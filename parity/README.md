# Parity vectors

Golden message streams that prove a dispatcher gives the same answers in Python and on the ESP32 (assignment
item 11). The format, the number rules and the full C++ requirements are in
[specs/004-dispatchers/contracts/parity-vectors.md](../specs/004-dispatchers/contracts/parity-vectors.md).

## What is here

- `vectors/`: 15 files, one per scenario. Each is JSON lines:
  - a header (`parity_vector`, `algorithm`, `params`, `scenario`, `building`, `numbers`, `near_ties`);
  - then the contract messages in protocol order: `SimulationConfig`, one `ElevatorState` per elevator, the
    `Request`, the expected `Response`, and a `score_gap` annotation.
- `inputs/`: the two soak inputs files (`soak_200_parity.jsonl`, `soak_200_example.jsonl`), captured once from engine
  runs. They hold the same lines as a vector without `Response` and `score_gap`.

There are two sets:

| Set | Files | Building | Numbers |
|---|---|---|---|
| strict | 11 (`*_basic`, `*_edge`, `*_alpha_design`, `*_soak`) | the parity building, or hand-built `custom` ones | every non-integer is a multiple of 1/1024 below 2¹⁴, so any parser reads it exactly |
| real | 4 (`*_example`, `costins_a1_example_soak`) | the example building | Python's shortest text (`0.8`); proves the firmware parses decimals to the same doubles |

`costins_a1_edge` also drives one car past the CostInsertion hard cap (64 remembered passengers per elevator): the
answer to `CAPX` depends on the cap, so a port without it, or with another cap, fails there.

## Regenerate

```powershell
uv run python scripts/regenerate_parity_vectors.py            # writes parity/vectors
uv run python scripts/regenerate_parity_vectors.py --out tmp  # somewhere else, to compare
```

The script reads only `inputs/` and its own hand-written streams; it never imports the engine, so an engine change
cannot change the vectors. Regenerating gives byte-identical files; `tests/dispatch/test_parity_vectors.py` checks
it.

## Re-capture the soak inputs

```powershell
uv run python scripts/capture_soak_inputs.py
```

Re-capturing is a deliberate, reviewed change (it changes the soak vectors too). The script refuses a run with a
re-request or a car over capacity.

## How the firmware replays a file

Start a new dispatcher of the header's `algorithm` with its `params`, then for each line:
- `SimulationConfig`: call `configure`;
- `ElevatorState`: collect it;
- `Request`: call `assign` with the collected states, clear them, and compare the answer with the next line, the
  expected `Response` (both strings, exact);
- `score_gap`: send nothing.

On a mismatch, report the request's `near_tie` flag. A mismatch on a request with `near_tie: false` is a logic bug;
with `near_tie: true` it is first investigated as a float issue (parsing, operation order, fused multiply-add). The
header's `near_ties` counts the flagged requests. The C++ requirements (doubles only, correctly rounded parsing,
`-ffp-contract=off`, the fixed-size passenger book, the proposed 31-byte `request_id` limit) are in the contract file
linked above.
