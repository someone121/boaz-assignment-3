# Research: Request Generator (feature 002, item 7)

All decisions below follow the spec as accepted by the user (2026-12-10, clarify skipped) and the fixed technical
decisions in CLAUDE.md. No NEEDS CLARIFICATION items were open.

## R1 — Package and layer

- **Decision**: a new package `assignment_3.generator` that imports only `assignment_3.model`. A pure function
  builds the requests; a separate module writes the file; a thin CLI ties them together.
- **Rationale**: constitution III lists `generator` as its own layer. Keeping generation pure (no file I/O) lets
  feature 003's tests and feature 004's experiment runs call it directly (FR-017).
- **Alternatives considered**: putting the generator in `engine` (wrong track and layer); a class with state
  (`RequestGenerator(config).next()`): nothing needs incremental generation, so a function is simpler.

## R2 — Random source and draw order

- **Decision**: `rng = SimulationRandom(config.seed).stream(STREAM_NAME)` with `STREAM_NAME = "generator.requests"`.
  For each call, in this exact order:
  1. `gap = rng.expovariate(rate)`; `t += gap` (`t` starts at 0.0 and keeps full float precision);
  2. stop when `t >= duration_s`;
  3. for `up_peak`, `down_peak`, `lunch`: `u = rng.random()` picks the trip kind (R6);
     for `inter_floor`: no draw (the kind is `ANY`);
  4. `i = rng.randrange(len(pairs))` picks the pair in that kind's sorted list (R5);
  5. the time is rounded to hundredths (R4); if the rounded time reaches `duration_s`, the call is dropped and
     generation stops.
