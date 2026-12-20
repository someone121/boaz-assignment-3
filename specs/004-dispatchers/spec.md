# Feature Specification: Dispatchers (FCFS, SCAN, CostInsertion, RemoteDispatcher)

**Feature Branch**: `004-dispatchers`

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "004-dispatchers (Track B; assignment items 3, 4, 5, 11, 12). The real dispatchers (FCFS, SCAN, CostInsertion, RemoteDispatcher) are added to the assignment_3.dispatch package created by feature 003 and registered there. Common capacity, fallback and tie-break rules. Golden parity vectors. The Dispatcher protocol is a shared interface and is not changed; Track A files are not touched."

**Assignment items**:
- **3** (high-level design: allocation as interchangeable strategies);
- **4** (low-level design: the dispatcher classes and their public methods);
- **5** (the allocation method: CostInsertion, with FCFS and SCAN as baselines);
- **11** (ESP32: deterministic algorithms that can be ported to C++, golden parity vectors, RemoteDispatcher with timeout and fallback);
- **12** (the algorithms the later comparison runs; the experiments themselves are out of scope).

Track B ("the brain and hardware").

## Context

Feature 003 (Track A, the partner) owns the engine and creates the dispatch package. It defines:
- the `Dispatcher` protocol: `configure(config)`, then `assign(request, elevator_states) -> Response`;
- `DispatcherNotConfiguredError`;
- the registry: `create_dispatcher`, `available_dispatchers`, `UnknownDispatcherError`;
- the shared motion helpers `travel_time` and `plan_motion`;
- a temporary FCFS.

This feature adds the real dispatchers to that package. They use only feature 001's model types, the motion helpers and the contract messages. The engine (feature 003) calls them through the protocol and never knows which one it holds (constitution III).

The protocol is a shared interface (constitution, Governance), and this feature does not change it. Anything below that seems to need a change to it, or to a Track A file, is raised as a question, not made.

How a dispatcher sees the world (003 FR-008, dispatch-api.md). Before each `Request`, it receives one `ElevatorState` per elevator, in `config.json` order, taken at the request's time. Each state holds:
- `floor`: the last floor passed;
- `queue`: the planned stops in serving order, an empty queue meaning idle;
- `persons` and `load_kg`: always filled by the engine.

The engine serves stops with the collective sweep of 003 FR-006.

## Clarifications

### Session 2026-12-06

- Q: How does the registry get the ESP32 settings that `Remote` needs? → A: `create_dispatcher` gets an optional keyword `esp32: Esp32Params | None = None`. If the name is `Remote` and `esp32` is missing, it raises a clear error instead of using a default. This is a shared-interface change that needs partner approval. It touches two places in 003: the signature in dispatch-api.md, and the engine/CLI call that must pass `runtime.esp32`. This feature does not edit any 003 file (FR-019).
- Q: How does CostInsertion get rid of "ghost" passengers, who have been delivered but whose destination is still in the queue for someone else? → A: Keep the destination-leaves-queue rule, and add a persons cap. When more remembered passengers are riding than the state's `persons`, the earliest-assigned riders are dropped until the counts match (FR-016).
- Q: Must SCAN's "moving toward src" elevator also be going in the passenger's direction? → A: No. The passenger's direction is ignored, as the constitution states the rule. An elevator going up past a down-call still counts, and the engine's sweep picks the passenger up on the way back (FR-009).
- Q: After the ESP32 connection is lost mid-run, does RemoteDispatcher retry or keep using the fallback? → A: It uses the fallback, with no waiting, for every request until the next `configure`. That `configure` reconnects and sends a fresh `SimulationConfig`. There are no retries mid-run (FR-023).
- Q: Do CostInsertion's estimates include boarding time? → A: Yes. Each stop's dwell is the elevator's `boarding_time_s.mean` times the number of passengers alighting or boarding there. FCFS keeps 003's rule without boarding times (FR-014).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Baseline dispatchers selectable by name (Priority: P1)

