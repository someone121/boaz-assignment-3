# Research: ESP32 Dispatch Firmware (006)

Each entry gives the decision, the rationale and the alternatives considered. Sources: [spec.md](spec.md), feature 004's [esp32-wire.md](../004-dispatchers/contracts/esp32-wire.md) and [parity-vectors.md](../004-dispatchers/contracts/parity-vectors.md), the Python dispatchers in `src/assignment_3/dispatch/`, and the ArduinoJson documentation (Context7, `/websites/arduinojson`).

## R1. Layout: a portable core plus a thin board layer

- **Decision**: three portable C++17 libraries under `firmware/esp32/lib/`, with no Arduino header:
  - `elevator_core` (the model and the three algorithms);
  - `wire` (line framing, message parsing, the session state machine);
  - `console` (the command parser and settings validation).

  Only `src/main.cpp` and `src/board_*.cpp` touch Arduino (Wi-Fi, TCP server, USB serial, NVS storage).
- **Rationale**:
  - FR-008: the same core source compiles for the board and for the host tests.
  - The host tests can drive the whole device logic: feed text lines and receive `Response` lines, exactly as on the board.
  - The board layer is then only transport, so the hardware check (FR-018) tests transport, not logic.
- **Alternatives**:
  - One `main.cpp` with everything: it cannot be host-tested.
  - Separate host and board copies of the algorithms: they could drift, which defeats parity.

## R2. Numbers must parse to Python's double (parity-vectors.md rule 3)

- **Finding**: ArduinoJson 7.2 and later stores a parsed decimal with six or fewer digits as a 32-bit float to save memory ("only numbers with more than six digits use doubles", ArduinoJson 7.2 release notes). Its string-to-float conversion is table-based and not documented as correctly rounded. So `as<double>()` of `0.8` is not guaranteed to be the double nearest 0.8.
- **Decision**: a **number-quoting pre-pass** (`wire/number_tag`).
  - Before `deserializeJson`, one pass over the line copies it into a second static buffer.
  - Every JSON number token **outside strings** is rewritten as a plain JSON string: `0.8` becomes `"0.8"`.
  - The pass checks the strict JSON number grammar on each token: `-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?`. A token that breaks it makes the line "bad number".
  - ArduinoJson then validates the structure and keeps the raw number text as a string.
  - The message reader knows each field's type and converts the text:
    - number fields (`time_s`, `load_kg`, speeds, door and boarding times): `strtod`, which must consume the whole text;
    - integer fields (floors, `max_persons`, `persons`): `strtod`, then the value must be a whole number within `int32`. This matches Python's `_int` (`building.py`), which accepts `4.0` as well as `4`;
    - `seed`: checked only to be a number, never converted. The schema gives it no bounds, and the algorithms do not use it.
- **Accepted trade-off**: after quoting, a number and a string holding the same text look alike to the reader. A client could therefore send `"time_s":"1.5"` (a string where a number belongs) and the board would accept it where Python refuses it. `RemoteDispatcher` sends only validated contract messages, so this cannot happen in a run. The mirror case is accepted too: a bare number where an id belongs (`"request_id":5`) reads as the id `"5"`.
  - A marker character would remove the ambiguity, but it costs about 9 extra bytes per number: a queue of one-digit floors grows about 5.5×. Plain quoting costs 2 bytes per number, at most 3× for one-digit queues.
- **Buffers**: the quoted copy has its own static buffer of 3 × `MAX_LINE_BYTES`. A line whose quoted copy does not fit is dropped as "line too long". A unit test covers the worst case: a maximum line of one-digit queue entries.
- **ArduinoJson memory**: v7's `JsonDocument` grows on the heap by default.
  - The document is given a custom `ArduinoJson::Allocator` over a static arena (64 KB), reset before each line. When the arena is full, the allocator returns `nullptr`, so ArduinoJson reports `NoMemory`, which counts as a bad line.
  - With this, no heap is used per request.
  - `ARDUINOJSON_DECODE_UNICODE` keeps its v7 default (1).
