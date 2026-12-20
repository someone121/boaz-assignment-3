# Feature Specification: Simulation Engine

**Feature Branch**: `003-simulation-engine`

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "Feature 003-simulation-engine (items 8, 10). Single-threaded time-step engine, elevator state machine with acceleration/deceleration and door times, boarding, capacity by persons and weight, full-elevator re-request rule (failed_requests.csv), output.csv writer (ASSIGN/PICKUP/DROPOFF), metrics (avg/max/p95 of wait, ride, total), headless CLI. Until feature 004 exists, use a simple built-in FCFS dispatcher behind the Dispatcher interface (configure, assign). Feature 005 (GUI) is built by my partner in parallel, so the spec must define a stable public API for the GUI: step(dt), an immutable snapshot (time, each elevator's position, direction, door state, passengers inside, waiting passengers per floor, live metrics), add a manual request, reset with a different elevator list. Use the existing assignment_3.model package. Commit and push the spec."

**Assignment items**: **8** (complete simulation of a building with elevators and time-based requests, testing
the allocation method; shared engine for the GUI) and **10** (simulator output in the request-list format plus
an allocation and a line per stop, with the elevator ID). It also supports item 9 (post-run invariants) and
item 12 (metrics for comparing algorithms). Track A ("the world").

## Context

Feature 001 provides the immutable building model, loading and validation of `config.json` and
`runtime_config.json`, the contract messages (`Request`, `Response`, `ElevatorState`), the semantic rules,
`Passenger`/`Stop`, and keyed per-passenger randomness (boarding time, weight). This feature adds the thing that
*runs*: simulated time, elevators that move, open their doors and carry passengers, and the files and figures
that come out of a run.

Three consumers depend on it:

- **The experimenter** runs it headless from the command line on thousands of requests (items 8, 12).
- **Feature 004 (dispatchers, Track B)** plugs allocation algorithms into it through the Dispatcher interface.
  Until 004 exists, a simple built-in FCFS dispatcher stands in.
- **Feature 005 (GUI, built in parallel by the partner)** drives it step by step and draws what it sees. This
  spec therefore fixes a stable public engine interface that the GUI can be written against before the engine
  is finished.

## Clarifications

### Session 2026-12-06

- Q: In what order does a car serve the stops of the passengers assigned to it? → A: A collective sweep with
  direction-aware boarding: the car keeps its direction while it has stops ahead, then reverses. A passenger boards
  only when the car will leave their floor in their direction, or is idle there (FR-006).
- Q: How does the built-in FCFS dispatcher decide which elevator becomes free first? → A: The time the car
  would finish its current planned stops: travel by the motion model plus door open and close times at each stop,
  without boarding times. An idle car is free now; ties go to the elevator listed first in `config.json` (FR-011).
- Q: What do the ids of manual requests added from the GUI look like? → A: `M1`, `M2`, … in creation order,
  restarting at `M1` on reset; a request file that already uses an id of the form `M<n>` is rejected at load
  (FR-019, FR-028).
- Q: What happens when the GUI adds a manual request after the run has finished? → A: It is allowed; the run
  becomes unfinished again until that passenger is delivered. Advancing a finished run is allowed and only moves
  time forward. Output files contain everything up to the moment they are written (FR-026–FR-028).
- Q: What format and name does the metrics file have? → A: `metrics.json`, one JSON object with a fixed key order:
  counts, end time, `wait`/`ride`/`total` each with `avg`, `max`, `p95` (2 decimals, `null` when nobody was
  delivered), the dispatcher name, the seed and the traffic profile name (FR-021).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a headless simulation and get output.csv (Priority: P1)

An experimenter has a valid `config.json`, a `requests.csv` and (optionally) a `runtime_config.json`. They run one
command. The engine simulates every request, from the call until the passenger leaves the car at their
destination. It writes `output.csv` with exactly three rows per served request (ASSIGN, PICKUP, DROPOFF), each
naming the elevator.

**Why this priority**: this is the core of items 8 and 10. Without it there is no simulator, no metrics and nothing
for the GUI to show. On its own, it is already a working simulator.

**Independent Test**: run the command on a small hand-written building and request list whose timings can be
worked out by hand. Compare `output.csv` with a golden file.

