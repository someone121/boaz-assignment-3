// Line framer (feature 006, data-model.md LineFramer, FR-001, FR-014).
//
// Splits the TCP byte stream into lines ending in "\n" (a "\r" before it is dropped).
// A line longer than MAX_LINE_BYTES is dropped whole, up to its "\n", with one event;
// the line after it is framed normally. Empty lines are ignored. Static buffer only.
#pragma once

#include <cstddef>

#include "core_limits.h"

namespace elevator {

/// Receives what the framer finds. Implemented by the session.
/// A callback must not call feed() or reset() on the framer that is calling it; the line
/// pointer is valid only until the callback returns.
class LineSink {
public:
    /// A complete line, without its ending; line[len] is a terminator.
    virtual void on_line(const char* line, std::size_t len) = 0;
    /// A line was longer than MAX_LINE_BYTES and is being dropped (once per such line).
    virtual void on_line_too_long() = 0;

protected:
    ~LineSink() = default;
};

/// Turns chunks of bytes into lines.
class LineFramer {
public:
    /// Consumes data[0, len) and reports every line it completes.
    void feed(const char* data, std::size_t len, LineSink& sink);
    /// Forgets a partial line (a new client starts clean).
    void reset();

private:
    // One spare byte for a "\r" after a line of exactly MAX_LINE_BYTES, one for the terminator.
    static constexpr std::size_t kCapacity = static_cast<std::size_t>(MAX_LINE_BYTES) + 1;

    void end_line(LineSink& sink);

    char buffer_[kCapacity + 1] = {};
    std::size_t len_ = 0;
    bool discarding_ = false;
};

}  // namespace elevator