An experimenter sets `dispatcher.name` in `runtime_config.json` to `FCFS` or `SCAN` and runs the simulator. The engine gets a dispatcher that always picks an elevator able to serve the request. It respects the elevators' capacity as reported, and it breaks ties the same documented way every time.

**Why this priority**: the baselines are what the main algorithm is compared against (items 5, 12), and they establish the rules every dispatcher shares:
- eligibility;
- room;
- the all-full fallback;
- config-order tie-break;
- configure-before-assign.

FCFS replaces 003's temporary version, so the engine works with the final code from this story on.

**Independent Test**: call `configure` and then `assign` directly with hand-built `ElevatorState` lists, and compare each answer with the one worked out by hand. No engine is needed.

**Acceptance Scenarios**:

1. **Given** FCFS and two eligible elevators, one idle and one with a planned stop, **When** a request arrives, **Then** the idle one is chosen, because it is free at `state.time_s`.
2. **Given** FCFS and two eligible elevators that become free at exactly the same time, listed in `config.json` as `E10` then `E2`, **When** a request arrives, **Then** `E10` is chosen.
3. **Given** SCAN and an elevator at floor 2 whose first stop is floor 9, **When** a request from floor 5 arrives, **Then** that elevator is chosen even if an idle elevator is nearer. It is moving up toward 5 and has not passed it. The same holds when the passenger at 5 wants to go down.
4. **Given** SCAN and an idle elevator at the request's source floor, plus an elevator moving toward the source, **When** the request arrives, **Then** the moving elevator is chosen. An idle elevator is never "moving toward src", so it competes only in the "nearest" step.
5. **Given** SCAN and no elevator moving toward the source, **When** a request arrives, **Then** the eligible elevator with room nearest to the source (`|floor − src|`) is chosen; a tie goes to config order.
6. **Given** any dispatcher and an elevator that does not stop at `src` or at `dst`, **When** a request arrives, **Then** that elevator is never chosen.
7. **Given** any dispatcher and an eligible elevator whose reported `persons` equals `max_persons` (or whose `load_kg` equals `max_weight_kg`), **When** another eligible elevator has room, **Then** the full one is not chosen.
8. **Given** any dispatcher and every eligible elevator full, **When** a request arrives, **Then** the dispatcher still answers. It applies its normal rule to all eligible elevators (the recorded deviation shared with 003).
9. **Given** a new dispatcher, **When** `assign` is called before `configure`, **Then** it raises `DispatcherNotConfiguredError`.
10. **Given** `runtime_config.json` naming `FCFS`, `SCAN` or `CostInsertion`, **When** the dispatcher is created, **Then** the registry returns the matching class, and `available_dispatchers()` lists it.
11. **Given** `dispatcher.name` is `Remote`, **When** `create_dispatcher` is called without `esp32`, **Then** it raises a clear error saying the ESP32 settings are required. **When** it is called with them, **Then** it returns a RemoteDispatcher (FR-019).

---

### User Story 2 - CostInsertion, the main allocation method (Priority: P1)

The experimenter selects `CostInsertion`. For each request, the dispatcher estimates, for every eligible elevator, what happens if that elevator takes the new passenger:
- how long the new passenger would take to arrive (wait + ride);
- how much later every passenger it has already assigned to that elevator, and who is not yet delivered, would arrive.

It picks the elevator with the lowest cost:

`cost = new passenger's estimated total time + alpha × total extra delay to those passengers`

Passengers with the same or nearby destinations therefore end up grouped in the same car.

**Why this priority**: this is the method item 5 asks for and the one item 12 must show is better. It is P1 together with the baselines because the whole comparison depends on it. It builds on the common rules of US1.

**Independent Test**: hand-built scenarios through `configure` and `assign`, with the estimated times worked out by hand. They include one designed scenario where alpha 0 and alpha 1 choose different elevators.

**Acceptance Scenarios**:

1. **Given** two eligible idle elevators at different distances from the source, **When** a request arrives, **Then** the one that gives the smaller estimated total time is chosen. With no other passengers, the cost is just that time.
2. **Given** an elevator already carrying passengers that this dispatcher assigned, and a new request whose stops lie on that elevator's way, **When** the costs are computed, **Then**:
   - the new passenger's estimated pickup and drop-off times follow the collective-sweep stop order (003 FR-006);
   - travel uses the shared `travel_time` helper;
   - each stop adds the door times and the boarding dwell (FR-014);
   - each remembered passenger's extra delay is their estimated drop-off time after insertion minus before (never below 0).
3. **Given** a designed scenario in which inserting the new passenger into elevator A is fastest for them but delays A's existing passengers, while elevator B is slightly slower but delays nobody, **When** alpha is 0, **Then** A is chosen. **When** alpha is 1, **Then** B is chosen.
4. **Given** two elevators with exactly equal cost, **When** the request arrives, **Then** the one listed first in `config.json` is chosen.
5. **Given** a passenger the dispatcher remembered on an elevator, **When** a later `ElevatorState` of that elevator no longer contains the passenger's destination in its queue, **Then** the passenger is removed from the dispatcher's model (FR-016) and no longer counts in any delay.
6. **Given** a dispatcher that has served requests, **When** `configure` is called again (a reset), possibly with a different elevator list, **Then** every remembered passenger is forgotten, and the next answer equals that of a brand-new dispatcher.
7. **Given** no `alpha` in the user's `runtime_config.json`, **When** CostInsertion is created, **Then** it uses `dispatcher.alpha` from `config/runtime_config.default.json` (1.0).

---

### User Story 3 - Parity readiness for the ESP32 (Priority: P2)

The firmware feature (item 11, later) re-implements the same algorithms in C++ on the ESP32. To prove that the two implementations are the same method, this feature commits **golden parity vectors**: recorded message streams with the expected answers. A future firmware test replays them and must produce exactly the same answers. The Python algorithms are written so that this is achievable:
- plain double-precision arithmetic in a fixed order;
- no reliance on the iteration order of unordered collections;
- no randomness;
- explicit tie-breaks and exact comparisons.

**Why this priority**: item 11 requires the same allocation method on the microcontroller, and constitution IV requires a parity test. The vectors are the half of that test that this feature can deliver now. They come after US1–US2, because they record those algorithms' behaviour.

**Independent Test**:
- replay every committed vector file through the Python dispatcher in a fresh process, and check that every answer matches the expected one;
- regenerate the vectors and check the files are byte-identical.

**Acceptance Scenarios**:

1. **Given** a committed vector file for FCFS, SCAN or CostInsertion, **When** its messages are replayed in order through a new Python dispatcher of that algorithm with the recorded parameters, **Then** every produced `Response` equals the expected one.
2. **Given** the same message stream, **When** it is replayed twice in one process and once in a fresh process, **Then** all answers are identical.
3. **Given** the vector set, **When** its scenarios are listed, **Then** together they cover:
   - each algorithm;
   - an elevator serving only some floors;
   - a config-order tie (`E10` before `E2`);
   - an all-full case;
   - a SCAN idle-elevator case;
   - a reset (a second `SimulationConfig` in the middle of a stream);
   - CostInsertion with alpha 0 and alpha 1 on the same stream, giving different answers;
   - every algorithm on the real example building (the "real" set), with near-tie requests flagged.

---

### User Story 4 - RemoteDispatcher with timeout and fallback (Priority: P3)

The experimenter selects `Remote`. The simulator sends the dispatcher message stream to the ESP32 over TCP, one JSON object per line:
- `SimulationConfig` on `configure`;
- then, for each request, every `ElevatorState` and the `Request`.

It uses the ESP32's `Response` as the answer. If the device is slow, disconnected or answers nonsense, the run does not stall and does not break. That request is answered by the local fallback dispatcher named in `dispatcher.fallback`, and the run continues. Latency is measured for every exchange.

**Why this priority**: it completes item 11 on the simulator side, but it is only useful once a firmware exists (a later feature). It is tested here with a fake local TCP server.

