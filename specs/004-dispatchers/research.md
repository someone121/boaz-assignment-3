# Research: Dispatchers (004)

The Technical Context has no NEEDS CLARIFICATION: the spec's only marker was resolved in clarify (FR-019). Each decision below
gives what was chosen, why, and what was rejected.

## R1. Module layout inside `assignment_3.dispatch`

- **Decision**: one module per algorithm (`fcfs.py`, `scan.py`, `cost_insertion.py`, `remote.py`). The shared rules
  go in `common.py`, the stop-plan estimator in `sweep.py`, the follower protocol in `follower.py`, and the vector I/O
  in `parity.py`. `registry.py` and `__init__.py` are extended. `fcfs.py` is replaced in place, so the import path
  that 003 and its tests use does not change.
- **Rationale**:
  - The design mirrors the Strategy pattern (item 3).
  - The common rules exist once, so every algorithm (and later the C++ port) shares exactly one definition of room,
    direction and tie-break.
  - Keeping `FcfsDispatcher` at the same path means the engine needs no change.
- **Alternatives rejected**:
  - One big `dispatchers.py`: hard to review, and it mixes the I/O (Remote) with pure logic.
  - A new `fcfs_final.py` beside the temporary one: two FCFS classes would exist and the registry would be ambiguous.

## R2. Stop-plan estimator mirrors the engine's planner without importing it

- **Decision**: `sweep.estimate_plan(...)` is a pure function in `dispatch`. It reimplements 003 research R5's rule:
  - keep the current direction while any stop lies ahead in it, and choose the nearest stop ahead;
  - a stop is a rider's destination, a waiting passenger's source when that passenger goes the current way, or the
    farthest opposite-direction pickup (the turning point);
  - at each stop, drop riders and pick up the passengers whose direction equals the departure direction;
  - when nothing lies ahead, reverse; an idle car takes the direction of its nearest stop (on a tie, riders before
    waiting passengers; riders in boarding order, waiting passengers in assignment order, as 003's
    `engine/route.py`), and if it is idle at a floor where passengers wait, it takes the direction of the first
    of them.
  Its inputs are only contract data (`floor`, direction per FR-007) and the passenger book.
- **Rationale**:
  - Constitution III forbids `dispatch → engine`.
  - The ESP32 must run the same function in C++, so it must not depend on engine internals such as velocity.
  - A test-only cross-check against `engine.route.plan_route` (SC-004, at least 10 scenarios) catches any drift
    between the two copies.
- **Alternatives rejected**:
  - Importing `engine.route`: breaks layering, and it needs inputs such as velocity that the contract does not carry.
  - Using `ElevatorState.queue` directly as the plan: the queue has no passenger identities, so per-passenger delay
    cannot be estimated from it.
- **Known gap**: the engine plans from "the nearest floor it can still stop at", and the estimator plans from the reported
  `floor` at rest. The cross-check scenarios use cars that are stopped or idle, where the two agree. Moving-car
  differences only affect the quality of the estimate (spec Assumptions).
