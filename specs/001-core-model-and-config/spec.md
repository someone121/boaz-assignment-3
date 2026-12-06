# Feature Specification: Core Domain Model and Configuration

**Feature Branch**: `001-core-model-and-config`

**Created**: 2026-12-03

**Status**: Draft

**Assignment items**: 2 (optimization problem definition), 4 (low-level design: main classes),
6 (simulation parameters in the agreed JSON format)

**Input**: User description: "Feature 001-core-model-and-config (assignment items 2, 4, 6). Domain model
(Building, Floors, Elevator, Request, Passenger, Stop, ElevatorState, Response), loading config.json and
runtime_config.json, schema validation against the contract and the 8 semantic rules, seeded RNG utilities
(boarding time, passenger weight). Include the optimization problem definition from docs/spec-source.md
section 2 as a requirement-level description. No simulation loop yet."

## Problem Definition *(assignment item 2)*

This feature is the base for every later feature, so it records the optimization problem the whole
system solves. Later features (dispatchers, simulator, metrics) MUST stay consistent with it.

- **Input**:
  - A building with a set of floors (a contiguous range that may include negative basement floors, or an
    explicit list) and M elevators. Each elevator has the subset of floors it stops at, a starting floor,
    capacity limits (maximum persons AND maximum passenger weight in kg), maximum speed (floors/s),
    acceleration (floors/s², deceleration equal to acceleration), door opening and closing times, and a
    per-passenger boarding time (random, Normal(mean, std) truncated at a minimum).
  - A stream of requests `Request(request_id, time_s, src, dst)`: at second `time_s` one passenger at
    floor `src` asks to travel to floor `dst` (destination dispatch).
- **Decision variable**: for each request, at the moment it arrives, choose exactly one of the M elevators.
- **Objective**: minimize the sum (equivalently, the mean) of total service time over all passengers,
  where, per the class contract, wait = PICKUP − ASSIGN, ride = DROPOFF − PICKUP and
  **total = DROPOFF − ASSIGN**. For a passenger who had to re-request because an elevator arrived full,
  time is measured from the ORIGINAL request's `time_s`.
- **Constraints**:
  1. The assigned elevator stops at both `src` and `dst`.
  2. At every moment, each elevator respects both `max_persons` and `max_weight_kg`.
  3. Motion follows continuous physics: constant acceleration up to maximum speed, cruise, constant
     deceleration of the same magnitude; door times and boarding times are respected.
  4. A passenger is picked up at `src` and dropped off at `dst`.
  5. Decisions are online: an assignment uses only information available at the request's time and is final.
- **Theoretical note**: the problem is a variant of the Dial-a-Ride Problem, which is NP-hard; this
  justifies heuristic allocation methods (FCFS, SCAN, Cost-Based Insertion) compared empirically.

## Clarifications

### Session 2026-12-03

- Q: How should each passenger's boarding time be drawn — from one shared seeded sequence in event order, or derived from the seed plus the passenger's identity? → A: Derived from (seed, original request id) only: one standard-normal value per passenger, independent of order and of which elevator serves them; the serving elevator's mean/std/min are applied to it, and the same value is used for boarding and alighting.
- Q: When "lowest elevator id" is used for tie-breaks and ordering, how are ids compared? → A: By position in `config.json`: the elevator listed first counts as "lowest"; ids are never compared as text or numbers.
- Q: What distribution should passenger weights be drawn from, and with what default values? → A: Normal(mean, std) clamped to [min, max]; defaults mean 75 kg, std 15 kg, min 40 kg, max 150 kg.
- Q: Should `runtime_config.json` be optional with built-in defaults, or must every run supply a complete file? → A: Keys may be omitted; defaults come from a committed, documented default runtime file (not from values hidden in code), and the fully resolved values actually used are recorded with each run's outputs.

## User Scenarios & Testing *(mandatory)*