**Acceptance Scenarios**:

1. **Given** one elevator idle at floor 0 with closed doors and one request at t=3.10 from floor 0 to 7,
   **When** the run completes, **Then**:
   - `output.csv` has the exact header `request_id,time_s,src,dst,elevator_id,event,floor` and three rows for
     the request.
   - ASSIGN is at 3.10 on floor 0.
   - PICKUP is at 3.10 + door opening time on floor 0.
   - DROPOFF is at the moment the doors finish opening at floor 7. That moment follows from the door, boarding,
     acceleration, top-speed and deceleration figures of that elevator.
2. **Given** a trip too short for the car to reach top speed, **When** it is simulated, **Then** the car accelerates
   to the midpoint and decelerates for the rest (no cruise phase), and the arrival time matches that profile.
3. **Given** a building whose elevators serve different floors, **When** a request is made, **Then** it is only ever
   served by an elevator that stops at both its source and destination floors.
4. **Given** a request list with an invalid row (a floor no elevator serves, `src == dst`, a malformed number),
   **When** the run starts, **Then** it stops before simulating. It reports every invalid row with its line number
   and reason, and writes no output.
5. **Given** a car moving up past floors it does not stop at, **When** its position is observed, **Then** it
   passes through them without stopping, and its reported floor changes one floor at a time (no jumps).

---

### User Story 2 - Capacity limits and the full-elevator re-request (Priority: P1)

Elevators have two limits: number of persons and total weight. A passenger whose assigned car arrives full cannot
board. That passenger calls again with a new request id (`R17-2`, then `R17-3`, …) and is reassigned. Their
waiting time still counts from the original call. The failed attempt disappears from `output.csv` and is
recorded in `failed_requests.csv`, together with the reason and the new request id.

**Why this priority**: the capacity limits are a hard constraint of the optimization problem (item 2). The
re-request rule is part of the agreed output format, and capacity enforcement is a mandatory test (constitution V).

**Independent Test**: give a one-person elevator two passengers at the same floor. Check the second passenger's
re-request chain in both files.

**Acceptance Scenarios**:

1. **Given** an elevator already holding `max_persons` passengers, **When** it opens its doors at a floor where
   another assigned passenger waits, **Then**:
   - that passenger does not board;
   - `failed_requests.csv` gets a row with reason `FULL_PERSONS`, the fail time and the new id `<original>-2`;
   - the passenger immediately calls again with that id;
   - the original id does not appear in `output.csv`.
2. **Given** an elevator with room for more persons but not for the waiting passenger's weight, **When** the doors
   open, **Then** the passenger does not board and the reason is `FULL_WEIGHT`.
3. **Given** a passenger who fails twice, **When** the run completes, **Then**:
   - `failed_requests.csv` has two rows, `R17 → R17-2` and `R17-2 → R17-3`;
   - `output.csv` has three rows only for `R17-3`;
   - that passenger's wait and total time are measured from R17's original call time.
4. **Given** any completed run, **When** every car's load is inspected at every moment, **Then** neither limit is
   ever exceeded.
5. **Given** a re-request, **When** its boarding time and weight are looked up, **Then** they are the same values
   as the original request's (they are keyed on the original request id).

---

### User Story 3 - Metrics for comparing dispatchers (Priority: P2)

After a run, the experimenter sees the average, maximum and 95th percentile of wait time, ride time and total
time over all delivered passengers, plus counts:
- requests;
- delivered passengers;
- failed boarding attempts.

The same figures are saved to a file so that runs can be compared and plotted (item 12).

**Why this priority**: the metrics are how dispatchers are judged (the objective function of item 2) and how item 12
is concluded. They need a working run first (US1, US2).

**Independent Test**: compute the figures independently from `output.csv` and `failed_requests.csv`, and compare
them with the reported ones.

**Acceptance Scenarios**:

1. **Given** a completed run, **When** the metrics are reported, **Then** for each passenger:
   - wait = PICKUP − original call time;
   - ride = DROPOFF − PICKUP;
   - total = DROPOFF − original call time.
   The average, maximum and 95th percentile of each are shown.