**Independent Test**: start a fake TCP server in the test that answers correctly, slowly, wrongly or not at all. Drive the RemoteDispatcher through the protocol and check each answer, the fallback decisions and the latency figures.

**Acceptance Scenarios**:

1. **Given** a fake server that answers each `Request` correctly in time, **When** requests are assigned, **Then**:
   - the server's answers are returned;
   - the server receives exactly the contract messages in protocol order, one JSON object per line;
   - a latency is recorded per request.
2. **Given** a fake server that does not answer one request within `esp32.timeout_ms`, **When** that request is assigned, **Then**:
   - the fallback's answer is returned no later than about the timeout;
   - a fallback is counted with reason "timeout";
   - the next request is handled normally.
   - A late answer to the timed-out request that arrives afterwards is discarded and never taken as the answer to a later request.
3. **Given** a fake server that answers with an unknown elevator, an elevator that does not serve both floors, a mismatched `request_id` or a malformed line, **When** the request is assigned, **Then** the fallback's answer is used and the reason is recorded.
4. **Given** a fake server that closes the connection, **When** the next requests are assigned, **Then** each one is answered by the fallback immediately (no timeout wait) until the next `configure`. On that `configure`, a new connection is tried.
5. **Given** the server is unreachable when `configure` is called, **When** requests are assigned, **Then** the fallback answers all of them, and `configure` itself does not fail the run.
6. **Given** a run where the remote answered some requests and the fallback others, **When** the fallback is asked, **Then** its internal model is in step with what was actually assigned (FR-024). It received `configure`, every `ElevatorState` and every final answer.
7. **Given** a complete simulated run with a server that times out on some requests, **When** the run finishes, **Then** every passenger is delivered, and the post-run invariants of 003 hold.

---

### Edge Cases

- **Single eligible elevator:** every dispatcher returns it, full or not.
- **States not matching the configuration:** `assign` receives states that do not contain exactly one state for every configured elevator, or receives an unknown elevator id. It fails with a clear error naming the problem. It never guesses.
- **Unreported capacity:** `persons` or `load_kg` is missing (possible with other simulators or a device). That part of the room check counts as room.
- **Queue starting at the current floor:** a queue whose first entries equal `floor` gives no direction from those entries. The direction comes from the first entry that differs from `floor`. If there is none, the elevator has no direction.
- **SCAN, source at the reported floor:** an elevator moving up whose reported floor equals `src` has already reached or passed it. It is not "moving toward src" (FR-009), and it competes in the "nearest" step with distance 0.
- **Re-requests:** a re-request (`R17-2`) is a new, independent request to every dispatcher. CostInsertion remembers it as a new passenger. The failed original stays in the model until the drop rule removes it (FR-016). Ids are never parsed.
- **Ghost passengers:** a remembered passenger whose destination is still in the queue for another passenger's sake stays in the model a little longer than needed. The persons cap (FR-016) removes riding ghosts; ghosts judged waiting stay until their stops leave the queue or the hard cap (64 per elevator, FR-016) drops them. If either cap drops a passenger who is in fact still undelivered, only the cost estimate is affected, never eligibility.
- **Equal costs computed through different paths:** two elevators whose costs are equal in exact arithmetic but differ in the last bit are compared exactly as computed, with no tolerance. Parity holds because the C++ code does the same operations in the same order.
- **Remote answer arriving after a fallback:** it is discarded by its `request_id`. The fallback's answer stands, and the device's model may then differ from the simulator's (recorded as a known effect of falling back).
- **Reset during a Remote run:** `configure` sends the new `SimulationConfig` on the existing connection, or opens a new one if the old one is gone, and also reconfigures the fallback.

## Requirements *(mandatory)*

### Functional Requirements

**Common rules (all dispatchers; items 3, 4, constitution IV)**

