# Golden parity vector format (item 11)

The files are in `parity/vectors/*.jsonl`. They are produced by `scripts/regenerate_parity_vectors.py` and replayed by
`tests/dispatch/test_parity_vectors.py` now, and by the firmware parity test later.

Parity compares **answers** (`Response`: the chosen elevator id), never costs or times. Two implementations agree if
they choose the same elevator for every request.

There are two sets of vectors:

| Set | Building | Numbers | Purpose |
|---|---|---|---|
| **strict** (`numbers: "exact"`) | the parity building (below) | every non-integer is exact in binary and written exactly | proves the *logic* is identical; any mismatch is a logic bug |
| **real** (`numbers: "shortest"`) | the real example building (`contracts/example.config.json`) | Python's shortest round-trip text (`0.8`, `1.2`, …) | proves the firmware also matches on the values used in real runs; a mismatch on a near-tie request is diagnosed as a float issue |

## Layout

- The text is UTF-8 with `\n` line endings. Each line is one compact JSON object (`separators=(",", ":")`), with no
  trailing spaces and a final newline.
- **Line 1, the header**:
  `{"parity_vector":1,"algorithm":"<FCFS|SCAN|CostInsertion>","params":{...},"scenario":"<name>","building":"<parity|custom|example>","numbers":"<exact|shortest>","near_ties":<int>}`.
  - `building`: `parity` is the parity building below; `custom` is a hand-built elevator list given by the file's
    `SimulationConfig` lines (needed, for example, for the `E10`/`E2` tie, which the example ids cannot express);
    `example` is `contracts/example.config.json`.
  - `numbers` is `exact` for `parity` and `custom`, and `shortest` for `example`.
  - For CostInsertion, `params` is `{"alpha":<number>}`; otherwise it is `{}`.
  - `near_ties` is the number of requests in the file marked `near_tie` (see "Score gap").
- **Then the contract messages in protocol order**:
  1. a `SimulationConfig`;
  2. for each request: one `ElevatorState` per configured elevator (config order), the `Request`, the **expected**
     `Response`, and then one `score_gap` line for that request;
  3. a later `SimulationConfig` means a reset, after which the replayer calls `configure` again.
- Each message is exactly `to_contract()` of the model type, with its key order. `ElevatorState` always includes
  `persons` and `load_kg`.

## How each line is identified

Lines are told apart by their keys, checked in this order:

| Key present | Line |
|---|---|
| `parity_vector` | header |
| `parity_inputs` | header of a soak inputs file (see "Soak inputs") |
| `score_gap` | score-gap annotation of the preceding request (not a contract message; never sent on the wire) |
| `building` | SimulationConfig |
| `queue` | ElevatorState |
| `src` | Request |
| exactly `{request_id, elevator_id}` | Response |

## Score gap (near-ties)

After each `Response` comes one annotation line:

`{"score_gap":{"request_id":"<id>","best":<number|null>,"second":<number|null>,"relative_gap":<number|null>,"near_tie":<bool>}}`

- `best` and `second` are the two smallest scores among the candidates the algorithm compared in its deciding step
  (the `Decision` of [dispatch-api-004.md](dispatch-api-004.md)):
  - FCFS: the free time;
  - SCAN: `|floor − src|` within the step that decided (the "moving toward src" group if it was not empty, otherwise
    all candidates), as a number;
  - CostInsertion: the cost.
- `relative_gap = (second − best) / max(|best|, |second|)`, or `0.0` when both are `0.0`.
- With a single candidate, `second` and `relative_gap` are `null` and `near_tie` is `false`.
- `near_tie` is `true` when `relative_gap < NEAR_TIE_REL` (`1e-9`). That includes exact ties, which config order
  breaks: on another platform the last bit of either score may differ.
- Score-gap values are diagnostic output, not inputs, so the number rule below does not apply to them. They are
  written with Python's shortest round-trip text.

**How a firmware mismatch is read**:
- on a request with `near_tie: false`, it is a **logic bug**;
- on a request with `near_tie: true`, it is first investigated as a **float issue** (parsing, operation order,
  contraction). In a strict file, it is still a bug, because the inputs there are exact.

## Numbers

**Strict files** (`numbers: "exact"`): every non-integer number in a contract message line:
- is a multiple of 1/1024;
- has an absolute value below 2¹⁴ = 16384;
- is written as its **exact** decimal value: `Decimal(text) == Decimal(float(text))`.

