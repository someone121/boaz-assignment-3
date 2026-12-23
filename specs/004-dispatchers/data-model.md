# Data Model: Dispatchers (004)

Assignment items: **3** (the strategy types), **4** (classes and their attributes), **5** and **12** (the
algorithms' state), and **11** (Remote link, parity files).

All the types are in `src/assignment_3/dispatch/`. Value types are `@dataclass(frozen=True, slots=True)`. The
mutable state lives only inside dispatcher instances and is fully reset by `configure`. Units are floors,
floors/s, floors/s², seconds and kg. Signatures are in [contracts/dispatch-api-004.md](contracts/dispatch-api-004.md).

## Overview

```text
Dispatcher (003 protocol) ◄─── FcfsDispatcher, ScanDispatcher, CostInsertionDispatcher, RemoteDispatcher
Follower   (004 protocol) ◄─── FcfsDispatcher, ScanDispatcher, CostInsertionDispatcher

CostInsertionDispatcher ──1──► PassengerBook ──0..n──► RememberedPassenger
                         └──uses──► estimate_plan(...) ──► StopPlan ──1..n──► PlannedStop
RemoteDispatcher ──1──► fallback (Dispatcher & Follower) ; ──1──► link (socket | None) ; ──► LinkStats
FcfsDispatcher, ScanDispatcher, CostInsertionDispatcher ──0..1──► Decision (last assign; diagnostic only)
Parity vector file ──► VectorHeader + contract messages (SimulationConfig, ElevatorState, Request, Response) + ScoreGap
Soak inputs file   ──► InputsHeader + contract messages without Response
```

## Shared enums and errors (`common.py`)

| Name | Kind | Values / fields |
|---|---|---|
| `Direction` | `StrEnum` | `UP = "up"`, `DOWN = "down"`, `NONE = "none"` |
| `ElevatorStatesMismatchError` | `ValueError` | raised when the states are not exactly one per configured elevator (FR-006). Its message names the id |
| `Candidate` | value | `elevator: Elevator`, `index: int` (config order), `state: ElevatorState` |
| `NEAR_TIE_REL` | constant | `1e-9` |
| `Decision` | value | see below |

**Decision** fields (a read-only diagnostic of one `assign`; it never affects a choice):

| Field | Type | Notes |
|---|---|---|
| `request_id` | `str` | the request decided |
| `chosen` | `str` | the elevator id answered |
| `scores` | `tuple[tuple[str, float], ...]` | `(elevator_id, score)` of the deciding step, in config order, for the candidate pool only (eligible elevators with room, or all eligible ones if all are full). FCFS: free time; SCAN: `float(abs(floor − src))` of the deciding group; CostInsertion: cost |
| `best` | `float` | the smallest score |
| `second` | `float \| None` | the second smallest score (`None` with one candidate); equal to `best` on an exact tie |
| `relative_gap` | `float \| None` | `(second − best) / max(abs(best), abs(second))`, `0.0` when both are `0.0`, `None` with one candidate |
| `near_tie` | `bool` | `relative_gap is not None and relative_gap < NEAR_TIE_REL` |

## Dispatcher instance state

Each dispatcher has the following mutable state:

| Class | State | Reset by `configure` |
|---|---|---|
| `FcfsDispatcher` | `config: SimulationConfig \| None`, `last: Decision \| None` | config replaced; `last = None` |
| `ScanDispatcher` | `config: SimulationConfig \| None`, `last: Decision \| None` | config replaced; `last = None` |
| `CostInsertionDispatcher` | `config: SimulationConfig \| None`, `alpha: float` (constructor; not reset), `book: PassengerBook`, `next_seq: int`, `last: Decision \| None` | config replaced; book emptied; `next_seq = 0`; `last = None`; `alpha` kept |
| `RemoteDispatcher` | `config: SimulationConfig \| None`, `esp32: Esp32Params` (constructor; not reset), `fallback` (constructor; not replaced), `link: socket \| None`, `link_state: LinkState`, `buffer: bytearray` (its length is readable as `buffered_bytes`), `last_call_answered: bool \| None` (added by 009; `None` until a run's first request), `stats` (counters behind `LinkStats`) | `fallback.configure(config)`; an open `link` is closed (with its `buffer`) and a new connection is attempted, one per configured run (esp32-wire.md); `stats` **not** reset (they cover the dispatcher's lifetime) |

`config is None` means "not configured", so `assign` and `observe` raise `DispatcherNotConfiguredError`.

## RememberedPassenger (CostInsertion)

| Field | Type | Notes |
|---|---|---|
| `request_id` | `str` | as received; never parsed |
| `src`, `dst` | `int` | |
| `elevator_index` | `int` | config index of the elevator it was assigned to |
| `seq` | `int` | assignment order: 0, 1, 2… since the last `configure` |
| `phase` | `Phase` (`StrEnum` in `cost_insertion.py`: `WAITING = "waiting"`, `RIDING = "riding"`) | set by `reconcile`; `WAITING` when it is created |

**Lifecycle** (spec FR-016), applied by `PassengerBook.reconcile(index, state)` for each state, in config order,
before any choice is made:

```text
created (WAITING) ──reconcile──► WAITING  if src at position i and dst at position j > i in state.queue
                               ► RIDING   otherwise, while dst ∈ state.queue
                               ► removed  if dst ∉ state.queue                        (delivered)
then: persons cap — if state.persons is not None and #RIDING > persons:
      remove RIDING passengers in ascending seq until #RIDING == persons

on add (assign or observe): hard cap — if #passengers on that elevator > MAX_REMEMBERED_PER_ELEVATOR (64):
      remove that elevator's passengers in ascending seq, whatever their phase, until 64 remain
```

The rule only uses the queue and the counts. It never uses a clock or a request id.

`PassengerBook` holds the passengers in a list ordered by `seq`. It is iterated only in that order and never
through a dict or set.

**Invariant**: at most `MAX_REMEMBERED_PER_ELEVATOR` = 64 passengers per elevator after every `add` (the constant is
in `cost_insertion.py`; `PassengerBook(max_per_elevator=...)` overrides it, for tests only).

## Stop plan (CostInsertion, `sweep.py`)

**Inputs** to `estimate_plan`:

| Input | Type |
|---|---|
| elevator | `Elevator` (speed, acceleration, door times, `boarding_time_s.mean`) |
| `start_floor` | `int` (`state.floor`) |
| `start_dir` | `Direction` (FR-007) |
| `start_time` | `float` (`state.time_s`) |
| `riders` | ordered `(seq, dst)` pairs |
| `waiting` | ordered `(seq, src, dst)` triples |

**PlannedStop** fields:

| Field | Type | Notes |
|---|---|---|
| `floor` | `int` | |
| `arrive_s` | `float` | after travel |
| `open_s` | `float` | `arrive_s + door_open_s`; the pickup and drop-off times |
| `depart_s` | `float` | `open_s + mean × (alight + board) + door_close_s` |
| `alighting` | `tuple[int, ...]` | seqs, in seq order |
| `boarding` | `tuple[int, ...]` | seqs, in seq order |

**StopPlan** fields:

| Field | Type | Notes |
|---|---|---|
| `stops` | `tuple[PlannedStop, ...]` | in serving order |
| `dropoff_s` | `tuple[tuple[int, float], ...]` | `(seq, drop-off time)`, ordered by seq |

**Invariants**:
- every rider and waiting passenger is dropped off exactly once;
- each waiting passenger is picked up before their drop-off;
- the times never decrease along `stops`;
- a stop with nothing to do is never produced.

The arithmetic order is research R3. The stop-order rule is spec FR-012 and research R2.

The new passenger gets the seq `next_seq` in the "after" plan. In the idle-start tie rule (riders before waiting
passengers, then the passenger assigned first) the new passenger is therefore the last waiting passenger.

## Remote link (`remote.py`)

| Name | Kind | Values / fields |
|---|---|---|
| `LinkState` | `StrEnum` | `UP`, `DOWN` |
| `FallbackReason` | `StrEnum` | `NOT_CONNECTED`, `TIMEOUT`, `DISCONNECTED`, `MALFORMED`, `RULE8` |
| `LinkStats` | value | `requests: int`, `remote_answers: int`, `fallbacks: tuple[tuple[FallbackReason, int], ...]` (in enum order), `stale_lines: int`, `latency_min_ms`, `latency_avg_ms`, `latency_max_ms` (`float \| None`) |

**Link transitions**:

```text
configure: (any) ── connect ok ──► UP ;  connect fails ──► DOWN (stats: no counter; next assigns are NOT_CONNECTED)
assign in UP:  reply ok ──► UP (remote answer) ; timeout ──► UP (fallback TIMEOUT) ; bad line ──► UP (MALFORMED/RULE8)
               line over MAX_LINE_BYTES ──► DOWN (fallback MALFORMED)
               EOF / OSError ──► DOWN (fallback DISCONNECTED)
close (the engine calls it at the end of `run_to_completion`): ──► DOWN until the next configure
assign in DOWN: ──► DOWN (fallback NOT_CONNECTED, no I/O, no waiting)
```

## Parity vector file

The file layout is defined in [contracts/parity-vectors.md](contracts/parity-vectors.md).

| Entity | Fields |
|---|---|
| `VectorHeader` | `parity_vector: int` (format version, 1), `algorithm: DispatcherName` (not `Remote`), `params: {"alpha": float}` (for CostInsertion only, else `{}`), `scenario: str`, `building: "parity" \| "custom" \| "example"` (`custom` = the elevator list given by the file's `SimulationConfig` lines), `numbers: "exact" \| "shortest"` (`exact` if and only if `building` is `parity` or `custom`), `near_ties: int` (≥ 0, the number of `ScoreGap` lines with `near_tie: true`) |
| `ScoreGap` | `request_id: str`, `best: float \| None`, `second: float \| None`, `relative_gap: float \| None`, `near_tie: bool`. One per request, written from the dispatcher's `Decision` |
| Vector stream | a sequence of `SimulationConfig \| ElevatorState \| Request \| Response \| ScoreGap` in protocol order. Every `Request` is followed by exactly one `Response` and then one `ScoreGap`. In `exact` files every non-integer number of a contract line is a multiple of 1/1024 written with its exact decimal digits |
| `InputsHeader` (soak inputs file) | `parity_inputs: int` (1), `scenario: str`, `building: "parity" \| "example"`, `source: str`. The stream that follows has no `Response` or `ScoreGap` lines. For `building: "parity"` the number rule of strict files applies. Committed once in `parity/inputs/` (written by `write_inputs` in `scripts/parity_files.py`); read only by the regeneration script (`read_inputs`) |
| `ReplayResult` | `expected: Response`, `actual: Response`, `recorded_gap: ScoreGap`, `actual_gap: ScoreGap \| None` (from the replayed dispatcher's `last_decision()`; `None` when the dispatcher has no `last_decision`, e.g. a test stub with only `configure`/`assign`). One per request of a replayed file. The dispatcher comes from `replay_vector`'s keyword-only `make_dispatcher(header)`, or by default from 003's registry; a missing registry raises `DispatcherRegistryMissingError` |
