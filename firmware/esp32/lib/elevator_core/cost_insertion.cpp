#include "cost_insertion.h"

#include <algorithm>

#include "common.h"
#include "sweep.h"

namespace elevator {

namespace {

// Working memory of cost(); static because the board's loop stack is only 8 KB.
Rider g_riders[MAX_PLANNED];
WaitingPassenger g_waiting[MAX_PLANNED];
StopPlan g_before;
StopPlan g_after;

// False when delivered: dst is not in the queue. Waiting when some src stop comes before some
// dst stop, that is when the first src comes before the last dst.
bool classify(const RememberedPassenger& passenger, const ElevatorStateIn& state, Phase* phase) {
    int first_src = state.queue_len;
    int last_dst = -1;
    for (int i = 0; i < state.queue_len; ++i) {
        if (state.queue[i] == passenger.src && first_src == state.queue_len) first_src = i;
        if (state.queue[i] == passenger.dst) last_dst = i;
    }
    if (last_dst < 0) return false;
    *phase = first_src < last_dst ? Phase::Waiting : Phase::Riding;
    return true;
}

AssignStatus to_assign_status(PlanStatus status) {
    switch (status) {
        case PlanStatus::Ok: return AssignStatus::Ok;
        case PlanStatus::SameFloor: return AssignStatus::SameFloor;
        case PlanStatus::FloorNotServed:
        case PlanStatus::TooMany:
        case PlanStatus::NoStop: break;
    }
    return AssignStatus::NoPlan;
}

}  // namespace

void book_add(PassengerBook& book, const RememberedPassenger& passenger) {
    if (book.count == MAX_REMEMBERED_PER_ELEVATOR) {
        std::copy(book.entries + 1, book.entries + book.count, book.entries);
        --book.count;
    }
    book.entries[book.count++] = passenger;
}

void book_reconcile(PassengerBook& book, const ElevatorStateIn& state) {
    int kept = 0;
    int riding = 0;
    for (int i = 0; i < book.count; ++i) {
        RememberedPassenger passenger = book.entries[i];
        if (!classify(passenger, state, &passenger.phase)) continue;
        if (passenger.phase == Phase::Riding) ++riding;
        book.entries[kept++] = passenger;
    }
    book.count = kept;
    if (!state.has_persons) return;
    int excess = riding - std::max<int>(static_cast<int>(state.persons), 0);
    if (excess <= 0) return;
    kept = 0;
    for (int i = 0; i < book.count; ++i) {
        if (excess > 0 && book.entries[i].phase == Phase::Riding) {
            --excess;
            continue;
        }
        book.entries[kept++] = book.entries[i];
    }
    book.count = kept;
}

void CostInsertionDispatcher::configure(Model& model) {
    model_ = &model;  // its book is already empty and next_seq is 0
    last_ = Decision();
}

AssignStatus CostInsertionDispatcher::cost(int index, const ElevatorStateIn& state,
                                           const RequestIn& request, double* out) const {
    const ElevatorConfig& elevator = model_->elevators[index];
    const PassengerBook& book = model_->book[index];
    int rider_count = 0;
    int waiting_count = 0;
    for (int i = 0; i < book.count; ++i) {
        const RememberedPassenger& p = book.entries[i];
        if (p.phase == Phase::Riding) {
            g_riders[rider_count++] = {p.seq, p.dst};
        } else {
            g_waiting[waiting_count++] = {p.seq, p.src, p.dst};
        }
    }
    const Direction way = direction(state);
    PlanStatus status = estimate_plan(elevator, state.floor, way, state.time_s, g_riders, rider_count,
                                      g_waiting, waiting_count, &g_before);
    if (status != PlanStatus::Ok) return to_assign_status(status);
    const std::uint32_t new_seq = model_->next_seq;
    g_waiting[waiting_count++] = {new_seq, request.src, request.dst};
    status = estimate_plan(elevator, state.floor, way, state.time_s, g_riders, rider_count, g_waiting,
                           waiting_count, &g_after);
    if (status != PlanStatus::Ok) return to_assign_status(status);

    double after = 0.0;
    if (!g_after.dropoff_of(new_seq, &after)) return AssignStatus::NoPlan;
    const double new_total = after - request.time_s;
    double extra = 0.0;
    for (int i = 0; i < book.count; ++i) {
        double before = 0.0;
        if (!g_after.dropoff_of(book.entries[i].seq, &after) ||
            !g_before.dropoff_of(book.entries[i].seq, &before)) {
            return AssignStatus::NoPlan;
        }
        const double delay = after - before;
        extra = extra + (delay > 0.0 ? delay : 0.0);
    }
    *out = new_total + model_->alpha * extra;
    return AssignStatus::Ok;
}

AssignStatus CostInsertionDispatcher::assign(const RequestIn& request, const ElevatorStateIn* states,
                                             int count, int* chosen) {
    if (model_ == nullptr || !model_->configured) return AssignStatus::NotConfigured;
    const ElevatorStateIn* ordered[MAX_ELEVATORS];
    if (!index_states(*model_, states, count, ordered)) return AssignStatus::StatesMismatch;
    // The book follows the states even if the request is then refused, as in Python.
    for (int i = 0; i < model_->elevator_count; ++i) book_reconcile(model_->book[i], *ordered[i]);
    const CandidateList pool = candidates(*model_, request, ordered);
    if (pool.count == 0) return AssignStatus::NoElevator;
    double scores[MAX_ELEVATORS];
    for (int i = 0; i < pool.count; ++i) {
        const AssignStatus status = cost(pool.index[i], *ordered[pool.index[i]], request, &scores[i]);
        if (status != AssignStatus::Ok) return status;
    }
    // Only an answered passenger is added (spec, Edge Cases). Python, which raises here, has
    // already added it; only overflowing speeds or times can show the difference.
    if (!make_decision(scores, pool.count, &last_)) return AssignStatus::NotFinite;
    *chosen = pool.index[pick_min(scores, pool.count)];
    RememberedPassenger passenger;
    passenger.seq = model_->next_seq++;
    passenger.src = request.src;
    passenger.dst = request.dst;
    book_add(model_->book[*chosen], passenger);
    return AssignStatus::Ok;
}

}  // namespace elevator