- **FR-001**: Every dispatcher MUST implement the existing `Dispatcher` protocol of the dispatch package (`configure`, `assign`) unchanged. It MUST depend only on feature 001's model, the dispatch package's shared helpers and the standard library. It MUST NOT import the engine.
- **FR-002**: Every dispatcher MUST choose only among the elevators that stop at both `src` and `dst`, as returned by `building.eligible_elevators(src, dst)` (in config order). Every answer MUST satisfy rule 8.
- **FR-003**: An elevator **has room** when `persons < max_persons` and `load_kg < max_weight_kg`. The values come from its `ElevatorState`, and a missing value counts as room. A dispatcher MUST apply its selection rule to the eligible elevators with room. If none has room, it MUST apply the same rule to all eligible elevators. This is the deviation already recorded by 003, reused here, not a new one.
- **FR-004**: Every tie MUST go to the elevator listed first in `config.json`. Elevator ids MUST NOT be compared as text or numbers.
- **FR-005**: `assign` before the first `configure` MUST raise `DispatcherNotConfiguredError`. Every `configure` MUST reset the dispatcher's whole internal model, so that after it the dispatcher behaves exactly like a new instance configured with the same configuration.
- **FR-006**: `assign` MUST reject, with an error naming the problem, an `elevator_states` list that does not hold exactly one state per configured elevator (unknown id, missing elevator, duplicate). It MUST look states up by elevator id and never rely on their position.
- **FR-007**: The **direction** of an elevator, used by SCAN and CostInsertion, comes from its state:
  - **up** if the first queue entry that differs from `floor` is above `floor`;
  - **down** if it is below;
  - **none** if the queue is empty or holds only `floor`.

**FCFS (item 5 baseline)**

- **FR-008**: FCFS MUST replace 003's temporary FCFS with the same behaviour (dispatch-api.md "Temporary FCFS"). Among eligible elevators with room (FR-003), it picks the one with the smallest free time.
  - **Free time** = `state.time_s` plus, over consecutive stops `floor → queue[0] → queue[1] → …`, `travel_time(|Δ|, max_speed, acceleration) + door_open_s + door_close_s`, added in that order. An empty queue gives `state.time_s`.
  - Boarding times are not counted.
  - Ties go to config order.
  - The temporary class's tests from 003 MUST still pass against it.

**SCAN (item 5 baseline)**

- **FR-009**: SCAN MUST pick, among eligible elevators with room (FR-003), the ones **moving toward src and not past it**: direction up with `src > floor`, or direction down with `src < floor`. If there are any, it picks the one with the smallest `|floor − src|`, ties to config order. Otherwise it picks, among all eligible elevators with room, the one with the smallest `|floor − src|`, ties to config order. An idle elevator (direction none) is never "moving toward src". The passenger's own travel direction is not considered.

**CostInsertion (item 5, main method)**

- **FR-010**: CostInsertion MUST remember every passenger it assigns: request id, `src`, `dst`, the chosen elevator, and the order of assignment. It MUST keep remembering them until the drop rule (FR-016) removes them. Its model is updated only from the message stream (`SimulationConfig`, `ElevatorState`, `Request`, and its own answers).
- **FR-011**: For each eligible elevator (with room, per FR-003), CostInsertion MUST estimate a **stop plan** twice: once without the new passenger and once with them. The plan starts from the elevator's state: position `floor`, direction per FR-007, at rest at `state.time_s`. It covers that elevator's remembered passengers, classified per FR-016, and in the second estimate the new passenger as well:
  - a waiting passenger needs a pickup at `src`, then a drop-off at `dst`;
  - a riding passenger needs only a drop-off at `dst`.
- **FR-012**: The stop order of the plan MUST follow the same collective-sweep rule as the engine (003 FR-006 and its research R5):
  - keep the current direction while any stop lies ahead in it, then reverse;
  - a waiting passenger is picked up only when the car leaves their floor in their direction, or is idle there;
  - an idle car starts toward its nearest stop. On a tie, as in the engine's route planner, a rider's destination wins over a waiting passenger's source; among riders the one who boarded first wins, among waiting passengers the one assigned first. The contract does not report boarding order, so CostInsertion passes its riders in assignment order; its estimate can differ from the engine only in an exact idle tie between two riders who boarded in another order. If it is idle at a floor where passengers wait, it takes the direction of the first of them in assignment order.