- **Rationale**: one sequential stream is what `SimulationRandom.stream` exists for (feature 001 R7: "sequential
  needs, e.g. the request generator"). A fixed draw order per call makes the file a pure function of
  `(seed, building, traffic)`. Only `traffic` is passed in, so other runtime settings cannot change the file
  (FR-003).
- **Alternatives considered**: keyed draws per request id (`keyed_normal`): those are for per-passenger values
  that must not depend on order; arrival times are inherently sequential. Drawing the time first and the trip
  afterwards for a dropped last call wastes nothing that matters (the stream is discarded).

## R3 — Stability of Python's `random`

- **Decision**: rely on `random.Random.expovariate(lambd)`, `.random()` and `.randrange(n)` with an explicit
  argument (never `expovariate()` without one, whose default changed in 3.12).
- **Rationale**: the Mersenne Twister output for a given seed, `random()`, `randrange` (via `_randbelow` →
  `getrandbits`) and `expovariate` (`-log(1 - random()) / lambd`) have been unchanged since Python 3.2. A golden
  test pins the first rows for one seed, so any future change is caught.
- **Alternatives considered**: our own exponential via `-log(u)`: equal stability, more code.

## R4 — Times: two decimals, strictly increasing

- **Decision**: convert each time to integer hundredths `h = round(t * 100)`; if `h <= previous_h` then
  `h = previous_h + 1`; stop if `h / 100 >= duration_s`. The `Request` gets `time_s = h / 100`; the writer formats
  with `f"{time_s:.2f}"`, which gives back exactly `h` for every time below 10^13 s.
- **Rationale**: integers make ties and the strictly-increasing rule exact (FR-005); strictly increasing times mean
  the contract's tie-break by `request_id` is never needed, so `R10` vs `R9` text order never matters (FR-012).
  The contract example uses two decimals.
- **Alternatives considered**: writing full precision (`repr(t)`): long, ugly rows and no tie problem, but the
  contract example and the engine's goldens use two decimals; floor instead of round: biases times slightly low.

## R5 — Servable pairs per trip kind

- **Decision**: build a `TripTable` once per run: the set of servable pairs is the union over elevators of
  `{(s, d) : s, d ∈ elevator floors, s ≠ d}` (equivalent to `Building.eligible_elevators(s, d)` being non-empty),
  then split by kind with the lobby `L`: `FROM_LOBBY = {(L, d)}`, `TO_LOBBY = {(s, L)}`,
  `BETWEEN = {(s, d) : s ≠ L, d ≠ L}`, `ANY` = all. Each list is sorted ascending by `(src, dst)`.
- **Rationale**: enumerating from the elevators' own floor lists never expands the building's full range
  (a range like `{min: -1000, max: 1000}` with short elevators stays cheap). Sorting removes any set-order
  dependence (constitution II). Uniform choice by index gives every servable pair the same chance (spec
  Assumptions). Tests cross-check every pair against `Building.eligible_elevators`.
- **Alternatives considered**: rejection sampling over random floors (no table, but the number of draws per call
  depends on the building and is harder to reason about); weighting pairs by the number of elevators serving
  them (rejected by the spec).

## R6 — Trip-kind choice and fallback

- **Decision**: shares from FR-008 in the fixed order `FROM_LOBBY, TO_LOBBY, BETWEEN`. Kinds whose list is empty
  are removed; with `total` the sum of the remaining shares and `x = u * total`, pick the first kind whose running
  sum exceeds `x` (the last remaining kind if rounding leaves none). Computed once per run, so every call uses the
  same thresholds.
- **Rationale**: exactly the spec's renormalization; one `u` per call whatever the building.
- **Alternatives considered**: redrawing when the kind is empty (variable number of draws per call).

## R7 — The lobby

- **Decision**: `building.lobby_floor` when the metadata gives it; else 0 when `0 in building.floors`; else
  `building.floors.lowest` (FR-007). Rule 7 already guarantees a given lobby is a building floor.
- **Rationale**: most buildings in the class use 0 as the entrance (the contract example has basements -2, -1);
  the lowest floor is the natural fallback for a building that starts above 0.

## R8 — Errors and limits

- **Decision**: `RequestGenerationError(Exception)` with a readable message for: (a) `rate × duration_s >
  MAX_EXPECTED_REQUESTS` (1,000,000), checked before building anything; (b) no servable pair at all. Input errors
  stay the model's `ConfigError` subclasses from `load_simulation_config` / `load_runtime_config`.
- **Rationale**: FR-009, FR-014; reusing the loaders' errors gives the same messages as the rest of the project.
  A building with no servable pair is still possible after validation (each elevator could serve one floor).

## R9 — Writing the file

- **Decision**: `requests_csv_text` builds the whole text (header + rows, `\n` line endings, final newline);
  `write_requests_csv` creates the parent folder, writes UTF-8 bytes (no BOM) to a temporary file in the same
  folder (`tempfile.mkstemp`), then `os.replace` onto the target; the temporary file is removed on any failure.
- **Rationale**: all-or-nothing (FR-013); `os.replace` is atomic on the same volume on Windows and POSIX. Writing
  bytes avoids Windows newline translation (FR-010). Files are ~20 bytes per row, so building the text in memory
  is fine even at the 1,000,000-row limit (~20 MB).
- **Alternatives considered**: `csv.writer` (quotes nothing here, but its `\r\n` default needs care; plain
  formatting of four known fields is simpler); reusing feature 003's writers (not on `main`, other track's layer).

## R10 — Command line

- **Decision**: `argparse` with `--config` (required), `--runtime` (optional), `--out` (default
  `data/requests.csv`). `main(argv) -> int`: 0 success, 1 for `ConfigError`, `RequestGenerationError` or
  `OSError` (each problem as one `error: …` line on stderr, nothing written), 2 for usage errors (argparse's own).
  On success one stdout line: `wrote <n> requests (<profile>) to <path>`. stdout/stderr are reconfigured with
  `errors="backslashreplace"` when possible, so a non-ASCII path cannot crash a cp1252 console.
- **Rationale**: FR-015, FR-016; same conventions as the simulator's CLI in feature 003.
- **Alternatives considered**: `--seed` / `--profile` overrides (out of scope: the spec reads them from the files
  only, and sample runtime files are trivial to write).