- **Ghosts and the hard cap** (measured December 2026; scripts kept outside the repo):
  - Under lobby traffic, floor 0 rarely leaves the queue, so ghosts judged waiting are never removed by the FR-016
    queue rule or the persons cap. In the example building at 0.33 req/s they grow with run length: about 10 per
    assignment in the first 600 s, up to 167 after 30 minutes, while real passengers level off at about 70-107.
  - A plan-expiry rule (drop a passenger once the stored plan's drop-off time has passed) was measured. It removes
    almost all ghosts but changes average total time by under 3%, so it was rejected: it would add a stored plan
    per elevator to the ESP32 port for no measurable gain.
  - A hard cap per elevator, earliest-assigned dropped first, was measured at 8, 16, 32 and 64 (average total time
    vs no cap): example 0.33 req/s 3600 s: +4.0%, +2.2%, +1.3%, +0.7%; example 0.33 req/s 900 s: +1.8%, +0.9%,
    +0.3%, +0.1%; example 0.1 req/s and the 4-car building at 0.2 req/s: no change; 4-car at 0.33 req/s: only 8
    triggers (-4.7%). 64 was chosen: the smallest effect, and a fixed firmware budget of 64 x elevators.

## R3. Arithmetic order (parity contract for the C++ port)

- **Decision**: all values are IEEE-754 doubles, and integers are converted with `float(n)` at the point of use.
  1. **FCFS free time**: `t = state.time_s`, then for each consecutive pair `(a, b)` in `[floor] + queue`:
     `t = t + travel_time(float(abs(b - a)), v, acc)`, then `t = t + door_open_s`, then `t = t + door_close_s`.
     The time is accumulated step by step, never summed separately and then added.
  2. **SCAN key**: `abs(floor - src)` as an integer, so it is exact.
  3. **Stop plan**: `t = state.time_s`, and `prev = floor`. For each stop:
     - `t = t + travel_time(float(abs(stop - prev)), v, acc)` (when `stop == prev` this adds 0.0);
     - `open = t + door_open_s`, and the drop-offs and pickups at this stop take time `open`;
     - `t = open + mean * float(n_alight + n_board)`, then `t = t + door_close_s`;
     - `prev = stop`.
  4. **Cost**: `new_total = drop_new - request.time_s`. Then `extra = 0.0`, and for each remembered passenger on that
     elevator, in assignment order: `d = after - before`, and `extra = extra + (d if d > 0.0 else 0.0)`. Finally
     `cost = new_total + alpha * extra`.
  5. **Selection**: candidates are visited in config order, and a candidate replaces the best only if its
     `key < best_key`. Comparisons are exact.
  - `travel_time` is 003's helper: either `distance / vmax + vmax / acc`, or `2 * sqrt(distance / acc)`. It uses only
    `+ − × ÷ sqrt`, and IEEE-754 rounds all of them correctly, so C++ `double` gives identical results when the
    operations are done in the same order.
- **Rationale**: these are FR-020 and constitution IV. Writing the order down is what makes bit-exact parity
  achievable.
- **Alternatives rejected**:
  - `math.fsum` or other compensated summation: harder to port, and not needed.
  - Tolerance-based ties (`abs(a - b) < eps`): they create a non-transitive "equal" and make parity fragile.

## R4. Common rules in `common.py`

- **Decision**:
  - `index_states(config, states) -> tuple[ElevatorState, ...]` returns the states in config order. It raises
    `ElevatorStatesMismatchError(ValueError)` for an unknown id, a duplicate or a missing elevator. The message names
    the id.
  - `has_room(elevator, state)` is `persons < max_persons` (or `persons is None`) and the same for `load_kg`.
  - `direction(state) -> Direction` (`UP`, `DOWN`, `NONE`) is FR-007.
  - `candidates(config, request, states)` returns the eligible elevators with room. If there are none, it returns all
    eligible ones. Each item is an `(elevator, index, state)` triple in config order.
  - `pick_min(items, key)` returns the first item with the strictly smallest key.
  - `Decision` and `make_decision(request_id, chosen, scores)` hold the scores of the deciding step and compute the
    best and second-best values, the relative gap and the near-tie flag (`NEAR_TIE_REL = 1e-9`). Every local
    dispatcher stores one per `assign` and returns it from `last_decision()`. This is a read-only diagnostic: it never
    affects a choice, and it is not part of the `Dispatcher` protocol (R9).
- **Rationale**: one place for FR-002 to FR-007, tested once (`test_common.py`) and reused by every algorithm.

## R5. Keeping the fallback in step: the `Follower` protocol

- **Decision**: a separate runtime-checkable protocol in `follower.py`:
  `observe(request: Request, elevator_states: Sequence[ElevatorState], response: Response) -> None`.
  It does everything `assign` does, except choosing: it checks the configuration, indexes the states, reconciles
  the model, and records `response` as the assignment. FCFS and SCAN only check the inputs, because they keep no
  passengers. CostInsertion reconciles its book and appends the passenger to `response.elevator_id`.
  RemoteDispatcher requires its fallback to be both a `Dispatcher` and a `Follower`.
- **Rationale**: FR-024 says the fallback must learn every final answer without changing the `Dispatcher` protocol.
  An additional protocol owned by this feature leaves `Dispatcher` and the engine untouched. Its message content is
  only the message stream (constitution IV: the model is "updated only from the message stream").
- **Alternatives rejected**:
  - Calling `fallback.assign` on every request and ignoring its answer: the fallback would remember the passenger on
    its own choice, not the device's, and the models would drift apart.
  - Adding `observe` to `Dispatcher`: a shared-interface change, and the user said the protocol must not change.

## R6. TCP link: connection, writing, reading with a deadline

- **Decision**:
  - **Connect**: `socket.create_connection((host, port), timeout=timeout_ms / 1000)` inside `configure`. Any
    `OSError` puts the link in the `DOWN` state and is recorded. `configure` itself never raises because of the link.
  - **Write**: one `sendall` per message. Each message is
    `json.dumps(msg.to_contract(), separators=(",", ":"), ensure_ascii=False) + "\n"`, encoded as UTF-8. The states
    and the request are sent as consecutive lines.
  - **Read**:
    - A byte buffer is split on `\n`.
    - The deadline is `t0 + timeout_ms`, measured on `time.perf_counter_ns()`.
    - Before each `recv`, `settimeout(remaining)` is called; a remaining time ≤ 0 means a timeout.
    - Lines whose `request_id` is not the current one are discarded as stale and counted.
    - The first line that matches the request is validated (R8).
  - **Close or reset by the peer** (`recv` returns `b""`, or an `OSError`): the link goes to `DOWN`. That request and
    every later one, up to the next `configure`, go straight to the fallback (clarify Q3).
  - A **timeout** does not close the connection. A late reply is discarded the next time a read happens.
- **Rationale**: FR-022 and FR-023 with the standard library only. No threads are needed: the only waiting is one
  bounded `recv` loop, so the engine's single-threaded loop never stalls longer than the timeout.
- **Alternatives rejected**:
  - asyncio: adds complexity, and the engine is synchronous.
  - A background reader thread: breaks the single-thread rule and is harder to test.
  - Reconnect attempts mid-run: rejected in clarify Q3.

## R7. Latency and link statistics

- **Decision**: latency = `perf_counter_ns()` after the matching reply is parsed, minus the time before the first byte
  of that request's messages is sent, in ms (a float). `LinkStats` (a frozen snapshot, from `stats()`) counts:
  requests, remote answers, fallbacks per `FallbackReason` (`NOT_CONNECTED`, `TIMEOUT`, `DISCONNECTED`,
  `MALFORMED`, `RULE8`), stale lines discarded, and the min, average and max latency of remote
  answers (`None` while there are none).
- **Rationale**: FR-025 and constitution IV ("measure latency"). The counters never feed back into the choices, so the
  statistics do not affect determinism. They are kept out of the engine's output files (Track A).

## R8. Validating a remote answer

- **Decision**: the line is parsed as JSON. A parse failure or a non-object is `MALFORMED`. The value is then validated
  with `Response.from_contract`; a schema failure is also `MALFORMED`. A `request_id` that is not the current one is
  treated as stale and discarded, and reading continues. A matching id whose elevator fails
  `response_violations(response, request, building)` is `RULE8` (this covers unknown elevator ids too).
- **Rationale**: these checks reuse feature 001's contract validation, so the definition of "valid" is the same as
  the engine's (003 FR-009).
- **Note**: the spec's "mismatched `request_id`" case (US4 scenario 3, FR-023) still ends in a fallback for that
  request, as the spec requires, but its recorded reason is `TIMEOUT`, not a separate reason. A reply with another
  id is discarded and counted as stale, and reading continues until the matching reply or the deadline. This way a
  late reply to an earlier request can never be mistaken for a wrong answer to the current one.

## R9. Parity vectors

- **Decision**:
  - The format is described in [contracts/parity-vectors.md](contracts/parity-vectors.md): a JSON-lines file whose
    first line is a header (`parity_vector`, `algorithm`, `params`, `scenario`, `building`, `numbers`, `near_ties`),
    followed by the contract messages in protocol order. Each `Request` is followed by its expected `Response` and a
    `score_gap` annotation line.
  - Parity compares answers (elevator ids), never costs. There are two sets: **strict** vectors on the parity
    building with exact numbers, which prove the logic is identical, and **real** vectors on the example building
    with ordinary numbers, which prove the firmware also matches on real values.
  - Each line is written with `json.dumps(obj, separators=(",", ":"), ensure_ascii=False, sort_keys=False)`.
    Contract dicts keep the key order of `to_contract()`, and `\n` ends each line.
  - Scenarios are defined in `scripts/regenerate_parity_vectors.py` as hand-built streams, and the expected answers
    come from running the Python dispatcher.
  - 15 files (the table in parity-vectors.md):
    - **11 strict files**: for each of FCFS, SCAN and CostInsertion with α = 1, a "basic" file (parity building) and an
      "edge" file (partial floors, E10/E2 tie, all-full, reset mid-stream, SCAN idle); CostInsertion with α = 1 and
      α = 0 on the same alpha-design stream (different answers); a "soak" file per algorithm (200 requests). The edge
      and alpha-design files use hand-built elevator lists (`building: "custom"`), because the example ids (E1, E2)
      cannot express cases such as the E10/E2 tie.
    - **4 real files**: FCFS, SCAN and CostInsertion α = 1 on the example building, and a CostInsertion soak on the
      example building.
  - **Numbers (strict files)**: every non-integer number in a contract line is a multiple of 1/1024 below 2¹⁴ whose
    text is its exact decimal value (`Decimal(text) == Decimal(float(text))`). It is therefore exact in binary, even as
    a 32-bit float (at most 24 significant bits), and any JSON parser reads it without rounding. Hand-written streams
    and the buildings use multiples of 1/8 (at most 3 fractional digits). The soak inputs round `time_s` and `load_kg`
    to multiples of 1/1024 (up to 10 exact fractional digits) and stay below 16384 s. `vector_text` and
    `inputs_text` (used by the writers in `scripts/parity_files.py`) refuse a strict file that breaks the rule. Real files use Python's shortest round-trip text.
  - **Parity building**: the example building has non-exact values (`0.8`, `0.3`, `1.2`, …). The strict vectors use the
    same building with each non-integer value rounded to the nearest multiple of 1/8 (table in parity-vectors.md). It
    is defined once, as `parity_config()` in `dispatch/parity.py`; the scripts and the test builders call it.
  - **Near-ties**: every local dispatcher exposes `last_decision()`, a read-only `Decision` from its last
    `assign`, holding the two best scores of the deciding step. Each request in a vector gets a `score_gap` line with
    `best`, `second`, `relative_gap = (second − best) / max(|best|, |second|)` and `near_tie = relative_gap < 1e-9`
    (exact ties included). A firmware mismatch on a near-tie request is diagnosed first as a float issue, and on any
    other request as a logic bug. The header counts the near-ties. Score-gap lines are annotations, never sent on the
    wire, and exempt from the number rule.
  - **Soak inputs come from committed files**: `scripts/capture_soak_inputs.py` runs the engine **once** per building
    and writes `parity/inputs/soak_200_parity.jsonl` (times and loads rounded to 1/1024) and
    `parity/inputs/soak_200_example.jsonl` (config, states and requests, without answers). The regeneration script
    reads those files and never imports the engine, so a Track A engine change cannot change the vectors or break the
    byte-identity test. Re-capturing is a deliberate, reviewed change.
  - The test (not marked `slow`, so the default suite runs it; one subprocess is cheap) replays every file
    in-process, in a `subprocess` (a fresh interpreter), and checks that regeneration
    into a temp folder is byte-identical to the committed files. It checks the number rule on the raw text of every
    number of every strict file (`json.loads(..., parse_float=str)`). It also checks that each `score_gap` line equals
    the replayed dispatcher's `last_decision()`.
  - **C++ requirements for the firmware feature** (full list in parity-vectors.md):
    - `double` everywhere, never `float`;
    - `#define ARDUINOJSON_USE_DOUBLE 1`, made explicit;
    - non-integer values parsed to the correctly rounded double of their text. From ArduinoJson 7.2,
      `deserializeJson()` may store short numbers as 32-bit floats, so `strtod` on the raw text, or a pinned version,
      is needed. The real vectors check this;
    - the same operation order as R3;
    - `std::sqrt` (double) only;
    - `-ffp-contract=off`, so there is no fused multiply-add, and no `-ffast-math`.
- **Rationale**: FR-021, SC-003 and US3.
  - Exact binary numbers remove the one place where C++ and Python could disagree on inputs, which is text→double
    conversion; ArduinoJson does not guarantee correctly rounded parsing.
  - The real vectors keep the firmware honest on the values the experiments actually use.
  - The near-tie flag separates "same logic, different last bit" from "different logic".
- **Alternatives rejected**:
  - Binary vector files: unreadable in review.
  - A type tag added to each message: the contract has no type field, and the shapes are already distinct
    (SimulationConfig has `building`, ElevatorState has `queue`, Request has `src`, Response has exactly `request_id` and
    `elevator_id`, the vector header has `parity_vector`, and the soak inputs header has `parity_inputs`).
  - Generating the soak streams from the engine on every regeneration: it couples a Track B test to Track A
    behaviour, and any engine change would break byte-identity.
  - Synthetic soak states built without the engine: their queues would not reflect a real collective sweep.
  - Only strict vectors: they would hide a firmware that parses `0.8` differently from Python, which is exactly the
    risk on real runs.
  - Comparing costs between Python and C++: answers are what must match. Costs are recorded only as the near-tie
    diagnostic.

## R10. Registry changes

- **Decision**:
  - `create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher` maps
    `FCFS → FcfsDispatcher()`, `SCAN → ScanDispatcher()` and `CostInsertion → CostInsertionDispatcher(alpha=params.alpha)`.
  - `Remote → RemoteDispatcher(esp32, fallback=create_dispatcher(DispatcherParams(params.fallback, params.alpha, params.fallback)))`.
  - `Remote` with `esp32 is None` raises `Esp32SettingsMissingError(ValueError)`, whose message says
    `"dispatcher 'Remote' needs the esp32 settings (host, port, timeout_ms); pass esp32=runtime.esp32"`.
  - `available_dispatchers()` returns `(FCFS, SCAN, CostInsertion, Remote)`, in `DispatcherName` order.
  - `CostInsertionDispatcher.__init__(self, *, alpha: float)` has no default, so alpha comes only from the runtime
    configuration (FR-017).
- **Rationale**: FR-018, FR-019 and clarify Q1. `fallback` can never be `Remote`, because feature 001's runtime
  loader already rejects that.
- **Shared interface**: this needs partner approval, and the 003 touch points are listed in the plan (SI-1).

## R11. Test approach

- **Decision**:
  - Hand-worked scenario tests per algorithm use a tiny `make_config(...)` builder and `state(...)` helper. The
    expected times are computed by hand in comments.
  - SC-001: a parametrized test over every ordered floor pair of `contracts/example.config.json` × 3 local
    algorithms, run with a few state variations (idle, moving, all-full).
  - Layer boundary (FR-001, constitution III): `test_layering.py` imports `assignment_3.dispatch` and every one of
    its modules in a fresh interpreter (`subprocess`), then asserts that no `assignment_3.engine` module is in
    `sys.modules`.
  - `test_sweep_vs_engine.py` is skipped with a clear reason until `assignment_3.engine.route` exists (dependency
    OQ-1).
  - Full runs (`test_full_runs.py`, marker `slow`) go through the public `load_engine` / `run` of 003, passing a
    dispatcher instance or name, and assert the 003 invariant checker. Remote is run twice (SC-006): against a server
    that times out on some requests, and against one that never answers.
  - Remote tests use `fake_esp32.py`: a thread-backed server on `127.0.0.1:0` (the OS picks the port) with a script of
    behaviours per request (`answer`, `delay(ms)`, `late(ms)`, `garbage`, `wrong_elevator`, `other_id`, `close`,
    `silent`). They use small timeouts
    (50–100 ms) so the suite stays fast.
- **Rationale**: constitution V, SC-001 to SC-007.

## R12. Performance

- **Decision**: there is no caching. Each `assign` builds 2 plans per candidate, each O(P log P) for the P remembered
  passengers on that elevator, with E ≤ 8. This is measured in a `slow` test: replaying 10,000 recorded requests
  through CostInsertion takes under 10 s, and the 003 SC-004 benchmark is re-run with `CostInsertion`.
- **Rationale**: constitution VII. P stays small because the drop rule and the persons cap keep the book close to the
  real load.