The "users" of this feature are the two development tracks (Track A: simulator/engine/GUI, Track B:
generator/dispatchers/ESP32) and the person running an experiment who supplies configuration files.

### User Story 1 - Load and validate a building configuration (Priority: P1)

An experimenter provides a `config.json` describing the seed and the building. The system loads it,
confirms it conforms exactly to the frozen class contract (structure) and to all contract rules the
structure cannot express, and produces an in-memory building model that the rest of the system uses.
An invalid file is rejected with messages that name every problem and where it is.

**Why this priority**: nothing else (generator, dispatchers, simulator, ESP32 parity) can run without a
trusted building model, and contract compliance is shared with the whole class (item 6).

**Independent Test**: load the contract's example configuration and a set of deliberately broken files;
the example loads into a model with the expected building, floors and elevators, and every broken file
is rejected with a message identifying the violated rule.

**Acceptance Scenarios**:

1. **Given** the contract's example configuration, **When** it is loaded, **Then** loading succeeds and the
   model exposes the seed, building name, building floors -2..20, and elevators E1 and E2 with their exact
   parameters (E2 stops only at 0 and 10–20).
2. **Given** a configuration containing a key not defined in the contract (at any level), **When** it is
   loaded, **Then** it is rejected and the message names the unexpected key and its location.
3. **Given** a configuration that is structurally valid but has two elevators with the same id, **When** it
   is loaded, **Then** it is rejected and the message cites contract rule 1.
4. **Given** a configuration that violates several semantic rules at once, **When** it is loaded, **Then**
   all violations are reported together, not only the first.
5. **Given** a file that is not valid JSON or does not exist, **When** it is loaded, **Then** a clear error
   says so, and no partial model is produced.

---

### User Story 2 - Shared domain model for both tracks (Priority: P1)

Both development tracks build on the same set of domain concepts — Building, Floors, Elevator, Request,
Passenger, Stop, ElevatorState and Response — with clearly defined attributes and queries (for example
"does this elevator stop at floor X?", "which elevators can serve src→dst?"). Messages exchanged with
dispatchers (ElevatorState, Request, Response) map one-to-one onto the contract's message definitions.

**Why this priority**: the model is the low-level design of item 4 and the shared interface between the
two tracks; parallel work cannot start until it is fixed.

**Independent Test**: construct model objects from the example configuration and from hand-written
messages; check floor-membership queries, eligible-elevator queries and round-tripping of messages to
and from their contract representation.

**Acceptance Scenarios**:

1. **Given** a floor set written as a range `{min: -2, max: 20}`, **When** membership of -2, 0, 20 and 21 is
   queried, **Then** the answers are yes, yes, yes, no; **Given** the list `[0, 10, 11]`, 5 is not a member.
2. **Given** the example building, **When** asking which elevators can serve a request from 0 to 15,
   **Then** the answer is E1 then E2 (configuration order); for 0 to 5, only E1. **Given** a configuration
   listing elevators in the order E10, E2, **When** both qualify, **Then** the order is E10, E2.
3. **Given** a Request, Response or ElevatorState in its contract form, **When** it is converted to a model
   object and back, **Then** the result is identical to the original and validates against the contract.
4. **Given** an ElevatorState without the optional `persons` and `load_kg` fields, **When** it is read,
   **Then** it is accepted and the optional values are reported as absent (not as zero).

---

### User Story 3 - Validate requests and responses against the building (Priority: P2)

Before a request is dispatched and after a dispatcher answers, the system checks the two per-message
contract rules: a request must have `src ≠ dst` and at least one elevator that stops at both floors
(rule 6), and a response must name an elevator that stops at both floors of its request (rule 8).

**Why this priority**: these rules protect every later feature (generator output, dispatcher output,
ESP32 replies) but are only exercised once requests flow, so they follow the configuration rules.

**Independent Test**: with the example building, check valid and invalid requests and responses directly.

**Acceptance Scenarios**:

1. **Given** the example building, **When** a request 3→3 is checked, **Then** it is rejected citing rule 6.
2. **Given** the example building, **When** a request to a floor no elevator serves (e.g. 25) is checked,
   **Then** it is rejected citing rule 6.
3. **Given** a request 0→5 and a response assigning E2, **When** the response is checked, **Then** it is
   rejected citing rule 8; assigning E1 is accepted.
4. **Given** a response naming an elevator id that does not exist, **When** it is checked, **Then** it is
   rejected.

---

### User Story 4 - Load runtime parameters (Priority: P2)

An experimenter provides a separate `runtime_config.json` holding every parameter that is not allowed in
the contract file: traffic profile, arrival rate, run duration, passenger weight distribution, dispatcher
name and its alpha weight, ESP32 host/port/timeout, and GUI defaults. The system loads and validates it,
filling anything omitted from the committed default runtime file, and can output the fully resolved
parameter set so a run is completely described by files.

**Why this priority**: required to run experiments and the ESP32 link, but every value has a sensible
default, so the system is usable before it exists.

**Independent Test**: load an empty runtime file, a complete one, and broken ones; check resulting values
and error messages.

**Acceptance Scenarios**:

1. **Given** no runtime file or an empty object, **When** runtime parameters are loaded, **Then** every
   parameter has the value from the committed default runtime file.
5. **Given** a partial runtime file, **When** the resolved parameters are written out and loaded again as a
   runtime file, **Then** the result is identical (all keys present, no defaults needed).
6. **Given** the committed default runtime file itself, **When** it is validated, **Then** it is complete
   (every key present) and valid.
2. **Given** a runtime file with an unknown key, **When** it is loaded, **Then** it is rejected naming the key.
3. **Given** a runtime file with an out-of-range value (e.g. negative arrival rate, unknown traffic
   profile, unknown dispatcher name, timeout ≤ 0), **When** it is loaded, **Then** it is rejected naming the
   field and the allowed values or range.
4. **Given** a runtime file, **When** it is loaded, **Then** the building configuration is unaffected, and
   nothing from the runtime file can ever be written into `config.json`.

---

### User Story 5 - Reproducible random values (Priority: P2)

Every random value in a run is derived from the configuration's seed. Per-passenger values are keyed on
(seed, original request id), so they are the same no matter in which order passengers are processed or
which elevator or algorithm serves them: a passenger's boarding time is Normal(mean, std) of the serving
elevator truncated at its minimum, built from that passenger's own standard-normal value, and a
passenger's weight is drawn from the runtime weight distribution.

**Why this priority**: determinism is a constitutional principle and a precondition for fair algorithm
comparison, golden files and ESP32 parity; it must be correct before the simulation loop exists.

**Independent Test**: compute boarding times and weights for many passengers twice with the same seed and
compare; repeat with a different seed; compute them in different orders and in separate runs.

**Acceptance Scenarios**:

1. **Given** the same seed and the same passenger and elevator, **When** the boarding time is computed in
   two separate runs, or before/after other passengers' values in any order, **Then** it is identical.
2. **Given** an elevator with mean 1.2, std 0.3, min 0.3, **When** boarding times are computed for 10,000
   different passengers, **Then** none is below 0.3 and the sample mean is within 0.05 s of
   E[max(min, X)] with X ~ Normal(mean, std) (values below `min` are replaced by `min`, see Assumptions).
3. **Given** std = 0, **When** boarding times are computed, **Then** every value equals the mean exactly.
4. **Given** one passenger and two elevators with different boarding parameters, **When** the boarding time
   is computed for each, **Then** both use the same underlying standard-normal value for that passenger
   (value = max(min, mean + std × z)), and a re-request "R17-2" uses the same value as "R17".
5. **Given** seed 42 and request "R17", **When** its weight is computed before or after other passengers'
   weights, in any order, in any run, **Then** the weight is the same.
6. **Given** a re-request "R17-2" for the same passenger, **When** its weight is computed, **Then** it equals
   the weight of "R17".
