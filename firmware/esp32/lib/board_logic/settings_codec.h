// How the settings are stored on the board (feature 006, T022; research R7): NVS namespace
// "dispatch", keys "algo" (text) and "alpha" (double). board_settings.cpp does the storing.
#pragma once

#include "settings.h"

namespace elevator {

/// The two stored values; nullptr and has_alpha == false mean "not stored yet".
struct StoredSettings {
    const char* algo = nullptr;
    bool has_alpha = false;
    double alpha = 0.0;
};

/// The values to store for settings. algo points to static text.
StoredSettings encode_settings(const Settings& settings);

/// The settings to start with. A value that was never stored gives its default. When a stored
/// value is unusable, *valid is false and both settings are the defaults.
Settings decode_settings(const StoredSettings& stored, bool* valid);

}  // namespace elevator
