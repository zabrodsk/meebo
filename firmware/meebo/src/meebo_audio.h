/**
 * @file meebo_audio.h
 * @brief Audio queues between the I2S modules and the brain link.
 *
 * Audio format everywhere: signed 16-bit little-endian mono PCM at 16 kHz.
 *
 * MicUplink  — the microphone's capture task (core 0) pushes every chunk in;
 *              loop() pulls fixed-size frames out for the transport. It also
 *              keeps a running RMS/peak for the `level` event, gated or not.
 * Playback   — brain PCM is queued from loop() (serial) or the network task
 *              (WebSocket); a FreeRTOS task of its own drains it into the
 *              speaker, because Speaker::writeSamples() blocks on i2s_write.
 */

#ifndef MEEBO_AUDIO_H
#define MEEBO_AUDIO_H

#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/stream_buffer.h"
#include "freertos/semphr.h"

namespace meebo {

static constexpr int SAMPLE_RATE = 16000;
static constexpr int BYTES_PER_MS = SAMPLE_RATE * 2 / 1000;   // 32

class MicUplink {
public:
    bool begin(size_t bytes);

    // Capture task (core 0). Copies into the queue and updates the level meter.
    void onSamples(const int16_t* samples, int count);

    // false = captured audio is dropped at the source (muted, or speaker playing).
    void setOpen(bool open) { _open = open; }
    bool isOpen() const { return _open; }

    size_t available() const;
    // Reads exactly `samples` samples if that many are queued, else nothing.
    bool readFrame(int16_t* dst, size_t samples);
    void discard();

    // RMS and peak (0..32767) since the previous call.
    void takeLevel(int& rms, int& peak);

    uint32_t dropped() const { return _dropped; }
    size_t capacity() const { return _capacity; }

private:
    StreamBufferHandle_t _sb = nullptr;
    size_t _capacity = 0;
    volatile bool _open = false;
    volatile uint32_t _dropped = 0;

    portMUX_TYPE _levelMux = portMUX_INITIALIZER_UNLOCKED;
    uint64_t _sumSquares = 0;
    uint32_t _count = 0;
    int _peak = 0;
};

class Playback {
public:
    typedef void (*WriteFn)(const int16_t* samples, int count);

    bool begin(size_t bytes, WriteFn write);

    // Any task. Queues a whole chunk, or drops it when it does not fit
    // (protocol: the newest chunk is the one dropped).
    bool push(const uint8_t* pcm, size_t len);
    // Empties the queue now (stop_audio). Takes effect on the playback task.
    void flush();
    // Holds PCM back until `untilMs` (millis), so a tone and PCM never share I2S.
    void holdUntil(uint32_t untilMs) { _holdUntil = untilMs; }
    // Holds PCM back until released (the meeting is paused). Queued audio is kept.
    void setHeld(bool held) { _held = held; }
    bool held() const { return _held; }

    // Queued or sounding.
    bool active() const;
    // millis() when the last PCM was handed to the speaker (0 = never).
    uint32_t lastWriteMs() const { return _lastWriteMs; }

    // Edge flags for the `playback` event, each returned once.
    bool takeStarted();
    bool takeEnded();

    size_t capacity() const { return _capacity; }
    size_t queued() const;
    uint32_t dropped() const { return _dropped; }

    void _taskLoop();
    uint32_t receivedBytes() const { return _receivedBytes; }
    uint32_t writtenBytes() const { return _writtenBytes; }
    uint32_t underruns() const { return _underruns; }
    bool playClip(const char* path, const char* id);
    bool takeClipDone(char* id, size_t size);

private:
    StreamBufferHandle_t _sb = nullptr;
    SemaphoreHandle_t _pushLock = nullptr;
    WriteFn _write = nullptr;
    size_t _capacity = 0;

    volatile bool _playing = false;
    volatile bool _started = false;
    volatile bool _ended = false;
    volatile bool _flushRequested = false;
    volatile uint32_t _holdUntil = 0;
    volatile bool _held = false;
    volatile uint32_t _lastPushMs = 0;
    volatile uint32_t _lastWriteMs = 0;
    volatile uint32_t _dropped = 0;
    volatile uint32_t _receivedBytes = 0;
    volatile uint32_t _writtenBytes = 0;
    volatile uint32_t _underruns = 0;
    char _clipPath[64] = {};
    char _clipId[40] = {};
    char _clipDone[40] = {};
};

// Base64 helpers (mbedTLS). Return the output length, or -1 on error / no room.
int base64Encode(const uint8_t* src, size_t len, char* dst, size_t dstSize);
int base64Decode(const char* src, size_t len, uint8_t* dst, size_t dstSize);

}  // namespace meebo

#endif  // MEEBO_AUDIO_H
