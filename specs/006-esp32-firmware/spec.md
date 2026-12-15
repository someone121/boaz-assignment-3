# Feature Specification: ESP32 Dispatch Firmware

**Feature Branch**: `006-esp32-firmware`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "ESP32 firmware for remote elevator dispatch (assignment item 11, Track B). Short name: esp32-firmware. Target hardware: the team's board is an ESP32-S3 (QFN56, rev v0.2, 4MB embedded flash, 2MB PSRAM, native USB-Serial/JTAG; PlatformIO board lolin_s3_mini). Stack is fixed by the constitution: PlatformIO, Arduino framework, C++, ArduinoJson v7, WiFi TCP, one JSON object per line. Code lives in firmware/esp32/. What it must do: act as the TCP server side of the protocol already defined in specs/004-dispatchers/contracts/esp32-wire.md [...]. Algorithms: the same three dispatchers as Python feature 004 (FCFS, SCAN, CostInsertion with alpha) [...] Must pass every vector in parity/vectors/ [...] Robustness: invalid JSON or a message that breaks the contract must not crash the device or desync the model [...] Wi-Fi network credentials must never be committed to git [...] Verification: the parity vectors must be replayable both on the host (native unit tests, so CI can run them without hardware) and against the real board over TCP [...]. Out of scope: changing the frozen contract schema, changing Python dispatcher behaviour, multiple simultaneous clients."

**Assignment items**:
- **11** (the ESP32 controller: it receives the contract messages over Wi-Fi, runs the allocation method in C++ and answers; parity with the simulator proves it is the same method);
- **5** (the same allocation method, CostInsertion, with FCFS and SCAN as baselines, now running on the microcontroller);
- **9** (testing strategy: host-side parity replay and an end-to-end hardware parity run);
- **12** (the comparison runs can use the device through `RemoteDispatcher`; the experiments themselves are out of scope).

Track B ("the brain and hardware").

## Context

Feature 004 built everything on the PC side of item 11: the three dispatchers in Python, `RemoteDispatcher` (the TCP client with a timeout and a local fallback), the wire protocol ([esp32-wire.md](../004-dispatchers/contracts/esp32-wire.md)) and 15 golden parity vectors with the C++ porting rules ([parity-vectors.md](../004-dispatchers/contracts/parity-vectors.md)). The only missing piece is the device side: `firmware/esp32/` is empty.

This feature delivers that device: a program for the team's board that a simulator run can use, through `RemoteDispatcher`, in place of a local dispatcher, giving the same assignments.

What this feature does not change:
- the frozen contract (`contracts/`), `config.json` or its schema;
- the Python dispatchers, `RemoteDispatcher`, the wire protocol and the parity vectors (all feature 004). If the device side shows that one of them must change, work stops and the question goes to both partners (shared interface, constitution Governance);
- Track A code (model, engine, GUI).

**Hardware**: the board is an ESP32-S3 (dual core, 240 MHz, Wi-Fi, 4 MB embedded flash, 2 MB PSRAM, native USB). Like the original ESP32, its hardware floating point is single precision only, so doubles run in software; parity-vectors.md rule 7 applies unchanged.

## Clarifications

### Session 2026-12-15

- Q: How is the algorithm chosen on the device? → A: At run time, from the USB serial console, with one firmware for all three algorithms; the choice persists across reboots and applies from the next `SimulationConfig` (FR-009).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Same answers as Python, proven without the board (Priority: P1)

A developer changes the device's allocation code and, without any hardware, replays every golden parity vector against it on the PC. Every request gets the same elevator as in the vector. The CI runs the same replay on every push.

**Why this priority**: parity is the core of item 11. The allocation logic is the hard and risky part; proving it on the host first makes every later step (network, board) a transport problem only. It also lets the CI guard the firmware without a board.

**Independent Test**: run the host replay of the device's allocation core over `parity/vectors/`; it reports, per file, the number of requests and of mismatches, and passes only with zero mismatches in all 15 files.

**Acceptance Scenarios**:

1. **Given** the 11 strict vector files, **When** the host replay runs them, **Then** every `Response` matches exactly (request id and elevator id).
2. **Given** the 4 real vector files (example building, shortest decimal text such as `0.8`), **When** the host replay runs them, **Then** every `Response` matches exactly, which proves numbers are read as the same doubles as Python.
3. **Given** `costins_a1_edge`, **When** it is replayed, **Then** the elevator pushed past 64 remembered passengers gives the vector's answer for `CAPX`, and the 40- and 63-byte request ids are echoed whole.
4. **Given** a deliberately wrong algorithm (for example SCAN ties broken by id text), **When** the replay runs, **Then** it fails and names the file, the request id, the expected and actual elevator, and the vector's `near_tie` flag for that request.

---

### User Story 2 - A simulation run dispatched by the real board (Priority: P1)

The operator powers the board, connects the PC to it over Wi-Fi, sets the dispatcher to `Remote` in `runtime_config.json` and runs the simulator. Every request is answered by the board within the timeout, and the run's `output.csv` is byte-identical to the same run with the local dispatcher of the same algorithm.

**Why this priority**: this is item 11 as the assignment states it: the microcontroller makes the allocation decisions in a real run. Together with User Story 1 it is the minimum to demonstrate.

**Independent Test**: run the example building and its requests once with the local CostInsertion and once through the board; compare the two `output.csv` files byte for byte and read `RemoteDispatcher`'s statistics (remote answers, fallbacks by reason, latency).

**Acceptance Scenarios**:

1. **Given** the board running and reachable, **When** a full example run goes through `RemoteDispatcher`, **Then** zero requests fall back (no timeout, malformed or rule-8 reason) and `output.csv` is byte-identical to the local run.
2. **Given** a run in progress, **When** the simulator resets (a new `SimulationConfig` on the same connection), **Then** the board's model starts over and the next answers match a fresh local run.
3. **Given** a run has ended and the client disconnects, **When** a new run connects, **Then** the board accepts it and answers it from a clean model, without being restarted.

---

### User Story 3 - Choose the algorithm on the device (Priority: P2)

The operator chooses which algorithm the board runs (FCFS, SCAN or CostInsertion, and alpha for CostInsertion) to match the local dispatcher used for comparison, then repeats User Story 2 with each of the three.

**Why this priority**: parity must hold for all three algorithms, and item 12's comparison may run each through the device. The wire protocol does not carry the algorithm (esp32-wire.md), so the choice must be made on the device.

**Independent Test**: set the board to each algorithm in turn from the USB serial console (no reflash) and run the hardware parity check against the matching local dispatcher; the board's start-up report states which algorithm and alpha it is using.

**Acceptance Scenarios**:

1. **Given** the board set to SCAN, **When** the hardware parity run uses local SCAN as the reference, **Then** the outputs are byte-identical.
2. **Given** the board set to CostInsertion with alpha 0, **When** the `costins_a0_alpha_design` stream is sent over TCP, **Then** the designed request gets the alpha-0 answer.
3. **Given** the board starts, **When** the operator reads its USB serial log, **Then** it shows the algorithm, alpha, network name, its IP address and port.
4. **Given** the board set to SCAN from the console, **When** it is power-cycled, **Then** it starts again with SCAN.
5. **Given** a run in progress with CostInsertion, **When** the operator switches to FCFS on the console, **Then** the rest of that run is still answered by CostInsertion and FCFS applies from the next `SimulationConfig`.
---

### User Story 4 - Bad input never breaks the board (Priority: P2)

A malformed line, a message that breaks the contract, a request id longer than 63 bytes, or a dropped connection never crashes or hangs the board, and the board recovers by itself at the next valid `SimulationConfig` or full group of states plus `Request`.

**Why this priority**: `RemoteDispatcher` already falls back when the board misbehaves, but a crashed or desynchronized board would turn a single bad line into a run where every request falls back. The board must recover by itself.

**Independent Test**: send a scripted sequence of bad lines mixed with valid streams (on the host core and over TCP) and check that every valid `Request` after a recovery point still gets the vector's answer, and that the board stays up.