- **Correct rounding**: `strtod` is correctly rounded on both targets.
  - On the board: ESP-IDF newlib's `strtod` comes from David Gay's gdtoa.
  - On the host: glibc, or the UCRT in a 64-bit MinGW.
  - The 4 real vectors (`numbers: "shortest"`) prove it, and a unit test checks the exact bit patterns of `strtod("0.8")`, `strtod("1.2")` and `strtod("0.3")` against Python's (`struct.pack('<d', ...)`). That test also runs on the board (the board's self-test, quickstart §3).
- **Alternatives**:
  - Trusting ArduinoJson's parser: this breaks rule 3 for the real vectors.
  - Pinning ArduinoJson 7.1: the double storage is kept, but the conversion is still not shown to be correctly rounded, and pinning an old version only hides the problem.
  - A hand-written JSON parser: it leaves the constitution's fixed stack (ArduinoJson v7), and more code to trust.
- `#define ARDUINOJSON_USE_DOUBLE 1` is still set (rule 2) through `build_flags`.

## R3. Floating point on every target

- **Decision**: the flags in `platformio.ini`:
  - **Both environments** (`[env]`): `build_flags = -std=gnu++17 -ffp-contract=off -fno-fast-math -O2 -DARDUINOJSON_USE_DOUBLE=1`.
    - `build_unflags = -std=gnu++11 -std=gnu++14 -std=gnu++2a -std=gnu++2b`, because the espressif32 Arduino builder passes its own `-std` and adding ours alone is not reliable.
    - PlatformIO applies `build_flags` to `lib/` as well, so the core gets them.
  - **`[env:native]` only**: `-msse2 -mfpmath=sse`. The Xtensa gcc rejects these flags.
- **Guard**: `elevator_core` has a compile-time guard: `static_assert(FLT_EVAL_METHOD == 0)` and `std::numeric_limits<double>::is_iec559`.
  - A host compiler that evaluates doubles in 80-bit x87 registers therefore fails to build, instead of passing with double rounding.
  - The development PC's current `C:\MinGW` (gcc 6.3, 32-bit `mingw32`) is exactly such a compiler.
- **Host compiler choice**:
  - CI uses Ubuntu's gcc (x86-64).
  - On the Windows PC, the host tests run with a 64-bit gcc: MSYS2 UCRT64 or WinLibs, or inside WSL (already installed). quickstart.md §2 gives the commands.
  - The board build needs nothing extra, because PlatformIO's Xtensa toolchain is already installed.
- The ESP32-S3 (Xtensa LX7) has a single-precision FPU only, so doubles run in software, which is IEEE-754 correctly rounded (rule 7). `std::sqrt` from `<cmath>` is the only square root (rule 5).

## R4. Porting the algorithms: module for module

- **Decision**: each Python module in `src/assignment_3/dispatch/` gets one C++ counterpart with the same function names and the same operation order (rule 4):

| Python | C++ (`lib/elevator_core/`) | Holds |
|---|---|---|
| `common.py` | `common.{h,cpp}` | states check by id, `has_room`, `direction`, `candidates` (eligible, then with room, else all eligible), `pick_min` with config-order ties |
| `motion.py` | `motion.{h,cpp}` | `stopping_distance`, `travel_time` (`std::sqrt`), `STOP_TOLERANCE` |
| `sweep.py` | `sweep.{h,cpp}` | `estimate_plan`: collective-sweep stop order and stop times |
| `fcfs.py` | `fcfs.{h,cpp}` | free time, the choice |
| `scan.py` | `scan.{h,cpp}` | moving-toward group, nearest |
| `cost_insertion.py` | `cost_insertion.{h,cpp}` | `PassengerBook` (fixed 64 per elevator, drop the earliest), `reconcile`, cost with alpha |
| `base.py` | `dispatcher.h` | an abstract `configure` / `assign` interface; "not configured" is an error code, not an exception |

