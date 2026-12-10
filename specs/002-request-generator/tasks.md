# Tasks: Request Generator (feature 002, assignment item 7)

**Input**: Design documents from `specs/002-request-generator/` — [spec.md](spec.md), [plan.md](plan.md),
[research.md](research.md), [data-model.md](data-model.md), [contracts/generator-api.md](contracts/generator-api.md),
[quickstart.md](quickstart.md).

**Tests**: REQUIRED. Constitution V and CLAUDE.md: every task is test-first (write the failing test, see it fail,
implement, refactor), then an ECC code review of the diff, then tests green, ruff clean, checkbox ticked, one
conventional commit, push.

**Scope**: tight (user, 2026-12-10). `assignment_3.model`, `contracts/` and other features' files are not modified.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 (valid file, P1), US2 (traffic patterns, P1), US3 (arrival rate, P2)

## Path Conventions

Source in `src/assignment_3/generator/`, tests in `tests/generator/`, samples in `data/samples/`.

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 Create the package skeleton and test folder: `src/assignment_3/generator/__init__.py` (module docstring
  citing item 7 and the layer rule; empty `__all__` for now), `tests/generator/fixtures/` with small hand-made
  configs: `lobby_unserved.config.json` (no elevator stops at the metadata lobby), `no_metadata.config.json` (floors
  1–6, no metadata, so the lobby falls back to the lowest floor), `zero_floor.config.json` (floors -1–5, no metadata,
  lobby 0), `no_pairs.config.json` (each elevator serves one floor), `two_floors.config.json` (one car, floors 0–1).
  Add `"assignment_3.generator"` to `[tool.coverage.run] source` in `pyproject.toml`. Test first:
  `tests/generator/test_fixtures.py` loads every fixture with `load_simulation_config` (all valid per the contract
  and the 8 rules) and imports the package.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: trip tables and the file writer, needed by every story.

- [ ] T002 [P] Implement `src/assignment_3/generator/trips.py`: `TripKind`, `PROFILE_SHARES` (data-model.md
  `PROFILE_SHARES` table), `lobby_floor(building)` (research R7; data-model.md `TripTable.lobby`) and
  `TripTable.for_building` / `is_empty` (research R5; data-model.md `TripTable.pairs`: sorted, servable only,
  `ANY` is the union). Tests first in `tests/generator/test_trips.py`: lobby from metadata, 0, lowest floor;
  each kind's pairs on the contract example (spot pairs such as `(0, 15)` served by both cars and `(-2, 15)`
  served only by E1, none with `src = dst`); every listed pair cross-checked against `Building.eligible_elevators`
  and every servable pair present; lists sorted; the lobby-unserved and no-pairs fixtures; each profile's shares sum
  to 1 and keep the order `FROM_LOBBY, TO_LOBBY, BETWEEN`.
- [ ] T003 [P] Implement `src/assignment_3/generator/csv_io.py`: `requests_csv_text` and `write_requests_csv`
  (research R9; contracts/generator-api.md). Tests first in `tests/generator/test_csv_io.py`: exact bytes for a
  2-row example (header, `3.10`, negative floor, LF, final newline, no BOM); header-only for no requests; missing
  parent folders created; an existing file replaced; a failure during the write (monkeypatched `os.replace` or
  write) leaves the old file unchanged and no temporary file behind.

**Checkpoint**: trip tables and writer ready.

---

## Phase 3: User Story 1 - Generate a request file for a simulation run (Priority: P1) 🎯 MVP

**Goal**: one command turns `config.json` (+ optional runtime file) into a valid, deterministic `requests.csv`.

**Independent Test**: quickstart §2, §3, §5; every row passes `request_violations`; same inputs → same bytes.

- [ ] T004 [US1] Implement `src/assignment_3/generator/generate.py`: `STREAM_NAME`, `MAX_EXPECTED_REQUESTS`,
  `RequestGenerationError`, `generate_requests(config, traffic)` with the exact draw order of research R2, the kind
  choice of R6 and the hundredths rule of R4 (data-model.md generated `Request.request_id`, `Request.time_s`,
  `Request.src`/`Request.dst`); re-export the public names from `__init__.py` (contracts/generator-api.md).
  Tests first in `tests/generator/test_generate.py`: ids `R1…Rn` without gaps; times strictly increasing, two
  decimals, in `[0, duration)`; every request passes `request_violations` (SC-001); same inputs → equal tuples;
  a different seed → a different result; only `traffic` is an input, so weights/dispatcher settings cannot matter
  (SC-002); a golden of the first 5 requests for the example config, seed 42, `up_peak` 0.2/s (pins R2/R3);
  errors: expected count above 1,000,000 (message names both numbers, raised before any work) and the no-pairs
  fixture (FR-009); a two-floor building gives only `(0, 1)`/`(1, 0)`; a tiny `rate × duration` may give `()`.
