#include "common.h"

#include <cmath>

namespace elevator {

namespace {
constexpr double NEAR_TIE_REL = 1e-9;  // diagnostic only, as in common.py
}

bool index_states(const Model& model, const ElevatorStateIn* states, int count,
                  const ElevatorStateIn* ordered[MAX_ELEVATORS]) {
    if (count != model.elevator_count) return false;
    for (int i = 0; i < MAX_ELEVATORS; ++i) ordered[i] = nullptr;
    for (int i = 0; i < count; ++i) {
        const int index = model.index_of(states[i].elevator_id);
        if (index < 0 || ordered[index] != nullptr) return false;  // unknown or duplicate
        ordered[index] = &states[i];
    }
    return true;  // count distinct known ids: nobody is missing
}

bool has_room(const ElevatorConfig& elevator, const ElevatorStateIn& state) {
    if (state.has_persons && state.persons >= elevator.max_persons) return false;
    return !(state.has_load_kg && state.load_kg >= elevator.max_weight_kg);
}

Direction direction(const ElevatorStateIn& state) {
    for (int i = 0; i < state.queue_len; ++i) {
        if (state.queue[i] > state.floor) return Direction::Up;
        if (state.queue[i] < state.floor) return Direction::Down;
    }
    return Direction::None;
}

CandidateList candidates(const Model& model, const RequestIn& request,
                         const ElevatorStateIn* const ordered[MAX_ELEVATORS]) {
    CandidateList eligible;
    CandidateList with_room;
    for (int i = 0; i < model.elevator_count; ++i) {
        const ElevatorConfig& elevator = model.elevators[i];
        if (!elevator.floors.contains(request.src) || !elevator.floors.contains(request.dst)) continue;
        eligible.index[eligible.count++] = i;
        if (has_room(elevator, *ordered[i])) with_room.index[with_room.count++] = i;
    }
    return with_room.count > 0 ? with_room : eligible;
}

int pick_min(const double* scores, int count) {
    int best = 0;
    for (int i = 1; i < count; ++i) {
        if (scores[i] < scores[best]) best = i;
    }
    return best;
}

bool make_decision(const double* scores, int count, Decision* out) {
    for (int i = 0; i < count; ++i) {
        if (!std::isfinite(scores[i])) return false;
    }
    const int best = pick_min(scores, count);
    Decision decision;
    decision.best = scores[best];
    for (int i = 0; i < count; ++i) {
        if (i == best) continue;
        if (!decision.has_second || scores[i] < decision.second) decision.second = scores[i];
        decision.has_second = true;
    }
    if (decision.has_second) {
        const double scale = std::fmax(std::fabs(decision.best), std::fabs(decision.second));
        const double gap = scale == 0.0 ? 0.0 : (decision.second - decision.best) / scale;
        decision.near_tie = gap < NEAR_TIE_REL;
    }
    *out = decision;
    return true;
}

}  // namespace elevator
