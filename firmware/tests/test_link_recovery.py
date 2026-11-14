"""Host regression tests for the actual watchdog and QUIT retry code.

Run from honesty-box: python3 firmware/tests/test_link_recovery.py
No USB, WiFi, server connection or firmware upload is used. The tests compile
Link::poll(), setMode() and the quit retry block extracted from the firmware,
with a simulated uint32 clock and observable WiFi/serial/playback operations.
They test recovery decisions, not whether ESP32 WiFi.disconnect unblocks lwIP.
"""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def function(source: str, signature: str) -> str:
    """Extract a definition, retaining its body exactly as compiled on the board."""
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 1
    for index in range(opening + 1, len(source)):
        depth += (source[index] == "{") - (source[index] == "}")
        if depth == 0:
            return source[start:index + 1]
    raise ValueError(f"Unclosed function: {signature}")


STUB = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
uint32_t clockMs = 0;
uint32_t millis() { return clockMs; }
struct FakeWifi {
    unsigned calls = 0;
    bool disconnect(bool powerOff, bool eraseSettings, unsigned waitMs) {
        assert(!powerOff && !eraseSettings && waitMs == 0);
        ++calls;
        return true;
    }
} WiFi;
struct FakeSerial {
    unsigned calls = 0;
    template<class... Args> void printf(const char*, Args...) { ++calls; }
} Serial;
'''


UI_STUB = r'''
Link brainLink;
enum class Mode { Idle, Setup, Meeting, Paused, Rating };
Mode mode = Mode::Paused;
bool quitPending = true, timerOn = true, screenDirty = false, lengthTouched = false;
int rating = 0, alignStep = 0, people = 2, lengthMin = 5, setupStep = 0;
int PEOPLE_DEFAULT = 2, LENGTH_DEFAULT = 5;
uint32_t timerDeadline = 60000, setupTouchedAt = 0;
int32_t timerPausedLeft = 30000;
std::string setupTitle;
struct FakePlayback {
    bool held = true;
    unsigned flushes = 0;
    void setHeld(bool value) { held = value; }
    void flush() { ++flushes; }
} playback;
std::vector<std::string> events;
void sendEvent(const char* key, const char* value) {
    assert(std::string(value) == "1");
    events.emplace_back(key);
}
'''


MAIN = r'''
void observe(Link& link, uint32_t now) {
    clockMs = now;
    link.poll();
}
int main(int argc, char** argv) {
    assert(argc == 2);
    std::string scenario = argv[1];
    Link link;
    link._configured = true;
    link._wsUp = true;
    link._paused = true;
    link._muted = true;
    if (scenario == "healthy") {
        for (uint32_t t = 0; t < 60000; t += 250) {
            ++link.taskBeat;
            if (t % 5000 == 0) link._lastRxAt = t;
            observe(link, t);
        }
        assert(!link._restartRequested && link.recoveries == 0);
        assert(WiFi.calls == 0 && Serial.calls == 0);
    } else if (scenario == "stalled") {
        link.taskBeat = 10;
        observe(link, 1000);
        observe(link, 8999);
        assert(link.recoveries == 0);
        observe(link, 9000);
        assert(link.recoveries == 1 && link._restartRequested && !link._wsUp);
        assert(WiFi.calls == 1);
        assert(link._paused && link._muted);  // recovery preserves meeting controls
        observe(link, 16999);
        assert(link.recoveries == 1);
        observe(link, 17000);
        assert(link.recoveries == 2 && WiFi.calls == 2);
    } else if (scenario == "silent_peer") {
        link._lastRxAt = 1000;
        for (uint32_t t = 1000; t <= 10999; ++t) {
            ++link.taskBeat;
            observe(link, t);
        }
        assert(link.recoveries == 0);
        ++link.taskBeat;
        observe(link, 11000);
        assert(link.recoveries == 1 && link._restartRequested && !link._wsUp);
        assert(WiFi.calls == 0);  // responsive socket task can reconnect itself
    } else if (scenario == "failed_connects") {
        link._wsUp = false;
        link._wifiUp = true;
        for (uint32_t t = 0; t < 30000; t += 250) {
            ++link.taskBeat;  // connection attempts return, so it is not a stuck task
            observe(link, t);
        }
        assert(link.recoveries == 0);
        ++link.taskBeat;
        observe(link, 30000);
        assert(link.recoveries == 1 && WiFi.calls == 1 && link._restartRequested);
        assert(link._paused && link._muted);
        for (uint32_t t = 30250; t < 60000; t += 250) {
            ++link.taskBeat;
            observe(link, t);
        }
        assert(link.recoveries == 1);  // allow another full reconnect window
        ++link.taskBeat;
        observe(link, 60000);
        assert(link.recoveries == 2 && WiFi.calls == 2);
    } else if (scenario == "wifi_join") {
        link._wsUp = false;
        link._wifiUp = false;
        for (uint32_t t = 0; t < 60000; t += 250) {
            ++link.taskBeat;
            observe(link, t);
        }
        assert(link.recoveries == 0 && WiFi.calls == 0);
        link._wifiUp = true;
        for (uint32_t t = 60000; t < 89000; t += 250) {
            ++link.taskBeat;
            observe(link, t);
        }
        assert(link.recoveries == 0);  // WiFi join time does not consume WS deadline
    } else if (scenario == "unconfigured") {
        link._configured = false;
        observe(link, 60000);
        assert(link.recoveries == 0 && WiFi.calls == 0);
    } else if (scenario == "wrap") {
        const uint32_t start = UINT32_MAX - 4000;
        link.taskBeat = 1;
        link._recoveryAt = start - 10000;
        link._lastRxAt = start;
        observe(link, start);
        observe(link, start + uint32_t(7999));
        assert(link.recoveries == 0);
        observe(link, start + uint32_t(8000));
        assert(link.recoveries == 1 && WiFi.calls == 1);
    } else if (scenario == "quit_retry") {
        brainLink._configured = true;
        brainLink._wsUp = false;
        clockMs = 8000;
        brainLink.poll();
        retryQuit(clockMs);
        assert(quitPending && events.empty());
        setMode(Mode::Paused);  // reconnect reports the same meeting
        assert(quitPending);
        brainLink._wsUp = true;
        retryQuit(8500);
        retryQuit(8999);
        assert(events.size() == 1 && events[0] == "meeting_end");
        retryQuit(9000);
        assert(events.size() == 2 && events[1] == "meeting_end");
        setMode(Mode::Rating);  // server acknowledges the end
        assert(!quitPending && !timerOn && !playback.held && playback.flushes == 1);
        retryQuit(9500);
        assert(events.size() == 2);  // no quit retry can become knob_long/start
    } else if (scenario == "idle_ack") {
        setMode(Mode::Idle);  // server already ended it during the disconnect
        assert(!quitPending && !timerOn && !brainLink._paused);
        brainLink._wsUp = true;
        retryQuit(10000);
        assert(events.empty());
    } else return 2;
    return 0;
}
'''


class LinkRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            raise unittest.SkipTest("A C++ compiler is required")
        cpp = (ROOT / "meebo/src/meebo_link.cpp").read_text()
        header = (ROOT / "meebo/src/meebo_link.h").read_text()
        project = (ROOT / "project.yaml").read_text()
        constants = "\n".join(re.findall(
            r"static constexpr uint32_t LINK_(?:TASK_STALL|RX_STALE|CONNECT_STALE)_MS = \d+;", cpp))
        # Use scalar field definitions from the real header, with public access for
        # the test driver. Other fields/types are unused by poll().
        fields = "\n".join(re.findall(
            r"(?:volatile )?(?:bool|uint32_t|uint8_t|int) \w+ = (?:false|true|\d+);", header))
        link_class = "class Link { public:\n" + fields + "\nvoid poll();\n" + (
            "bool wsUp() const { return _wsUp; }\n"
            "void setPaused(bool value) { _paused = value; }\n};\n")
        retry_start = project.index("    static uint32_t quitRetryAt = 0;")
        retry_end = project.index("    wasWs = brainLink.wsUp();", retry_start)
        retry = "void retryQuit(uint32_t now) {\n" + project[retry_start:retry_end] + "\n}\n"
        source = (STUB + constants + "\n" + link_class + function(cpp, "void Link::poll()")
                  + UI_STUB + function(project, "static void setMode(Mode m)") + retry + MAIN)
        cls.tmp = tempfile.TemporaryDirectory(prefix="meebo-link-test-")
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

    def test_healthy_stream_and_pongs_never_restart(self): self.run_scenario("healthy")
    def test_frozen_socket_task_recovers_and_rate_limits(self): self.run_scenario("stalled")
    def test_missing_peer_uses_socket_restart(self): self.run_scenario("silent_peer")
    def test_repeated_failed_connections_cycle_wifi(self): self.run_scenario("failed_connects")
    def test_wifi_join_does_not_trigger_connection_deadline(self): self.run_scenario("wifi_join")
    def test_unconfigured_device_does_not_restart_wifi(self): self.run_scenario("unconfigured")
    def test_millis_wrap_preserves_deadline(self): self.run_scenario("wrap")
    def test_pending_quit_survives_recovery_and_retries_until_rating(self): self.run_scenario("quit_retry")
    def test_idle_ack_stops_quit_retries(self): self.run_scenario("idle_ack")


if __name__ == "__main__":
    unittest.main(verbosity=2)