- **No exceptions, no RTTI** on the board. Every fallible call returns a status enum. Python's `ValueError` cases (an empty pool, a states mismatch) map to "no answer" (spec FR-005, edge cases).
- **Order of steps and side effects**: each port must follow its Python `assign` step for step, including the side effects before a refusal. CostInsertion (`cost_insertion.py` `assign`) runs in this order:
  1. the configured check;
  2. the states check by id;
  3. `reconcile` of **every** elevator's passengers, which changes the book;
  4. `candidates` (an empty pool means no answer);
  5. the costs (`estimate_plan` refuses a waiting passenger with `src == dst`, so CostInsertion gives **no answer** when `src == dst`, while FCFS and SCAN do answer it);
  6. remember the passenger.

  A request refused at step 4 or 5 has therefore **already reconciled** the book, exactly as in Python.
- **`reconcile` in full** (`PassengerBook.reconcile`):
  - a passenger whose `dst` is not in the queue is delivered and removed;
  - the others are re-classified WAITING or RIDING by `_classify`, so a phase can go back from RIDING to WAITING;
  - when `persons` is known, the earliest RIDING passengers (lowest `seq`) are dropped until at most `persons` remain riding (`_drop_earliest`). `costins_a1_edge` "ghost and persons cap" checks this.
- **`seq`**: one counter shared by all elevators, reset to 0 at `configure`, incremented only when a passenger is remembered (`_remember`). It orders the book, the dropping and the sweep's rider and waiting lists.
- **Lists keep their order**: in `sweep.py`, riders and waiting passengers stay in book order (by `seq`), never sorted by floor. `_idle_direction` lets riders win a tie over waiting passengers, then follows list order.
- **Stack**: the per-call arrays of `estimate_plan` (stops, riders, waiting) are static or live in the model, never on the loop task's 8 KB stack.
- `observe` (Python's `Follower`) is **not** ported. The board always answers with its own choice, and only that choice is remembered (spec edge case "Divergence after a fallback").
- `last_decision` / score gap: a host-only debug hook (`Decision` struct: best, second, near_tie) lets the replay test print `near_tie` next to a mismatch (FR-017). It costs nothing on the board and is never sent on the wire.

## R5. Memory and limits (FR-015)

- **Decision**: fixed limits, compile-time constants in `core_limits.h` (not `limits.h`, which would shadow the C standard header), checked at `configure`:

| Limit | Value | Why |
|---|---|---|
| `MAX_ELEVATORS` | 16 | the example and parity buildings have 2; the GUI's demo has 3 |
| `MAX_LIST_FLOORS` | 256 entries per explicit floor list | lists only; a `{min,max}` range is stored as two ints and never expanded (as `floors.py` does) |
| `MAX_QUEUE` | 256 floors in one `ElevatorState.queue` | far above what the engine produces |
| `MAX_REMEMBERED_PER_ELEVATOR` | 64 | parity-vectors.md rule 8, Python's constant |
| `MAX_ID_BYTES` | 63 | rule 9 (a 64-byte buffer with the terminator) |
| `MAX_LINE_BYTES` | 8192 | the longest vector line is 828 bytes; the margin covers long queues and 16 elevators |

- The whole model is one statically sized struct (36 KB, half of it the passenger book: 16 × 64 entries). It is reset, not reallocated, at every `SimulationConfig`. That makes rule 8's "allocated once" literal and removes heap fragmentation.
- The `JsonDocument` uses the static 64 KB arena allocator of R2. Together with the 24 KB quoted-line buffer and the 8 KB framer, the static total is about 180 KB of the S3's 512 KB.
- Measured on the board (T007, 2026-12-18, Wi-Fi access point running): the fullest legal line (8,190 bytes of distinct 4-digit numbers) takes 52,744 of the arena's 65,536 bytes; 16 elevators with 50 listed floors each take 30,312. The same line needs about 107 KB on a 64-bit host, whose slots and headers are twice as big.
- The S3 has 512 KB of SRAM, so PSRAM is not needed. With the access point up and the arena allocated, 201,384 bytes of internal RAM were free; the reader (45,680), the model (36,336), the session with one state per elevator (18,096) and the framer (about 8 KB) must fit in that.
- Measured again with the algorithms (T015, 2026-12-18): a temporary sketch replayed lines over USB through the real session, with the access point up. 69,148 bytes stayed free and 5,580 bytes of the 8 KB loop stack were never used. The slowest answer in `parity/vectors/` took 1.9 ms for the states and the request together; 16 elevators with 64 remembered passengers each took 70 ms.

## R6. Contract checks the board makes

- **Decision**: the board checks only what the algorithms need, and never refuses what Python accepts:
  - the presence of every field the algorithms read, and that it is a number, an integer (whole number) or a string;
  - the schema's own minimums: speed and acceleration > 0, `max_persons` ≥ 1, `max_weight_kg` > 0, door and boarding times ≥ 0;
  - the floors:
    - a `{min,max}` with min ≤ max;
    - or a non-empty list in any order, which the board sorts and in which a repeated floor is refused (as `Floors.from_list` does);
  - ids of 1–63 bytes;
  - unique elevator ids.
- `initial_floor` and `seed` are not checked beyond their type, because no algorithm uses them.
- It does not re-run the full JSON Schema or all 8 semantic rules. The PC has already validated `config.json` against the frozen schema (feature 001), and `RemoteDispatcher` only forwards validated messages.
- Unknown extra keys are ignored on input, as Python's `from_contract` does, and the board never sends one.
- **Rationale**: these checks keep the algorithms safe (no division by zero, no out-of-range index) at low cost. A full schema validator on the board would add code with no parity benefit.

## R7. Algorithm choice: serial console and NVS (clarified FR-009)

- **Decision**: a line-based console on the USB-Serial/JTAG port (115200 baud, the setting has no effect on native USB).
  - The commands are in [contracts/console.md](contracts/console.md): `show`, `algo <fcfs|scan|costins>`, `alpha <number ≥ 0>`, `help`.
  - Settings are stored with the Arduino `Preferences` library (NVS namespace `dispatch`).
  - A change is staged and applied at the next `SimulationConfig` (spec US3 scenario 5).
  - `alpha` is parsed with the same `strtod` rule and must be finite and ≥ 0, as `runtime_config.schema.json` requires.
- **Default after a first flash**: CostInsertion with alpha 1.0, matching `config/runtime_config.default.json`.
- **Alternatives**:
  - Build-time selection: rejected at clarification.
  - A Wi-Fi web page: adds an HTTP server, and the protocol must stay contract-only.

## R8. Network and TCP server (FR-001, FR-011 to FR-013)

- **Decision**:
  - **Access point (default)**: `WiFi.softAP(ssid, password)`.
    - The address is `192.168.4.1` (the ESP32 soft-AP default, already the `runtime_config.json` default).
    - The SSID is `elevator-dispatch` and the password comes from `include/secrets.h`.
    - The password must be at least 8 characters; a shorter one is refused at boot with a log line, and the board falls back to the placeholder.
  - **Station (optional)**: if `secrets.h` defines `STA_SSID`, the board joins that network and logs the IP address it receives.
    - If it cannot join within 15 s (one attempt every 5 s), it falls back to its own access point, so the board is never left without a network. It stays there until a reboot.
  - **Server**: `WiFiServer` on port 5000 (a `secrets.h`/console-free compile constant).
    - Nagle is turned off on the accepted client (`setNoDelay(true)`), so the one-line answer leaves at once.
    - **One client**: when a new client is accepted while one is active, the old one is stopped and its session discarded.
    - **Half-open connections**: the old one is replaced as above. No idle timeout, since a run can pause in the GUI.
  - **Main loop**: single-threaded `loop()`. Accept, read all available bytes into the framer, handle complete lines, and serve the console. There are no FreeRTOS tasks of our own.
- **Secrets**:
  - `include/secrets.h` is git-ignored (already in `.gitignore`).
  - `include/secrets.example.h` is committed with placeholders.
  - `platformio.ini` includes `secrets.h` only if it exists (`__has_include`). Without it, the example placeholders are used and a warning is logged, so CI builds without secrets.

## R9. Host tests: PlatformIO `native` plus Unity

- **Decision**: `pio test -e native` runs Unity test suites in `firmware/esp32/test/`:
  - `test_number_tag` (R2 grammar, quoting, worst-case buffer, `strtod` bit patterns);
  - `test_framer` (packet splits, `\r\n`, overflow drop);
  - `test_session` (state machine, FR-003 to FR-005, US4 scenarios);
  - `test_console` (commands and validation);
  - `test_parity_vectors` (FR-017).
- **Locating the vectors**: the parity test reads `parity/vectors/*.jsonl`. It builds the path at run time from `__FILE__`, going up from `firmware/esp32/test/test_parity_vectors/`.
  - A `-D PARITY_DIR="C:\..."` define is avoided, because the backslashes of a Windows path are not valid C++ escapes.
- **Per vector file** (parity-vectors.md "Replay rule"):
  1. The **header** line is read by the test, never fed to the session. Its `algorithm` and `params.alpha` are applied through the same Settings API the console uses, before the first `SimulationConfig`. The header's own `building` key would otherwise look like a `SimulationConfig`.
  2. Contract lines (`SimulationConfig`, `ElevatorState`, `Request`) are fed to the session one by one.
  3. After each `Request`, the session's output is compared with the next line, the expected `Response`. Both strings are compared exactly, after compact re-serialization of each.
  4. The following `score_gap` line is read by the test, not fed, so its `near_tie` flag can be printed next to a mismatch.
- **Unity**:
  - one `RUN_TEST` per vector file, so a failure names the file;
  - inside each test, every mismatch is collected and printed (`file, request_id, expected, actual, near_tie`), then the test fails once at the end. A Unity assertion would stop at the first mismatch.
  - `-DUNITY_INCLUDE_DOUBLE` is set, and the motion and sweep tests compare doubles bit for bit with `memcmp` against values Python printed with `float.hex`.
- **PlatformIO details**:
  - `[env:native]` has its own `lib_deps = bblanchon/ArduinoJson@^7`.
  - `test_build_src` stays false (the default), so `src/` (Arduino) is never compiled for tests.
  - `build_src_filter = -<*>` in `[env:native]` makes a plain `pio run -e native` build nothing from `src/`.
- **CI**:
  - A new job `firmware-native` in `.github/workflows/ci.yml` runs `pio test -e native`.
  - The existing `firmware` job runs `pio run -e esp32s3`.
  - If `ci.yml` is not on this branch's base when implementation starts (it was added on `005-gui`, PR #4), the first task brings it in unchanged, then adds the job.

## R10. Hardware parity check (FR-018)

- **Decision**: one Python script, `scripts/esp32_parity.py` (Track B owns `scripts/`, the 004 scripts are there). It uses only the existing package:
  1. **Vector mode**: open a TCP connection to the board and send each vector file's **contract lines only**, never the header, `Response` or `score_gap` lines, in order; read one answer per `Request` with a 2 s guard timeout, and compare it with the expected `Response`.
     - The board must be set to the file's algorithm, so the script groups files by algorithm and prompts the operator to switch from the console between groups.
     - It reports mismatches and missing answers per file.
  2. **Run mode**: build the example engine twice with the engine's public loader:
     - once with the local dispatcher of the chosen algorithm;
     - once with `RemoteDispatcher` (`create_dispatcher` with `name=Remote`, `fallback` = the same algorithm).
     
     It then compares `output.csv` byte for byte and prints `RemoteDispatcher.stats()`: remote answers, fallbacks by reason, and latency min/avg/max.
- The script is a tool, not part of the test suite, because it needs the board. It has unit tests with a fake TCP server (as 004 tested `RemoteDispatcher`), so its comparison logic is covered in CI.
- **Alternatives**:
  - Adding remote statistics to the engine CLI: that touches Track A's engine.
  - A C++ test that talks to the board: it duplicates the Python vector reader.

## R11. Latency budget (FR-016, SC-004)

- **Estimate**: CostInsertion is the heaviest step. Per request it plans each eligible elevator with at most 64 remembered passengers plus the new one, which is a few thousand software-double operations. The S3 does a software double add or multiply in roughly 100–300 cycles at 240 MHz, so about 1–5 ms per request. Wi-Fi round trips on a direct soft-AP link are typically a few ms. The total is well under 200 ms.
- **Check**: the hardware parity check reports the measured min/avg/max (SC-004). If the soak streams exceed 100 ms average, optimisation is a follow-up; arithmetic order must not change (rule 4).
