#include "meebo_link.h"
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include <esp_mac.h>
#include <LittleFS.h>
#include "meebo_websocket.h"

namespace meebo {

static constexpr size_t TX_TEXT_BYTES = 4096;
static constexpr size_t TX_AUDIO_FRAMES = 4;   // 400 ms of uplink while TCP is slow
static constexpr size_t RX_TEXT_BYTES = 8192;
static constexpr size_t SERIAL_HEADROOM = 1024;  // TX buffer kept free for non-audio lines
// A WiFi join that has not finished by then is restarted from scratch.
static constexpr uint32_t WIFI_RETRY_MS = 20000;
static constexpr uint32_t WS_RECONNECT_MS = 2000;
// The library's own reconnect sometimes never fires after a heartbeat drop (seen on a
// phone hotspot, 14 Nov). After this long down with WiFi up, rebuild the socket.
static constexpr uint32_t WS_STUCK_MS = 8000;
static constexpr uint32_t LINK_TASK_STALL_MS = 8000;
static constexpr uint32_t LINK_RX_STALE_MS = 10000;
static constexpr uint32_t LINK_CONNECT_STALE_MS = 30000;
static constexpr int MAX_SENDS_PER_PASS = 4;   // frames per queue per loop pass

static BrainWebSocket ws;
static Link* wsOwner = nullptr;
static bool audioFs = false;
static File cacheFile;
static String cacheId, cachePath;
static size_t cacheExpected = 0, cacheReceived = 0;

static void resetCacheUpload() {
    cacheFile.close();
    if (cachePath.length()) LittleFS.remove((cachePath + ".tmp").c_str());
    cacheExpected = cacheReceived = 0;
}

static bool validClipId(const char* id) {
    if (strlen(id) != 32) return false;
    for (int i = 0; i < 32; i++) if (!isxdigit((unsigned char)id[i])) return false;
    return true;
}

static void cacheReply(Link* link, const char* key, const char* id) {
    char msg[128];
    snprintf(msg, sizeof(msg), "{\"type\":\"event\",\"key\":\"%s\",\"value\":\"%s\"}", key, id);
    link->sendJson(msg);
}

static void wsEventTrampoline(WStype_t type, uint8_t* payload, size_t length) {
    if (wsOwner) wsOwner->_onWsEvent((int)type, payload, length);
}

static void linkTaskTrampoline(void* self) {
    ((Link*)self)->_taskLoop();
}

// ws://host[:port][/path] -> parts. Only plain ws:// (the brain is on the LAN).
static bool parseWsUrl(const String& url, String& host, uint16_t& port, String& path) {
    if (!url.startsWith("ws://")) return false;
    String rest = url.substring(5);
    int slash = rest.indexOf('/');
    String hostPort = slash < 0 ? rest : rest.substring(0, slash);
    path = slash < 0 ? "/" : rest.substring(slash);
    int colon = hostPort.indexOf(':');
    host = colon < 0 ? hostPort : hostPort.substring(0, colon);
    port = colon < 0 ? 80 : (uint16_t)hostPort.substring(colon + 1).toInt();
    return host.length() > 0 && port > 0;
}

void Link::begin(const char* fwVersion, Playback* playback) {
    _fw = fwVersion;
    _playback = playback;
    audioFs = LittleFS.begin(true);

    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    snprintf(_deviceId, sizeof(_deviceId), "meebo-%02x%02x", mac[4], mac[5]);

    _cfgLock = xSemaphoreCreateMutex();
    _txTextLock = xSemaphoreCreateMutex();
    _txText = xMessageBufferCreate(TX_TEXT_BYTES);
    _txAudio = xMessageBufferCreate(TX_AUDIO_FRAMES * (WS_FRAME_SAMPLES * 2 + sizeof(size_t)));
    _rxText = xMessageBufferCreate(RX_TEXT_BYTES);
    _loadConfig();

    wsOwner = this;
    // Core 0, below the audio tasks: the WiFi stack lives there already.
    // WebSocket's nested parser callbacks plus LittleFS exceeded the old 6 KB
    // stack during audio_prepare. Keep headroom for filesystem/cache operations.
    xTaskCreatePinnedToCore(linkTaskTrampoline, "MeeboLink", 12288, this, 1, nullptr, 0);
}

void Link::poll() {
    const uint32_t now = millis();
    if (_wsUp || !_wifiUp) _wsMissingAt = now;
    if (taskBeat != _observedBeat) {
        _observedBeat = taskBeat;
        _progressAt = now;
    }
    if (!_configured || now - _recoveryAt < LINK_TASK_STALL_MS) return;
    const bool stalled = now - _progressAt >= LINK_TASK_STALL_MS;
    const bool silent = _wsUp && now - _lastRxAt >= LINK_RX_STALE_MS;
    const bool unreachable = _wifiUp && !_wsUp && now - _wsMissingAt >= LINK_CONNECT_STALE_MS;
    if (!stalled && !silent && !unreachable) return;
    _recoveryAt = now;
    recoveries++;
    _restartRequested = true;
    _wsUp = false;
    _wsMissingAt = now;
    if (stalled || unreachable) {
        // The socket owner cannot execute its own reconnect while blocked. Taking
        // the interface down makes its pending TCP operation fail. Do not delete
        // the task or reboot: either would lose pending controls or held locks.
        WiFi.disconnect(false, false, 0);
    }
    Serial.printf("{\"type\":\"meebo_link_recovery\",\"stalled\":%s,\"unreachable\":%s,\"step\":%u,\"count\":%lu}\n",
                  stalled ? "true" : "false", unreachable ? "true" : "false", (unsigned)taskStep, (unsigned long)recoveries);
}

void Link::_loadConfig() {
    Preferences prefs;
    prefs.begin("meebo", true);
    String ssid = prefs.getString("ssid", "");
    String pass = prefs.getString("pass", "");
    String brain = prefs.getString("brain", "");
    prefs.end();

    xSemaphoreTake(_cfgLock, portMAX_DELAY);
    _ssid = ssid;
    _pass = pass;
    _brain = brain;
    xSemaphoreGive(_cfgLock);
    _configured = ssid.length() > 0;
    _reconfigure = true;
}

bool Link::storeWifi(const char* json, const char** error) {
    JsonDocument doc;
    if (deserializeJson(doc, json) != DeserializationError::Ok || !doc.is<JsonObject>()) {
        *error = "value is not a JSON object";
        return false;
    }
    String ssid = doc["ssid"] | "";
    String pass = doc["pass"] | "";
    String brain = doc["brain"] | "";
    String host, path;
    uint16_t port;
    if (ssid.length() && !parseWsUrl(brain, host, port, path)) {
        *error = "brain must be ws://host:port/path";
        return false;
    }

    Preferences prefs;
    prefs.begin("meebo", false);
    if (ssid.length()) {
        prefs.putString("ssid", ssid);
        prefs.putString("pass", pass);
        prefs.putString("brain", brain);
    } else {
        prefs.clear();
    }
    prefs.end();
    _loadConfig();
    return true;
}

const char* Link::status() const {
    if (_wsUp) return "wifi";
    if (_configured && !_wifiUp) return "wifi...";
    return _serialPeer ? "serial" : "no brain";
}

void Link::_formatHello(char* buf, size_t size, const char* transport) {
    snprintf(buf, size,
             "{\"type\":\"hello\",\"device\":\"%s\",\"fw\":\"%s\",\"transport\":\"%s\",\"muted\":%s,\"paused\":%s,\"cached_audio\":%s,\"audio_chunk_ack\":%s}",
             _deviceId, _fw, transport, _muted ? "true" : "false", _paused ? "true" : "false", audioFs ? "true" : "false", audioFs ? "true" : "false");
}

void Link::sendHello(bool forceSerial) {
    char hello[256];
    bool ws = _wsUp && !forceSerial;
    _formatHello(hello, sizeof(hello), ws ? "wifi" : "serial");
    if (!ws || !_queueText(hello, strlen(hello))) {
        Serial.printf("{\"type\":\"meebo\",\"payload\":%s}\n", hello);
    }
}

bool Link::_queueText(const char* json, size_t len) {
    // FreeRTOS message buffers allow one writer. Both the UI task and the
    // WebSocket cache-reply callback produce text, so serialize those writes.
    if (!_txTextLock || xSemaphoreTake(_txTextLock, pdMS_TO_TICKS(2)) != pdTRUE) return false;
    bool sent = xMessageBufferSend(_txText, json, len, 0) == len;
    xSemaphoreGive(_txTextLock);
    return sent;
}

void Link::sendJson(const char* json) {
    size_t len = strlen(json);
    if (_wsUp && len <= MAX_TEXT) {
        if (_queueText(json, len)) return;
    }
    // One printf, so the line reaches the port whole.
    Serial.printf("{\"type\":\"meebo\",\"payload\":%s}\n", json);
}

bool Link::sendAudio(const int16_t* samples, int count) {
    size_t bytes = count * sizeof(int16_t);
    if (_wsUp && count == WS_FRAME_SAMPLES) {
        if (xMessageBufferSend(_txAudio, samples, bytes, 0) == bytes) return true;
        _audioDropped = _audioDropped + 1;
        return false;
    }

    // {"type":"meebo_audio","b64":"..."}\n with 1600 bytes -> 2136 base64 chars.
    static char line[40 + (SERIAL_FRAME_SAMPLES * 2 + 2) / 3 * 4 + 1];
    static const char head[] = "{\"type\":\"meebo_audio\",\"b64\":\"";
    size_t pos = sizeof(head) - 1;
    memcpy(line, head, pos);
    int n = base64Encode((const uint8_t*)samples, bytes, line + pos, sizeof(line) - pos - 4);
    if (n < 0) return false;
    pos += n;
    line[pos++] = '"';
    line[pos++] = '}';
    line[pos++] = '\n';
    // Never write half a line (the USB core truncates a write it cannot queue), and
    // leave headroom so event lines still fit when the host reads slowly.
    if ((size_t)Serial.availableForWrite() < pos + SERIAL_HEADROOM) {
        _audioDropped = _audioDropped + 1;
        return false;
    }
    Serial.write((const uint8_t*)line, pos);
    return true;
}

size_t Link::nextMessage(char* buf, size_t size) {
    if (!_rxText || size < 2) return 0;
    size_t n = xMessageBufferReceive(_rxText, buf, size - 1, 0);
    buf[n] = '\0';
    return n;
}

// ------------------------------------------------------------- link task

void Link::_onWsEvent(int type, uint8_t* payload, size_t length) {
    if (type != WStype_DISCONNECTED && type != WStype_ERROR) _lastRxAt = millis();
    switch ((WStype_t)type) {
        case WStype_CONNECTED: {
            // Anything queued while the socket was down is stale now.
            // (A receive buffer smaller than the next message would leave it in place.)
            static uint8_t scratch[WS_FRAME_SAMPLES * 2];
            while (xMessageBufferReceive(_txText, scratch, sizeof(scratch), 0) > 0) {}
            while (xMessageBufferReceive(_txAudio, scratch, sizeof(scratch), 0) > 0) {}
            char hello[256];
            _formatHello(hello, sizeof(hello), "wifi");
            ws.sendTXT(hello);
            _wsUp = true;
            break;
        }
        case WStype_DISCONNECTED:
            resetCacheUpload();
            _wsUp = false;
            break;
        case WStype_TEXT: {
            JsonDocument doc;
            if (length <= MAX_TEXT && deserializeJson(doc, payload, length) == DeserializationError::Ok) {
                const char* kind = doc["type"] | "";
                const char* id = doc["id"] | "";
                if (!strcmp(kind, "audio_prepare") || !strcmp(kind, "audio_play")) {
                    if (!audioFs || !validClipId(id)) {
                        if (!strcmp(kind, "audio_prepare")) resetCacheUpload();
                        cacheReply(this, "audio_error", id);
                        break;
                    }
                    String path = String("/meebo-") + id + ".pcm";
                    if (!strcmp(kind, "audio_play")) {
                        if (!LittleFS.exists(path.c_str()) || !_playback || !_playback->playClip(path.c_str(), id))
                            cacheReply(this, "audio_error", id);
                        break;
                    }
                    resetCacheUpload();
                    size_t bytes = doc["bytes"] | 0;
                    if (!bytes || bytes > 512000 || (bytes & 1)) { cacheReply(this, "audio_error", id); break; }
                    File existing = LittleFS.open(path.c_str(), "r");
                    bool hit = existing && existing.size() == bytes;
                    existing.close();
                    if (hit) { cacheReply(this, "audio_cached", id); break; }
                    // Evict only this app's audio files when the flash cache is full.
                    if (LittleFS.totalBytes() - LittleFS.usedBytes() < bytes + 4096) {
                        File root = LittleFS.open("/");
                        File old = root.openNextFile();
                        while (old && LittleFS.totalBytes() - LittleFS.usedBytes() < bytes + 4096) {
                            String name = old.path(); old.close();
                            if (name.startsWith("/meebo-")) LittleFS.remove(name.c_str());
                            old = root.openNextFile();
                        }
                        old.close(); root.close();
                    }
                    cacheId = id; cachePath = path; cacheExpected = bytes; cacheReceived = 0;
                    cacheFile = LittleFS.open((path + ".tmp").c_str(), "w");
                    if (cacheFile) cacheReply(this, "audio_ready", id);
                    else {
                        resetCacheUpload();
                        cacheReply(this, "audio_error", id);
                    }
                    break;
                }
            }
            if (length <= MAX_TEXT) xMessageBufferSend(_rxText, payload, length, 0);
            break;
        }
        case WStype_BIN:
            if (cacheFile) {
                if (cacheReceived + length > cacheExpected || cacheFile.write(payload, length) != length) {
                    resetCacheUpload();
                    cacheReply(this, "audio_error", cacheId.c_str());
                } else {
                    cacheReceived += length;
                    // The brain sends the next chunk only after this write finishes.
                    // That keeps flash transfers from filling the TCP receive window
                    // while live microphone frames travel in the other direction.
                    cacheReply(this, "audio_chunk", cacheId.c_str());
                    if (cacheReceived == cacheExpected) {
                        cacheFile.close();
                        LittleFS.remove(cachePath.c_str());
                        bool ok = LittleFS.rename((cachePath + ".tmp").c_str(), cachePath.c_str());
                        resetCacheUpload();
                        cacheReply(this, ok ? "audio_cached" : "audio_error", cacheId.c_str());
                    }
                }
            } else if (!cacheExpected && _playback) _playback->push(payload, length);
            break;
        default:
            break;
    }
}

void Link::_taskLoop() {
    bool wifiStarted = false;
    bool wsStarted = false;
    uint32_t wsDownSince = 0;
    uint32_t wifiBeganMs = 0;
    String ssid, pass, brain;
    static uint8_t buf[WS_FRAME_SAMPLES * 2];

    for (;;) {
        taskStackFree = uxTaskGetStackHighWaterMark(nullptr);
        taskBeat = taskBeat + 1;
        taskStep = 1;
        if (_restartRequested) {
            _restartRequested = false;
            if (wsStarted) ws.disconnect();
            wsStarted = false;
            _wsUp = false;
            // Rejoin after the independent watchdog took the interface down.
            if (WiFi.status() != WL_CONNECTED) {
                WiFi.reconnect();
                wifiBeganMs = millis();
            }
            wsDownSince = 0;
        }
        if (_reconfigure) {
            _reconfigure = false;
            if (wsStarted) ws.disconnect();
            if (wifiStarted) WiFi.disconnect(true);
            wsStarted = wifiStarted = false;
            _wsUp = _wifiUp = false;
            xSemaphoreTake(_cfgLock, portMAX_DELAY);
            ssid = _ssid;
            pass = _pass;
            brain = _brain;
            xSemaphoreGive(_cfgLock);
        }

        if (!ssid.length()) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }

        if (!wifiStarted) {
            WiFi.persistent(false);   // the settings live in our own NVS keys
            WiFi.mode(WIFI_STA);
            WiFi.setSleep(false);     // modem sleep adds 100+ ms of latency to audio
            WiFi.setAutoReconnect(true);
            WiFi.begin(ssid.c_str(), pass.c_str());
            wifiStarted = true;
            wifiBeganMs = millis();
        }

        _wifiUp = WiFi.status() == WL_CONNECTED;
        taskStep = 2;
        if (!_wifiUp) {
            if (wsStarted) {
                ws.disconnect();
                wsStarted = false;
                _wsUp = false;
            }
            if (millis() - wifiBeganMs > WIFI_RETRY_MS) {
                WiFi.disconnect();
                WiFi.begin(ssid.c_str(), pass.c_str());
                wifiBeganMs = millis();
            }
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        _rssi = WiFi.RSSI();

        if (!wsStarted) {
            taskStep = 3;
            String host, path;
            uint16_t port;
            if (!parseWsUrl(brain, host, port, path)) {
                vTaskDelay(pdMS_TO_TICKS(500));
                continue;
            }
            path += (path.indexOf('?') < 0 ? "?id=" : "&id=");
            path += _deviceId;
            ws.begin(host, port, path);
            ws.onEvent(wsEventTrampoline);
            ws.setReconnectInterval(WS_RECONNECT_MS);
            // PONG can sit behind audio-cache frames. Valid inbound traffic proves
            // the peer is alive; poll() owns the no-traffic deadline, rather than
            // disconnecting on a late PONG while we are still receiving audio.
            ws.enableHeartbeat(5000, 2500, 0);
            wsStarted = true;
            wsDownSince = millis();
        }

        taskStep = 4;
        ws.loop();

        if (_wsUp) {
            wsDownSince = 0;
        } else if (!wsDownSince) {
            wsDownSince = millis();
        } else if (millis() - wsDownSince > WS_STUCK_MS) {
            ws.disconnect();       // the next pass calls ws.begin() again
            wsStarted = false;
            wsDownSince = 0;
            vTaskDelay(pdMS_TO_TICKS(200));
            continue;
        }

        if (_wsUp) {
            size_t n;
            // A bounded batch per pass, and stop at the first failed write: on a dead
            // socket each write takes WEBSOCKETS_TCP_TIMEOUT to fail while the mic keeps
            // queueing frames, so draining "until empty" never returned and ws.loop()
            // never ran again to notice the drop (14 Nov, mid-meeting server restart).
            bool ok = true;
            taskStep = 5;
            for (int i = 0; ok && i < MAX_SENDS_PER_PASS; i++) {
                n = xMessageBufferReceive(_txText, buf, sizeof(buf), 0);
                if (!n) break;
                ok = ws.sendTXT(buf, n);
            }
            taskStep = 6;
            // Check inbound controls between mic frames, including on a slow uplink.
            for (int i = 0; ok && i < 1; i++) {
                n = xMessageBufferReceive(_txAudio, buf, sizeof(buf), 0);
                if (!n) break;
                ok = ws.sendBIN(buf, n);
            }
            if (!ok) {
                _wsUp = false;
                ws.disconnect();
                wsStarted = false;   // the next pass calls ws.begin() again
                wsDownSince = 0;
                vTaskDelay(pdMS_TO_TICKS(200));
                continue;
            }
        }
        taskStep = 7;
        vTaskDelay(pdMS_TO_TICKS(2));
    }
}

}  // namespace meebo
