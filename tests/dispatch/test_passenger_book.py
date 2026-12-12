"""Tests for the CostInsertion passenger book (T010; items 5, 12; FR-010, FR-016)."""

import dataclasses

import pytest
from builders import state

from assignment_3.dispatch.cost_insertion import (
    MAX_REMEMBERED_PER_ELEVATOR,
    PassengerBook,
    Phase,
    RememberedPassenger,
)


def make(request_id: str, src: int, dst: int, index: int, seq: int) -> RememberedPassenger:
    """Build a remembered passenger (WAITING)."""
    return RememberedPassenger(
        request_id=request_id, src=src, dst=dst, elevator_index=index, seq=seq
    )


def book_of(*passengers: RememberedPassenger) -> PassengerBook:
    """Build a book holding the given passengers."""
    book = PassengerBook()
    for passenger in passengers:
        book.add(passenger)
    return book


def phases(book: PassengerBook) -> dict[str, Phase]:
    """Map request id to phase for the passengers in the book."""
    return {p.request_id: p.phase for p in book.passengers()}


def test_phase_values() -> None:
    assert Phase.WAITING == "waiting"
    assert Phase.RIDING == "riding"


def test_new_passenger_defaults_to_waiting() -> None:
    assert make("R1", 1, 5, 0, 0).phase is Phase.WAITING


def test_remembered_passenger_is_frozen() -> None:
    passenger = make("R1", 1, 5, 0, 0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        passenger.src = 3  # type: ignore[misc]


def test_dst_missing_from_queue_removes_passenger() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 3, queue=(7,)))
    assert len(book) == 0


def test_empty_queue_removes_passenger() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 3, queue=()))
    assert book.passengers() == ()


def test_src_before_dst_is_waiting() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 0, queue=(1, 5)))
    assert phases(book) == {"R1": Phase.WAITING}


def test_dst_only_is_riding() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 2, queue=(5,), persons=1))
    assert phases(book) == {"R1": Phase.RIDING}


def test_src_after_dst_is_riding() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 2, queue=(5, 1), persons=1))
    assert phases(book) == {"R1": Phase.RIDING}


def test_src_twice_one_before_dst_is_waiting() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 2, queue=(1, 5, 1)))
    assert phases(book) == {"R1": Phase.WAITING}


def test_waiting_turns_into_riding_after_pickup() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    book.reconcile(0, state("E1", 0, queue=(1, 5)))
    book.reconcile(0, state("E1", 1, queue=(5,), persons=1))
    assert phases(book) == {"R1": Phase.RIDING}


def test_persons_cap_drops_earliest_riders() -> None:
    book = book_of(
        make("A", 1, 5, 0, 0),
        make("B", 1, 6, 0, 1),
        make("C", 1, 7, 0, 2),
    )
    book.reconcile(0, state("E1", 3, queue=(5, 6, 7), persons=1))
    assert [p.request_id for p in book.passengers()] == ["C"]
    assert book.passengers()[0].phase is Phase.RIDING


def test_persons_none_means_no_cap() -> None:
    book = book_of(make("A", 1, 5, 0, 0), make("B", 1, 6, 0, 1))
    no_count = dataclasses.replace(state("E1", 3, queue=(5, 6)), persons=None)
    book.reconcile(0, no_count)
    assert len(book) == 2


def test_persons_cap_never_drops_waiting() -> None:
    book = book_of(
        make("A", 1, 5, 0, 0),
        make("B", 2, 6, 0, 1),
        make("C", 2, 7, 0, 2),
    )
    # A rides; B and C wait at floor 2.
    book.reconcile(0, state("E1", 1, queue=(2, 5, 6, 7), persons=0))
    assert [p.request_id for p in book.passengers()] == ["B", "C"]
    assert set(phases(book).values()) == {Phase.WAITING}


def test_persons_zero_drops_all_riders() -> None:
    book = book_of(make("A", 1, 5, 0, 0), make("B", 1, 6, 0, 1))
    book.reconcile(0, state("E1", 3, queue=(5, 6), persons=0))
    assert len(book) == 0


def test_persons_equal_to_riders_keeps_all() -> None:
    book = book_of(make("A", 1, 5, 0, 0), make("B", 1, 6, 0, 1))
    book.reconcile(0, state("E1", 3, queue=(5, 6), persons=2))
    assert len(book) == 2


def test_other_elevators_are_untouched() -> None:
    book = book_of(make("A", 1, 5, 0, 0), make("B", 1, 6, 1, 1))
    book.reconcile(0, state("E1", 3, queue=(), persons=0))
    assert [p.request_id for p in book.passengers()] == ["B"]
    assert book.passengers()[0].phase is Phase.WAITING