- **FR-013**: The times of the plan MUST use the shared `travel_time` helper between consecutive stops, from rest to rest. Pickups and drop-offs at a stop happen at its door-open time: arrival + `door_open_s`.
- **FR-014**: The car leaves a stop after its dwell plus `door_close_s`. The dwell is the elevator's `boarding_time_s.mean` times the number of passengers who alight or board there in the plan. Times MUST be accumulated in plan order.
- **FR-015**: For each candidate elevator:
  - `new_total` = the new passenger's estimated drop-off time minus `request.time_s`;
  - `extra_delay` = the sum, in assignment order, of `max(0, after − before)` over that elevator's remembered passengers, where "after" and "before" are each passenger's estimated drop-off times in the two plans;
  - `cost = new_total + alpha × extra_delay`.
  CostInsertion MUST pick the minimum cost, compared exactly. Ties go to config order. Remembered passengers on other elevators are not affected and are not counted.
- **FR-016**: **Drop and classification rule.** Each time an `ElevatorState` of elevator E arrives, every passenger remembered on E is checked against that state's `queue`, in assignment order:
  - **delivered**, removed from the model: their `dst` does not appear anywhere in the queue;
  - **waiting**: `src` appears in the queue at some position, and `dst` appears at a later position;
  - **riding**: in every other case.

  **Persons cap.** If the state reports `persons`, and more remembered passengers on E are riding than `persons`, the riding passengers are dropped in assignment order (earliest first) until their number equals `persons`. If `persons` is missing, no cap is applied.

  **Hard cap.** After a new passenger is remembered on elevator E (by `assign` or `observe`), if more than 64 passengers (`MAX_REMEMBERED_PER_ELEVATOR`) are remembered on E, the earliest-assigned ones on E are dropped, whatever their phase, until 64 remain. This bounds the model, and the firmware's memory, when ghosts build up. A dropped passenger who is in fact still undelivered only stops counting in cost estimates; eligibility, room and rule 8 are unaffected. Measured cost: at most +0.7% average total time, and only in a saturated building (research R2).

  This relies on the engine's guarantee (003 FR-006, FR-008) that the queue lists every planned stop of the car, including the destination of every undelivered passenger assigned to it. A passenger's destination therefore leaves the queue only once the car has opened its doors there for the last planned time. A passenger may stay remembered after delivery while their `dst` (or, for one still judged waiting, their `src` before their `dst`) remains in the queue for other passengers (a "ghost"). The persons cap removes riding ghosts only. Under heavy lobby traffic, ghosts judged waiting accumulate with run length (measured: up to 167 at 0.33 req/s over 3600 s in the example building); the hard cap bounds them. Ghosts only lengthen cost estimates; they never affect eligibility or room.
- **FR-017**: `alpha` MUST come from `runtime_config.json` `dispatcher.alpha`, which defaults to the value in `config/runtime_config.default.json`. No default may be written in code. Alpha 0 MUST mean "new passenger's time only".

**Registry (items 3, 4)**

- **FR-018**: The registry MUST create FCFS, SCAN and CostInsertion from `dispatcher.name`, passing `alpha` to CostInsertion. `available_dispatchers()` MUST list every implemented name in `DispatcherName` order. When US4 is done, the list includes `Remote`. Each call MUST return a new, unconfigured instance.
- **FR-019**: `create_dispatcher` MUST gain an optional keyword argument: `create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher`.
  - With `params.name == Remote`, it builds a RemoteDispatcher from `esp32` (`host`, `port`, `timeout_ms`) and a fallback created from `params.fallback` (with `params.alpha`).
  - With `params.name == Remote` and `esp32` missing (`None`), it MUST raise a clear error that says the ESP32 settings are required. It MUST NOT use a silent default.
  - For every other name, `esp32` is ignored, so existing calls without it keep working unchanged.

  **This is a shared-interface change** (constitution, Governance). It needs your partner's approval in a pull request before merge. It touches two places owned by feature 003, and this feature does not edit either of them; your partner applies them or approves them in the PR:
  1. the `create_dispatcher` signature in `specs/003-simulation-engine/contracts/dispatch-api.md` (Registry section);
  2. the engine and command-line call to `create_dispatcher` (`load_engine` and the headless CLI). It must pass `esp32=runtime.esp32`.

  Until both are in place, `Remote` can be created only by callers that pass `esp32` themselves, such as this feature's tests.

