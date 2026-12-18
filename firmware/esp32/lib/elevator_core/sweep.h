// Stop-plan estimator for CostInsertion (feature 006; counterpart of dispatch/sweep.py).
#pragma once

#include <cstdint>

#include "common.h"
#include "core_limits.h"
#include "model.h"

namespace elevator {

/// Most passengers one plan can hold: a full book plus the new one.
constexpr int MAX_PLANNED = MAX_REMEMBERED_PER_ELEVATOR + 1;
/// Every stop drops or picks up at least one passenger.
constexpr int MAX_PLAN_STOPS = 2 * MAX_PLANNED;

/// A passenger on board.
struct Rider {
    std::uint32_t seq;
    std::int32_t dst;
};

/// A passenger still to be picked up.
struct WaitingPassenger {
    std::uint32_t seq;
    std::int32_t src;
    std::int32_t dst;
};

/// One stop with its times. Only tests ask for these.
struct PlannedStop {
    std::int32_t floor;
    double arrive_s;
    double open_s;  ///< Also the pickup and drop-off time of this stop.
    double depart_s;
    int alighting;
    int boarding;
};

/// When one passenger gets out.
struct Dropoff {
    std::uint32_t seq;
    double time_s;
};

/// The part of a plan the cost needs.
struct StopPlan {
    int stop_count = 0;
    int dropoff_count = 0;
    Dropoff dropoffs[MAX_PLANNED];  ///< In drop-off order.

    /// False when seq is not in the plan.
    bool dropoff_of(std::uint32_t seq, double* time_s) const;
};

/// Anything but Ok means "cannot be planned" (Python raises there).
enum class PlanStatus : std::uint8_t {
    Ok,
    FloorNotServed,
    SameFloor,
    TooMany,
    NoStop,  ///< A safety net; one reversal always finds the next stop.
};

/// Plans the stops of one elevator, starting at rest at start_floor. riders are in boarding
/// order, waiting in ascending seq. stops, if given, needs MAX_PLAN_STOPS entries. Uses
/// static working memory, so it is not reentrant.
PlanStatus estimate_plan(const ElevatorConfig& elevator, std::int32_t start_floor, Direction start_dir,
                         double start_time, const Rider* riders, int rider_count,
                         const WaitingPassenger* waiting, int waiting_count, StopPlan* out,
                         PlannedStop* stops = nullptr);

}  // namespace elevator