The value is then exact in binary, even as a 32-bit float, because it has at most 24 significant bits. Any JSON parser
therefore reads the identical double, even one that does not round correctly or that stores short numbers as floats
(ArduinoJson, plan OQ-2).

- Hand-written streams, `custom` buildings and the parity building use multiples of 1/8, a subset of the rule, so
  they have at most 3 fractional digits (for example `0.5`, `1.25`, `2.125`).
- The soak inputs round `time_s` and `load_kg` to multiples of 1/1024 (up to 10 fractional digits, for example
  `12.0009765625`), and their runs stay below 16384 s. Python's shortest `repr` prints such values exactly.
- `vector_text` and `inputs_text` (written to disk by `scripts/parity_files.py`) refuse to produce a strict file with a number that breaks the rule. The replay test checks every
  number of every contract line of every strict file, on the raw text (`json.loads(..., parse_float=str)`), not on
  the parsed double.

**Real files** (`numbers: "shortest"`): numbers are written with Python's shortest round-trip text (`json.dumps`). A
correctly rounding parser reads exactly Python's double. The firmware must do the same (see "C++ requirements").

**Parity building**: the example building has values that are not exact in binary (`0.8`, `0.3`, `1.2`, …). The
strict vectors therefore use a **parity building**. It is the same building (floors −2..20, `E1` serving every floor,
`E2` serving 0 and 10..20, the same ids, initial floors and capacities), with each non-integer value replaced by the
nearest multiple of 1/8:

| Field | E1 | E2 |
|---|---|---|
| `max_speed_floors_per_s` | 0.75 | 1.25 |
| `acceleration_floors_per_s2` | 0.25 | 0.375 |
| `door_open_s` / `door_close_s` | 2.0 / 2.5 | 1.75 / 2.25 |
| `boarding_time_s` mean / std / min | 1.25 / 0.25 / 0.25 | 1.0 / 0.25 / 0.25 |

It is defined once, as `parity_config()` in `src/assignment_3/dispatch/parity.py`, and validated against the contract
schema there. The regeneration script, the capture script and the test builders all use that function.

## Soak inputs

The soak vectors need realistic states. They come from committed inputs files in `parity/inputs/`, captured **once**
from engine runs by `scripts/capture_soak_inputs.py`:
- `soak_200_parity.jsonl`: the parity building, with `time_s` and `load_kg` rounded to multiples of 1/1024;
- `soak_200_example.jsonl`: the example building, with numbers written as the engine produced them (shortest text).

Each has the same layout as a vector file, without `Response` and `score_gap` lines. Its header is
`{"parity_inputs":1,"scenario":"<name>","building":"<parity|example>","source":"<how it was captured>"}`. They are
produced by `inputs_text` (`parity.py`), written by `write_inputs` (`scripts/parity_files.py`) and read by `read_inputs` (`parity.py`). The regeneration script reads only these files, never
the engine. A later engine change therefore cannot change the
vectors. Re-capturing is a deliberate, reviewed change.

## Replay rule

Starting from a new dispatcher of `algorithm` with `params`:
- on a `SimulationConfig`, call `configure`;
- collect the `ElevatorState` lines;
- on a `Request`, call `assign(request, collected_states)` and clear the collection;
- compare the result with the next line, the expected `Response`, for exact equality of both strings;
- on a `score_gap` line, do not send anything to the dispatcher. The Python replay test also checks that the
  dispatcher's `last_decision()` gives the same `best`, `second` and `near_tie`. A firmware replayer only reports the
  flag next to any mismatch.

## Scenario names

These are the minimum set:

