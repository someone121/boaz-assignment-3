// The Dispatcher interface (feature 006, counterpart of dispatch/base.py; constitution IV).
#pragma once

#include <cstdint>

#include "contract_input.h"
#include "model.h"

namespace elevator {

/// Result of Dispatcher::assign(). Anything but Ok means "no answer" (Python raises there).
enum class AssignStatus : std::uint8_t {
    Ok,
    NotConfigured,   ///< assign() before configure().
    StatesMismatch,  ///< Not exactly one state per configured elevator.
    NoElevator,      ///< No elevator stops at both src and dst.
    SameFloor,       ///< CostInsertion only: src == dst cannot be planned.
    NoPlan,          ///< CostInsertion only: the stop planner refused; never expected.
    NotFinite,       ///< A score overflowed (absurd speeds or times).
};

/// Diagnostic of the latest answer, for the host replay only; it never affects a choice.
struct Decision {
    double best = 0.0;
    double second = 0.0;
    bool has_second = false;
    bool near_tie = false;
};

/// One allocation algorithm. configure() comes first, and again on every reset.
class Dispatcher {
public:
    /// Starts with the freshly configured model, which must outlive the dispatcher's use.
    virtual void configure(Model& model) = 0;

    /// Chooses the elevator for request; *chosen is its config index when the result is Ok.
    /// states holds one state per configured elevator, in any order.
    virtual AssignStatus assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                                int* chosen) = 0;

    const Decision& last_decision() const { return last_; }

protected:
    ~Dispatcher() = default;  // dispatchers are static objects, never deleted by pointer
    Decision last_;
};

/// Gives the dispatcher of an algorithm; nullptr when the build does not have it.
using DispatcherSource = Dispatcher* (*)(Algorithm algorithm);

}  // namespace elevator
