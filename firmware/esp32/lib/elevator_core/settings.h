// The operator's choice of algorithm and alpha (feature 006, data-model.md "Settings").
#pragma once

#include <cmath>
#include <cstring>
#include <initializer_list>

#include "model.h"

namespace elevator {

/// The algorithm's short name, as the console and the log write it.
inline const char* to_string(Algorithm algorithm) {
    switch (algorithm) {
        case Algorithm::Fcfs: return "fcfs";
        case Algorithm::Scan: return "scan";
        case Algorithm::CostInsertion: return "costins";
    }
    return "unknown";
}

/// The algorithm with this short name (lower case). False, leaving *out alone, for any other.
inline bool algorithm_from_name(const char* name, Algorithm* out) {
    for (Algorithm algorithm : {Algorithm::Fcfs, Algorithm::Scan, Algorithm::CostInsertion}) {
        if (std::strcmp(name, to_string(algorithm)) != 0) continue;
        *out = algorithm;
        return true;
    }
    return false;
}

/// Chosen on the device, never over the wire. A change is only staged here; the session
/// applies it at the next SimulationConfig, so one run always has one algorithm (FR-009).
struct Settings {
    Algorithm algorithm = Algorithm::CostInsertion;
    double alpha = 1.0;
    bool pending = false;  ///< A change waits for the next SimulationConfig.

    void stage_algorithm(Algorithm value) {
        algorithm = value;
        pending = true;
    }

    /// False, changing nothing, unless value is finite and >= 0.
    bool stage_alpha(double value) {
        if (!std::isfinite(value) || value < 0.0) return false;
        alpha = value;
        pending = true;
        return true;
    }
};

}  // namespace elevator