2. **Given** the same run, **When** someone recomputes the figures from the two output files alone, **Then** they
   get the same numbers, within the rounding of the files.
3. **Given** a run in which some passengers needed re-requests, **When** the metrics are computed, **Then** each
   passenger is counted once, under their original call time.

---

### User Story 4 - Drive the engine from the GUI (Priority: P2)

The partner's GUI (feature 005) shows the building live:
- smooth car motion;
- waiting passengers per floor;
- passengers inside each car;
- a live average wait.

The user can pause or change the speed, add a passenger by hand, and add or remove elevators and restart. The
GUI never simulates anything itself. It asks the engine to advance by a time interval and reads an immutable
snapshot of the current state.

**Why this priority**: item 8 requires a GUI, and the GUI is built in parallel, so the interface must be fixed early
and must not change under the partner. It comes after US1 because it exposes the same engine.

**Independent Test**: drive the engine through its public interface only (advance, snapshot, manual request,
reset). Check the snapshots against the headless run of the same inputs.

**Acceptance Scenarios**:

1. **Given** a loaded engine at time 0, **When** the GUI advances it by an interval, **Then** simulated time
   increases by exactly that interval. Every event due in that interval has happened.
2. **Given** any moment, **When** the GUI takes a snapshot, **Then** it contains:
   - the simulated time;
   - for each elevator, in configuration order: id, exact (fractional) position in floors, direction (up, down or
     none), door state (closed, opening, open or closing), passengers inside and current load;
   - the passengers waiting on each floor;
   - live metrics.
   Changing anything in the snapshot, or advancing the engine further, never alters a snapshot already taken.
3. **Given** a running engine, **When** the GUI adds a manual request from floor 3 to floor 9, **Then** it gets the
   next manual id (`M1` for the first one, then `M2`, …), which cannot clash with file ids. The request is
   assigned at the current simulated time and appears in later snapshots and in `output.csv` like any other.
4. **Given** a manual request that breaks the request rules (same floor, or no elevator serving both floors),
   **When** the GUI submits it, **Then** it is refused with the reason, and the engine state does not change.
5. **Given** a running engine, **When** the GUI resets it with a configuration that has a different list of
   elevators, **Then**:
   - time returns to 0;
   - all passengers and outputs of the previous run are discarded;
   - the dispatcher is reconfigured;
   - the new elevators start at their initial floors with closed doors.
   A configuration that fails validation is refused, and the engine keeps its previous state.
6. **Given** the same inputs, **When** the engine is advanced by the GUI in small, uneven steps and also run headless
   to completion, **Then** the final `output.csv` files are byte-identical.

---

### User Story 5 - Reproducible runs (Priority: P2)

Running the same configuration, request list and runtime settings twice gives byte-identical output files, on
the same or another machine. The result also does not depend on how the run is advanced (one go, or many steps
of any size). That is what makes golden-file tests, fair algorithm comparison (item 12) and ESP32 parity
(feature 004 / item 11) possible.

**Why this priority**: it is a constitution requirement (Principle II) and the basis of every later comparison. It
is listed separately so that it is tested explicitly, not assumed.

**Independent Test**: run the same inputs twice and with several step sizes, then compare the files byte for byte.

**Acceptance Scenarios**:

1. **Given** identical inputs, **When** the headless run is repeated, **Then** `output.csv`, `failed_requests.csv`
   and the metrics file are byte-identical.
2. **Given** identical inputs, **When** the run is advanced in steps of 0.05 s, 0.5 s and 5 s, **Then** all output
   files are byte-identical to the one-go run.
3. **Given** several events at the same instant (two requests at the same time, two cars arriving together), **When**
   they are processed, **Then** they follow one fixed, documented order. Elevators go in configuration order and
   requests in file order; nothing depends on chance or on the order of internal collections.

---

### Edge Cases

- **Request at the car's floor:** a request arrives while its assigned car is idle at the request's source
  floor. The doors open, and PICKUP is logged when they are fully open.
- **Doors already open:** a request arrives while its assigned car is already stopped at the source with doors
  open and will leave in the passenger's direction (or is idle). The passenger joins without the doors reopening,
  and PICKUP is logged at the call time. If the doors are already closing, or the car leaves the other way, the
  car serves the passenger later.
