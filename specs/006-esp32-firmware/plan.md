# Implementation Plan: ESP32 Dispatch Firmware

**Branch**: `006-esp32-firmware` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-esp32-firmware/spec.md`

**Assignment items**: 11 (main), 5, 9, 12. Track B.

## Summary

Firmware for the team's ESP32-S3 that is the TCP server of feature 004's wire protocol and answers each `Request` with the same elevator as the Python dispatchers (FCFS, SCAN, CostInsertion). The design keeps all logic in portable C++17 libraries (`elevator_core`, `wire`, `console`, `board_logic`) that compile both for the board and for host tests. The host tests replay the 15 parity vectors in CI, without hardware. A thin Arduino layer adds Wi-Fi (own access point by default), the single-client TCP server, the USB serial console and NVS settings. Numbers are parsed to Python's exact doubles by quoting number tokens before ArduinoJson and converting them with `strtod` ([research R2](research.md#r2-numbers-must-parse-to-pythons-double-parity-vectorsmd-rule-3)). A Python tool, `scripts/esp32_parity.py`, runs the vectors and a full simulation against the real board.

## Technical Context

**Language/Version**: C++17 (`gnu++17`) for the firmware and host tests; Python 3.11 for the hardware parity tool.

**Primary Dependencies**:
- Board: PlatformIO `espressif32` with the Arduino framework (already installed). ArduinoJson 7.x (`bblanchon/ArduinoJson@^7`). Arduino `WiFi` and `Preferences` (built in).
- Host: PlatformIO `native` platform with Unity.
- Tool: only the existing `assignment_3` package.

**Storage**: NVS (`Preferences`, namespace `dispatch`) for the algorithm and alpha; nothing else is persisted.

**Testing**:
- `pio test -e native` (Unity): number quoting and `strtod` bit patterns, framer, session, console, and replay of all 15 parity vectors.
- pytest: the parity tool's comparison logic, with a fake TCP server.
- Manual: the hardware parity check (quickstart §6).

**Target Platform**: ESP32-S3 (Xtensa LX7, 240 MHz, 512 KB SRAM, 4 MB flash; PlatformIO board `lolin_s3_mini`). Host tests on Linux x86-64 (CI) and on a 64-bit gcc on Windows or WSL.

**Project Type**: embedded firmware with a host-testable core, plus a PC-side validation script.

**Performance Goals**: answer time below 200 ms per request (`timeout_ms` default) as `RemoteDispatcher` measures it; estimated 1–5 ms of compute per request ([R11](research.md#r11-latency-budget-fr-016-sc-004)).

**Constraints**:
- Bit-exact IEEE-754 doubles: `-ffp-contract=off`, no fast-math, `std::sqrt`, `FLT_EVAL_METHOD == 0`.
- No heap allocation per request, no exceptions or RTTI on the board.
- Fixed limits: 16 elevators, 64 remembered passengers each, 63-byte ids, 8 KB lines. ArduinoJson uses a static arena allocator, so no heap is used per line.
- Each port follows its Python `assign` step for step, including side effects before a refusal: CostInsertion reconciles the book before it can refuse ([R4](research.md#r4-porting-the-algorithms-module-for-module)).

**Scale/Scope**: about 1,500 to 2,000 lines of C++ (the port of about 1,350 lines of Python dispatch code plus wire, console and board), about 150 lines of Python tool.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. Contract First | Only contract messages on the wire; the schema, `config.json` and `runtime_config.json` structure are untouched (the board uses the existing `esp32.*` defaults). | PASS |
| II. Determinism | Single-threaded loop. No randomness on the board. Ties follow config order; ids are compared only for equality, never ordered. The same messages give the same answers (proven by the vectors). | PASS |
| III. Separation of Layers | The firmware is the `comms`/hardware side. The portable core has no Arduino or network code. The tool uses only public package APIs (engine loader, `create_dispatcher`, `RemoteDispatcher.stats()`, parity readers). | PASS |
| IV. Dispatcher parity | `configure` before `assign` ("not configured" means no answer). States are matched by id. Eligibility and room follow the Python rules. Same algorithms, operation order and arithmetic. Python `observe` is not needed. Parity is proven on the host (CI) and on the board. | PASS |
| V. Test-First | Each module starts with a failing Unity test. The parity replay test exists before the algorithms (it fails until they are right). The tool is tested with a fake server. The board layer's decisions are host-tested too: whether to replace or keep a client, which Wi-Fi settings to use and when to fall back, and how saved settings are encoded and decoded, all in `lib/board_logic`. Only thin Arduino calls in `src/` remain without a host test; they are a recorded exception (Complexity Tracking), checked by the board build and named quickstart steps. | PASS (with recorded exception) |
| VI. Traceability | The spec, this plan and the tasks cite items 11, 5, 9 and 12. | PASS |
| VII. Simplicity | No extra dependency beyond the fixed stack (ArduinoJson v7, Arduino WiFi and Preferences are part of it). Unity ships with PlatformIO. The tool adds no package. | PASS |
| Tracks | Every file is Track B (`firmware/`, `scripts/`, `tests/scripts/` or a new test folder). The only shared file is `.github/workflows/ci.yml` (one new job). It is listed in the PR notes. | PASS |
| Windows dev machine | All commands work in PowerShell (quickstart). The 64-bit host compiler requirement is documented, and an x87 compiler fails loudly. | PASS |

**Post-design re-check (after Phase 1)**: unchanged, all PASS. The number-quoting pre-pass keeps ArduinoJson as the JSON library (fixed stack) and only changes how numbers are read, which parity-vectors.md rule 3 explicitly allows ("by converting the raw number text with `strtod`").

## Project Structure

### Documentation (this feature)

```text
specs/006-esp32-firmware/
├── plan.md              # this file
├── research.md          # Phase 0: R1–R11 decisions
├── data-model.md        # Phase 1: device types, session state machine
├── quickstart.md        # Phase 1: validation guide (PowerShell)
├── contracts/
│   ├── device-server.md # server behaviour per input line
│   ├── console.md       # USB serial commands and log lines
│   └── parity-tool.md   # scripts/esp32_parity.py modes and exit codes
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
firmware/esp32/
├── platformio.ini               # envs: esp32s3 (lolin_s3_mini), native; strict FP build_flags
├── include/
│   ├── secrets.example.h        # committed placeholders
│   └── secrets.h                # local only (already git-ignored)
├── lib/
│   ├── elevator_core/           # portable: no Arduino, no I/O
│   │   ├── limits.h             # MAX_ELEVATORS, MAX_REMEMBERED_PER_ELEVATOR, MAX_ID_BYTES, ...
│   │   ├── fp_guard.h           # static_assert FLT_EVAL_METHOD == 0, is_iec559
│   │   ├── model.{h,cpp}        # Floors, ElevatorConfig, ElevatorState, Request, Model
│   │   ├── common.{h,cpp}       # states by id, has_room, direction, candidates, pick_min
│   │   ├── motion.{h,cpp}       # stopping_distance, travel_time
│   │   ├── sweep.{h,cpp}        # estimate_plan
│   │   ├── fcfs.{h,cpp}  scan.{h,cpp}  cost_insertion.{h,cpp}
│   │   └── dispatcher.{h,cpp}   # configure/assign over the three, Decision (host debug)
│   ├── wire/                    # portable: ArduinoJson + elevator_core
│   │   ├── number_tag.{h,cpp}   # R2 pre-pass and strict number grammar
│   │   ├── messages.{h,cpp}     # read SimulationConfig/ElevatorState/Request; write Response
│   │   ├── framer.{h,cpp}       # LineFramer
│   │   └── session.{h,cpp}      # state machine of data-model.md
│   ├── console/                 # portable: console command parsing into Settings
│   │   └── console.{h,cpp}
│   └── board_logic/             # portable: every decision the board layer makes
│       ├── client_slot.{h,cpp}  # replace/keep a client, session reset
│       ├── net_config.{h,cpp}   # AP/STA choice, password and placeholder fallback, 15 s station timeout
│       └── settings_codec.{h,cpp} # Settings <-> stored values (NVS keys), defaults, rejecting bad stored values
├── src/                         # Arduino glue only (no decisions)
│   ├── main.cpp                 # setup/loop: wires board pieces to session and console
│   ├── board_net.{h,cpp}        # WiFi/WiFiServer calls driven by net_config and client_slot
│   └── board_settings.{h,cpp}   # Preferences calls driven by settings_codec
└── test/                        # Unity, env native
    ├── test_smoke/  test_fp/  test_number_tag/  test_framer/  test_model/  test_messages/
    ├── test_session/  test_motion/  test_common/  test_sweep/
    ├── test_fcfs/  test_scan/  test_cost_insertion/
    ├── test_console/  test_board_logic/  test_robustness/
    ├── gen/                     # Python generators of expected values (float.hex)
    └── test_parity_vectors/     # FR-017: all 15 files through Session

