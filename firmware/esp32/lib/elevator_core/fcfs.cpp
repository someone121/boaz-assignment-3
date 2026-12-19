#include "fcfs.h"

#include "common.h"
#include "motion.h"

namespace elevator {

void FcfsDispatcher::configure(Model& model) {
    model_ = &model;
    last_ = Decision();
}

double FcfsDispatcher::free_time(const ElevatorConfig& elevator, const ElevatorStateIn& state) {
    double t = state.time_s;
    std::int32_t previous = state.floor;
    for (int i = 0; i < state.queue_len; ++i) {
        t = t + travel_time(floor_distance(state.queue[i], previous), elevator.max_speed_floors_per_s,
                            elevator.acceleration_floors_per_s2);
        t = t + elevator.door_open_s;
        t = t + elevator.door_close_s;
        previous = state.queue[i];
    }
    return t;
}

AssignStatus FcfsDispatcher::assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                                    int* chosen) {
    if (model_ == nullptr || !model_->configured) return AssignStatus::NotConfigured;
    const ElevatorStateIn* ordered[MAX_ELEVATORS];
    if (!index_states(*model_, states, count, ordered)) return AssignStatus::StatesMismatch;
    const CandidateList pool = candidates(*model_, request, ordered);
    if (pool.count == 0) return AssignStatus::NoElevator;
    double scores[MAX_ELEVATORS];
    for (int i = 0; i < pool.count; ++i) {
        scores[i] = free_time(model_->elevators[pool.index[i]], *ordered[pool.index[i]]);
    }
    if (!make_decision(scores, pool.count, &last_)) return AssignStatus::NotFinite;
    *chosen = pool.index[pick_min(scores, pool.count)];
    return AssignStatus::Ok;
}

}  // namespace elevator