- **Simultaneous events:** several passengers board and alight at the same stop. Everyone alights first, then
  passengers board one by one in call order (original call time, then request id). Each takes their own
  boarding time.
- **Partial boarding:** a car has room for some, but not all, waiting passengers assigned to it. Those who fit
  board in call order; the rest each get their own re-request.
- **Fit check:** the capacity check uses the load after everyone has alighted, before anyone boards.
- **Both limits:** a passenger would break both limits. The reason is `FULL_PERSONS`, the persons limit being
  checked first.
- **Too heavy for any car:** a passenger heavier than an elevator's whole weight limit could never board it. The
  dispatcher must not choose that elevator, and the request is rejected at load time if no eligible elevator can
  ever carry them. Weights come from the runtime weight distribution, clamped to its maximum, so this only
  happens with a misconfigured weight maximum.
- **Bad dispatcher answer:** a dispatcher returns an elevator that does not exist or does not serve both floors
  (rule 8). The run stops with an error naming the request and the answer. The engine never silently reassigns.
- **No requests:** the run ends at time 0 with header-only output files and empty metrics, shown as "no data", not
  zero (`null` in `metrics.json`).
- **Requests after the last arrival:** the run continues until every passenger is delivered, not until the last
  call time.
- **Zero door times:** a car whose door times are 0 opens and closes instantly; events still happen in the documented
  order.
- **Snapshot during a move:** a snapshot taken while a car is moving between floors shows a fractional position.
  The reported floor (for `ElevatorState`) is the last floor passed.
- **Manual request after the end:** the GUI adds a manual request after every passenger has been delivered. It
  is accepted like any other; the run is unfinished again until that passenger is delivered. Advancing a finished
  run only moves simulated time forward; nothing else happens.
- **Reset while advancing:** a reset requested while the GUI is advancing takes effect between two advances, never
  in the middle of one.

## Requirements *(mandatory)*

### Functional Requirements

**Simulation core (item 8)**

- **FR-001**: The engine MUST simulate a building loaded through feature 001 (validated `config.json` and
  `runtime_config.json`). It MUST use feature 001's model types, its rules 6 and 8, and its keyed boarding-time
  and weight values. It MUST NOT re-implement them.
- **FR-002**: The engine MUST run in a single thread and advance simulated time in steps chosen by its caller.
  Every event MUST take place at its exact time, even if that falls inside a step. Event times, and therefore all
  outputs, MUST NOT depend on the step sizes used.
- **FR-003**: Each elevator MUST move with the contract's motion model:
  - constant acceleration up to its top speed;
  - constant speed;
  - constant deceleration, equal to the acceleration, to a stop exactly at a floor it serves.
  Short trips that cannot reach top speed MUST accelerate, then decelerate, with no cruise.
- **FR-004**: Each elevator MUST follow a state machine with at least these states:
  - idle;
  - moving (accelerating, cruising, decelerating);
  - doors opening (`door_open_s`);
  - doors open while passengers alight and board;
  - doors closing (`door_close_s`).
  The car MUST NOT move unless its doors are closed.
- **FR-005**: An elevator MUST stop only at floors it serves. It MUST pass other floors without stopping. Its
  last-passed floor MUST change by exactly one floor at a time.
- **FR-006**: A car MUST serve its stops (pickups and drop-offs of the passengers assigned to it) as a
  **collective sweep**. It keeps going in its current direction while it has stops ahead in that direction, then
  reverses; an idle car starts toward its nearest stop (on a tie, the stop of the passenger assigned first). A waiting passenger boards only when the car will leave
  their floor in the passenger's direction, or when the car is idle there. Otherwise the car does not pick them
  up on that pass and serves them when it comes back in their direction. A car that is already moving MUST take a
  newly added stop ahead of it on the way only if it can still stop there with its normal deceleration.
- **FR-007**: At a stop, the doors MUST open fully. Then every passenger whose destination is this floor alights,
  then the waiting passengers assigned to this car who may board on this pass (FR-006) board one at a time, in
  call order. Each passenger takes their
  keyed boarding time to alight and the same time to board. Then the doors close.
