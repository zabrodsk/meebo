"""Run the actual playback task against a simulated clock, WiFi and 128 ms DMA.

No board is touched. Optional source directory allows comparing older firmware.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "meebo/src"

STUB = r'''
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <deque>
#include <memory>
#include <vector>
using std::size_t;
unsigned long millis();
void advance(unsigned long);
using portMUX_TYPE = int;
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL(x) ((void)0)
#define portEXIT_CRITICAL(x) ((void)0)
#define pdMS_TO_TICKS(x) (x)
#define pdTRUE 1
#define pdPASS 1
#define portMAX_DELAY 0xffffffff
#define MALLOC_CAP_SPIRAM 1
#define MALLOC_CAP_8BIT 2
#define MALLOC_CAP_INTERNAL 4
inline void* heap_caps_malloc(size_t n, int) { return malloc(n); }
inline void vTaskDelay(unsigned long n) { advance(n); }
inline int xTaskCreatePinnedToCore(void(*)(void*), const char*, int, void*, int, void*, int) { return 1; }
using SemaphoreHandle_t = void*;
inline void* xSemaphoreCreateMutex() { return reinterpret_cast<void*>(1); }
inline int xSemaphoreTake(void*, unsigned long) { return 1; }
inline void xSemaphoreGive(void*) {}
struct Buffer { size_t capacity; std::deque<uint8_t> bytes; };
using StreamBufferHandle_t = Buffer*;
struct StaticStreamBuffer_t {};
inline Buffer* xStreamBufferCreateStatic(size_t n, int, uint8_t*, StaticStreamBuffer_t*) { return new Buffer{n, {}}; }
inline size_t xStreamBufferBytesAvailable(Buffer* b) { return b->bytes.size(); }
inline size_t xStreamBufferSpacesAvailable(Buffer* b) { return b->capacity-b->bytes.size(); }
inline size_t xStreamBufferSend(Buffer* b, const void* src, size_t n, int) {
    n = std::min(n, xStreamBufferSpacesAvailable(b));
    auto p = static_cast<const uint8_t*>(src);
    b->bytes.insert(b->bytes.end(), p, p+n); return n;
}
inline size_t xStreamBufferReceive(Buffer* b, void* dst, size_t n, unsigned long wait) {
    if (b->bytes.empty() && wait) advance(wait);
    n = std::min(n, b->bytes.size()); auto p = static_cast<uint8_t*>(dst);
    for (size_t i=0; i<n; i++) { p[i]=b->bytes.front(); b->bytes.pop_front(); }
    return n;
}
inline void xStreamBufferReset(Buffer* b) { b->bytes.clear(); }
inline int mbedtls_base64_encode(unsigned char*, size_t, size_t*, const unsigned char*, size_t) { return -1; }
inline int mbedtls_base64_decode(unsigned char*, size_t, size_t*, const unsigned char*, size_t) { return -1; }
struct File {
    std::shared_ptr<std::vector<uint8_t>> data;
    size_t pos = 0;
    explicit operator bool() const { return bool(data); }
    void close() { data.reset(); }
    size_t read(uint8_t* dst, size_t n) {
        n = std::min(n, data->size()-pos);
        memcpy(dst, data->data()+pos, n); pos += n; return n;
    }
};
struct FakeFS {
    std::shared_ptr<std::vector<uint8_t>> data;
    File open(const char*, const char*) { return File{data,0}; }
};
inline FakeFS LittleFS;
'''

MAIN = r'''
#include "meebo_audio.h"
#include <cassert>
#include <functional>
#include <iostream>
#include <vector>
struct Done {};
struct Event { unsigned long t; std::function<void()> fn; };
unsigned long clockMs = 0, stopAt = 6000;
size_t nextEvent = 0;
std::vector<Event> events;
std::vector<int16_t> output;
double dmaEnd = 0;
int gaps = 0;
unsigned long millis() { return clockMs; }
void advance(unsigned long ms) {
    unsigned long target = clockMs + ms;
    while (nextEvent < events.size() && events[nextEvent].t <= target) {
        clockMs = events[nextEvent].t;
        auto fn = events[nextEvent++].fn; fn();
    }
    clockMs = target;
    if (clockMs >= stopAt) throw Done{};
}
void writeAudio(const int16_t* samples, int count) {
    if (dmaEnd > clockMs + 128) advance(static_cast<unsigned long>(dmaEnd-clockMs-128+0.5));
    if (!output.empty() && clockMs > dmaEnd + 1) gaps++;
    dmaEnd = std::max(dmaEnd, double(clockMs)) + count/16.0;
    output.insert(output.end(), samples, samples+count);
}
int main(int argc, char** argv) {
    std::string scenario = argv[1];
    meebo::Playback player;
    assert(player.begin(48000, writeAudio));
    std::vector<int> times;
    if (scenario == "jitter") times = {0,160,320,330,340,350,400,500,600,700,800,900};
    else if (scenario == "short") times = {0,10};
    else if (scenario == "pause") times = {0,1,2,3,4,5,100,200,300,400};
    else if (scenario == "flush") times = {0,1,2,3,4,5};
    else if (scenario == "overflow") times = std::vector<int>(20,0);
    else if (scenario == "rebuffer") times = {0,1,2,3,4,5,740,900,1060,1070,1080,1090};
    else if (scenario == "cached") times = std::vector<int>(12,0);
    else return 2;
    if (scenario == "cached") {
        LittleFS.data = std::make_shared<std::vector<uint8_t>>();
        for (int i=0;i<12;i++) for (int j=0;j<1600;j++) {
            LittleFS.data->push_back(i+1); LittleFS.data->push_back(0);
        }
        assert(player.playClip("/test.pcm", "test"));
    }
    for (int i=0; scenario != "cached" && i<int(times.size()); i++) {
        events.push_back({(unsigned long)times[i], [&,i]{
            int16_t frame[1600];
            std::fill_n(frame,1600,int16_t(i+1));
            player.push(reinterpret_cast<uint8_t*>(frame),sizeof(frame));
        }});
    }
    if (scenario == "pause") {
        events.push_back({150,[&]{player.setHeld(true);}});
        events.push_back({900,[&]{player.setHeld(false);}});
    }
    if (scenario == "flush") events.push_back({150,[&]{player.flush();}});
    std::stable_sort(events.begin(),events.end(),[](auto& a,auto& b){return a.t<b.t;});
    try { player._taskLoop(); } catch (Done&) {}
    assert(!player.active());
    assert(player.takeEnded());
    assert(!player.takeEnded());
    if (scenario == "cached") {
        char id[40]; assert(player.takeClipDone(id, sizeof(id)));
        assert(strcmp(id, "test") == 0); assert(!player.takeClipDone(id, sizeof(id)));
        assert(gaps == 0);
    }
    if (scenario == "overflow") assert(player.dropped() == 5);
    else assert(player.dropped() == 0);
    if (scenario != "flush" && scenario != "overflow") {
        assert(output.size() == times.size()*1600);
        for (size_t i=0;i<output.size();i++) assert(output[i] == int(i/1600)+1);
    }
    if (scenario == "flush") assert(output.size() < times.size()*1600);
    std::cout << scenario << ": samples=" << output.size() << " gaps=" << gaps << " drops=" << player.dropped() << "\n";
    if ((scenario == "jitter" || scenario == "short") && gaps) return 1;
    return 0;
}
'''

with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    (root / "stub.h").write_text(STUB)
    for header in ("Arduino.h", "freertos/FreeRTOS.h", "freertos/stream_buffer.h",
                   "freertos/semphr.h", "esp_heap_caps.h", "mbedtls/base64.h", "LittleFS.h"):
        path = root / header
        path.parent.mkdir(exist_ok=True)
        path.write_text('#include "stub.h"\n')
    (root / "main.cpp").write_text(MAIN)
    executable = root / "playback"
    subprocess.run(["c++", "-std=c++17", "-Wno-deprecated-volatile", f"-I{root}", f"-I{SOURCE}",
                    str(SOURCE / "meebo_audio.cpp"), str(root / "main.cpp"), "-o", str(executable)], check=True)
    failed = False
    for case in ("jitter", "short", "pause", "flush", "overflow", "rebuffer", "cached"):
        result = subprocess.run([str(executable), case])
        failed |= result.returncode != 0
    sys.exit(int(failed))
