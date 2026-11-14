"""Compile the real meebo_websocket.h against a simulated nonblocking socket.

Run from honesty-box: python3 firmware/tests/test_socket_deadline.py
Tests the actual write deadline and WebSocket transport replacement without
accessing USB, WiFi or the running brain. Socket ownership here models the
shared ownership documented by the installed NetworkClient implementation.
"""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "meebo/src"

WIFI = r'''
#pragma once
#include <cstddef>
#include <cstdint>
#include <memory>
uint32_t millis();
void delay(uint32_t);
struct FakeSerial { template<class... Args> void printf(const char*, Args...) {} };
inline FakeSerial Serial;
struct SocketState {
    bool open = true;
    unsigned stops = 0;
    unsigned ownersDestroyed = 0;
};
class WiFiClient {
public:
    std::shared_ptr<SocketState> state = std::make_shared<SocketState>();
    WiFiClient() = default;
    WiFiClient(const WiFiClient&) = default;
    virtual ~WiFiClient() { ++state->ownersDestroyed; }
    virtual size_t write(const uint8_t*, size_t) { return 0; }
    size_t write(uint8_t value) { return write(&value, 1); }
    int fd() const { return state->open ? 42 : -1; }
    void stop() { state->open = false; ++state->stops; }
};
'''

WEBSOCKET = r'''
#pragma once
#include "WiFi.h"
enum WStype_t { WStype_CONNECTED, WStype_DISCONNECTED };
class WebSocketsClient {
public:
    unsigned callbacks = 0;
    virtual ~WebSocketsClient() { delete _client.tcp; }
protected:
    struct Client { WiFiClient* tcp = nullptr; bool isSSL = false; unsigned pongTimeoutCount = 0; } _client;
    virtual void runCbEvent(WStype_t, uint8_t*, size_t) { ++callbacks; }
};
'''

SOCKETS = r'''
#pragma once
#include <cstddef>
#define MSG_DONTWAIT 0x40
int send(int socket, const void* data, size_t size, int flags);
'''