7. **Given** a weight distribution with a configured range, **When** weights are drawn, **Then** every value
   lies within that range.

---

### Edge Cases

- Floor range with `max < min` (building or elevator) → rejected citing rule 4 (the schema does not catch it).
- Floor range with `max == min` (a single-floor building or elevator) → accepted.
- Explicit floor list given unsorted (e.g. `[12, 0, 10]`) → accepted; the model treats it as a set and
  exposes floors in ascending order.
- Elevator floors not a subset of building floors, including partial overlap → rejected citing rule 2,
  listing the offending floors.
- `initial_floor` outside the elevator's own floors but inside the building → rejected citing rule 3.
- `boarding_time_s.min > mean` → rejected citing rule 5; `min == mean` → accepted.
- `lobby_floor` absent → accepted (rule 7 applies only when present); present but not a building floor →
  rejected citing rule 7.
- Negative or very large seed values, and negative (basement) floors everywhere floors appear → supported.
- Numbers given as integers where decimals are allowed (e.g. `"door_open_s": 2`) → accepted.
- Integer fields given as decimals (e.g. `"initial_floor": 1.5`) or booleans → rejected by the structure check.
- A file starting with a UTF-8 byte-order mark → accepted; a file with duplicate keys in one object →
  rejected as ambiguous.
- A request whose `src` or `dst` is a building floor that no elevator stops at → rejected citing rule 6.
- An ElevatorState whose `queue` is empty → valid and means the elevator is idle.

## Requirements *(mandatory)*

### Functional Requirements

**Problem definition (item 2)**

- **FR-001**: The repository MUST contain the optimization problem definition stated in "Problem
  Definition" above (input, decision variable, objective, constraints, theoretical note), and the
  metric definitions (wait, ride, total) used anywhere in the system MUST match it.

**Domain model (item 4)**

- **FR-002**: The system MUST provide the domain concepts Building, Floors, Elevator, Request, Passenger,
  Stop, ElevatorState and Response, each with typed attributes and a documented purpose.
- **FR-003**: Floors MUST support both contract forms (inclusive range and explicit list), answer
  membership queries, report their floors in ascending order, and support subset checks.
- **FR-004**: Building MUST expose its name, optional address, floors, optional metadata (building type,
  lobby floor, occupants, timezone, notes), its elevators in configuration order, lookup of an elevator by
  id, each elevator's position (index) in the configuration, and the list of elevators that stop at both
  a given `src` and `dst`, in configuration order. Configuration order is the single canonical elevator
  order: wherever the system says "lowest elevator id" (tie-breaks), it means the elevator listed first
  in `config.json`; ids are never compared as text or numbers.
- **FR-005**: Elevator MUST expose every static parameter of the contract (id, floors, initial floor,
  maximum weight, maximum persons, door open/close times, maximum speed, acceleration, boarding-time
  parameters) and answer "do you stop at floor X?".
- **FR-006**: Request, Response and ElevatorState MUST correspond one-to-one with the contract message
  definitions, convert to and from their contract form without loss, and preserve the absence of
  optional fields.
- **FR-007**: Passenger MUST represent one person travelling: the original request id, original
  `time_s`, `src`, `dst`, deterministic weight, and the current request id (which differs after a
  re-request `<original>-2`, `<original>-3`, …).
- **FR-008**: Stop MUST represent one planned stop of an elevator (floor, plus which passengers board
  and which alight there), so that later features can express an elevator's stop queue.
- **FR-009**: Model objects that describe configuration (Building, Floors, Elevator) MUST NOT change after
  loading.

**Configuration loading and validation (item 6)**

- **FR-010**: The system MUST load `config.json` and validate it against the frozen contract schema,
  rejecting any key not defined in the contract at any nesting level.