scripts/esp32_parity.py          # FR-018 tool (vectors, run)
tests/scripts/test_esp32_parity.py   # tool logic against a fake TCP server
.github/workflows/ci.yml         # + job firmware-native (pio test -e native)
```

**Structure Decision**: a PlatformIO project in `firmware/esp32/` (the path the constitution and CI already use), with logic in `lib/` so that PlatformIO's library finder builds it for both environments. The board-only code stays in `src/` and is excluded from `native` with `build_src_filter`, and the tests live in PlatformIO's standard `test/` folder. The Python tool lives next to the existing 004 scripts.

## Phases for /speckit-tasks

1. **Setup**: the PlatformIO project, both environments with strict flags, `secrets.example.h`, the fp guard, and the CI job. Bring in `ci.yml` if it is not on the base.
2. **US1 core (P1)**: number quoting, then framer, then messages, then `elevator_core` module by module (motion, then sweep, then common, then FCFS, SCAN and CostInsertion), then session, then the parity replay of all 15 files. Each module is test-first.
3. **US2 board (P1)**: the network, the TCP server, the single client, and `main.cpp` wiring. Then the parity tool and its tests. Then the hardware check (manual, recorded in the PR notes).
4. **US3 console (P2)**: commands, NVS, and applying settings at configure.
5. **US4 robustness (P2)**: the bad-line sweep on the host (100+ lines, SC-005) and on the board.
6. **Polish**: README firmware section, quickstart walk-through, and the PR notes (shared-file edits: `ci.yml`).

## Complexity Tracking

One recorded exception to constitution V, plus design choices for reviewers:

| Exception | Why needed | How it is kept small and checked |
|---|---|---|
| Arduino glue in `firmware/esp32/src/` (WiFi, WiFiServer, Preferences, USB serial calls) has no failing host test first | These calls only exist on the board; there is no host implementation of the ESP32 Wi-Fi stack or NVS to test against, and adding a mock layer would be speculative code (constitution VII). | Every decision lives in `lib/board_logic`, `lib/wire` or `lib/console` and is test-first. The glue only forwards calls. It is checked by the board build in CI and by the quickstart steps named in tasks T019, T020 and T023, with results recorded in `docs/pr-006-notes.md`. |

| Choice | Why needed | Simpler alternative rejected because |
|---|---|---|
| Number-quoting pre-pass before ArduinoJson, then `strtod` | ArduinoJson 7.2+ stores short decimals as 32-bit floats, and its decimal conversion is not shown to be correctly rounded, so the 4 real parity vectors could fail. | Using `as<double>()` directly breaks parity-vectors.md rule 3. Pinning an old ArduinoJson still does not prove correct rounding. A marker character was dropped because it grows lines up to 5.5×. |
| Static arena allocator for `JsonDocument` | v7 documents grow on the heap; the plan forbids heap use per request. | The default allocator would use the heap on every line. |