MAIN = r'''
#include <cassert>
#include <cerrno>
#include <climits>
#include <string>
#include <vector>
#include "meebo_websocket.h"

uint32_t clockMs = 0;
unsigned calls = 0;
std::string behavior;
std::vector<uint8_t> delivered;
uint32_t millis() { return clockMs; }
void delay(uint32_t ms) { clockMs += ms; }

int send(int socket, const void* data, size_t size, int flags) {
    assert(socket == 42 && flags == MSG_DONTWAIT);
    ++calls;
    if (behavior == "again") { errno = EAGAIN; return -1; }
    if (behavior == "retransmit" && calls <= 1500) { errno = EAGAIN; return -1; }
    if (behavior == "zero") return 0;
    if (behavior == "error") { errno = EPIPE; return -1; }
    if (behavior == "partial_error" && calls > 1) { errno = ECONNRESET; return -1; }
    if (behavior == "interrupted" && calls <= 2) { errno = EINTR; return -1; }
    const auto* bytes = static_cast<const uint8_t*>(data);
    const size_t n = behavior == "partial" || behavior == "partial_error" ? 1 : size;
    delivered.insert(delivered.end(), bytes, bytes + n);
    return static_cast<int>(n);
}

class TestWebSocket : public meebo::BrainWebSocket {
public:
    void adopt(WiFiClient* client, bool ssl = false) {
        delete _client.tcp;
        _client.tcp = client;
        _client.isSSL = ssl;
    }
    WiFiClient* transport() { return _client.tcp; }
    void emit(WStype_t type) { runCbEvent(type, nullptr, 0); }
};

int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string scenario = argv[1];
    WiFiClient original;
    meebo::DeadlineClient client(original);
    std::vector<uint8_t> data(2000);
    for (unsigned i = 0; i < data.size(); ++i) data[i] = i % 251;

    if (scenario == "success") {
        assert(client.write(data.data(), data.size()) == data.size());
        assert(delivered == data && calls == 1 && clockMs == 0);
        assert(client.state->open && client.state->stops == 0);
    } else if (scenario == "again" || scenario == "zero") {
        behavior = scenario;
        assert(client.write(data.data(), data.size()) == 0);
        assert(clockMs == 3000 && calls == 3000);
        assert(!client.state->open && client.state->stops == 1);
    } else if (scenario == "partial") {
        behavior = "partial";
        data.resize(6000);
        assert(client.write(data.data(), data.size()) == 3000);
        assert(clockMs == 3000 && calls == 3000);
        assert(delivered == std::vector<uint8_t>(data.begin(), data.begin() + 3000));
        assert(!client.state->open && client.state->stops == 1);
    } else if (scenario == "retransmit") {
        behavior = "retransmit";
        assert(client.write(data.data(), data.size()) == data.size());
        assert(clockMs == 1500 && calls == 1501 && delivered == data);
        assert(client.state->open && client.state->stops == 0);
    } else if (scenario == "error" || scenario == "partial_error") {
        behavior = scenario;
        const unsigned prefix = scenario == "partial_error" ? 1 : 0;
        assert(client.write(data.data(), data.size()) == prefix);
        assert(calls == prefix + 1 && clockMs == prefix);
        assert(!client.state->open && client.state->stops == 1);
    } else if (scenario == "interrupted") {
        behavior = "interrupted";
        assert(client.write(data.data(), data.size()) == data.size());
        assert(calls == 3 && clockMs == 2 && delivered == data);
        assert(client.state->open && client.state->stops == 0);
    } else if (scenario == "wrap") {
        behavior = "again";
        const uint32_t start = UINT32_MAX - 500;
        clockMs = start;
        assert(client.write(data.data(), data.size()) == 0);
        assert(clockMs - start == 3000 && calls == 3000);
        assert(!client.state->open);
    } else if (scenario == "no_data") {
        assert(client.write(nullptr, 10) == 0);
        assert(client.write(data.data(), 0) == 0);
        assert(client.state->open && client.state->stops == 0);
        client.state->open = false;
        assert(client.write(data.data(), 10) == 0);
        assert(calls == 0 && clockMs == 0 && client.state->stops == 0);
    } else if (scenario == "replace_transport") {
        TestWebSocket ws;
        for (unsigned connection = 0; connection < 3; ++connection) {
            auto* transport = new WiFiClient;
            auto state = transport->state;
            ws.adopt(transport);
            ws.emit(WStype_CONNECTED);
            assert(dynamic_cast<meebo::DeadlineClient*>(ws.transport()) != nullptr);
            assert(state->ownersDestroyed == 1 && state->open && state->stops == 0);
            assert(ws.callbacks == connection + 1);
            assert(ws.transport()->write(data.data(), 5) == 5);
        }
    } else if (scenario == "other_events") {
        TestWebSocket ws;
        auto* transport = new WiFiClient;
        ws.adopt(transport, true);
        ws.emit(WStype_CONNECTED);
        assert(ws.transport() == transport && ws.callbacks == 1);
        ws.emit(WStype_DISCONNECTED);
        assert(ws.transport() == transport && ws.callbacks == 2);
    } else return 2;
}
'''


class SocketDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            raise unittest.SkipTest("A C++ compiler is required")
        cls.tmp = tempfile.TemporaryDirectory(prefix="meebo-socket-test-")
        root = Path(cls.tmp.name)
        (root / "lwip").mkdir()
        (root / "WiFi.h").write_text(WIFI)
        (root / "WebSocketsClient.h").write_text(WEBSOCKET)
        (root / "lwip/sockets.h").write_text(SOCKETS)
        (root / "test.cpp").write_text(MAIN)
        cls.binary = root / "test"
        subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-I", str(root),
                        "-I", str(SOURCE), str(root / "test.cpp"), "-o", str(cls.binary)],
                       check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_scenario(self, name):
        subprocess.run([str(self.binary), name], check=True, timeout=5)

    def test_success_keeps_socket_open(self): self.run_scenario("success")
    def test_eagain_stops_at_three_seconds(self): self.run_scenario("again")
    def test_zero_progress_stops_at_three_seconds(self): self.run_scenario("zero")
    def test_hotspot_retransmit_keeps_connection_open(self): self.run_scenario("retransmit")
    def test_partial_progress_does_not_extend_deadline(self): self.run_scenario("partial")
    def test_socket_error_closes_connection(self): self.run_scenario("error")
    def test_partial_frame_error_closes_connection(self): self.run_scenario("partial_error")
    def test_eintr_can_recover_within_deadline(self): self.run_scenario("interrupted")
    def test_millis_wrap_does_not_extend_deadline(self): self.run_scenario("wrap")
    def test_null_empty_and_closed_socket_are_benign(self): self.run_scenario("no_data")
    def test_reconnect_replaces_transport_without_closing_shared_socket(self): self.run_scenario("replace_transport")
    def test_ssl_and_other_events_preserve_transport(self): self.run_scenario("other_events")


if __name__ == "__main__":
    unittest.main(verbosity=2)
