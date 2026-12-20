---

description: "Task list for feature 006-esp32-firmware"
---

# Tasks: ESP32 Dispatch Firmware

**Input**: Design documents from `/specs/006-esp32-firmware/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/device-server.md](contracts/device-server.md), [contracts/console.md](contracts/console.md),
[contracts/parity-tool.md](contracts/parity-tool.md), [quickstart.md](quickstart.md); feature 004's
[esp32-wire.md](../004-dispatchers/contracts/esp32-wire.md) and [parity-vectors.md](../004-dispatchers/contracts/parity-vectors.md).

**Assignment items**: 11, 5, 9, 12 (Track B). Every task cites its items as `(items …)` (constitution VI).

**Tests**: REQUIRED (constitution V, Test-First). Every task that adds production code is one test-first unit, driven
with the ECC `tdd-guide` agent:
1. **Red**: write the tests listed in the task, run them, and confirm they fail for the expected reason.
2. **Green**: the minimal implementation that passes them.
3. **Refactor**: tidy up while staying green.

**Board glue exception** (plan.md Complexity Tracking): every decision the board layer makes lives in a host-tested library, written test-first:
- `lib/board_logic`: whether to replace or keep a client, which Wi-Fi settings to use and when to fall back, how saved settings are encoded;
- `lib/wire` and `lib/console`.

Only the Arduino calls in `firmware/esp32/src/` (WiFi, WiFiServer, Preferences, USB serial) have no host test. For them, the check is the board build (`pio run -e esp32s3`) plus the quickstart step named in the task, recorded in `docs/pr-006-notes.md`. A glue file that grows a decision (an `if` on data rather than a call) moves that decision into `lib/board_logic` first, with a test.

**Commands** (PowerShell, from the repository root; `pio` = `"$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"`):
- host tests: `pio test -d firmware/esp32 -e native` (needs a 64-bit gcc or WSL, quickstart §0);
- board build: `pio run -d firmware/esp32 -e esp32s3`;
- Python: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`.

**Definition of done for every task**:
- Host tests green, the board build green, and the Python suite green when Python files changed.
- ruff clean for Python files.
- An ECC review pass: `cpp-reviewer` for C++, `python-reviewer` for Python.
- The checkbox is ticked here.
- A short conventional commit (`feat:` / `test:` / `chore:` / `docs:` / `ci:`), checked by `commit-reviewer`.

Push the branch at the end of every phase.

**Hard limits for every task**:
- No file in `contracts/`, `src/assignment_3/` (any package), `parity/vectors/`, `parity/inputs/` or `specs/004-dispatchers/` changes. The board follows Python, never the other way round. If a task seems to need such a change, stop and ask the user (shared interface, constitution Governance).
- The C++ follows research R4's step order and parity-vectors.md "C++ requirements" rules 1–9 everywhere.
- No `float`, no `sqrtf`, no fast-math, no exceptions or RTTI, and no heap allocation per line or per request.
- No secret is ever committed. `firmware/esp32/include/secrets.h` stays git-ignored.

**Organization**: grouped by user story (spec.md US1–US4), so each story can be implemented and tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: US1–US4 of spec.md.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: a PlatformIO project that builds for the board and runs host tests, with strict floating point, and CI.

- [x] T001 Create the PlatformIO project in `firmware/esp32/` (items 11, 9). It replaces `firmware/esp32/.gitkeep`.
  - **`platformio.ini`**, with the flags of research R3 and R9:
    - `[env]`: `build_flags = -std=gnu++17 -ffp-contract=off -fno-fast-math -O2 -DARDUINOJSON_USE_DOUBLE=1`; `build_unflags = -std=gnu++11 -std=gnu++14 -std=gnu++2a -std=gnu++2b`; `lib_deps = bblanchon/ArduinoJson@^7`.
    - `[env:esp32s3]`: `platform = espressif32`, `board = lolin_s3_mini`, `framework = arduino`, `monitor_speed = 115200`.
    - `[env:native]`: `platform = native`, extra `-msse2 -mfpmath=sse -DUNITY_INCLUDE_DOUBLE`, its own `lib_deps = bblanchon/ArduinoJson@^7`, `build_src_filter = -<*>`.
  - **Other files**:
    - `include/secrets.example.h`: placeholders `AP_SSID "elevator-dispatch"`, `AP_PASSWORD "change-me-please"`, commented `STA_SSID` and `STA_PASSWORD`.
    - a minimal `src/main.cpp` that prints `[dispatch] boot` over USB serial;
    - one smoke test, `test/test_smoke/test_main.cpp`, with a single Unity assertion.
  - **Done when**:
    - `pio run -e esp32s3` and `pio test -e native` both succeed;
    - `git check-ignore firmware/esp32/include/secrets.h` confirms that file is ignored.
