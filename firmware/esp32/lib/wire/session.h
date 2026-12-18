// One client's conversation (feature 006, data-model.md "Session state machine",
// contracts/device-server.md "Per line").
#pragma once

#include <cstddef>

#include "core_limits.h"
#include "dispatcher.h"
#include "messages.h"
#include "model.h"
#include "settings.h"

namespace elevator {

/// Receives one log text without the "[dispatch] " prefix or a line ending.
using LogFn = void (*)(const char* text);

/// Turns contract lines into Responses. Large (about 18 KB): keep it static.
class Session {
public:
    Session(MessageReader& reader, Model& model, Settings& settings, DispatcherSource source,
            LogFn log);
    Session(const Session&) = delete;
    Session& operator=(const Session&) = delete;

    /// Handles one framed line. Returns the bytes of the Response written to out (with its
    /// "\n"), or 0 when nothing may be sent. out needs RESPONSE_BYTES.
    std::size_t on_line(const char* line, std::size_t len, char* out, std::size_t capacity);

    /// The framer dropped a line that was too long.
    void on_line_too_long();

    /// A new client or a disconnect: back to unconfigured. The settings are kept.
    void reset();

    bool configured() const { return model_.configured; }

private:
    void on_config(ReadStatus status);
    void on_state(ReadStatus status);
    std::size_t on_request(ReadStatus status, char* out, std::size_t capacity);
    void clear_group();
    void spoil_group();
    bool group_complete() const { return seen_count_ == model_.elevator_count; }
    void dropped(const char* format, ...) __attribute__((format(printf, 2, 3)));
    void log(const char* text) const;

    MessageReader& reader_;
    Model& model_;
    Settings& settings_;
    DispatcherSource source_;
    LogFn log_;
    Dispatcher* dispatcher_ = nullptr;
    ElevatorStateIn states_[MAX_ELEVATORS];  ///< By config index.
    bool seen_[MAX_ELEVATORS] = {};
    int seen_count_ = 0;
    bool collecting_ = false;  ///< A state line arrived since the last Request.
    bool invalid_ = false;     ///< A line of this group was bad, so it gets no answer.
};

}  // namespace elevator