| File | Set | Scenario |
|---|---|---|
| `fcfs_basic` | strict | FCFS on the parity building |
| `fcfs_edge` | strict (`custom`) | FCFS edge cases: partial floors, E10/E2 tie, all-full, reset |
| `scan_basic` | strict | SCAN on the parity building |
| `scan_edge` | strict (`custom`) | SCAN edge cases: idle-elevator case, source at the reported floor, down-call passed on the way up, all-full, reset |
| `costins_a1_basic` | strict | CostInsertion α = 1 on the parity building |
| `costins_a1_edge` | strict (`custom`) | CostInsertion α = 1 edge cases: ghost and persons cap, tie, all-full, reset, long request ids (40 and 63 bytes), and the hard cap (65 passengers on one car; the cap decides `CAPX`) |
| `costins_a1_alpha_design` | strict (`custom`) | the alpha-design stream with α = 1 |
| `costins_a0_alpha_design` | strict (`custom`) | the same stream with α = 0, giving a different answer on the designed request |
| `fcfs_soak`, `scan_soak`, `costins_a1_soak` | strict | the 200 requests of `soak_200_parity.jsonl`, answered by each algorithm |
| `fcfs_example`, `scan_example`, `costins_a1_example` | real | the same streams as `*_basic`, with the `SimulationConfig` replaced by the example building (both buildings have the same ids and floors) |
| `costins_a1_example_soak` | real | the 200 requests of `soak_200_example.jsonl`, answered by CostInsertion α = 1 |

That makes **15 files**: 11 strict and 4 real. A strict row marked (`custom`) uses hand-built elevator lists (for example `E10` listed before `E2`, or an elevator serving only some floors), with multiples of 1/8; every other strict row uses the parity building.

## C++ requirements for the firmware feature

The firmware must meet these requirements for the same stream to give the same answers. The firmware feature's parity
test replays every file above.

1. **Doubles everywhere.** Every time, speed, acceleration, door, boarding, weight and cost value is a `double`, never
   a `float`, including locals and intermediates. Floating literals are written as doubles (`0.0`, not `0.0f`).
2. **`#define ARDUINOJSON_USE_DOUBLE 1`** before including ArduinoJson. It is the library default, but it is made
   explicit so that a configuration change cannot silently switch to 32-bit storage.
3. **Numbers must be parsed to Python's double.** From ArduinoJson 7.2, `deserializeJson()` may store a number with
   few digits as a 32-bit float to save memory, so `as<double>()` of `0.8` is not necessarily the double nearest to
   0.8. The strict files are immune, because their values are exact even as 32-bit floats: multiples of 1/1024
   below 2¹⁴ (see "Numbers"). The real files are not. The
   firmware must obtain every non-integer value as the correctly rounded double of its text: for example, by
   converting the raw number text with `strtod`, or by pinning an ArduinoJson version that stores doubles. The real
   vectors prove that it does.
4. **Same operation order as Python** (research R3): accumulate times step by step, in plan order; convert integers to
   `double` at the same points; compare with `<` exactly; visit candidates in config order and passengers in
   assignment order; break ties to config order; no tolerance in comparisons.
5. **`std::sqrt` only** (the double overload from `<cmath>`) in `travel_time`. No `sqrtf`, no fast or approximate
   square roots, no lookup tables. IEEE-754 requires `sqrt` to be correctly rounded, like `+ − × ÷`.
6. **No fused multiply-add**: compile with `-ffp-contract=off` (PlatformIO `build_flags`). `alpha * extra` followed by
   `+` must round twice, as in Python. Also no `-ffast-math`, `-Ofast` or `-funsafe-math-optimizations`.
7. **Note on the ESP32 FPU**: the ESP32 (Xtensa LX6) has a single-precision FPU only, so doubles are computed in
   software. Software doubles are still IEEE-754 and correctly rounded, so this is slower but not different. The
   vectors confirm it.
8. **Fixed-size passenger book**: 64 × number of elevators entries (`MAX_REMEMBERED_PER_ELEVATOR`, spec FR-016),
   allocated once at `configure`. When an elevator would hold 65, its earliest-assigned entry is dropped, exactly as in
   Python; the firmware never allocates per request. At least one committed vector drives one elevator past 64 remembered
   passengers, so the port's cap is checked against Python's.
9. **Maximum `request_id` length: 63 bytes.** The contract sets only `minLength: 1` for `request_id`, no maximum,
   and the contract is frozen, so the firmware fixes its own limit: ids are stored in a 64-byte buffer (at most 63
   bytes of UTF-8 plus the terminator). That fits a UUID (36 characters) plus a re-request suffix such as `-123`, so
   other classes' simulators can use UUID ids. A longer id is not truncated (a truncated id could not be echoed in the
   `Response`); the firmware sends no answer for it, so `RemoteDispatcher` times out and falls back to the local
   dispatcher, as for any missing answer. `costins_a1_edge` carries a 40-character id and one of exactly 63 bytes,
   which the port must echo whole in its `Response`. No id in any vector is longer than 63 bytes.
