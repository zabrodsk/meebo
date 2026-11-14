/**
 * @file meebo_link.h
 * @brief The box's connection to the brain (see PROTOCOL.md).
 *
 * Transport A: WiFi + WebSocket client, run on a FreeRTOS task of its own so a
 * slow connect or a full TCP window never stalls loop(). Transport B: JSON lines
 * on USB serial, relayed by brain/bridge_serial.py. Device -> brain traffic goes
 * over the WebSocket while it is up, else over serial. Brain -> device traffic is
 * accepted from both: WebSocket text is queued for loop() (nextMessage), WebSocket
 * binary goes straight into the Playback queue; serial arrives as Atech actions,
 * which loop() hands over (storeWifi, and its own handling of meebo / meebo_pcm).
 *
 * WiFi settings live only in NVS (Preferences namespace "meebo"), written by the
 * meebo_wifi serial action. Nothing is compiled in.
 */

#ifndef MEEBO_LINK_H
#define MEEBO_LINK_H

#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/message_buffer.h"
#include "freertos/semphr.h"
#include "meebo_audio.h"

namespace meebo {

class Link {
public:
    static constexpr int WS_FRAME_SAMPLES = 1600;      // 100 ms per binary frame
    static constexpr int SERIAL_FRAME_SAMPLES = 800;   // 50 ms per meebo_audio line

    void begin(const char* fwVersion, Playback* playback);
    // Called by the UI task, so a blocked socket loop cannot disable recovery.
    void poll();

    const char* deviceId() const { return _deviceId; }
    bool wsUp() const { return _wsUp; }
    bool wifiUp() const { return _wifiUp; }
    bool wifiConfigured() const { return _configured; }
    int rssi() const { return _wifiUp ? _rssi : 0; }
    const char* transport() const { return _wsUp ? "wifi" : "serial"; }
    int frameSamples() const { return _wsUp ? WS_FRAME_SAMPLES : SERIAL_FRAME_SAMPLES; }
    // "wifi", "wifi...", "serial" or "no brain", for the idle screen.
    const char* status() const;

    // The bridge sent us something, so serial has a listener.
    void noteSerialPeer() { _serialPeer = true; }
    void setMuted(bool muted) { _muted = muted; }
    void setPaused(bool paused) { _paused = paused; }

    // Device -> brain. One JSON object, no newline.
    void sendJson(const char* json);
    void sendHello(bool forceSerial = false);
    // `count` must be frameSamples(). Returns false when the frame was dropped.
    bool sendAudio(const int16_t* samples, int count);

    // Brain -> device JSON received over the WebSocket. Copies one message into
    // buf (NUL-terminated) and returns its length, or 0 when none is waiting.
    // buf must hold MAX_TEXT + 1 bytes.
    static constexpr size_t MAX_TEXT = 1024;
    size_t nextMessage(char* buf, size_t size);

    // meebo_wifi: {"ssid","pass","brain"}; {"ssid":""} clears. False = bad value.
    bool storeWifi(const char* json, const char** error);

    uint32_t audioDropped() const { return _audioDropped; }

    void _taskLoop();
    void _onWsEvent(int type, uint8_t* payload, size_t length);

private:
    void _formatHello(char* buf, size_t size, const char* transport);
    void _loadConfig();
    bool _queueText(const char* json, size_t len);

    char _deviceId[16] = "meebo-0000";
    const char* _fw = "0";
    Playback* _playback = nullptr;

    SemaphoreHandle_t _cfgLock = nullptr;
    SemaphoreHandle_t _txTextLock = nullptr;
    String _ssid, _pass, _brain;

    MessageBufferHandle_t _txText = nullptr;
    MessageBufferHandle_t _txAudio = nullptr;
    MessageBufferHandle_t _rxText = nullptr;

    volatile bool _configured = false;
    volatile bool _reconfigure = true;
    volatile bool _wifiUp = false;
    volatile bool _wsUp = false;
    volatile bool _serialPeer = false;
public:
    // Diagnostics for the heartbeat: the link task's loop count and where it is.
    volatile uint32_t taskBeat = 0;
    volatile uint32_t taskStackFree = 0;
    volatile uint8_t taskStep = 0;   // 1 cfg, 2 wifi wait, 3 ws begin, 4 ws.loop, 5 send text, 6 send audio, 7 idle
    volatile uint32_t recoveries = 0;
    bool wsUpFlag() const { return _wsUp; }
private:
    volatile uint32_t _lastRxAt = 0;
    volatile bool _restartRequested = false;
    uint32_t _observedBeat = 0;
    uint32_t _progressAt = 0;
    uint32_t _recoveryAt = 0;
    uint32_t _wsMissingAt = 0;
    volatile bool _muted = false;
    volatile bool _paused = false;
    volatile int _rssi = 0;
    volatile uint32_t _audioDropped = 0;
};

}  // namespace meebo

#endif  // MEEBO_LINK_H
