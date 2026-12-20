#include "settings_codec.h"

namespace elevator {

StoredSettings encode_settings(const Settings& settings) {
    StoredSettings stored;
    stored.algo = to_string(settings.algorithm);
    stored.has_alpha = true;
    stored.alpha = settings.alpha;
    return stored;
}

Settings decode_settings(const StoredSettings& stored, bool* valid) {
    Settings settings;
    *valid = (stored.algo == nullptr || algorithm_from_name(stored.algo, &settings.algorithm)) &&
             (!stored.has_alpha || settings.stage_alpha(stored.alpha));
    if (!*valid) return Settings();
    settings.pending = false;  // nothing is applied yet, so there is no change to announce
    return settings;
}

}  // namespace elevator