def test_on_elevator_filters_in_seq_order() -> None:
    book = book_of(
        make("A", 1, 5, 1, 0),
        make("B", 1, 6, 0, 1),
        make("C", 1, 7, 1, 2),
    )
    assert [p.request_id for p in book.on_elevator(1)] == ["A", "C"]
    assert book.on_elevator(5) == ()


def test_iteration_is_in_seq_order() -> None:
    book = book_of(make("Z", 1, 5, 0, 3), make("A", 1, 6, 1, 4), make("M", 1, 7, 0, 9))
    assert [p.seq for p in book.passengers()] == [3, 4, 9]


def test_request_ids_are_never_parsed() -> None:
    book = book_of(make("R17", 1, 5, 0, 0), make("R17-2", 1, 5, 0, 1))
    book.reconcile(0, state("E1", 0, queue=(1, 5)))
    assert len(book) == 2
    assert phases(book) == {"R17": Phase.WAITING, "R17-2": Phase.WAITING}


@pytest.mark.parametrize("seq", [1, 0, -1])
def test_add_rejects_non_increasing_seq(seq: int) -> None:
    book = book_of(make("A", 1, 5, 0, 1))
    with pytest.raises(ValueError, match="seq"):
        book.add(make("B", 1, 6, 0, seq))
    assert len(book) == 1


def test_add_accepts_first_passenger_with_any_seq() -> None:
    book = book_of(make("A", 1, 5, 0, 0))
    assert len(book) == 1


def test_clear_empties_the_book() -> None:
    book = book_of(make("A", 1, 5, 0, 0))
    book.clear()
    assert len(book) == 0
    book.add(make("B", 1, 5, 0, 0))
    assert len(book) == 1


def test_passengers_returns_snapshot() -> None:
    book = book_of(make("A", 1, 5, 0, 0))
    snapshot = book.passengers()
    book.clear()
    assert len(snapshot) == 1


def test_cap_on_one_elevator_keeps_riders_on_another() -> None:
    book = book_of(make("R1", 1, 5, 0, 0), make("R2", 1, 5, 0, 1), make("R3", 2, 7, 1, 2))
    book.reconcile(1, state("E2", 3, queue=(7,), persons=1))
    book.reconcile(0, state("E1", 3, queue=(5,), persons=0))
    assert phases(book) == {"R3": Phase.RIDING}


def test_snapshot_is_unchanged_by_reconcile() -> None:
    book = book_of(make("R1", 1, 5, 0, 0))
    snapshot = book.passengers()
    book.reconcile(0, state("E1", 5, queue=()))
    assert snapshot == (make("R1", 1, 5, 0, 0),)
    assert book.passengers() == ()


# --- Hard cap (FR-016): at most MAX_REMEMBERED_PER_ELEVATOR passengers per elevator -----------


def test_default_cap_is_64_per_elevator() -> None:
    assert MAX_REMEMBERED_PER_ELEVATOR == 64
    book = PassengerBook()
    for seq in range(70):
        book.add(make(f"R{seq}", 1, 5, 0, seq))
    assert len(book) == 64
    assert book.passengers()[0].seq == 6


def test_cap_drops_the_earliest_assigned_on_that_elevator_only() -> None:
    book = PassengerBook(max_per_elevator=2)
    book.add(make("A0", 1, 5, 0, 0))
    book.add(make("B1", 1, 5, 1, 1))
    book.add(make("A2", 1, 6, 0, 2))
    book.add(make("B3", 2, 7, 1, 3))
    book.add(make("A4", 2, 8, 0, 4))  # E1 now holds three: A0, the earliest, is dropped
    assert [p.request_id for p in book.passengers()] == ["B1", "A2", "B3", "A4"]
    book.add(make("B5", 3, 9, 1, 5))
    assert [p.request_id for p in book.on_elevator(1)] == ["B3", "B5"]
    assert [p.request_id for p in book.on_elevator(0)] == ["A2", "A4"]


def test_cap_drops_by_assignment_order_whatever_the_phase() -> None:
    book = PassengerBook(max_per_elevator=2)
    book.add(make("W0", 1, 5, 0, 0))
    book.add(make("R1", 2, 6, 0, 1))
    book.reconcile(0, state("E1", 3, queue=(1, 5, 6), persons=1))  # W0 waiting, R1 riding
    assert phases(book) == {"W0": Phase.WAITING, "R1": Phase.RIDING}
    book.add(make("N2", 4, 8, 0, 2))
    assert phases(book) == {"R1": Phase.RIDING, "N2": Phase.WAITING}


@pytest.mark.parametrize("cap", [0, -1])
def test_cap_must_be_positive(cap: int) -> None:
    with pytest.raises(ValueError, match="max_per_elevator"):
        PassengerBook(max_per_elevator=cap)
