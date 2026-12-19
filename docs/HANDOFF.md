# Handoff — feature 002-request-generator

Last updated: 2026-12-19. Branch `002-request-generator` (from `main`, which has feature 001 merged), pushed to
origin at the commit that added this note. Read `CLAUDE.md` first; it overrides defaults (Spec Kit for planning,
ECC TDD + code review per task). Feature 001's handoff is in the git history of this file and `docs/pr-001.md`;
feature 003's handoff is `docs/HANDOFF.md` on branch `003-simulation-engine`.

## Where we are

- Feature 002 (assignment item 7) is complete: T001–T009 of `specs/002-request-generator/tasks.md` ticked, each
  committed and pushed after an ECC code review. Clarify was skipped by the user (spec defaults accepted);
  `/speckit-analyze` found one HIGH (untestable inter_floor uniformity scenario), fixed in `0c425b6`.
- 850 tests in the repository, ruff clean; 100% line and branch coverage on `assignment_3.generator` except
  `__main__.py` (runs only in a subprocess test), 100% on `assignment_3.model`.
- No pull request yet (open one only when the user asks).
- Feature 003 (`003-simulation-engine`) is at the end of its Phase 4 (T001–T018); next there is Phase 5 (T019).

## What is built

| Module | Task | Contents |
|---|---|---|
| `tests/generator/fixtures/` | T001, T006 | Six small buildings: lobby not served, no metadata (lobby = lowest floor 1), basement (lobby 0), single-floor cars (no pairs), two floors, 0–5 one car (30 pairs). |
| `generator/trips.py` | T002 | `TripKind`, `PROFILE_SHARES` (read-only), `lobby_floor`, `TripTable.for_building` / `is_empty` (sorted servable pairs per kind, built from each elevator's own floors). |
| `generator/csv_io.py` | T003 | `requests_csv_text`, `write_requests_csv` (temp file + `os.replace`), `DEFAULT_OUTPUT = data/requests.csv`. |
| `generator/generate.py` | T004 | `generate_requests(config, traffic)`, `STREAM_NAME`, `MAX_EXPECTED_REQUESTS`, `RequestGenerationError`. |
| `generator/cli.py`, `__main__.py` | T005 | `python -m assignment_3.generator --config PATH [--runtime PATH] [--out PATH]`; exit 0/1/2. |
| `tests/generator/test_profiles.py`, `test_arrivals.py` | T006, T007 | Fixed-seed statistics: shares within 3 points, uniform inter_floor, renormalization, lobby rules, mean count over 50 seeds, exponential gaps, collisions, speed. |
| `data/samples/` | T008 | `<profile>.requests.csv` + `<profile>.runtime.json` for the four profiles (example config, seed 42, 0.2/s, 3600 s) and a README with counts and shares; `test_samples.py` regenerates and byte-compares them. |

Public API: `specs/002-request-generator/contracts/generator-api.md`.

## Decisions and reasons (research R1–R10, plus review outcomes)

- **One sub-stream, fixed draw order** (R2): `SimulationRandom(seed).stream("generator.requests")`; per call the
  exponential gap, then the trip kind (lobby profiles only), then the pair index. Only `traffic` is an input, so
  weights, dispatcher, ESP32 and GUI settings cannot change the file. The three lobby profiles therefore share the
  same arrival times (fair comparison; noted in the samples README).
- **Golden** (R3): seed 42, `up_peak` 0.2/s for 3600 s gives 719 requests starting `R1,0.04,-2,0`,
  `R2,4.12,0,7`; `test_generate.py` pins it, so a change in Python's `random` or in the draw order is caught.
- **Times as integer hundredths** (R4): strictly increasing, so the contract's tie-break by `request_id` is never
  needed. Rates above 100/s cannot fit two decimals and are spaced 0.01 s apart (spec Assumptions).
- **Fixed shares** (FR-008): `up_peak` 85/5/10, `down_peak` 5/85/10, `lunch` 45/45/10 (from lobby / to lobby /
  between); `inter_floor` uniform over servable pairs. An empty kind is dropped and the rest renormalized (R6).
- **Lobby** (R7): metadata `lobby_floor`, else 0, else the lowest floor.
- **Limits** (R8): `rate × duration > 1,000,000` is refused before any work; a building with no servable pair is
  refused. Both exit 1 from the CLI with nothing written.
- **Writer** (R9, T003 review): rejects a `request_id` that is empty or holds a comma, quote or line break, and a
  negative or non-finite `time_s` (`ValueError`), because the contract allows any non-empty id and the file is
  written without quoting. `-0.0` is written as `0.00`. `TripTable` compares and hashes by identity (`eq=False`).
- **CLI** (R10, T005 review): one `error: <file>: <violation>` line per config problem; stdout/stderr switch to
  `errors="backslashreplace"` before argument parsing, so a Hebrew path or argument cannot crash a cp1252 console.
  Unexpected exceptions are left as tracebacks (reviewer: a blanket catch would hide bugs).

## Merge notes

- `pyproject.toml` `[tool.coverage.run] source` now lists `assignment_3.generator`; feature 003 edits the same
  line (adds `dispatch`, `engine`). Whichever merges second keeps all four packages.
- `docs/HANDOFF.md` is rewritten per feature branch, so it conflicts at every merge; keep the newest feature's
  version and point to the others.
- SC-001 (generated files pass the simulator's request checks) is tested here with the shared rule-6 check. Once
  feature 003 is on `main`, run quickstart §6 (simulator on `data/samples/up_peak.requests.csv`).

## Open findings (LOW, not blocking)

- Uniformity checks use the spec's "at most twice the uniform share" bound (no lower bound).
- Renormalization with an empty `from_lobby` or `to_lobby` kind (others present) is untested; the code is generic.
- Servable pairs are enumerated per elevator (O(floors² × elevators)): fine for hundreds of floors.

## Working rules (from CLAUDE.md and the user)

Tests first (ECC TDD), ECC code review on each diff, commit and push after every task. PR only on request. Never
edit `contracts/`. Do not modify `src/assignment_3/model/` (feature 001, shared) or the partner's GUI (feature 005).
Windows/PowerShell.

## Prompt to continue

```text
Feature 002-request-generator is complete on its branch. To continue feature 003, check out 003-simulation-engine
and follow its docs/HANDOFF.md (Phase 5, T019). When asked, open the PR for 002 (cite item 7, mention the
pyproject coverage-line conflict with 003, and that data/samples/ are ready for feature 004).
```
