#pragma once

#include <WiFi.h>
#include <WebSocketsClient.h>
#include <lwip/sockets.h>
#include <errno.h>
#include <new>

namespace meebo {

// NetworkClient::write can spend ten seconds in select(), then reset that
// budget after each partial write. The WebSockets timeout outside it cannot
// interrupt that call. A blocked ping also blocks mic uplink and QUIT.
class DeadlineClient : public WiFiClient {
public:
    explicit DeadlineClient(const WiFiClient& client) : WiFiClient(client) {}
    using WiFiClient::write;

    size_t write(const uint8_t* data, size_t size) override {
        const uint32_t started = millis();
        size_t sent = 0;
        int lastError = 0;
        const int socket = fd();
        if (!data || socket < 0) return 0;
        // Hotspot retransmits can take more than one second even on a live link.
        // Keep a total deadline, with room for a retransmit before retiring it.
        while (sent < size && millis() - started < 3000) {
            int n = ::send(socket, data + sent, size - sent, MSG_DONTWAIT);
            if (n > 0) sent += n;
            else if (n < 0) {
                lastError = errno;
                if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) break;
            }
            if (sent < size) delay(1);
        }
        // A partial WebSocket frame cannot be reused on the next connection.
        if (sent != size) {
            Serial.printf("{\"type\":\"meebo_socket_write_failed\",\"elapsed_ms\":%lu,\"sent\":%u,\"size\":%u,\"errno\":%d}\n",
                          (unsigned long)(millis() - started), (unsigned)sent, (unsigned)size, lastError);
            stop();
        }
        return sent;
    }
};

class BrainWebSocket : public WebSocketsClient {
protected:
    void runCbEvent(WStype_t type, uint8_t* payload, size_t length) override {
        if (type == WStype_DISCONNECTED) {
            Serial.printf("{\"type\":\"meebo_socket_closed\",\"pong_timeouts\":%u}\n",
                          (unsigned)_client.pongTimeoutCount);
        }
        if (type == WStype_CONNECTED && _client.tcp && !_client.isSSL) {
            auto* original = _client.tcp;
            auto* bounded = new (std::nothrow) DeadlineClient(*original);
            if (!bounded) {
                original->stop();
                return;
            }
            // NetworkClient copies share the socket and RX buffer. Its destructor
            // releases ownership without stop(), so the connection stays open.
            _client.tcp = bounded;
            delete original;
        }
        WebSocketsClient::runCbEvent(type, payload, length);
    }
};

}  // namespace meebo
