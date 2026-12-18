#include "scan.h"

#include "common.h"
#include "motion.h"

namespace elevator {

namespace {

bool moving_toward(const ElevatorStateIn& state, std::int32_t src) {
    const Direction way = direction(state);
    return (way == Direction::Up && src > state.floor) || (way == Direction::Down && src < state.floor);
}

}  // namespace

void ScanDispatcher::configure(Model& model) {
    model_ = &model;
    last_ = Decision();
}

AssignStatus ScanDispatcher::assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                                    int* chosen) {
    if (model_ == nullptr || !model_->configured) return AssignStatus::NotConfigured;
    const ElevatorStateIn* ordered[MAX_ELEVATORS];
    if (!index_states(*model_, states, count, ordered)) return AssignStatus::StatesMismatch;
    const CandidateList pool = candidates(*model_, request, ordered);
    if (pool.count == 0) return AssignStatus::NoElevator;
    CandidateList moving;
    for (int i = 0; i < pool.count; ++i) {
        if (moving_toward(*ordered[pool.index[i]], request.src)) moving.index[moving.count++] = pool.index[i];
    }
    const CandidateList& group = moving.count > 0 ? moving : pool;
    double scores[MAX_ELEVATORS];
    for (int i = 0; i < group.count; ++i) {
        scores[i] = floor_distance(ordered[group.index[i]]->floor, request.src);
    }
    if (!make_decision(scores, group.count, &last_)) return AssignStatus::NotFinite;
    *chosen = group.index[pick_min(scores, group.count)];
    return AssignStatus::Ok;
}

}  // namespace elevator