**Acceptance Scenarios**:

1. **Given** a line that is not valid JSON, **When** it arrives, **Then** the board drops it, logs the reason on the serial log, sends nothing, and keeps the connection.
2. **Given** a `Request` whose `request_id` is longer than 63 bytes, **When** it arrives, **Then** the board sends no answer (so the client times out and falls back, per parity-vectors.md rule 9) and the next request is handled normally.
3. **Given** a `Request` before any `SimulationConfig`, **When** it arrives, **Then** the board sends no answer and logs "not configured".
4. **Given** the client disconnects in the middle of a run, **When** it reconnects, **Then** the board accepts the new connection; the old model is not used until the next `SimulationConfig`.

---

### Edge Cases

- A `SimulationConfig` that is valid JSON but breaks the contract (missing field, wrong type, an elevator with no floors): the board stays unconfigured (it answers no request until the next valid `SimulationConfig`) and logs why.
- An `ElevatorState` for an unknown elevator id, a missing elevator, or a duplicate before a `Request`: the board sends no answer for that request (as the Python dispatcher rejects it, 004 FR-006) and logs it; the following request starts a new collection of states.
- Every elevator that stops at both floors is full: the board applies the same all-full fallback as Python (004 FR-003), and the vectors' "all-full" scenarios check it.
- A `Request` with `src == dst`: FCFS and SCAN answer it, as in Python; CostInsertion gives no answer, because Python's CostInsertion refuses it (its stop planning rejects a waiting passenger going nowhere).
- **Side effects before a refusal**: CostInsertion updates its remembered passengers from the states (delivered, riding or waiting, the `persons` cap) before it can refuse a request. A refused request has therefore still updated the book, exactly as in Python; only an answered passenger is added.
- No elevator stops at both floors: contract rule 6 forbids such a request, and the Python dispatchers raise an error on it; if it arrives anyway, the board sends no answer and logs it.
- **Divergence after a fallback**: whenever `RemoteDispatcher`'s local fallback answers instead of the board (timeout, late, malformed or rule-8 reply, or an id over 63 bytes), the fallback decides alone, and the board's CostInsertion passenger book may then differ from the fallback's until the next `SimulationConfig`. Parity is therefore guaranteed only for streams with zero fallbacks (SC-003). The board MUST NOT remember a passenger whose `Request` it did not answer.
- A client vanishes without closing the connection (for example a Wi-Fi drop): an idle connection is not timed out, but a new connection replaces the half-open one, so the single-client listener never stays blocked.
- A line split across several TCP packets, or several lines in one packet, or `\r\n` endings: lines are reassembled and split on `\n` exactly.
- A line longer than the receive buffer: it is dropped whole (up to the next `\n`) and logged, never processed in part. If it falls inside a group of states, the whole group is invalid and the following `Request` gets no answer, so a missing state is never mistaken for a complete group.
- A second client connects while one is active: the new connection replaces the old one (see the half-open case below); the new client must send a `SimulationConfig` before it gets answers.
- Wi-Fi drops and comes back: the board returns to listening without a reset; the client's run has already fallen back (feature 004 behaviour).
- The largest building the contract allows within the board's memory: the board refuses, with a log line, a configuration larger than its fixed limits instead of crashing (the limits are documented).

## Requirements *(mandatory)*

### Functional Requirements

**Protocol (server side of esp32-wire.md)**

