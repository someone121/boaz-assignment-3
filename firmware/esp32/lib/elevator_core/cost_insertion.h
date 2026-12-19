// CostInsertion (feature 006; counterpart of dispatch/cost_insertion.py): the elevator with
// the lowest new_total + alpha * extra_delay. It remembers whom it assigned where, and works
// out who was picked up or delivered from each elevator's queue and person count.
#pragma once

#include "dispatcher.h"
#include "model.h"

namespace elevator {

/// Remembers a passenger; a 65th drops the earliest one. seq must be the highest so far.
void book_add(PassengerBook& book, const RememberedPassenger& passenger);

/// Updates one elevator's passengers from its state: the delivered are removed, the others
/// become waiting or riding, then the earliest riders beyond state.persons are dropped.
void book_reconcile(PassengerBook& book, const ElevatorStateIn& state);

class CostInsertionDispatcher : public Dispatcher {
public:
    void configure(Model& model) override;
    AssignStatus assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                        int* chosen) override;

private:
    AssignStatus cost(int index, const ElevatorStateIn& state, const RequestIn& request, double* out) const;

    Model* model_ = nullptr;
};

}  // namespace elevator