- [x] T002 CI for the firmware (items 9, 11).
  - If `.github/workflows/ci.yml` is not on this branch, bring it unchanged from `005-gui` with `git checkout 005-gui -- .github/workflows/ci.yml`.
  - Change the `firmware` job's build to `pio run -d firmware/esp32 -e esp32s3`.
  - Add a job `firmware-native` that runs `pio test -d firmware/esp32 -e native` on `ubuntu-latest` (spec FR-017, FR-019).
  - Record the shared-file edit in `docs/pr-006-notes.md`, which this task creates with a "Shared-file edits" section.
  - **Done when**: both jobs are green on a push of the branch.
- [x] T003 [P] Floating-point guard and limits in `firmware/esp32/lib/elevator_core/fp_guard.h` and `core_limits.h` (items 11, 5).
  - **Red** (`test/test_fp/test_main.cpp`):
    - `strtod("0.8")`, `strtod("1.2")` and `strtod("0.3")` have exactly the bits Python gives (`(0.8).hex()` and so on, written into the test as hex double literals; research R2);
    - `std::numeric_limits<double>::is_iec559`.
  - **Green**:
    - `fp_guard.h`: `static_assert(FLT_EVAL_METHOD == 0, ...)` and the `is_iec559` check (research R3);
    - `core_limits.h`: the constants of research R5 (named so it cannot shadow the standard `limits.h`);
    - a small `fp_self_test()` function, reused by the board at boot (T020).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: reading and writing contract lines exactly. Every story needs this.

**⚠️ CRITICAL**: no user-story work begins until this phase is complete.

- [x] T004 [P] Number quoting in `firmware/esp32/lib/wire/number_tag.{h,cpp}` (item 11; research R2). Tests in `test/test_number_tag/`:
  - numbers outside strings are quoted: `{"a":0.8,"b":[1,-2,3e5]}` becomes `{"a":"0.8","b":["1","-2","3e5"]}`;
  - text inside strings is untouched, including `\"`, `\\` and `é` escapes and digits inside ids;
  - `true`, `false` and `null` are untouched;
  - grammar failures make the line "bad number": `01`, `1.`, `.5`, `+1`, `1e`, `-`, `NaN`, `Infinity`;
  - the worst case, a maximum line of one-digit queue entries, fits the 3 × `MAX_LINE_BYTES` buffer, and a line whose quoted copy does not fit is "line too long".
- [x] T005 [P] Line framer in `firmware/esp32/lib/wire/framer.{h,cpp}` (item 11; data-model.md LineFramer). Tests in `test/test_framer/`:
  - a line split over several `feed` calls;
  - several lines in one call;
  - a `\r\n` ending;
  - an empty line, which is ignored;
  - a line over 8192 bytes, which is dropped whole up to the next `\n`, gives one "line too long" event, and is followed by a correctly framed line.
- [x] T006 [P] Model types and Floors in `firmware/esp32/lib/elevator_core/model.{h,cpp}` (items 11, 5). Tests in `test/test_model/`, citing data-model.md **Floors** and **ElevatorConfig**:
  - a range `{min,max}` is never expanded, and membership is checked at both ends and outside;
  - a list given in any order is sorted, and membership uses a binary search;
  - a repeated floor, an empty list, and a list over `MAX_LIST_FLOORS` are refused;
  - the `Model` struct is static (no heap) and resets fully, including `next_seq = 0` (data-model.md **Model.next_seq**).
