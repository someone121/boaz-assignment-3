// First come, first served (feature 006; counterpart of dispatch/fcfs.py): the eligible
// elevator expected to become free first; ties go to the one listed first.
#pragma once

#include "dispatcher.h"

namespace elevator {

class FcfsDispatcher : public Dispatcher {
public:
    void configure(Model& model) override;
    AssignStatus assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                        int* chosen) override;

    /// When the elevator finishes its queue: travel and doors per stop, boarding not counted.
    static double free_time(const ElevatorConfig& elevator, const ElevatorStateIn& state);

private:
    const Model* model_ = nullptr;
};

}  // namespace elevator
