"""Compile the firmware's actual cache receive block with a controllable filesystem."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_link_recovery import function

ROOT = Path(__file__).resolve().parents[1]

STUB = r'''
#include <cassert>
#include <cstdint>
#include <string>
#include <vector>
#include <algorithm>
struct FakeFile {
    bool open = true;
    bool shortWrite = false;
    size_t written = 0;
    explicit operator bool() const { return open; }
    void close() { open = false; }
    size_t write(const uint8_t*, size_t n) {
        size_t result = shortWrite ? n - 1 : n;
        written += result;
        return result;
    }
} cacheFile;
struct FakeFS {
    bool renameOK = true;
    std::vector<std::string> removed;
    bool remove(const char* path) { removed.emplace_back(path); return true; }
    bool rename(const char*, const char*) { return renameOK; }
} LittleFS;
std::string cacheId = "clip", cachePath = "/meebo-clip.pcm";
size_t cacheExpected = 8, cacheReceived = 0;
struct Playback {
    size_t bytes = 0;
    void push(const uint8_t*, size_t length) { bytes += length; }
} playback;
struct Link {
    Playback* _playback = &playback;
    void receive(uint8_t* payload, size_t length);
};
std::vector<std::string> replies;
void cacheReply(Link*, const char* key, const char* id) {
    assert(std::string(id) == "clip");
    if (std::string(key) == "audio_chunk") assert(cacheFile.written >= cacheReceived);
    replies.emplace_back(key);
}
'''

MAIN = r'''
int main(int argc, char** argv) {
    assert(argc == 2);
    std::string scenario = argv[1];
    Link link;
    uint8_t payload[12] = {};
    if (scenario == "success") {
        link.receive(payload, 4);
        assert(cacheExpected == 8 && cacheReceived == 4);
        assert(replies == std::vector<std::string>{"audio_chunk"});
        link.receive(payload, 4);
        assert((replies == std::vector<std::string>{"audio_chunk", "audio_chunk", "audio_cached"}));
        assert(!cacheFile && cacheExpected == 0 && cacheReceived == 0);
        assert(playback.bytes == 0);
    } else if (scenario == "short_write") {
        cacheFile.shortWrite = true;
        link.receive(payload, 4);
        assert(replies == std::vector<std::string>{"audio_error"});
        assert(!cacheFile && cacheExpected == 0 && cacheReceived == 0);
        link.receive(payload, 4);
        assert(playback.bytes == 4);  // failed cache must not swallow later streaming PCM
    } else if (scenario == "oversize") {
        link.receive(payload, 12);
        assert(replies == std::vector<std::string>{"audio_error"});
        assert(cacheFile.written == 0 && cacheExpected == 0 && cacheReceived == 0);
    } else if (scenario == "rename_failure") {
        LittleFS.renameOK = false;
        link.receive(payload, 8);
        assert((replies == std::vector<std::string>{"audio_chunk", "audio_error"}));
        assert(!cacheFile && cacheExpected == 0 && cacheReceived == 0);
        assert(std::find(LittleFS.removed.begin(), LittleFS.removed.end(), "/meebo-clip.pcm.tmp") != LittleFS.removed.end());
    } else if (scenario == "reset") {
        cacheReceived = 4;
        resetCacheUpload();
        assert(!cacheFile && cacheExpected == 0 && cacheReceived == 0);
        assert(LittleFS.removed == std::vector<std::string>{"/meebo-clip.pcm.tmp"});
    } else return 2;
}
'''


class CacheUploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            raise unittest.SkipTest("A C++ compiler is required")
        cpp = (ROOT / "meebo/src/meebo_link.cpp").read_text()
        start = cpp.index("        case WStype_BIN:") + len("        case WStype_BIN:")
        end = cpp.index("            break;", start)
        source = (STUB + function(cpp, "static void resetCacheUpload()")
                  + "\nvoid Link::receive(uint8_t* payload, size_t length) {\n"
                  + cpp[start:end] + "\n}\n" + MAIN)
        cls.tmp = tempfile.TemporaryDirectory(prefix="meebo-cache-test-")
        path = Path(cls.tmp.name)
        (path / "test.cpp").write_text(source)
        cls.binary = path / "test"
        subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", str(path / "test.cpp"),
                        "-o", str(cls.binary)], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_scenario(self, name):
        subprocess.run([str(self.binary), name], check=True, timeout=5)

    def test_each_committed_chunk_is_acknowledged_before_completion(self): self.run_scenario("success")
    def test_short_write_fails_and_releases_streaming(self): self.run_scenario("short_write")
    def test_oversize_chunk_is_never_written(self): self.run_scenario("oversize")
    def test_rename_failure_clears_transfer_state(self): self.run_scenario("rename_failure")
    def test_reset_cleans_partial_file_and_counters(self): self.run_scenario("reset")


if __name__ == "__main__":
    unittest.main(verbosity=2)
