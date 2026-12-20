# Feature Specification: Request Generator

**Feature Branch**: `002-request-generator`

**Created**: 2026-12-10

**Status**: Draft

**Input**: User description: "Feature 002-request-generator (item 7). Generate requests.csv from config.json and
runtime_config.json (use its traffic section and load_runtime_config from assignment_3.model), deterministic by seed
via SimulationRandom.stream. Profiles up_peak, down_peak, lunch, inter_floor with Poisson arrivals; only src/dst
pairs that at least one elevator serves (Building.eligible_elevators); ids R1, R2, ... (never M<n>, reserved for
manual requests); exact requests.csv format from CLAUDE.md and CONTRACT.md §11; CLI entry point
(python -m assignment_3.generator). My partner needs real requests.csv files for full runs in feature 004, so keep
the scope tight."

**Assignment items**: 7 (time-based request list and its auto-generator that takes the simulation JSON as input).
The generator is a Track B component (constitution, "Tracks").

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Generate a request file for a simulation run (Priority: P1)

A person preparing an experiment has a building description (`config.json`: seed and building) and run settings
(`runtime_config.json`: traffic profile, mean arrival rate, run length). They run one command and get a
`requests.csv` that the simulator accepts as is: every row is a valid call that at least one elevator can serve,
the rows are in the contract's order, and the file has the contract's exact format.

**Why this priority**: the simulator (feature 003) and the dispatcher comparison (feature 004) need real request
files for full runs. Without this story nothing downstream can run a realistic scenario.

**Independent Test**: run the command on the contract's example configuration with a runtime file, then check the
output file against the contract format (§11) and the request rules (§13 rule 6), and feed it to the simulator.

**Acceptance Scenarios**:

1. **Given** a valid `config.json` and a valid `runtime_config.json`, **When** the user runs the generator command,
   **Then** a `requests.csv` is written whose first line is exactly `request_id,time_s,src,dst`, every following row
   has an id `R1`, `R2`, … in order, a time in `[0, duration_s)`, and floors `src ≠ dst` that at least one elevator
   stops at both.
2. **Given** the same two input files, **When** the user runs the command twice, **Then** the two output files are
   byte-identical.
3. **Given** a generated file, **When** it is given to the simulator (feature 003) with the same `config.json`,
   **Then** the simulator accepts it without any request problem.
4. **Given** no runtime file, **When** the user runs the command with only `config.json`, **Then** the committed
   runtime defaults are used (`up_peak`, 0.2 requests/s, 3600 s).

---

### User Story 2 - Choose a traffic pattern (Priority: P1)

The person compares dispatchers under different daily patterns. They set `traffic.profile` to `up_peak` (morning:
people arrive at the lobby and go up), `down_peak` (evening: people go down to the lobby), `lunch` (mixed: both
directions through the lobby) or `inter_floor` (trips between any floors), and the file reflects that pattern.

**Why this priority**: item 7 and the approved design (spec-source §1) name these four profiles; the comparison in
item 12 is only meaningful if the patterns really differ.

**Independent Test**: generate a large file for each profile on a building with a lobby and count the share of
trips from the lobby, to the lobby, and between other floors.

**Acceptance Scenarios**:

1. **Given** profile `up_peak` and a building whose lobby is served, **When** a file of at least 2000 requests is
   generated, **Then** the share of trips that start at the lobby is within 3 percentage points of 85%.
2. **Given** profile `down_peak`, **When** the same is done, **Then** the share of trips that end at the lobby is
   within 3 percentage points of 85%.
3. **Given** profile `lunch`, **When** the same is done, **Then** trips from the lobby and trips to the lobby are
   each within 3 percentage points of 45%.
4. **Given** profile `inter_floor` and a building with at most 30 servable (src, dst) pairs, **When** a file of at
   least 2000 requests is generated, **Then** every servable pair appears and no pair's share is more than twice
   its uniform share (uniform choice over servable pairs).

---

### User Story 3 - Arrivals follow the configured rate (Priority: P2)

The person sets `arrival_rate_per_s` and `duration_s`. Calls arrive at random, independent moments (a Poisson
process), so the number of calls over the run is close to `rate × duration` and the gaps between calls vary as in a
real building.

**Why this priority**: the load level is what makes a dispatcher comparison interesting, but a wrong distribution
still produces usable files, so this is after the format and the patterns.

**Independent Test**: generate files with several seeds and check the mean count and the gap distribution.