- **FR-001**: The device MUST listen for one TCP client at a time on a fixed port (default 5000, matching `runtime_config.json` `esp32.port`) and read UTF-8 text split into lines on `\n`, accepting `\r\n`.
- **FR-002**: The device MUST tell messages apart by key exactly as esp32-wire.md does: `building` → `SimulationConfig`, `queue` → `ElevatorState`, `src` → `Request`, checked in that order (so a line holding several of these keys is classified by the first one found). Any other line is dropped and logged.
- **FR-003**: On a `SimulationConfig`, the device MUST (re)initialize its whole model from it and send nothing. A later `SimulationConfig` on the same connection is a full reset. A `SimulationConfig` that is invalid or over the limits (FR-015) discards the previous model and leaves the device unconfigured, so it never answers from a stale model.
- **FR-004**: The device MUST collect the `ElevatorState` lines that precede each `Request` (the client re-sends every state before every request, so an `ElevatorState` after a `Request` starts a new collection) and, on the `Request`, send exactly one line, and never answer a request after a newer one has arrived: a compact contract `Response` `{"request_id":...,"elevator_id":...}` followed by `\n`, with the request id echoed byte for byte. It MUST NOT send any other key or any line that is not a `Response` (no `score_gap`, no envelope, no greeting).
- **FR-005**: The device MUST NOT answer a `Request` when it is not configured, when the states before it are not exactly one per configured elevator (states are matched by `elevator_id`, never by position or order, as in 004 FR-006; an unknown, duplicate or missing id means no answer; but an `ElevatorState` whose id is already collected **starts a new group** when the current group is already complete or already invalid, so the group after a lost or broken `Request` is still answered), or when its `request_id` is longer than 63 bytes. In each case it sends nothing and logs the reason (the client then falls back on timeout).

**Allocation (same method as Python)**

- **FR-006**: The device MUST implement FCFS, SCAN and CostInsertion with the same rules, internal model, operation order and tie-breaks as the Python dispatchers of feature 004, following every rule of "C++ requirements for the firmware feature" in parity-vectors.md (doubles only, correctly rounded number parsing, `std::sqrt`, no fused multiply-add or fast-math, config-order tie-breaks, ids never compared as text, the fixed 64-per-elevator passenger book, the 63-byte id limit).
- **FR-007**: The device MUST only choose an elevator that stops at both `src` and `dst`, and among those prefer the ones with room under both `max_persons` and `max_weight_kg` (constitution IV). When every eligible elevator is full, it MUST apply feature 004's all-full fallback (004 FR-003: choose among all eligible elevators), exactly as Python does. As in 004 FR-003, a missing `persons` or `load_kg` counts as room.
- **FR-008**: The allocation core MUST be separable from the network and board code, so that the same core source is compiled both for the board and for a host test that replays the parity vectors without hardware.
- **FR-009**: The algorithm (FCFS, SCAN, CostInsertion) and CostInsertion's alpha MUST be chosen on the device, never over the wire. One firmware build contains all three. The operator changes them at run time with short text commands over the USB serial console (for example, to choose SCAN or set alpha to 0), without reflashing. The choice is kept across reboots. A change takes effect at the next `SimulationConfig`, never in the middle of a run, so a run is always answered by one algorithm. The console also has a command that shows the current settings. An invalid command or value is rejected with a message and changes nothing. The default after a first flash is CostInsertion with alpha 1, matching `runtime_config.default.json`.
- **FR-010**: On start-up and on every change of algorithm, the device MUST report on its USB serial log the algorithm, alpha, network mode and name, IP address and port.

**Network and configuration**

- **FR-011**: By default the device MUST start its own Wi-Fi access point and listen at `192.168.4.1:5000`, matching the defaults in `runtime_config.json`, so it works with no router and no stored credentials. It MAY instead join an existing network (station mode) when credentials are provided locally.
- **FR-012**: Wi-Fi names and passwords (the access-point password and any station credentials) MUST come from a local file that is excluded from git; the repository holds only an example file with placeholder values. A build with no local file still works, using the access-point default with a documented placeholder password.
- **FR-013**: When the client disconnects or the network drops, the device MUST return to listening by itself and accept the next client, without a reboot.

**Robustness and limits**

- **FR-014**: No input line, however malformed or long, may crash, hang or reboot the device, or make it process a partial line. A line that is too long is dropped whole. A bad line never changes the model.
- **FR-015**: All memory for the model (elevators, floors, passenger book) MUST be reserved once per `SimulationConfig` within documented fixed limits (maximum elevators, maximum floors), never per request. A configuration over the limits is refused with a log line and leaves the device unconfigured.
- **FR-016**: The device MUST answer every `Request` in under the default `timeout_ms` (200 ms), as SC-004 states, for the example building and for the soak streams, measured as `RemoteDispatcher` measures latency: from the start of sending the states to the receipt of the `Response` line (esp32-wire.md "Timing").