- **FR-008**: Before each request is handed to the dispatcher, the engine MUST send it the current `ElevatorState`
  of every elevator, in configuration order. The states MUST always include `persons` and `load_kg`, and the
  queue MUST list the car's planned stops in serving order.
- **FR-009**: The engine MUST call the dispatcher's `configure` with the run's configuration before the first
  request, and again on every reset. It MUST check each answer with rule 8. On an invalid answer it MUST stop
  with an error that names the request and the answer.
- **FR-010**: The engine MUST work with any dispatcher that implements the Dispatcher interface
  (`configure`, `assign`) and MUST NOT depend on which one it is.
- **FR-011**: Until feature 004 delivers the real dispatchers, the engine MUST come with a simple built-in FCFS
  dispatcher behind the same interface. It picks the elevator expected to become free first, among those that stop
  at both floors and have room; ties go to the elevator listed first in `config.json`. "Free" is the time the car
  would finish its current planned stops: travel between them with the FR-003 motion model, plus `door_open_s` and
  `door_close_s` at each stop; boarding times are not counted, and an idle car is free now. It MUST be selectable
  by name and clearly marked as temporary.

**Capacity and re-requests**

- **FR-012**: A passenger MUST board only if, after everyone alighting at that stop has left, the car stays within
  both `max_persons` and `max_weight_kg`. Weight is the passenger's keyed weight.
- **FR-013**: A passenger who cannot board MUST be recorded as a failed attempt at the moment the doors are fully
  open. The reason is `FULL_PERSONS` if the persons limit is the one broken (checked first), else `FULL_WEIGHT`.
  The passenger MUST immediately call again from the same floor to the same destination with the next id
  (`<original>-2`, `<original>-3`, …). The new call is assigned at that moment.
- **FR-014**: A failed attempt MUST NOT appear in `output.csv`. It MUST be written to `failed_requests.csv` with the
  exact header `request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id`. `time_s` is the failed
  attempt's own call time.
- **FR-015**: A re-request MUST keep the original passenger's identity for keyed values (boarding time, weight) and
  for metrics (measured from the original call time).

**Output (item 10)**

- **FR-016**: The engine MUST write `output.csv` with the exact header
  `request_id,time_s,src,dst,elevator_id,event,floor`, in UTF-8, with `,` separators and `.` decimals.
- **FR-017**: For every served request (including a re-request that was finally served) there MUST be exactly three
  rows:
  - ASSIGN, at the request's call time, on the source floor;
  - PICKUP, when the doors were fully open at the source (or at the call time, if the doors were already open), on
    the source floor;
  - DROPOFF, when the doors were fully open at the destination, on the destination floor.
- **FR-018**: Rows MUST be grouped per request (ASSIGN, PICKUP, DROPOFF) and the requests ordered by ASSIGN time,
  then request id. Numbers MUST be written in one fixed format, so that identical runs give byte-identical files.
- **FR-019**: The engine MUST read `requests.csv` in the contract format: exact header `request_id,time_s,src,dst`,
  sorted by `time_s`, then `request_id`. It MUST check every row (format, duplicate ids, sort order, rule 6), and
  report every problem with its line number before simulating anything. An id of the form `M<n>` (`M` followed by
  digits) MUST be rejected, because that form is reserved for manual requests (FR-028).

**Metrics (items 8, 12)**

- **FR-020**: For each delivered passenger, the engine MUST compute:
  - wait = PICKUP − original call time;
  - ride = DROPOFF − PICKUP;
  - total = DROPOFF − original call time.
- **FR-021**: After a run, the engine MUST report the average, maximum and 95th percentile (nearest-rank method) of
  wait, ride and total over delivered passengers. It MUST also report:
  - the number of requests in the input;
  - delivered passengers;
  - failed boarding attempts;
  - simulated end time.
  It MUST write the same figures to `metrics.json`: one JSON object with a fixed key order, holding the counts,
  the simulated end time, `wait`, `ride` and `total` each with `avg`, `max` and `p95`, the dispatcher name, the
  seed and the traffic profile name (`traffic.profile` from the runtime settings). Times use 2 decimals; a figure
  with no delivered passenger is `null`.