**Acceptance Scenarios**:

1. **Given** rate 0.2/s and duration 3600 s, **When** files are generated for 50 different seeds, **Then** the
   average number of requests is within 3% of 720.
2. **Given** any generated file, **When** its times are read in order, **Then** they are strictly increasing and
   each has exactly two decimal places.

---

### Edge Cases

- **No elevator serves the lobby** (for example only express cars that skip it), or the profile's preferred kind of
  trip has no servable pair: the generator falls back to the other kinds of trip for that call (FR-008), so the
  file is still valid; it never writes a pair that no elevator serves.
- **The building has no servable pair at all** (for example every elevator serves a single floor): the command
  fails with a clear message and writes nothing (FR-009).
- **The building has no lobby in its metadata**: the lobby is floor 0 when it is a building floor, otherwise the
  lowest building floor (FR-007).
- **Very low load** (`rate × duration` small): the file may contain only the header line; the command still
  succeeds and reports 0 requests.
- **Huge load** (expected count above 1,000,000 requests): the command refuses before generating, with a message
  naming the expected count and the limit; nothing is written (FR-014).
- **Two calls round to the same hundredth of a second**: the later call moves to the next hundredth so times stay
  strictly increasing (FR-005); a call that would then reach `duration_s` is dropped and generation stops.
- **Invalid input files** (bad JSON, contract violations, the 8 semantic rules, unknown runtime keys): the command
  reports every problem the existing loaders report, exits with a failure code and writes nothing.
- **Output folder missing, or an older file exists**: the folder is created when missing; an older file is replaced
  only when the new file is complete (no half-written file is ever left) (FR-013).
- **Passenger weights** are not part of `requests.csv`; a generated file can still be rejected by the simulator if
  some passenger's keyed weight exceeds every car that serves their trip. That is the simulator's check
  (feature 003), not the generator's.

## Requirements *(mandatory)*

### Functional Requirements

**Inputs**

- **FR-001**: The generator MUST read the seed and building from `config.json` using the existing project loader
  (contract validation and the 8 semantic rules), and the traffic section from `runtime_config.json` using the
  existing runtime loader (defaults for missing keys). It MUST NOT require any new key in either file (the contract
  is frozen; the runtime layout is shared).
- **FR-002**: When no runtime file is given, the committed runtime defaults MUST be used.

**Determinism**

- **FR-003**: All randomness MUST come from one named sequential sub-stream of the run's seeded random source (a
  fixed stream name), never from a global or time-based source. The same `config.json` and the same traffic section
  MUST give a byte-identical file on every run and every machine (constitution II). Settings outside the traffic
  section (weights, dispatcher, ESP32, GUI) MUST NOT change the file.

**Arrival times**

- **FR-004**: Call times MUST follow a homogeneous Poisson process with the configured mean rate: gaps between
  consecutive calls are independent exponential draws with mean `1 / arrival_rate_per_s`, starting from time 0.
  Calls are generated while the time is below `duration_s`; no call has `time_s ≥ duration_s`.
- **FR-005**: Each time MUST be written with exactly two decimal places (as in the contract example), and times MUST
  be strictly increasing down the file. A time that rounds to the previous call's time or lower MUST be raised to
  the previous time + 0.01; if that reaches `duration_s`, the call is dropped and generation stops.

**Trips**

- **FR-006**: Every row MUST have `src ≠ dst` and at least one elevator that stops at both floors (contract §13
  rule 6). A pair no elevator serves is never written.
- **FR-007**: The lobby MUST be the building metadata's `lobby_floor` when given; otherwise floor 0 when it is a
  building floor; otherwise the lowest building floor.
- **FR-008**: For `up_peak`, `down_peak` and `lunch`, each call MUST first pick a kind of trip with the profile's
  fixed shares, then pick a servable pair of that kind uniformly at random. For `inter_floor`, each call picks a
  servable pair uniformly among all of them (lobby included, no kinds).

  | Profile | From the lobby (lobby → other floor) | To the lobby (other floor → lobby) | Between other floors |
  |---|---|---|---|
  | `up_peak` | 85% | 5% | 10% |
  | `down_peak` | 5% | 85% | 10% |
  | `lunch` | 45% | 45% | 10% |

  When the chosen kind has no servable pair in this building, the choice MUST be made among the kinds that have
  one, with their shares renormalized. The shares are fixed by this spec, not configurable.
- **FR-009**: When the building has no servable pair at all, the command MUST fail with a clear message and write
  nothing.