- **FR-011**: The system MUST enforce all 8 semantic rules of contract section 13, each identified by its
  rule number in error messages:
  1. elevator ids are unique;
  2. each elevator's floors are a subset of the building's floors;
  3. each elevator's `initial_floor` is one of its floors;
  4. in every floor range, `max ≥ min`;
  5. in every boarding-time definition, `min ≤ mean`;
  6. every request has `src ≠ dst` and at least one elevator stops at both;
  7. `lobby_floor`, when present, is a building floor;
  8. every response's elevator stops at both `src` and `dst` of its request.
- **FR-012**: Rules 1–5 and 7 MUST be checked when `config.json` is loaded; rules 6 and 8 MUST be
  available as checks of an individual request or response against a loaded building.
- **FR-013**: Structural (schema) validation MUST run before semantic validation; if structure is
  invalid, semantic checks are not attempted.
- **FR-014**: Every validation failure MUST report all detected violations at once, each with its
  location in the file (path to the offending value) and a human-readable reason; a failed load MUST
  NOT yield a partial model.
- **FR-015**: The system MUST also be able to validate any single contract message (ElevatorState,
  Request, Response, requests.csv row, output.csv row) against its contract definition.
- **FR-016**: The system MUST never write, add, or rename keys in `config.json` and MUST NOT modify the
  contract schema file.

**Runtime configuration (item 6)**

- **FR-017**: The system MUST load an optional `runtime_config.json` containing: traffic profile (one of
  `up_peak`, `down_peak`, `lunch`, `inter_floor`), arrival rate (requests per second, > 0), run duration
  (seconds, > 0), passenger weight distribution (mean, std, min, max in kg), dispatcher name (one of
  `FCFS`, `SCAN`, `CostInsertion`, `Remote`) and alpha (≥ 0), ESP32 host, port (1–65535) and timeout in
  milliseconds (> 0), fallback dispatcher name for the remote case, and GUI defaults (initial simulation
  speed factor, > 0).
- **FR-018**: Every runtime parameter MUST have a default defined in a single committed default runtime
  file (not in code), used when the key or the whole user file is absent. The default file itself MUST be
  complete and valid. The system MUST be able to produce the fully resolved runtime parameters in the
  same file format, so later features can record them alongside each run's outputs.
- **FR-019**: Runtime configuration MUST reject unknown keys and out-of-range or wrongly typed values,
  naming the field and the allowed values or range; the weight distribution MUST satisfy
  `0 < min ≤ mean ≤ max` and `std ≥ 0`.
- **FR-020**: The runtime configuration structure MUST be documented in the repository, since it is a
  shared interface between the two tracks.

**Seeded randomness**

- **FR-021**: All randomness MUST originate from the configuration's `seed` through one explicitly passed
  seeded source; no hidden or global random source may be used. Per-passenger values (boarding time,
  weight) MUST be derived from (seed, original request id) and MUST NOT depend on the order in which
  values are requested.
- **FR-022**: Each passenger MUST have one standard-normal value z derived from (seed, original request
  id), independent of the serving elevator. The boarding time with elevator parameters (mean, std, min)
  MUST be max(min, mean + std × z); std = 0 MUST yield exactly `mean`. The same value MUST be used for
  that passenger's boarding and alighting.
- **FR-023**: Passenger weight MUST be a pure function of (seed, original request id, weight
  distribution): independent of draw order, of other passengers, and stable across runs, processes and
  machines. Re-requests (`<original>-k`) MUST yield the weight of the original request. The weight's
  standard-normal value MUST be statistically independent of the passenger's boarding-time value.
- **FR-024**: Passenger weight MUST be min(max, max(min, mean + std × w)), where w is the passenger's
  weight standard-normal value, i.e. Normal(mean, std) clamped to `[min, max]`. Defaults: mean 75 kg,
  std 15 kg, min 40 kg, max 150 kg.

**Scope**

- **FR-025**: This feature MUST NOT include a simulation loop, elevator motion, dispatching algorithms,
  request generation, CSV reading/writing, GUI or ESP32 communication.

### Key Entities