- [x] T007 Message reading and writing in `firmware/esp32/lib/wire/messages.{h,cpp}` (item 11), including the static arena `ArduinoJson::Allocator` (research R2, R5). Tests in `test/test_messages/`:
  - lines are classified by key, checked in this order: `building`, then `queue`, then `src` (spec FR-002); anything else is "unknown message";
  - **SimulationConfigIn**: every check in data-model.md **SimulationConfigIn**, **ElevatorConfig** (`id`, `max_persons`, `max_weight_kg`, door times, speed, acceleration, `boarding_time_s.mean`) and **Floors**:
    - one passing and one failing case per check;
    - `4.0` is accepted as an integer and `4.5` is refused;
    - `seed` is never converted, so a 30-digit seed is accepted;
    - unknown extra keys are ignored;
    - a duplicate elevator id is refused;
    - more than `MAX_ELEVATORS` elevators is "over limits".
  - **ElevatorStateIn** (data-model.md): absent `persons` and absent `load_kg` are kept as "absent", and a queue over `MAX_QUEUE` is refused.
  - **RequestIn** (data-model.md): `request_id` of 63 bytes is accepted, 64 bytes is "id too long", and an empty id is refused.
  - **Response** writing: exactly `{"request_id":"…","elevator_id":"…"}` with the id echoed byte for byte. The 40- and 63-byte ids of `costins_a1_edge` are included.
  - **Real vectors**: every number in the 4 real vector files parses to the same bits as Python. The expected bits are produced once with a Python one-liner and committed as a test fixture `test/test_messages/real_numbers.h`.
  - **Memory**: arena exhaustion gives a bad line, never a crash.

**Checkpoint**: contract lines can be read and a `Response` written; user stories can start.

---

## Phase 3: User Story 1 — Same answers as Python, proven without the board (Priority: P1) 🎯 MVP

**Goal**: the portable core gives the vectors' answers for all 15 files on the host, and CI runs it.

**Independent Test**: `pio test -d firmware/esp32 -e native -f test_parity_vectors` reports 15 files, 0 mismatches.

- [x] T008 [US1] Dispatcher interface, Settings and Session in `firmware/esp32/lib/elevator_core/dispatcher.h` and `firmware/esp32/lib/wire/session.{h,cpp}` (item 11; data-model.md **Session state machine**, **Collection**, **Settings.algo**, **Settings.alpha**, **Settings.pending**; contracts/device-server.md).
  - **Settings**: the `Settings` struct and its API are defined here (stage a change; apply it at `SimulationConfig`). T021's console only parses commands into it.
  - Tests in `test/test_session/`, using a fake dispatcher that records calls:
    - every row of the device-server.md "Per line" table;
    - UNCONFIGURED drops states and requests;
    - a bad `SimulationConfig` discards the old model;
    - states are matched by id in any order;
    - unknown and duplicate ids;
    - the group-restart rule (data-model.md "Starting a new group"; spec FR-005): after a bad `Request` line, the next full group is answered, while a repeat inside an incomplete valid group means no answer;
    - an id over 63 bytes gets no answer;
    - the dispatcher is called only with a complete, valid collection;
    - a staged setting is applied only at the next `SimulationConfig`, and `pending` is cleared then;
    - a disconnect or new client resets the session to UNCONFIGURED.
- [x] T009 [US1] The parity replay harness in `firmware/esp32/test/test_parity_vectors/test_main.cpp` (items 11, 9; FR-017; research R9 "Per vector file"):
  - the vectors path is built from `__FILE__`;
  - one `RUN_TEST` per file;
  - the header line is read for `algorithm` and `params.alpha`, which are applied through T008's Settings API and never fed to the session;
  - contract lines are fed to the session;
  - each output is compared with the expected `Response`, and the `score_gap` line is read for `near_tie`;
  - every mismatch is printed as `file request_id expected actual near_tie`, then the test fails once at the end.
  - A self-test of the harness uses a deliberately wrong fake dispatcher, for example "always the last elevator", on `fcfs_basic`. It checks that the harness reports the mismatches (US1 scenario 4).
  - Expected now: **red** for all 15 files (no algorithms yet).