**Determinism and ESP32 parity (item 11, constitution II, IV)**

- **FR-020**: Every dispatcher MUST be a pure function of the message stream it has received (and of its parameters). This means:
  - no randomness;
  - no clocks, except RemoteDispatcher's latency and timeout handling (FR-023);
  - no dependence on the iteration order of unordered collections;
  - all candidate loops in config order and all remembered-passenger loops in assignment order;
  - all arithmetic in double precision, in a fixed, documented order;
  - all comparisons exact, with explicit tie-breaks.
  The algorithms MUST be portable to C++ on the ESP32 so that the same stream gives the same answers there.
- **FR-021**: The feature MUST commit golden parity vectors for FCFS, SCAN and CostInsertion:
  - text files with one JSON object per line;
  - each file states its algorithm and parameters (e.g. alpha);
  - then follow the contract messages in protocol order (`SimulationConfig`, then for each request every `ElevatorState` and the `Request`), each `Request` followed by its expected `Response`.
  The contract messages carry no type field, so each line is identified by its keys, and the messages themselves are exact contract shapes. The vectors MUST cover the scenarios of US3 scenario 3. A test MUST replay every vector file and compare every answer. A regeneration command MUST reproduce the files byte for byte, without running the engine.

  Parity compares answers (elevator ids), not costs. There MUST be two sets of vectors:
  - **strict** vectors use a copy of the example building whose non-integer values are rounded to multiples of 1/8 (the "parity building"). Every number in them MUST be exact in binary and written with its exact decimal digits, so that even a parser that does not round correctly reads the same value;
  - **real** vectors use the example building itself, with ordinary numbers.

  For every request, a vector MUST record the gap between the best and second-best score of the deciding step, and mark it **near-tie** when the relative gap is below 1e-9 (exact ties included). A future firmware mismatch on a near-tie request is then diagnosed as a floating-point issue, and on any other request as a logic bug. The vectors MUST also document the C++ requirements the firmware must follow for parity (double precision, correctly rounded parsing, the same operation order, no fused multiply-add).

**RemoteDispatcher (item 11)**

- **FR-022**: On `configure`, RemoteDispatcher MUST:
  - configure its fallback;
  - close any open connection and open a new one to `esp32.host:esp32.port` (one connection per configured run; amended after the PR 004 review, 2026-12-20);
  - send the `SimulationConfig` contract message.
  On `assign`, it MUST send every `ElevatorState`, in the order received, then the `Request`. Each message is one compact JSON object per line, UTF-8. It then waits for one `Response` line.
- **FR-023**: RemoteDispatcher MUST wait for at most `esp32.timeout_ms` per request, measured with a monotonic clock. It MUST record each exchange's latency. It MUST use the fallback's answer instead when:
  - the timeout passes;
  - the connection fails or closes;
  - the line is not a valid `Response`;
  - the `request_id` does not match;
  - the elevator does not satisfy rule 8.
  Each fallback MUST be recorded with its reason. A reply that arrives after its request has been answered MUST be discarded and never matched to another request. After the connection is lost, it MUST answer every request from the fallback, without waiting and without trying to reconnect, until the next `configure`. That `configure` opens a new connection and sends the `SimulationConfig`. A failed connection MUST never raise out of `configure` or `assign`.
