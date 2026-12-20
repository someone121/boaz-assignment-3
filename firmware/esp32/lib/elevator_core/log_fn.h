// How the host-testable libraries write to the log (feature 006, contracts/console.md).
#pragma once

namespace elevator {

/// Receives one log text without the "[dispatch] " prefix or a line ending.
using LogFn = void (*)(const char* text);

}  // namespace elevator