- **FR-022**: Live metrics MUST be available at any moment of a run:
  - average wait over passengers picked up so far;
  - average total over passengers delivered so far;
  - number of passengers waiting, riding and delivered.

**Headless command line (item 8)**

- **FR-023**: A single command MUST run a full simulation without a GUI. It takes the paths of `config.json`,
  `requests.csv` and, optionally, `runtime_config.json`, plus an output folder. It writes `output.csv`,
  `failed_requests.csv` and `metrics.json` into that folder, then prints the metrics summary.
- **FR-024**: The dispatcher used MUST be the one named in `runtime_config.json`. A name whose implementation does
  not exist yet MUST fail with a clear message listing the available ones.
- **FR-025**: The command MUST exit with a non-zero status and a readable message when:
  - an input is invalid;
  - a dispatcher answer breaks rule 8;
  - an output cannot be written.
  It MUST NOT leave partial output files behind.

**Engine interface for the GUI (item 8; shared with feature 005)**

- **FR-026**: The engine MUST offer a documented public interface with exactly these operations:
  - load a run (configuration, requests, runtime settings, dispatcher);
  - advance by a time interval greater than 0;
  - take a snapshot;
  - add a manual request (source and destination floors);
  - reset with a new configuration, including a different list of elevators;
  - run to completion;
  - write the output files.
- **FR-027**: A snapshot MUST be immutable and self-contained. It MUST contain:
  - the simulated time;
  - per elevator, in configuration order: id, fractional position in floors, last-passed floor, direction
    (up, down, none), door state (closed, opening, open, closing), passengers inside (request id, source,
    destination) and current persons and load;
  - per floor: the waiting passengers (request id, destination, assigned elevator);
  - the live metrics;
  - whether the run is finished: the request list is used up and every passenger so far has been delivered.
    This is the current state, not a permanent one (FR-028).
  Taking a snapshot MUST NOT change the engine state.
- **FR-028**: A manual request MUST get the id `M1`, `M2`, … in creation order; the counter restarts at `M1` on
  every reset. These ids cannot clash with ids from the request file (FR-019). Its re-requests use the usual
  suffix (`M3-2`). It MUST be checked with rule 6, then assigned at the current simulated time. If refused,
  the reason MUST be returned and nothing changes. A manual request is accepted after the run has finished too;
  the run is then unfinished until that passenger is delivered. Advancing a finished run MUST be allowed and only
  moves simulated time forward. Written output files contain everything up to the moment they are written.
- **FR-029**: A reset MUST validate the new configuration (feature 001), then:
  - discard all run state;
  - return time to 0;
  - put every elevator at its initial floor with closed doors;
  - reconfigure the dispatcher;
  - restart from the beginning of the request list.
  An invalid configuration MUST be refused, and the previous state kept.
- **FR-030**: The public engine interface is a shared interface between this feature and feature 005 (the GUI,
  built in parallel by the partner). It MUST be documented in the feature's contracts, and MUST change only through
  a pull request approved by both partners.

**Determinism (constitution II)**

- **FR-031**: Simultaneous events MUST be processed in one fixed, documented order. Elevators MUST be handled in
  configuration order and requests in file order (then manual requests in creation order). The result MUST NOT
  depend on chance, wall-clock time, or the iteration order of unordered collections.
- **FR-032**: The same configuration, request list, runtime settings and manual-request sequence (at the same
  simulated times) MUST give byte-identical output files, whatever the step sizes.

### Key Entities

- **Engine run**: one simulation from time 0 to completion. It holds the building, the request source, the
  dispatcher, simulated time, all cars and passengers, and the recorded events. It is created by loading or reset.
- **Car (elevator in motion)**: the live state of one configured elevator:
  - position, velocity and direction;
  - motion phase and door state;
  - planned stops in serving order;
  - passengers inside;
  - current persons and load.
  It reports itself as an `ElevatorState`.
- **Passenger in the run**: one person from the original call until delivery. They keep their original request id
  and call time across re-requests, and have a keyed weight and boarding time. Their state is waiting, riding or
  delivered.
