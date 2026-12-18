// Board entry point for the dispatch firmware (feature 006, T020 and T023). Glue only: every decision
// lives in the host-tested libraries under lib/.
#include <Arduino.h>

#include <cstdio>
#include <cstring>

#include "board_net.h"
#include "board_settings.h"
#include "console.h"
#include "dispatchers.h"
#include "fp_guard.h"
#include "framer.h"
#include "session.h"

using namespace elevator;

namespace {

// One write from a fixed buffer: Serial.printf() uses the heap for more than 63 characters.
void log_line(const char* text) {
    char line[CONSOLE_REPLY_BYTES + 16];
    int length = std::snprintf(line, sizeof line, "[dispatch] %s\n", text);
    if (length >= static_cast<int>(sizeof line)) {
        length = sizeof line - 1;
        line[length - 1] = '\n';
    }
    Serial.write(reinterpret_cast<const uint8_t*>(line), static_cast<std::size_t>(length));
}

// Static on purpose: too big for the loop task's stack, and no heap is used per line.
alignas(16) uint8_t arena[JSON_ARENA_BYTES];
MessageReader reader(arena, sizeof arena);
Model model;
Settings settings;
Session session(reader, model, settings, dispatcher_for, log_line);
LineFramer framer;
char response[RESPONSE_BYTES];
ConsoleInput console;
char input[1460];  // one TCP segment

BoardStatus board_status() {
    BoardStatus status;
    status.applied_algorithm = model.algorithm;
    status.applied_alpha = model.alpha;
    status.net = board_net::net_name();
    status.ssid = board_net::ssid();
    status.ip = board_net::ip();
    status.port = board_net::kPort;
    status.client = board_net::has_client();
    status.configured = session.configured();
    return status;
}

void log_status() {
    char text[CONSOLE_REPLY_BYTES];
    format_status(settings, board_status(), text, sizeof text);
    log_line(text);
}

/// Passes each line to the session and sends its answer before the next line is read.
class SessionSink : public LineSink {
public:
    void on_line(const char* line, std::size_t len) override {
        if (!board_net::has_client()) return;  // lost while answering an earlier line
        const bool was_pending = settings.pending;
        const std::size_t bytes = session.on_line(line, len, response, sizeof response);
        if (bytes > 0) board_net::write(response, bytes);
        if (was_pending && !settings.pending) log_status();
    }
    void on_line_too_long() override { session.on_line_too_long(); }
};

SessionSink sink;

/// Runs at most one command typed on the USB console, so that pasted text cannot hold up the
/// TCP client. Replies are not log lines: no prefix.
void serve_console() {
    while (Serial.available() > 0) {
        if (!console.push(static_cast<char>(Serial.read()))) continue;
        char reply[CONSOLE_REPLY_BYTES + 1];
        const bool changed =
            run_command(console.line(), settings, board_status(), reply, CONSOLE_REPLY_BYTES);
        const std::size_t length = std::strlen(reply);
        if (length > 0) {
            reply[length] = '\n';
            Serial.write(reinterpret_cast<const uint8_t*>(reply), length + 1);
        }
        if (changed) board_settings::save(settings, log_line);  // its warning comes last
        return;
    }
}

}  // namespace

void setup() {
    Serial.setTxBufferSize(2048);
    Serial.begin(115200);
    Serial.setTxTimeoutMs(0);  // a stalled serial monitor must never delay an answer
    log_line("boot");
    if (!fp_self_test()) {
        while (true) {
            log_line("fp self-test FAILED, halted: this build would not answer like Python");
            delay(5000);
        }
    }
    log_line("fp self-test ok");
    settings = board_settings::load(log_line);
    // Nothing is applied before the first SimulationConfig; show a stored choice as waiting.
    settings.pending = settings.algorithm != model.algorithm || settings.alpha != model.alpha;
    board_net::begin(log_line);
    log_status();
}

void loop() {
    if (board_net::poll()) log_status();
    serve_console();
    const std::size_t count = board_net::read(input, sizeof input);
    if (board_net::take_reset()) {
        framer.reset();
        session.reset();
    }
    if (count > 0) {
        framer.feed(input, count, sink);
    } else {
        delay(1);  // nothing to do: let the idle task run
    }
}