- **SimulationConfig**: the root of `config.json`: a seed and a building. Nothing else.
- **Floors**: a set of integer floors, written as an inclusive range or an explicit list; negative = basement.
- **Building**: name, optional address and metadata, its floors, and one or more elevators.
- **BuildingMetadata**: optional hints: building type, lobby floor, occupants, timezone, notes.
- **Elevator**: static definition of one car: id, floors served, initial floor, capacity (persons and kg),
  door times, speed, acceleration, boarding-time distribution.
- **Request**: one passenger call `(request_id, time_s, src, dst)`.
- **Passenger**: the person behind a request: original id and time, src, dst, deterministic weight,
  current request id (changes on re-request).
- **Stop**: one planned halt of an elevator at a floor, with the passengers boarding and alighting there.
- **ElevatorState**: dynamic report of one elevator at a moment: id, time, current (last passed) floor,
  ordered stop queue (empty = idle), optional persons count and load in kg.
- **Response**: a dispatcher's final answer `(request_id, elevator_id)`.
- **RuntimeConfig**: all non-contract parameters (traffic, duration, weight distribution, dispatcher,
  ESP32 link, GUI defaults).
- **Seeded random source**: the single origin of all random values in a run; per-passenger values are
  derived from (seed, original request id) so they do not depend on order.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The contract's example configuration loads successfully, and 100% of a catalogue of invalid
  configurations (at least one per semantic rule 1–5 and 7, plus unknown-key cases at every nesting
  level) is rejected with the correct rule or key identified.
- **SC-002**: Each of the 8 contract semantic rules has at least one test that triggers it and one that
  shows a compliant case is accepted, all passing.
- **SC-003**: For 10,000 passengers, two runs with the same seed, and runs that request the values in
  different orders, produce identical boarding times and weights (0 differences); two different seeds
  produce different values.
- **SC-004**: Over 10,000 boarding-time draws, 0 values fall below `min`; over 10,000 weight draws,
  0 values fall outside `[min, max]`.
- **SC-005**: Every contract message type round-trips (contract form → model → contract form) with 0
  differences for a test set covering optional fields present and absent.
- **SC-006**: A configuration with 100 elevators and 200 floors loads and validates in under 1 second.
- **SC-007**: A developer from either track can answer, from the repository documentation alone, what
  every runtime parameter means, its range and its default.

## Assumptions

- The optimization problem definition lives in this spec (and is mirrored in the design docs later);
  item 2 is satisfied by this section plus FR-001.
- Exact default values for the runtime parameters other than the weight distribution (FR-024) are fixed
  in planning and documented (FR-018, FR-020).
- A re-requesting passenger is the same person, so weight is keyed on the original request id (the part
  before the `-k` suffix).
- `runtime_config.json` is optional; when absent, the committed default runtime file applies. Its keys use
  snake_case to match the contract style, and unknown keys are rejected for the same reason the contract
  rejects them. Writing the resolved values next to each run's outputs is done by the later
  simulator/output feature; this feature only provides the resolved parameter set.
- Configuration files are UTF-8; a leading byte-order mark is tolerated; duplicate JSON keys are rejected
  as ambiguous.
- Elevator order is the order in `config.json`, for display and for every selection or tie-break. Since the
  ESP32 receives the same SimulationConfig, both sides see the same order. Reordering elevators in the
  file may legitimately change tie-break outcomes.
- "Truncated at `min`" (boarding time) means a drawn value below `min` is replaced by `min` (the value is
  not redrawn); statistically this is censoring, and the resulting mean is E[max(min, X)].
- Model objects belong to Track A's `model` layer. Files marked **[S]** in `contracts/python-api.md`
  (everything except `passenger.py`, including `runtime_config.py` and `rng.py`) are shared foundation
  that both tracks may edit in this feature; after merge, any change to them requires approval from both
  partners (constitution, Governance).
- Reading `requests.csv` and writing `output.csv` / `failed_requests.csv` belong to later features; this
  feature only validates individual rows.
