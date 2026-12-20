#include "board_net.h"

#include <Arduino.h>
#include <WiFi.h>
#include <lwip/sockets.h>

#include <cerrno>
#include <cstdio>

#include "client_slot.h"
#include "net_config.h"

#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#define USING_EXAMPLE_SECRETS
#endif

// secrets.h may leave any of them out.
#ifndef AP_SSID
#define AP_SSID nullptr
#endif
#ifndef AP_PASSWORD
#define AP_PASSWORD nullptr
#endif
#ifndef STA_SSID
#define STA_SSID nullptr
#endif
#ifndef STA_PASSWORD
#define STA_PASSWORD nullptr
#endif

namespace board_net {

using namespace elevator;

namespace {

void write_log(const char* text);

LogFn log_line = nullptr;
NetPlan plan(STA_SSID);
ClientSlot slot(write_log);
WiFiServer server(kPort);
WiFiClient client;
IPAddress current_ip;
char address[46] = "0.0.0.0";

void write_log(const char* text) {
    if (log_line != nullptr) log_line(text);
}

void start_access_point() {
    const char* warning = nullptr;
    const ApSettings ap = choose_access_point(AP_SSID, AP_PASSWORD, &warning);
    if (warning != nullptr) write_log(warning);
    WiFi.mode(WIFI_AP);
    if (!WiFi.softAP(ap.ssid, ap.password)) write_log("warning: the access point did not start");
}

void act(NetAction action) {
    if (action == NetAction::StartAccessPoint) {
        start_access_point();
    } else if (action == NetAction::JoinNetwork) {
        WiFi.mode(WIFI_STA);
        WiFi.setSleep(false);  // power saving would add up to 100 ms to each answer
        WiFi.begin(STA_SSID, STA_PASSWORD);
    }
}

bool update_address() {
    const IPAddress found = plan.mode() == NetMode::AccessPoint ? WiFi.softAPIP() : WiFi.localIP();
    if (found == current_ip) return false;  // toString() uses the heap, so only on a change
    current_ip = found;
    std::snprintf(address, sizeof address, "%s", found.toString().c_str());
    return true;
}

void accept_client() {
    WiFiClient arrived = server.accept();
    if (!arrived) return;
    arrived.setNoDelay(true);
    if (slot.accept(arrived.remoteIP().toString().c_str())) client.stop();
    client = arrived;
}

void close_client() {
    client.stop();
    slot.close();
}

}  // namespace

void begin(LogFn log) {
    log_line = log;
#ifdef USING_EXAMPLE_SECRETS
    write_log("warning: no include/secrets.h, using the public placeholder password");
#endif
    WiFi.persistent(false);
    WiFi.setAutoReconnect(false);  // NetPlan decides when to join again
    act(plan.begin(millis()));
    server.begin();
    server.setNoDelay(true);
    if (!server) write_log("warning: the TCP server did not start");
    update_address();
}

bool poll() {
    const NetMode before = plan.mode();
    act(plan.update(WiFi.status() == WL_CONNECTED, millis()));
    accept_client();
    const bool moved = plan.mode() != before;
    return (moved || plan.mode() != NetMode::AccessPoint) && (update_address() || moved);
}

bool take_reset() { return slot.take_reset(); }

// Reads the socket directly: WiFiClient::connected() stays true after the PC closes normally.
std::size_t read(char* out, std::size_t capacity) {
    if (!slot.active()) return 0;
    const int count = recv(client.fd(), out, capacity, MSG_DONTWAIT);
    if (count > 0) return static_cast<std::size_t>(count);
    if (count == 0 || (errno != EWOULDBLOCK && errno != EAGAIN)) close_client();
    return 0;
}

// Not WiFiClient::write(), which can wait 10 s for a PC that is gone. An answer is so small
// that it only does not fit when thousands of bytes before it were never acknowledged.
void write(const char* data, std::size_t len) {
    if (!slot.active()) return;
    if (send(client.fd(), data, len, MSG_DONTWAIT) != static_cast<int>(len)) close_client();
}

bool has_client() { return slot.active(); }

const char* net_name() { return plan.mode() == NetMode::AccessPoint ? "ap" : "sta"; }

const char* ssid() {
    if (plan.mode() != NetMode::AccessPoint) return STA_SSID;
    const char* warning = nullptr;
    return choose_access_point(AP_SSID, AP_PASSWORD, &warning).ssid;
}

const char* ip() { return address; }

}  // namespace board_net
