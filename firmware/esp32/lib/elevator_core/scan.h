// SCAN (feature 006; counterpart of dispatch/scan.py): an elevator already moving toward the
// source that has not reached it, else the nearest one; ties go to the one listed first.
#pragma once

#include "dispatcher.h"

namespace elevator {

class ScanDispatcher : public Dispatcher {
public:
    void configure(Model& model) override;
    AssignStatus assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                        int* chosen) override;

private:
    const Model* model_ = nullptr;
};

}  // namespace elevator
