#include "sweep.h"

#include <algorithm>

#include "motion.h"

namespace elevator {

namespace {

Direction opposite(Direction way) {
    if (way == Direction::Up) return Direction::Down;
    if (way == Direction::Down) return Direction::Up;
    return Direction::None;
}

Direction direction_of(std::int32_t src, std::int32_t dst) {
    return dst > src ? Direction::Up : Direction::Down;
}

// Whether floor lies strictly beyond from in direction way (never, for None).
bool ahead(Direction way, std::int32_t from, std::int32_t floor) {
    return (way == Direction::Up && floor > from) || (way == Direction::Down && floor < from);
}

// Whether a comes before b when travelling in direction way.
bool nearer(Direction way, std::int32_t a, std::int32_t b) {
    return way == Direction::Up ? a < b : a > b;
}

// The working state of one planning run. Lists keep their order throughout: it decides
// idle ties, as in sweep.py.
struct Sweep {
    std::int32_t floor;
    Direction way;
    int rider_count;
    int waiting_count;
    Rider riders[MAX_PLANNED];
    WaitingPassenger waiting[MAX_PLANNED];

    bool boards_here(const WaitingPassenger& w) const {
        return w.src == floor && direction_of(w.src, w.dst) == way;
    }
    bool has_stop_toward(Direction toward) const;
    Direction idle_direction() const;
    Direction departure_direction() const;
    bool next_stop(std::int32_t* stop) const;
    int alight(StopPlan* plan, double open_s);
    int board();
};

bool Sweep::has_stop_toward(Direction toward) const {
    for (int i = 0; i < rider_count; ++i) {
        if (ahead(toward, floor, riders[i].dst)) return true;
    }
    for (int i = 0; i < waiting_count; ++i) {
        const WaitingPassenger& w = waiting[i];
        if (ahead(toward, floor, w.src)) return true;
        if (w.src == floor && direction_of(w.src, w.dst) == toward) return true;
    }
    return false;
}

Direction Sweep::idle_direction() const {
    for (int i = 0; i < waiting_count; ++i) {
        if (waiting[i].src == floor) return direction_of(floor, waiting[i].dst);
    }
    // The nearest stop; riders are looked at first, so they win a tie.
    bool found = false;
    std::int32_t nearest = 0;
    const auto consider = [&](std::int32_t target) {
        if (found && !(floor_distance(target, floor) < floor_distance(nearest, floor))) return;
        found = true;
        nearest = target;
    };
    for (int i = 0; i < rider_count; ++i) {
        if (riders[i].dst != floor) consider(riders[i].dst);
    }
    for (int i = 0; i < waiting_count; ++i) consider(waiting[i].src);
    if (!found) return Direction::None;
    return nearest > floor ? Direction::Up : Direction::Down;
}

Direction Sweep::departure_direction() const {
    if (way == Direction::None) return idle_direction();
    if (has_stop_toward(way)) return way;
    if (has_stop_toward(opposite(way))) return opposite(way);
    return Direction::None;
}

// The next stop in the current direction; false when nothing lies ahead.
bool Sweep::next_stop(std::int32_t* stop) const {
    bool on_the_way = false;
    std::int32_t nearest = 0;
    bool turning = false;
    std::int32_t farthest = 0;
    for (int i = 0; i < rider_count; ++i) {
        const std::int32_t dst = riders[i].dst;
        if (dst == floor) {
            *stop = floor;
            return true;
        }
        if (ahead(way, floor, dst) && (!on_the_way || nearer(way, dst, nearest))) {
            on_the_way = true;
            nearest = dst;
        }
    }
    for (int i = 0; i < waiting_count; ++i) {
        const WaitingPassenger& w = waiting[i];
        if (boards_here(w)) {
            *stop = floor;
            return true;
        }
        if (!ahead(way, floor, w.src)) continue;
        if (direction_of(w.src, w.dst) == way && (!on_the_way || nearer(way, w.src, nearest))) {
            on_the_way = true;
            nearest = w.src;
        }
        if (!turning || nearer(way, farthest, w.src)) {
            turning = true;
            farthest = w.src;
        }
    }
    if (!on_the_way && !turning) return false;
    *stop = on_the_way ? nearest : farthest;
    return true;
}

// Drops the riders for this floor at open_s; returns how many.
int Sweep::alight(StopPlan* plan, double open_s) {
    int kept = 0;
    for (int i = 0; i < rider_count; ++i) {
        if (riders[i].dst == floor) {
            plan->dropoffs[plan->dropoff_count++] = {riders[i].seq, open_s};
        } else {
            riders[kept++] = riders[i];
        }
    }
    const int dropped = rider_count - kept;
    rider_count = kept;
    return dropped;
}

// Picks up everybody here who goes the departure direction; returns how many.
int Sweep::board() {
    int kept = 0;
    for (int i = 0; i < waiting_count; ++i) {
        if (boards_here(waiting[i])) {
            riders[rider_count++] = {waiting[i].seq, waiting[i].dst};
        } else {
            waiting[kept++] = waiting[i];
        }
    }
    const int boarded = waiting_count - kept;
    waiting_count = kept;
    return boarded;
}

PlanStatus check(const ElevatorConfig& elevator, const Rider* riders, int rider_count,
                 const WaitingPassenger* waiting, int waiting_count) {
    if (rider_count + waiting_count > MAX_PLANNED) return PlanStatus::TooMany;
    for (int i = 0; i < rider_count; ++i) {
        if (!elevator.floors.contains(riders[i].dst)) return PlanStatus::FloorNotServed;
    }
    for (int i = 0; i < waiting_count; ++i) {
        if (!elevator.floors.contains(waiting[i].src) || !elevator.floors.contains(waiting[i].dst)) {
            return PlanStatus::FloorNotServed;
        }
    }
    for (int i = 0; i < waiting_count; ++i) {
        if (waiting[i].src == waiting[i].dst) return PlanStatus::SameFloor;
    }
    return PlanStatus::Ok;
}

// Static: too big for the board's 8 KB loop stack. Everything is single-threaded.
Sweep g_sweep;

}  // namespace

bool StopPlan::dropoff_of(std::uint32_t seq, double* time_s) const {
    for (int i = 0; i < dropoff_count; ++i) {
        if (dropoffs[i].seq != seq) continue;
        *time_s = dropoffs[i].time_s;
        return true;
    }
    return false;
}

PlanStatus estimate_plan(const ElevatorConfig& elevator, std::int32_t start_floor, Direction start_dir,
                         double start_time, const Rider* riders, int rider_count,
                         const WaitingPassenger* waiting, int waiting_count, StopPlan* out,
                         PlannedStop* stops) {
    const PlanStatus checked = check(elevator, riders, rider_count, waiting, waiting_count);
    if (checked != PlanStatus::Ok) return checked;
    Sweep& sweep = g_sweep;
    sweep.floor = start_floor;
    sweep.way = start_dir;
    sweep.rider_count = rider_count;
    sweep.waiting_count = waiting_count;
    std::copy(riders, riders + rider_count, sweep.riders);
    std::copy(waiting, waiting + waiting_count, sweep.waiting);
    out->stop_count = 0;
    out->dropoff_count = 0;

    double t = start_time;
    bool reversed = false;
    while (sweep.rider_count > 0 || sweep.waiting_count > 0) {
        if (sweep.way == Direction::None) sweep.way = sweep.idle_direction();
        std::int32_t target = 0;
        if (!sweep.next_stop(&target)) {
            if (reversed) return PlanStatus::NoStop;
            reversed = true;
            sweep.way = opposite(sweep.way);
            continue;
        }
        reversed = false;
        if (out->stop_count == MAX_PLAN_STOPS) return PlanStatus::NoStop;

        // One addition at a time, in Python's order (parity-vectors.md rule 4).
        t = t + travel_time(floor_distance(target, sweep.floor), elevator.max_speed_floors_per_s,
                            elevator.acceleration_floors_per_s2);
        const double arrive = t;
        const double open = t + elevator.door_open_s;
        sweep.floor = target;
        const int alighting = sweep.alight(out, open);
        sweep.way = sweep.departure_direction();
        const int boarding = sweep.board();
        t = open + elevator.boarding_time_s.mean * static_cast<double>(alighting + boarding);
        t = t + elevator.door_close_s;
        if (stops != nullptr) stops[out->stop_count] = {target, arrive, open, t, alighting, boarding};
        ++out->stop_count;
    }
    return PlanStatus::Ok;
}

}  // namespace elevator
