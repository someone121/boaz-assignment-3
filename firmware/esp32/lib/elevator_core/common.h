// Rules shared by every algorithm (feature 006; counterpart of dispatch/common.py).
#pragma once

#include <cstdint>

#include "contract_input.h"
#include "core_limits.h"
#include "dispatcher.h"
#include "model.h"

namespace elevator {

/// Travel direction, read from an elevator's queue.
enum class Direction : std::uint8_t { None, Up, Down };

/// Elevators that may take a request: config indexes, in config order.
struct CandidateList {
    int index[MAX_ELEVATORS];
    int count = 0;
};

/// Points ordered[i] at the state of elevator i. False unless states holds exactly one state
/// per configured elevator (matched by id, in any order).
bool index_states(const Model& model, const ElevatorStateIn* states, int count,
                  const ElevatorStateIn* ordered[MAX_ELEVATORS]);

/// Whether one more passenger fits. An absent persons or load_kg counts as room.
bool has_room(const ElevatorConfig& elevator, const ElevatorStateIn& state);

/// The first queue entry different from the floor decides.
Direction direction(const ElevatorStateIn& state);

/// Elevators that stop at both src and dst: those with room, or all of them when all are
/// full. Empty when none stops at both.
CandidateList candidates(const Model& model, const RequestIn& request,
                         const ElevatorStateIn* const ordered[MAX_ELEVATORS]);

/// Position of the smallest score; the first one wins a tie. count must be >= 1.
int pick_min(const double* scores, int count);

/// Fills the diagnostic. False when a score is not finite, which means "no answer".
bool make_decision(const double* scores, int count, Decision* out);

}  // namespace elevator
