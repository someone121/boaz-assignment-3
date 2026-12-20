// Device-side model of the building and of the dispatcher's memory (feature 006,
// data-model.md Floors, ElevatorConfig, Model, RememberedPassenger).
//
// Everything here is plain, statically sized data: no heap, no constructors that
// allocate. The whole Model is one static object, reset (never reallocated) at every
// SimulationConfig.
#pragma once

#include <cstdint>

#include "core_limits.h"

namespace elevator {

/// Why a floor set was refused (mirrors the errors of Python's Floors.from_*).
enum class FloorsStatus : std::uint8_t { Ok, Empty, TooMany, Repeated, Reversed };

/// A set of integer floors, as the contract writes it: a range or an explicit list.
struct Floors {
    bool is_range = true;
    std::int32_t lowest = 0;   ///< Smallest floor (both forms).
    std::int32_t highest = 0;  ///< Largest floor (both forms).
    int count = 0;             ///< List form only: entries in listed.
    std::int32_t listed[MAX_LIST_FLOORS] = {};  ///< List form only: ascending, no repeats.

    /// A range {lowest..highest}; it is stored as two bounds and never expanded.
    static FloorsStatus from_range(std::int32_t lowest, std::int32_t highest, Floors* out);
    /// A list in any order; stored ascending. Refuses an empty list, a repeat, or too many.
    /// On a refusal *out is left unchanged.
    static FloorsStatus from_list(const std::int32_t* values, int count, Floors* out);

    /// The empty set (no floor belongs to it): the state of an unconfigured model.
    void clear();

    /// Whether floor belongs to the set (binary search for a list).
    bool contains(std::int32_t floor) const;
};

/// Per-elevator boarding time, seconds (only mean is used by the algorithms).
struct BoardingTime {
    double mean = 0.0;
    double std = 0.0;
    double min = 0.0;
};

/// One elevator of SimulationConfig.building.elevators, in config order.
struct ElevatorConfig {
    char id[ID_BUFFER_BYTES] = {};
    Floors floors;
    std::int32_t initial_floor = 0;
    std::int32_t max_persons = 0;
    double max_weight_kg = 0.0;
    double door_open_s = 0.0;
    double door_close_s = 0.0;
    double max_speed_floors_per_s = 0.0;
    double acceleration_floors_per_s2 = 0.0;
    BoardingTime boarding_time_s;
};

/// The SimulationConfig fields the algorithms use.
struct SimulationConfigIn {
    Floors floors;
    int elevator_count = 0;
    ElevatorConfig elevators[MAX_ELEVATORS];
};

/// The dispatch algorithm; chosen on the device, applied at SimulationConfig.
enum class Algorithm : std::uint8_t { Fcfs, Scan, CostInsertion };

/// Where a remembered passenger is, as CostInsertion's _classify decides.
enum class Phase : std::uint8_t { Waiting, Riding };

/// A passenger CostInsertion assigned to an elevator and still expects to serve.
struct RememberedPassenger {
    std::uint32_t seq = 0;  ///< Assignment order; the smallest is dropped first.
    std::int32_t src = 0;
    std::int32_t dst = 0;
    Phase phase = Phase::Waiting;
};

/// One elevator's remembered passengers (parity-vectors.md rule 8: at most 64).
struct PassengerBook {
    RememberedPassenger entries[MAX_REMEMBERED_PER_ELEVATOR];
    int count = 0;
};

/// Everything the board knows between messages.
struct Model {
    bool configured = false;
    Algorithm algorithm = Algorithm::CostInsertion;  ///< Applied at the last configure.
    double alpha = 1.0;                              ///< Applied at the last configure.
    int elevator_count = 0;
    ElevatorConfig elevators[MAX_ELEVATORS];
    Floors building_floors;
    PassengerBook book[MAX_ELEVATORS];
    std::uint32_t next_seq = 0;  ///< One counter for all elevators; +1 per remembered passenger.

    /// Back to the unconfigured state: everything cleared, next_seq 0, default settings.
    void reset();

    /// Resets, then takes the elevators of config and the settings of this run.
    void configure(const SimulationConfigIn& config, Algorithm chosen, double chosen_alpha);

    /// Index (config order) of the elevator with this exact id, or -1. Equality only.
    int index_of(const char* id) const;
};

}  // namespace elevator
