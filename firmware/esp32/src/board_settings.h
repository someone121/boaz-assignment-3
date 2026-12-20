// Keeps the operator's settings in the board's flash (feature 006, T023; research R7). Glue
// only: lib/board_logic/settings_codec.h decides what stored values mean.
#pragma once

#include "log_fn.h"
#include "settings.h"

namespace board_settings {

/// The stored settings, or the defaults (with a warning when what is stored is unusable).
elevator::Settings load(elevator::LogFn log);

/// Stores both settings; they survive a power cycle.
void save(const elevator::Settings& settings, elevator::LogFn log);

}  // namespace board_settings
