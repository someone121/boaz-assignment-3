// The operator's console (feature 006, T021; contracts/console.md). Text in, text out: the
// serial port itself belongs to main.cpp.
#pragma once

#include <cstddef>

#include "model.h"
#include "settings.h"

namespace elevator {

/// Enough for any reply or status line.
constexpr std::size_t CONSOLE_REPLY_BYTES = 320;

/// What the `show` line reports besides the settings.
struct BoardStatus {
    Algorithm applied_algorithm = Algorithm::CostInsertion;
    double applied_alpha = 1.0;
    const char* net = "ap";  ///< "ap" or "sta".
    const char* ssid = "";
    const char* ip = "0.0.0.0";
    int port = 0;
    bool client = false;
    bool configured = false;
};

/// Writes the `show` line, without a line ending.
void format_status(const Settings& settings, const BoardStatus& status, char* out, std::size_t capacity);

/// Runs one command. Writes the reply (empty for an empty line). True when a setting was
/// accepted, so that the caller stores it.
bool run_command(const char* line, Settings& settings, const BoardStatus& status, char* reply,
                 std::size_t capacity);

/// Collects typed characters into command lines ("\n" or "\r\n").
class ConsoleInput {
public:
    /// True when c completes a line, which line() returns until the next push().
    bool push(char c);
    /// A line that was too long comes back as "?", which no command matches.
    const char* line() const { return buffer_; }

private:
    static constexpr std::size_t kCapacity = 80;

    char buffer_[kCapacity] = {};
    std::size_t len_ = 0;
    bool too_long_ = false;
};

}  // namespace elevator
