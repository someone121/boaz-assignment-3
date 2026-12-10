# Files and Command-Line Contract (feature 003)

The files the engine reads and writes, and the headless command. `requests.csv` and `output.csv` follow the frozen
class contract (§§11–12). `failed_requests.csv` follows CLAUDE.md and the constitution. `metrics.json` is
project-owned (clarify Q5). All files are UTF-8 without BOM, use `\n` line endings, and write times with exactly two
decimals (`f"{t:.2f}"`). Floors are written as plain integers.

- **Assignment items**: 7 (the input list format), 10 (the output format), 12 (metrics for comparison).

## Input: `requests.csv` (contract §11)

```csv
request_id,time_s,src,dst
R1,3.10,0,7
R2,9.85,0,12
```

Checked before anything is simulated. Every problem is reported at once, with its line number (`RequestFileError`):

| Check | Message example |
|---|---|
| Header exactly `request_id,time_s,src,dst` | `line 1: header must be request_id,time_s,src,dst` |
| 4 fields per row | `line 7: expected 4 fields, found 3` |
| `request_id` not empty | `line 7: request_id is empty` |
| `request_id` without leading/trailing spaces or control characters | `line 7 ( R1): request_id has leading or trailing spaces` |
| `time_s` finite decimal ≥ 0 (ASCII digits, optional `-`, no `+`, no exponent) | `line 9 (R8): time_s 'abc' is not a number` |
| `src`, `dst` integers, no decimal point (ASCII digits, optional `-`, at most 9 digits) | `line 9 (R8): src '7.0' is not an integer` |
| Unique ids | `line 12 (R3): duplicate request_id, first on line 4` |
| Sorted by `time_s`, then `request_id` (as text) | `line 15 (R14): out of order after line 14 (R13)` |
| Reserved `M<digits>` ids | `line 5 (M2): ids of the form M<n> are reserved for manual requests` |
| Reserved re-request ids `<id>-<k>` of another row | `line 6 (R1-2): clashes with the re-request id of R1 (line 2)` |
| Rule 6 against the building | `line 8 (R7): src and dst are the same floor 4` |
| Too heavy for every serving elevator | `line 8 (R7): passenger weight 160.00 kg exceeds every elevator serving 0→9` |

A UTF-8 BOM is accepted on input. A blank last line is ignored. Line numbers are physical lines (a quoted field
may span lines). A file that is not UTF-8, or that the CSV reader cannot read, is reported as one problem
(`file is not valid UTF-8 (byte 27)`, `line 2: cannot read the CSV: ...`). Long values are shortened to 20
characters in messages.

## Output: `output.csv` (contract §12)

```csv
request_id,time_s,src,dst,elevator_id,event,floor
R1,3.10,0,7,E1,ASSIGN,0
R1,5.10,0,7,E1,PICKUP,0
R1,22.22,0,7,E1,DROPOFF,7
```

- Exactly three rows per served request, in the order ASSIGN, PICKUP, DROPOFF.
  - ASSIGN: at the request's call time, on `src`.
  - PICKUP: when the doors were fully open at `src`, or at the call time if the passenger joined open doors.
  - DROPOFF: when the doors were fully open at `dst`.
- Requests are ordered by exact ASSIGN time, then `request_id` as text.
- A failed attempt has no rows. The re-request that was finally served has three rows, and its ASSIGN carries its
  own call time (the fail time).
- Mid-run (GUI `write_outputs`): a request still waiting has only its ASSIGN row; a rider has ASSIGN and PICKUP.

## Output: `failed_requests.csv`

```csv
request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id
R17,40.00,0,9,E2,52.31,FULL_PERSONS,R17-2
R17-2,52.31,0,9,E1,70.05,FULL_WEIGHT,R17-3
```

- One row per failed boarding attempt: the attempt's own id and call time, the elevator that was full, the moment
  of failure, the reason (`FULL_PERSONS` is checked first, then `FULL_WEIGHT`), and the id of the new call.
- Ordered by `fail_time_s`, then `request_id` as text. A run with no failures has the header only.

## Output: `metrics.json`

```json
{
  "dispatcher": "FCFS",
  "seed": 42,
  "traffic_profile": "up_peak",
  "finished": true,
  "end_time_s": 812.34,
  "requests": 120,
  "manual_requests": 0,
  "delivered": 120,
  "failed_attempts": 3,
  "wait": {"avg": 12.31, "max": 45.0, "p95": 38.2},
  "ride": {"avg": 18.02, "max": 40.11, "p95": 33.9},
  "total": {"avg": 30.33, "max": 71.4, "p95": 62.0}
}
```

- The key order is fixed (as above). The file is written with `json.dumps(summary.to_dict(), indent=2)` plus a final
  newline, so its exact whitespace is whatever that call produces. The example above is shown compactly.
- Numbers are rounded to 2 decimals (`round(x, 2)`), so `45.0` is written as `45.0`, not `45.00`.
- With no delivered passenger, every `avg`, `max` and `p95` is `null`.
- Definitions: wait = PICKUP − original call time, ride = DROPOFF − PICKUP, total = DROPOFF − original call time,
  over delivered passengers. Each passenger is counted once, under their original call. `p95` is the nearest rank.

## Command line

```text
uv run python -m assignment_3.engine --config CONFIG --requests REQUESTS [--runtime RUNTIME] [--out DIR]
```

| Option | Meaning | Default |
|---|---|---|
| `--config` | `config.json` (contract) | required |
| `--requests` | `requests.csv` | required |
| `--runtime` | `runtime_config.json`; missing keys come from `config/runtime_config.default.json` | defaults only |
| `--out` | folder for `output.csv`, `failed_requests.csv`, `metrics.json` (created if missing) | `data/` |

- **Success**: writes the three files, prints the summary below to stdout, and exits with status `0`.
- **Any failure** (an invalid input, an unknown dispatcher, a rule-8 answer, an output that cannot be written):
  - prints a readable message to stderr listing every problem;
  - leaves no partial output files (existing files in `--out` are left as they were);
  - exits with status `1`.
- Wrong options exit with argparse's status `2`.

```text
dispatcher FCFS | seed 42 | profile up_peak | end 812.34 s
requests 120 (manual 0) | delivered 120 | failed attempts 3
            avg      max      p95
wait      12.31    45.00    38.20
ride      18.02    40.11    33.90
total     30.33    71.40    62.00
```

With no delivered passenger, the three time rows show `no data`.