- [x] T010 [P] [US1] Port `motion.py` to `firmware/esp32/lib/elevator_core/motion.{h,cpp}` (items 5, 11; research R4):
  - `stopping_distance`, `travel_time` with `std::sqrt`, and `STOP_TOLERANCE`.
  - Tests in `test/test_motion/`: at least 20 cases (zero distance, short trips that never reach max speed, long trips, the parity and example elevators' parameters), compared bit for bit with Python's results. The expected values are produced with `float.hex` by a committed script `firmware/esp32/test/gen/gen_motion_cases.py` (run with `uv run python`) and written to `test/test_motion/cases.h`.
- [x] T011 [P] [US1] Port `common.py` to `firmware/esp32/lib/elevator_core/common.{h,cpp}` (items 5, 11):
  - the functions: the states check by id, `has_room` (absent counts as room, data-model.md **ElevatorStateIn.persons** / **.load_kg**), `direction` from the queue, `candidates` (eligible; then those with room, else all eligible: 004 FR-003), and `pick_min` with ties to config order;
  - ids are compared only with `strcmp == 0`, never ordered.
  - Tests in `test/test_common/`: one test per rule, including the E10/E2 tie from `fcfs_edge`.
- [x] T012 [US1] Port `sweep.py` `estimate_plan` to `firmware/esp32/lib/elevator_core/sweep.{h,cpp}` (items 5, 11; research R4 "Lists keep their order", "Stack"):
  - the stop order, the stop times, `_idle_direction` (riders win ties), and `_check_floors` returning a refusal status when `src == dst` or a floor is not served;
  - the work arrays are static.
  - Tests in `test/test_sweep/`: at least 15 plans (idle, up, down, reversal, mixed riders and waiting, partial-floor elevator), compared with Python's `estimate_plan` output (stop floors exactly, times bit for bit). The expected values come from a committed generator `firmware/esp32/test/gen/gen_sweep_cases.py`.
- [x] T013 [US1] Port `fcfs.py` to `firmware/esp32/lib/elevator_core/fcfs.{h,cpp}` and register it in the dispatcher (items 5, 11).
  - Unit tests in `test/test_fcfs/`: the free time and the choice, including `src == dst` being answered.
  - Green: `fcfs_basic`, `fcfs_edge`, `fcfs_soak` and `fcfs_example` pass in T009's harness.
- [x] T014 [US1] Port `scan.py` to `firmware/esp32/lib/elevator_core/scan.{h,cpp}` and register it (items 5, 11).
  - Unit tests in `test/test_scan/`: the moving-toward group, the source at the reported floor, an idle elevator, the nearest fallback, and `src == dst` being answered.
  - Green: all 4 `scan_*` files pass.
- [x] T015 [US1] Port `cost_insertion.py` to `firmware/esp32/lib/elevator_core/cost_insertion.{h,cpp}` and register it (items 5, 11; research R4 "Order of steps", "`reconcile` in full", "`seq`"; data-model.md **RememberedPassenger**, **Model.next_seq**, **Model.book**).
  - Unit tests in `test/test_cost_insertion/`:
    - the book drops the earliest entry at the 65th;
    - `reconcile` removes delivered passengers, re-classifies, a RIDING passenger can go back to WAITING, and `persons` drops the earliest riders;
    - a refusal after the states check has still reconciled the book (spec Edge Cases "Side effects before a refusal");
    - `src == dst` gives no answer;
    - alpha 0 vs alpha 1.
  - Green: all 7 `costins_*` files pass, including `CAPX` and the long ids.
  - Then all 15 files pass. **US1 is done here** (SC-001).

**Checkpoint**: MVP. The C++ core is proven equal to Python on every vector, in CI.

---

## Phase 4: User Story 2 — A simulation run dispatched by the real board (Priority: P1)

**Goal**: the board serves `RemoteDispatcher` over Wi-Fi with zero fallbacks and an identical `output.csv`.

**Independent Test**: quickstart §5–6: `esp32_parity.py vectors` gives 0 mismatches, and `run` is identical with 0 fallbacks.

- [x] T016 [P] [US2] The parity tool's vectors mode in `scripts/esp32_parity.py` (items 11, 9; contracts/parity-tool.md "vectors").
  - It reuses `assignment_3.dispatch.parity` readers.
  - It sends only contract lines (no header, `Response` or `score_gap`).
  - It groups the files by algorithm and alpha, with an operator prompt (the prompt can be skipped with `--yes` for tests).
  - It measures each answer's time, from the start of sending the group's states to the reply line, the same span `RemoteDispatcher` measures, and reports min/avg/max per file (SC-004 on the soak streams).
  - The logic is in plain functions. Tests in `tests/scripts/test_esp32_parity.py` load the script by path with `importlib.util.spec_from_file_location`, since `scripts/` is not a package. They run against a fake TCP server that answers from the vector's expected responses:
    - 0 mismatches gives exit code 0;
    - a server that answers one request wrong gives a mismatch report with `near_tie` and exit code 1;
    - a server that stays silent gives "missing" after the guard timeout;
    - the header and `score_gap` lines are never sent;
    - the timing figures are reported.
- [x] T017 [P] [US2] The parity tool's run mode in `scripts/esp32_parity.py` (items 11, 12, 9; contracts/parity-tool.md "run").
  - It runs the engine twice through `load_engine(config, requests, runtime, dispatcher=...)`: local, then `create_dispatcher(name=Remote, fallback=<same>)`.
  - It compares `output.csv` byte for byte.
  - It prints `RemoteDispatcher.stats()`.
  - It writes only to a temporary folder.
  - Tests (same loading as T016): a fake TCP server backed by the local Python dispatcher gives identical files, 0 fallbacks and exit code 0. A server that drops every 10th answer gives fallbacks > 0 and exit code 1.
- [x] T018 [US2] Board decisions, host-tested, in `firmware/esp32/lib/board_logic/client_slot.{h,cpp}` and `net_config.{h,cpp}` (item 11; research R8; contracts/device-server.md "Listening"; plan.md Complexity Tracking). Tests in `test/test_board_logic/`:
  - **ClientSlot**: no client then accept; a new client while one is active replaces it and asks for a session reset; a disconnect empties the slot and asks for a reset; the log lines `client connected`, `client replaced … by …` and `client closed` (contracts/console.md).
  - **NetConfig** from the compile-time secrets:
    - the access point by default;
    - a password under 8 characters or missing falls back to the placeholder with a warning;
    - station mode when `STA_SSID` is set;
    - the station timeout of 15 s (measured with a clock passed in) falls back to the access point;
    - after a station drop, return to "joining" without a reboot (FR-013).
- [ ] T019 [US2] Board networking glue in `firmware/esp32/src/board_net.{h,cpp}` (item 11). It only forwards T018's decisions to `WiFi.softAP` / `WiFi.begin`, `WiFiServer` on 5000 and `setNoDelay(true)`.
  - **Check** (recorded in `docs/pr-006-notes.md`):
    - the board build;
    - quickstart §3 and §5: the IP log line, and `Test-NetConnection 192.168.4.1 -Port 5000`;
    - **Wi-Fi drop and re-join** (spec FR-013, Edge Cases): turn the PC's Wi-Fi off and on, re-join `elevator-dispatch`, and the board accepts a new client without a reboot. In station mode, restart the router or hotspot, and the board re-joins or falls back to its access point.
- [x] T020 [US2] Wire everything in `firmware/esp32/src/main.cpp` (item 11):
  - setup: run `fp_self_test()` (T003) and log `fp self-test ok` (or halt with a log line if it fails), start the network, and create the session with the default settings;
  - loop: let `ClientSlot` accept or replace the client (and reset the session), feed the available bytes to the framer, pass each line to the session, and write any `Response` in one call;
  - **Check**: quickstart §3 and §6. Record the numbers in `docs/pr-006-notes.md`.
    - `esp32_parity.py vectors` gives 15 files with 0 mismatches and 0 missing (SC-002), and the soak files' answer time max is under 200 ms (SC-004).
    - `run --algo CostInsertion` is identical, with 0 fallbacks and a latency max under 200 ms (SC-003, SC-004).

**Checkpoint**: item 11 can be demonstrated end to end with CostInsertion.

---

## Phase 5: User Story 3 — Choose the algorithm on the device (Priority: P2)

**Goal**: switch FCFS, SCAN and CostInsertion and alpha from the USB console, without reflashing, keeping the choice across reboots.

**Independent Test**: quickstart §4, then `esp32_parity.py run` for each algorithm, identical with 0 fallbacks.

- [x] T021 [P] [US3] The console parser in `firmware/esp32/lib/console/console.{h,cpp}` (items 11, 12; contracts/console.md). It parses commands into T008's Settings (data-model.md **Settings.algo**, **Settings.alpha**); it does not define Settings. Tests in `test/test_console/`:
  - every command and reply text;
  - case-insensitive keywords;
  - `alpha` refuses `-1`, `abc`, `1e400` (not finite) and `0.5x`, and changes nothing;
  - `algo lifo` is refused;
  - an accepted change stages `pending`;
  - the `show` line format with `%.17g`.
- [x] T022 [P] [US3] Settings storage format in `firmware/esp32/lib/board_logic/settings_codec.{h,cpp}` (item 11; research R7). Tests in `test/test_board_logic/`:
  - encode the Settings to the stored values (NVS keys `algo`, `alpha`) and decode them back;
  - with no stored values (first flash), the defaults are `costins` and alpha 1.0;
  - a stored value that is corrupt or out of range (an unknown algorithm name, a negative or non-finite alpha) gives the defaults and a warning, never a crash.
- [x] T023 [US3] NVS and console glue in `firmware/esp32/src/board_settings.{h,cpp}` and `firmware/esp32/src/main.cpp` (item 11).
  - It only forwards: `Preferences` namespace `dispatch` ↔ T022's codec; USB serial lines → T021's parser; save on each accepted change; log the `show` line at boot and when a change is applied.
  - **Check**: quickstart §4, including the power-cycle keeping `scan`. Then `esp32_parity.py run` for FCFS, SCAN and CostInsertion, plus the `costins_a0_alpha_design` vector with `alpha 0` (US3 scenarios 1–5, SC-003). Record the results in `docs/pr-006-notes.md`.

---

## Phase 6: User Story 4 — Bad input never breaks the board (Priority: P2)

**Goal**: no line or disconnect crashes, hangs or desynchronizes the board; it recovers at the next valid group.

**Independent Test**: the host noise test passes, and the board survives the tool's noise mode with the vectors still passing.

- [x] T024 [P] [US4] A host noise test in `firmware/esp32/test/test_robustness/test_main.cpp` (items 11, 9; SC-005; spec US4 scenarios 1–4):
  - a deterministic sequence of at least 100 bad lines is interleaved into `fcfs_edge` and `costins_a1_edge` at every group boundary and inside groups: not JSON, bad numbers, unknown messages, over-long lines, ids over 63 bytes, unknown and duplicate states, requests before config, a bad `SimulationConfig` followed by a valid one;
  - every valid request after each recovery point still gets the vector's answer;
  - nothing is answered for a request whose group was broken;
  - no line ever produces output except a `Response`.
- [x] T025 [US4] The tool's noise mode and the board check (items 11, 9).
  - Implement `--noise` in `esp32_parity.py vectors` as contracts/parity-tool.md describes: it sends the same bad lines between groups and expects no answer to them.
  - Test it with the fake server.
  - Then run it on the board (quickstart §7): the vectors still give 0 mismatches, and the board's log shows the `dropped:` reasons and no reboot. Record this in `docs/pr-006-notes.md`.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [x] T026 [P] Documentation (items 11, 9):
  - a "Firmware (feature 006)" section in `README.md`: what it is, the board, the first setup (secrets, build, flash), the console commands and the hardware parity check, with links to the quickstart and contracts;
  - fix the stale "proposed 31-byte `request_id` limit" in `parity/README.md` to the 63-byte limit of parity-vectors.md rule 9. This is a documentation fix in a Track B file, not a vector change;
  - list both files in `docs/pr-006-notes.md` "Shared-file edits".
- [x] T027 Walk the whole [quickstart.md](quickstart.md) §0–§8 on the board and in CI, and record each step's result in `docs/pr-006-notes.md` "Validation" (SC-001 to SC-006).
  - Confirm `git status` shows no `secrets.h`.
  - Confirm `git diff main -- contracts/ src/assignment_3/ parity/vectors/ parity/inputs/` is empty.

---

## Dependencies & Execution Order

- **Setup (T001–T003)**: T001 first; T002 and T003 after it, in parallel.
- **Foundational (T004–T007)**: T004, T005 and T006 in parallel; T007 needs T004 and T006. They block every story.
- **US1 (T008–T015)**:
  - T008, then T009 (the harness needs the session and Settings);
  - T010 and T011 in parallel (they can also start right after Phase 2);
  - T012 needs T010 and T011;
  - T013, T014 and T015 need T009 and T012;
  - T013, T014 and T015 touch different files and can be done in any order.
- **US2 (T016–T020)**:
  - T016 and T017 are Python only and can start any time after Phase 2;
  - T018 needs T001;
  - T019 needs T018;
  - T020 needs US1 complete, T019 and T016–T017 (for its check).
- **US3 (T021–T023)**: T021 after T008; T022 after T008; T023 after T020, T021 and T022.
- **US4 (T024–T025)**: T024 after US1; T025 after T016 and T020.
- **Polish (T026–T027)**: after the stories they describe; T027 last.

### Parallel examples

```text
After T001:            T002 ‖ T003
Phase 2:               T004 ‖ T005 ‖ T006   → T007
US1 ports:             T010 ‖ T011          → T012 → T013 → T014 → T015
While US1 runs:        T016 ‖ T017 ‖ T018 (Python tool, board logic: other files)
After US1:             T019 ‖ T021 ‖ T022 ‖ T024
```

## Implementation Strategy

1. **MVP = Phases 1–3 (US1)**: the C++ core proven equal to Python on all 15 vectors, in CI. No board is needed, and this is the riskiest part.
2. **Then US2**: the board on Wi-Fi with the parity tool. This is item 11 demonstrated with CostInsertion.
3. **Then US3 and US4**: all three algorithms on the device, and robustness.
4. **Polish**: docs and the full quickstart walk-through, then a PR when the user asks.