- **Event record**: an ASSIGN, PICKUP or DROPOFF for a request id, with time, floor and elevator. A failed attempt
  record has its reason, fail time and new request id.
- **Snapshot**: an immutable picture of the run at one moment, as defined in FR-027.
- **Metrics summary**: the counts and the average, maximum and 95th percentile of wait, ride and total, final or
  live.
- **Dispatcher**: the allocation strategy behind the `configure` / `assign` interface. The engine only sees the
  interface.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Two runs of the same inputs, and runs advanced in steps of 0.05 s, 0.5 s, 5 s and in one go, give
  byte-identical `output.csv`, `failed_requests.csv` and metrics files. This is checked on at least three traffic
  patterns: morning rush, evening rush and mixed.
- **SC-002**: After every test run, these post-run checks pass with no exception:
  - every passenger is delivered to their destination;
  - every served request has exactly three rows;
  - no car ever exceeds either capacity limit;
  - no car's floor ever jumps by more than one floor;
  - every DROPOFF is later than its original call.
- **SC-003**: For single trips worked out by hand (short trips without cruise, long trips with cruise, and doors
  with and without delays), the logged times match the hand calculation to within 0.01 s.
- **SC-004**: A headless run of 10,000 requests in a 20-floor building with 4 elevators completes in under 60
  seconds on the development machine.
- **SC-005**: Advancing the engine by one GUI frame and taking a snapshot takes under 10 ms for a building of 30
  floors, 8 elevators and 300 passengers in the system. This leaves room for at least 30 updates per second.
- **SC-006**: Metrics recomputed independently from `output.csv` and `failed_requests.csv` equal the engine's
  reported metrics to within the rounding of the files.
- **SC-007**: The partner can build the GUI against the documented engine interface without reading engine
  internals. Every interface operation has a documented input, output and failure, and a test that exercises it.
- **SC-008**: Every invalid input (bad request row, invalid configuration on reset, refused manual request,
  dispatcher answer that breaks rule 8) is rejected with a message that names the offending item. None of them
  leaves the engine in a partly changed state.

## Assumptions

- Feature 001 is merged, or this branch is based on it. All model types, validation and keyed randomness come
  from `assignment_3.model`, unchanged. Anything this feature needs from the model that is missing is raised as a
  question, not added silently.
- The Dispatcher interface (`configure`, then `assign(request, elevator_states) → Response`) is the one fixed in
  constitution Principle IV. Feature 004 (Track B) owns the real dispatchers. If the interface's code location is
  not yet agreed, the plan raises it as an open question for both partners. The built-in FCFS dispatcher is a
  stand-in to be retired or replaced when 004 lands.
- The request generator (item 7) is a separate feature. This feature reads any valid `requests.csv`; tests use
  small hand-written files.
- PICKUP and DROPOFF times are the moments the doors are fully open, as defined in contract section 12. Boarding and
  alighting take time after that moment, so they delay the car's departure but not the logged times.
- A failed boarding attempt is recorded at the moment the doors are fully open at the source, and the re-request is
  made and assigned at that same moment. In `output.csv` the re-request's ASSIGN row carries its own call time
  (the fail time). Metrics still use the original call time, which is linked through `failed_requests.csv`.
- Times in the output files are written with two decimals, as in the contract's example. Metrics are computed from
  the exact internal times, so recomputing from the files can differ by at most the rounding (SC-006).
- The 95th percentile uses the nearest-rank method: the value at position ⌈0.95·n⌉ in ascending order.
- Output files go to the folder given on the command line. When none is given, they go to `data/`, matching the
  `data/failed_requests.csv` location in CLAUDE.md.
- `metrics.json` is a small project-owned summary for item 12. It is not part of the class contract.
- The GUI calls the engine from its own single thread (tkinter's event loop), so the engine needs no locking. Pause
  and speed are the GUI's business: it simply calls advance with larger or smaller intervals, or not at all.
- A request list is finite. A run ends when the request list is exhausted and every passenger has been delivered.
- Out of scope:
  - the real dispatchers (FCFS, SCAN, CostInsertion, Remote), which are feature 004;
  - the request generator;
  - the GUI itself, which is feature 005;
  - ESP32 communication;
  - Phase 2 (keycard floors).
