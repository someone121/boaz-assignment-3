#include "board_settings.h"

#include <Preferences.h>

#include <cmath>

#include "settings_codec.h"

namespace board_settings {

using namespace elevator;

namespace {

constexpr const char* kNamespace = "dispatch";
constexpr const char* kAlgo = "algo";
constexpr const char* kAlpha = "alpha";

}  // namespace

Settings load(LogFn log) {
    Preferences flash;
    StoredSettings stored;
    char algo[16] = "";
    // Opened for writing, because opening a namespace that does not exist yet only to read fails.
    if (!flash.begin(kNamespace, false)) {
        log("warning: cannot open the stored settings, using the defaults");
        return Settings();
    }
    // A value of another type or size reads as "" or NaN, which the codec refuses.
    if (flash.isKey(kAlgo)) {
        flash.getString(kAlgo, algo, sizeof algo);
        stored.algo = algo;
    }
    stored.has_alpha = flash.isKey(kAlpha);
    if (stored.has_alpha) {
        const bool is_double = flash.getBytesLength(kAlpha) == sizeof(double);
        stored.alpha = is_double ? flash.getDouble(kAlpha, NAN) : NAN;
    }
    flash.end();
    bool valid = false;
    const Settings settings = decode_settings(stored, &valid);
    if (!valid) log("warning: the stored settings are not usable, using the defaults");
    return settings;
}

void save(const Settings& settings, LogFn log) {
    const StoredSettings stored = encode_settings(settings);
    Preferences flash;
    const bool saved = flash.begin(kNamespace, false) && flash.putString(kAlgo, stored.algo) > 0 &&
                       flash.putDouble(kAlpha, stored.alpha) > 0;
    flash.end();
    if (!saved) log("warning: the settings were not stored, a reboot will lose them");
}

}  // namespace board_settings