- [ ] T005 [US1] Implement `src/assignment_3/generator/cli.py` and `src/assignment_3/generator/__main__.py`
  (research R10; contracts/generator-api.md command table; FR-015, FR-016). Tests first in
  `tests/generator/test_cli.py`: `main([...])` writes the file and prints `wrote <n> requests (<profile>) to <path>`
  (exit 0); no `--runtime` uses the defaults (`up_peak`); two runs give byte-identical files; missing/invalid config
  or runtime → exit 1 with `error:` lines and no file; generation error → exit 1, an existing output file unchanged; a write failure (output path is a folder, or a
  monkeypatched replace) → exit 1; a tiny `rate × duration` writes the header only and reports `0 requests`;
  missing `--config` → exit 2; one subprocess run of `python -m assignment_3.generator` (exit 0).

**Checkpoint**: MVP — real `requests.csv` files for feature 004.

---

## Phase 4: User Story 2 - Choose a traffic pattern (Priority: P1)

**Goal**: the four profiles produce the trip mix of FR-008, with the fallback when a kind has no pair.

**Independent Test**: quickstart §4; share counts on 2000-request files.

- [ ] T006 [US2] Statistical and fallback tests in `tests/generator/test_profiles.py` (fixed seeds, deterministic),
  fixing `generate.py` / `trips.py` if any fail: for `up_peak`, `down_peak`, `lunch` on the example building with
  `duration` chosen for ≥ 2000 requests, each kind's share within 3 points of the table (SC-003); `inter_floor`
  covers every servable pair of a fixture with at most 30 servable pairs (e.g. a new
  `tests/generator/fixtures/small_inter.config.json`, floors 0–5, one car) and no pair exceeds twice its uniform
  share in ≥ 2000 requests (spec US2 scenario 4); `up_peak` on the
  lobby-unserved fixture never uses the lobby and still produces only servable pairs (renormalized kinds, R6);
  the no-metadata fixture uses floor 1 as the lobby and `zero_floor` uses 0 (FR-007).

---

## Phase 5: User Story 3 - Arrivals follow the configured rate (Priority: P2)

**Goal**: Poisson arrivals at the configured rate; strict, two-decimal times.

**Independent Test**: average count over 50 seeds; time checks on every file.

- [ ] T007 [US3] Tests in `tests/generator/test_arrivals.py`, fixing `generate.py` if any fail: over seeds 1–50
  at 0.2/s for 3600 s the mean count is within 3% of 720 (SC-004); the mean gap is within 5% of `1 / rate` on a
  long run; at a high rate (e.g. 300/s for 10 s) hundredth collisions are bumped by 0.01 so times stay strictly
  increasing, and a bumped time that reaches `duration_s` ends the file (FR-005); a one-hour default file is
  generated in under 2 s (SC-005).

---

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T008 Generate the samples: `data/samples/<profile>.runtime.json` (only `{"traffic": {"profile": "<profile>"}}`)
  and `data/samples/<profile>.requests.csv` for `up_peak`, `down_peak`, `lunch`, `inter_floor`, with
  `contracts/example.config.json` (seed 42) and the CLI, plus `data/samples/README.md` (command used, counts,
  profile shares). Test first: `tests/generator/test_samples.py` regenerates each sample in `tmp_path` and compares
  bytes with the committed file. Run quickstart §1–§5 and record any doc fix.
- [ ] T009 Update `docs/HANDOFF.md` for feature 002 (what is built, decisions R1–R10, the `pyproject.toml` coverage
  line that conflicts with feature 003, the samples, how to continue); full `uv run pytest`, ruff, coverage ≥ 80%
  (target 100% on `assignment_3.generator`).

---

## Dependencies & Execution Order

### Phase Dependencies

- Setup (T001) → Foundational (T002, T003 in parallel) → US1 (T004 → T005) → US2 (T006) and US3 (T007) → Polish
  (T008 → T009).

### User Story Dependencies

- US1 needs T002 and T003. US2 and US3 verify (and if needed adjust) `generate_requests` from T004, so they come
  after US1; they do not depend on each other.

### Within Each User Story

- Tests first and failing, then the implementation, then ECC review, then commit and push.

### Parallel Opportunities

- T002 and T003 (different files). T006 and T007 (different test files; a fix in `generate.py` must be merged in
  order).

## Parallel Example: Foundational

```text
Task: "T002 trips.py + tests/generator/test_trips.py"
Task: "T003 csv_io.py + tests/generator/test_csv_io.py"
```

## Implementation Strategy

### MVP First (User Story 1 Only)

T001–T005 give working files with the default profile; the partner can start full runs in feature 004 then.

### Incremental Delivery

US2 and US3 add the statistical guarantees; T008 commits the four sample files; T009 hands off.

## Notes

- One task = one commit = one push (user rule for this project).
- Statistical tests use fixed seeds, so they are deterministic and never flaky.
- Item 7 is cited in every commit body.