**Output**

- **FR-010**: The file MUST match CONTRACT.md §11 and CLAUDE.md exactly: UTF-8 without a byte-order mark, comma
  separator, `.` decimal point, header `request_id,time_s,src,dst`, one row per call, LF line endings, a final line
  ending, floors as plain integers (negative floors with a leading `-`).
- **FR-011**: Ids MUST be `R1`, `R2`, `R3`, … in time order with no gaps. The generator MUST never write an id of the
  form `M<n>` (reserved for manual requests from the GUI) or `<id>-<k>` (reserved for re-requests).
- **FR-012**: Rows MUST be sorted by `time_s` ascending; because times are strictly increasing (FR-005) there are no
  ties, so ordering never has to compare ids as text.
- **FR-013**: The output file MUST be written all-or-nothing: on any failure no partial file is left and an existing
  file at the target path is unchanged.
- **FR-014**: The generator MUST refuse, before generating, a run whose expected count `arrival_rate_per_s ×
  duration_s` is above 1,000,000, with a message naming both numbers.

**Command and reuse**

- **FR-015**: A command `python -m assignment_3.generator` MUST take the configuration path (required), the runtime
  path (optional) and the output path (optional, default `data/requests.csv`), write the file, and print one summary
  line with the number of requests, the profile and the output path.
- **FR-016**: The command MUST exit with 0 on success, 1 on any input, generation or write failure (`error: …` lines
  on the error stream, nothing written), and 2 on bad command-line usage.
- **FR-017**: The same generation MUST be callable from other code (the simulator's tests, feature 004's experiment
  runs) and return the requests as the project's existing request type, without writing a file.

### Key Entities

- **Traffic settings**: profile, mean arrival rate (requests per second), run length (seconds). Taken from
  `runtime_config.json`'s `traffic` section; already defined by feature 001.
- **Generated request**: one call `(request_id, time_s, src, dst)`, the contract's `Request`, with id `R<n>`.
- **Trip kind**: from the lobby, to the lobby, or between other floors; each profile fixes the share of each kind.
- **Lobby**: the floor most trips start or end at, from the building metadata or the rule in FR-007.
- **Request file**: `requests.csv`, the generator's output and the simulator's input (contract §11).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of generated files for the contract example and for every test building pass the simulator's
  request checks with no problem reported.
- **SC-002**: Generating the same inputs twice gives byte-identical files in 100% of runs, and changing only
  settings outside the traffic section changes nothing.
- **SC-003**: For each lobby profile, the trip-kind shares in a 2000-request file are within 3 percentage points of
  the table in FR-008 (on a building where every kind is servable).
- **SC-004**: Over 50 seeds with rate 0.2/s and 3600 s, the average request count is within 3% of 720.
- **SC-005**: A one-hour file at the default rate (about 720 requests) is generated in under 2 seconds on the
  development laptop.
- **SC-006**: Every invalid input listed in the edge cases ends with exit code 1, a message naming the problem, and
  no file written or changed.

## Assumptions

- **Tight scope** (user, 2026-12-10): one constant rate and one constant mix of trips for the whole run; no
  time-varying rate, no per-floor population weights, no group arrivals, no new settings. These can come later as a
  separate feature, with both partners' approval for any new runtime key.
- The trip-kind shares in FR-008 are this spec's choice (the approved design names the four profiles but not their
  shares); they are fixed and documented here so the report (item 12) can quote them.
- "Uniform over servable pairs" means every `(src, dst)` pair of the chosen kind that at least one elevator serves
  has the same chance; pairs served by more elevators are not favored.
- The default output folder `data/` matches the simulator's default; the generator does not run the simulator.
- Rates above 100 requests/s cannot be written as strictly increasing two-decimal times; FR-005 then spaces calls
  0.01 s apart, so the effective rate is at most 100/s. Real elevator loads are far below this (default 0.2/s).
- Two decimal places are enough: at the default rate two calls fall within the same hundredth of a second about
  once per 500 calls, and FR-005 keeps them strictly ordered.
- Per-passenger weight and boarding time stay keyed on the request id in the simulator (constitution II); the
  generator does not draw them.
- Dependencies: feature 001 (`assignment_3.model`: the configuration and runtime loaders, the building's
  eligible-elevator lookup, the seeded random source, the `Request` type), already merged into `main`. The
  generator does not depend on features 003 or 004; feature 003's simulator reads its files.
