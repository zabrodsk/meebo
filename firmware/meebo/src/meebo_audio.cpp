#include "meebo_audio.h"
#include <esp_heap_caps.h>
#include <mbedtls/base64.h>
#include <math.h>
#include <LittleFS.h>

namespace meebo {

// PCM that has stopped arriving for this long counts as the end of playback, so
// network jitter between paced chunks does not flap start/end events.
static constexpr uint32_t PLAYBACK_END_GAP_MS = 250;
// Queue this much before starting, or start anyway once chunks stop arriving.
// The speaker DMA immediately consumes up to 128 ms. The old 120 ms reserve
// could disappear before the next WiFi packet arrived. Keep half a second.
static constexpr size_t PLAYBACK_PREBUFFER_BYTES = 500 * BYTES_PER_MS;
static constexpr uint32_t PLAYBACK_PREBUFFER_WAIT_MS = 250;
static constexpr uint32_t PLAYBACK_DMA_MS = 128;
// One writeSamples() call: 16 ms. Small, so stop_audio and holds react quickly.
static constexpr size_t PLAYBACK_CHUNK_SAMPLES = 256;

// Audio queues prefer PSRAM and fall back to internal RAM.
static StreamBufferHandle_t createStream(size_t bytes) {
    uint8_t* storage = (uint8_t*)heap_caps_malloc(bytes + 1, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!storage) storage = (uint8_t*)heap_caps_malloc(bytes + 1, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    StaticStreamBuffer_t* control = (StaticStreamBuffer_t*)heap_caps_malloc(sizeof(StaticStreamBuffer_t), MALLOC_CAP_INTERNAL);
    if (!storage || !control) {
        free(storage);
        free(control);
        return nullptr;
    }
    return xStreamBufferCreateStatic(bytes, 1, storage, control);
}

// ---------------------------------------------------------------- MicUplink

bool MicUplink::begin(size_t bytes) {
    _sb = createStream(bytes);
    _capacity = _sb ? bytes : 0;
    return _sb != nullptr;
}

void MicUplink::onSamples(const int16_t* samples, int count) {
    uint64_t sum = 0;
    int peak = 0;
    for (int i = 0; i < count; i++) {
        int s = samples[i];
        sum += (int64_t)s * s;
        int a = s < 0 ? -s : s;
        if (a > peak) peak = a;
    }
    portENTER_CRITICAL(&_levelMux);
    _sumSquares += sum;
    _count += count;
    if (peak > _peak) _peak = peak;
    portEXIT_CRITICAL(&_levelMux);

    if (!_open || !_sb) return;
    size_t bytes = count * sizeof(int16_t);
    if (xStreamBufferSpacesAvailable(_sb) < bytes) {
        _dropped = _dropped + 1;
        return;
    }
    xStreamBufferSend(_sb, samples, bytes, 0);
}

size_t MicUplink::available() const {
    return _sb ? xStreamBufferBytesAvailable(_sb) / sizeof(int16_t) : 0;
}

bool MicUplink::readFrame(int16_t* dst, size_t samples) {
    if (available() < samples) return false;
    xStreamBufferReceive(_sb, dst, samples * sizeof(int16_t), 0);
    return true;
}

void MicUplink::discard() {
    // Reading (not xStreamBufferReset) keeps this safe while the capture task writes.
    int16_t scratch[256];
    while (_sb && xStreamBufferReceive(_sb, scratch, sizeof(scratch), 0) > 0) {}
}

void MicUplink::takeLevel(int& rms, int& peak) {
    portENTER_CRITICAL(&_levelMux);
    uint64_t sum = _sumSquares;
    uint32_t n = _count;
    peak = _peak;
    _sumSquares = 0;
    _count = 0;
    _peak = 0;
    portEXIT_CRITICAL(&_levelMux);
    rms = n ? (int)sqrt((double)sum / n) : 0;
    if (rms > 32767) rms = 32767;
    if (peak > 32767) peak = 32767;
}

// ----------------------------------------------------------------- Playback

static void playbackTrampoline(void* self) {
    ((Playback*)self)->_taskLoop();
}

bool Playback::begin(size_t bytes, WriteFn write) {
    _write = write;
    _sb = createStream(bytes);
    _pushLock = xSemaphoreCreateMutex();
    if (!_sb || !_pushLock) return false;
    _capacity = bytes;
    // Core 0 next to the speaker's own task; above the mic task so I2S never starves.
    return xTaskCreatePinnedToCore(playbackTrampoline, "MeeboPlay", 8192, this, 3, nullptr, 0) == pdPASS;
}

bool Playback::push(const uint8_t* pcm, size_t len) {
    len &= ~(size_t)1;   // whole samples only
    if (!_sb || len == 0) return false;
    if (xSemaphoreTake(_pushLock, pdMS_TO_TICKS(20)) != pdTRUE) {
        _dropped = _dropped + 1;
        return false;
    }
    bool ok = xStreamBufferSpacesAvailable(_sb) >= len;
    if (ok) {
        xStreamBufferSend(_sb, pcm, len, 0);
        _lastPushMs = millis();
        _receivedBytes += len;
    } else {
        _dropped = _dropped + 1;
    }
    xSemaphoreGive(_pushLock);
    return ok;
}

bool Playback::active() const {
    return _playing || _clipPath[0] || queued() > 0;
}

size_t Playback::queued() const {
    return _sb ? xStreamBufferBytesAvailable(_sb) : 0;
}

bool Playback::takeStarted() {
    if (!_started) return false;
    _started = false;
    return true;
}

bool Playback::takeEnded() {
    if (!_ended) return false;
    _ended = false;
    return true;
}

void Playback::flush() {
    if (!_pushLock) return;
    xSemaphoreTake(_pushLock, portMAX_DELAY);
    _clipPath[0] = 0;
    _flushRequested = true;
    xSemaphoreGive(_pushLock);
}

bool Playback::playClip(const char* path, const char* id) {
    if (xSemaphoreTake(_pushLock, pdMS_TO_TICKS(20)) != pdTRUE) return false;
    bool ok = (!_playing || _flushRequested) && !_clipPath[0];
    if (ok) {
        snprintf(_clipPath, sizeof(_clipPath), "%s", path);
        snprintf(_clipId, sizeof(_clipId), "%s", id);
    }
    xSemaphoreGive(_pushLock);
    return ok;
}

bool Playback::takeClipDone(char* id, size_t size) {
    if (xSemaphoreTake(_pushLock, pdMS_TO_TICKS(2)) != pdTRUE) return false;
    bool done = _clipDone[0];
    if (done) { snprintf(id, size, "%s", _clipDone); _clipDone[0] = 0; }
    xSemaphoreGive(_pushLock);
    return done;
}

void Playback::_taskLoop() {
    static int16_t chunk[PLAYBACK_CHUNK_SAMPLES];
    File clip;
    char clipId[40] = {};
    bool priming = true;
    bool gapPending = false;
    for (;;) {
        if (_flushRequested) {
            // Only this task reads the stream, and writers never block on it, so a
            // reset here is safe. The push lock keeps a writer out meanwhile.
            xSemaphoreTake(_pushLock, portMAX_DELAY);
            xStreamBufferReset(_sb);
            clip.close();
            _flushRequested = false;
            priming = true;
            gapPending = false;
            if (_playing) {
                _playing = false;
                _ended = true;
            }
            xSemaphoreGive(_pushLock);
        }

        if (_held || (int32_t)(millis() - _holdUntil) < 0) {
            // A deliberate hold is not a network underrun.
            priming = true;
            gapPending = false;
            _lastWriteMs = millis();
            vTaskDelay(pdMS_TO_TICKS(5));
            continue;
        }

        if (!clip && _clipPath[0]) {
            xSemaphoreTake(_pushLock, portMAX_DELAY);
            clip = LittleFS.open(_clipPath, "r");
            snprintf(clipId, sizeof(clipId), "%s", _clipId);
            _clipPath[0] = 0;
            xSemaphoreGive(_pushLock);
            if (clip) { _playing = true; _started = true; }
        }
        if (clip) {
            size_t got = clip.read(reinterpret_cast<uint8_t*>(chunk), sizeof(chunk));
            if (got) {
                _write(chunk, got / sizeof(int16_t));
                _writtenBytes += got;
                _lastWriteMs = millis();
            } else {
                clip.close();
                _playing = false;
                _ended = true;
                priming = true;
                xSemaphoreTake(_pushLock, portMAX_DELAY);
                snprintf(_clipDone, sizeof(_clipDone), "%s", clipId);
                xSemaphoreGive(_pushLock);
            }
            continue;
        }

        size_t avail = xStreamBufferBytesAvailable(_sb);
        if (_playing && !avail && millis() - _lastWriteMs > PLAYBACK_END_GAP_MS) {
            _playing = false;
            _ended = true;
            priming = true;
            gapPending = false;
        }
        if (priming) {
            bool ready = avail >= PLAYBACK_PREBUFFER_BYTES ||
                         (avail > 0 && millis() - _lastPushMs > PLAYBACK_PREBUFFER_WAIT_MS);
            if (!ready) {
                vTaskDelay(pdMS_TO_TICKS(5));
                continue;
            }
            if (!_playing) _started = true;
            if (gapPending) {
                _underruns++;
                gapPending = false;
            }
            priming = false;
            _playing = true;
            _lastWriteMs = millis();
        }

        size_t got = xStreamBufferReceive(_sb, chunk, sizeof(chunk), pdMS_TO_TICKS(10));
        if (got >= sizeof(int16_t)) {
            _write(chunk, got / sizeof(int16_t));   // blocks while the I2S DMA is full
            _writtenBytes += got;
            _lastWriteMs = millis();
        } else {
            // Once DMA runs dry, refill the reserve instead of playing every
            // late packet immediately and stuttering repeatedly.
            uint32_t gap = millis() - _lastWriteMs;
            if (gap > PLAYBACK_END_GAP_MS) {
                _playing = false;
                _ended = true;
                priming = true;
                gapPending = false;
            } else if (gap > PLAYBACK_DMA_MS) {
                priming = true;
                gapPending = true;
            }
        }
    }
}

// ------------------------------------------------------------------ base64

int base64Encode(const uint8_t* src, size_t len, char* dst, size_t dstSize) {
    size_t out = 0;
    if (mbedtls_base64_encode((unsigned char*)dst, dstSize, &out, src, len) != 0) return -1;
    return (int)out;
}

int base64Decode(const char* src, size_t len, uint8_t* dst, size_t dstSize) {
    size_t out = 0;
    if (mbedtls_base64_decode(dst, dstSize, &out, (const unsigned char*)src, len) != 0) return -1;
    return (int)out;
}

}  // namespace meebo