- **FR-024**: The fallback (a local FCFS, SCAN or CostInsertion, named by `dispatcher.fallback`) MUST receive every `configure` and every `ElevatorState`. It MUST also learn every final answer, whether from the device or from itself, so that its internal model matches what was actually assigned. This must be done without changing the `Dispatcher` protocol. If that turns out to be impossible, work stops and the question goes to the user.
- **FR-025**: RemoteDispatcher MUST expose its link statistics:
  - number of requests;
  - remote answers;
  - fallbacks by reason;
  - minimum, average and maximum latency of remote answers.
  They MUST NOT be written into any engine output file (those belong to Track A).

### Key Entities

- **Dispatcher (strategy)**: one allocation algorithm behind the shared protocol. It is configured with a `SimulationConfig` and answers each `Request` with a `Response`.
- **FCFS / SCAN / CostInsertion**: the three local algorithms.
  - FCFS and SCAN keep only the configuration.
  - CostInsertion also keeps remembered passengers.
- **Remembered passenger** (CostInsertion): request id, `src`, `dst`, assigned elevator, assignment order, and a phase derived from the latest state: waiting or riding (FR-016).
- **Stop plan** (CostInsertion): the estimated ordered stops of one elevator with a pickup/drop-off time for each passenger. It is computed before and after inserting the new passenger.
- **RemoteDispatcher**: a dispatcher that forwards the message stream to the ESP32. It holds a fallback dispatcher, the connection, and link statistics.
- **Parity vector file**: a recorded message stream with expected answers, for one algorithm and parameter set.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every ordered floor pair (src ≠ dst) of the example building that at least one elevator serves, and for every algorithm, the answer satisfies rule 8: 100% of pairs, with zero violations.
- **SC-002**: Every hand-built scenario in US1, US2 and US4 gives the hand-calculated answer, including:
  - the `E10`/`E2` config-order tie;
  - the full-elevator cases;
  - the SCAN idle-elevator case;
  - the alpha 0 / alpha 1 scenario.
- **SC-003**: Every committed parity vector replays with 100% matching answers, in repeated runs and in a fresh process. Regenerating the vectors gives byte-identical files.
- **SC-004**: CostInsertion's stop order equals the engine's planned queue for the same situation in at least 10 cross-check scenarios. The test sides only compare results; the dispatch code still does not import the engine.
- **SC-005**: Full simulated runs with each local algorithm deliver every passenger, and the 003 post-run invariants hold. With CostInsertion, the 10,000-request benchmark of 003 SC-004 (20 floors, 4 elevators) still finishes within its 60-second limit.
- **SC-006**: With a fake server that never answers, each request is answered within the timeout plus 50 ms, and a complete run still finishes. With a fake server that disconnects, the remaining requests add no waiting at all.
- **SC-007**: Line coverage of the new dispatch code is at least 80%. Lint and format checks are clean.

## Assumptions

- Feature 003's dispatch package (the protocol, `DispatcherNotConfiguredError`, the registry, `travel_time`/`plan_motion` and the temporary FCFS) exists before this feature's implementation starts. This branch is based on the 003 branch. If something there is missing or different, it is raised with the partner, not added to Track A files.
- The engine's `ElevatorState.queue` lists every planned stop, including the destination of every undelivered passenger assigned to that car (003 FR-006, FR-008). The drop rule (FR-016) depends on this.
- The dispatchers estimate from contract data only: no velocity, door state or passenger identities. Estimates therefore start "at rest at `floor`" and may differ from the engine's real timing. This affects only the quality of choices, never their validity.
- CostInsertion uses the mean boarding time for its dwell estimate. This is deterministic and needs no randomness. FCFS keeps 003's rule without boarding times so that it does not change behaviour.
- The wire protocol to the ESP32 carries only contract messages, one per line, with no envelope. Which algorithm the device runs, and its alpha, are set on the device by the firmware feature. The parity vector files state them in a header line, which is not sent on the wire.
- A Remote run is deterministic only when every answer comes from the device. Falling back depends on timing. The link statistics show when this happened.
- Out of scope:
  - the engine and any Track A file;
  - request generation (feature 002);
  - the GUI;
  - the ESP32 firmware and the parity test that runs on it;
  - comparison experiments, graphs and the item 12 report;
  - Phase 2.