**Verification**

- **FR-017**: A host replay test MUST run all 15 files of `parity/vectors/` through the allocation core, following the replay rule of parity-vectors.md, and fail on any mismatch, reporting file, request id, expected and actual elevator and the `near_tie` flag. The CI of FR-019 MUST run it on every push.
- **FR-018**: A hardware parity check MUST be documented and runnable from the PC (Windows PowerShell): it sends every vector file to the board over TCP and compares the answers, and it runs one full simulation of the example through `RemoteDispatcher`, comparing `output.csv` byte for byte with the local run and reporting `RemoteDispatcher`'s fallback counts and latency (minimum, average, maximum).
- **FR-019**: The project CI MUST run the host replay (FR-017) and build the board firmware with the strict floating-point flags (`-ffp-contract=off`, no fast-math); a build or host-replay failure fails the CI. The CI workflow `.github/workflows/ci.yml` was added on branch `005-gui` (PR #4) and already builds the firmware once `firmware/esp32/platformio.ini` exists; this feature adds the host replay to it. If that workflow is not yet on this branch's base when implementation starts, this feature brings it in.

### Key Entities

- **Device configuration**: the algorithm, alpha, Wi-Fi mode, network name and password, and the TCP port. Set on the device, never sent on the wire; secrets kept out of git.
- **Elevator model**: the device's copy of each configured elevator (served floors, capacities, motion and door parameters from `SimulationConfig`) plus its last reported state (floor, direction, queue, persons, load) and, for CostInsertion, its book of remembered passengers (at most 64).
- **Message line**: one contract message (`SimulationConfig`, `ElevatorState`, `Request`, `Response`) as one compact JSON line.
- **Parity vector**: a committed recorded stream with the expected `Response` for every request (feature 004); the device must reproduce every answer.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 15 of 15 parity vector files replay with zero mismatches on the host, on every CI run.
- **SC-002**: The same 15 files sent to the real board over Wi-Fi give zero mismatches and zero missing answers.
- **SC-003**: A full example simulation dispatched by the board gives an `output.csv` byte-identical to the local run, with zero fallbacks, for each of the three algorithms.
- **SC-004**: The board answers every request of the example run and of the soak streams in under 200 ms (the default timeout), as measured by `RemoteDispatcher`'s latency statistic, and the parity check reports the minimum, average and maximum.
- **SC-005**: A sequence of at least 100 malformed or out-of-contract lines mixed into a valid stream leaves the board running, and after each bad line, the next valid `SimulationConfig` or full group of states plus `Request` is answered correctly.
- **SC-006**: The board can be set up from a clean checkout on the Windows development PC (build, flash, connect, run the hardware parity check) by following one documented procedure, with no credentials in the repository.

## Assumptions

- The board is the team's ESP32-S3 (4 MB flash, 2 MB PSRAM). Other ESP32 boards are not targeted, but nothing in the allocation core depends on the S3.
- The access point is the default network mode because it matches the existing `runtime_config.json` defaults (`192.168.4.1:5000`) and needs no router; station mode is a convenience.
- One client at a time is enough: the simulator opens one connection per configured run (esp32-wire.md).
- The fixed model limits (elevators, floors) are chosen in planning to cover the contract example and the parity buildings with margin; a building beyond them is rare for this assignment and is refused cleanly.
- The default `timeout_ms` of 200 ms stays as it is; if measurements show the board needs more on the soak streams, raising it in `runtime_config.json` is a Track B runtime setting, not a contract change.
- Software double arithmetic on the S3 is IEEE-754 correctly rounded (parity-vectors.md rule 7); the host replay and the hardware parity check confirm it.
- No change is needed in feature 004's Python code or vectors. If one is found, it is raised as a shared-interface question before any change.
