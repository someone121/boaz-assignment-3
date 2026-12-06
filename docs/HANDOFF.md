# Handoff — feature 001-core-model-and-config

Last updated: 2026-12-06. Branch `001-core-model-and-config`, pushed to origin at the commit that added this note.
Read `CLAUDE.md` first; it overrides defaults (Spec Kit for planning, ECC TDD + code review per task).

## What is built (all phases; T001–T029 done, T030 left)

Package `src/assignment_3/model/` (Python 3.11, uv, pytest, ruff, jsonschema). 731 tests, ruff clean,
100% line and branch coverage on `assignment_3.model`.

| Module | Contents |
|---|---|
| `errors.py` | `Violation(source, rule, path, message)`, `ConfigError` + `ConfigFileError`, `ContractValidationError`, `RuntimeConfigError` (carry all violations; pickle-safe) |
| `jsonio.py` | strict `read_json` / `parse_json_text`: BOM ok; duplicate keys, NaN/Infinity, `1e999`, huge ints, deep nesting → `ConfigFileError` |
| `contract.py` | `MessageKind`, cached validators over the frozen contract, `schema_violations` (sorted by RFC 6901 path, message), `validate_message`, `json_pointer` |
| `floors.py` | immutable `Floors` (range or list form, O(1) membership, huge ranges never expanded) |
| `building.py` | `BoardingTimeParams`, `Elevator`, `BuildingType`, `BuildingMetadata`, `Building` (`elevator`, `has_elevator`, `index_of`, `eligible_elevators`, `lobby_floor`), `SimulationConfig`; `from_contract` / `to_contract` |
| `rules.py` | `config_rule_violations` — rules 1–5, 7 on the raw dict, follow-on errors skipped; `request_violations` (rule 6), `response_violations` (rule 8 + request_id match) |
| `config_loader.py` | `load_simulation_config` / `parse_simulation_config`: read → schema → rules → model |
| `messages.py` | `Request`, `Response`, `ElevatorState` (validated on read, fixed key order on write) |
| `passenger.py` | `Passenger` (`current_request_id`, `retry`, `to_request`), `Stop` |
| `rng.py` | `SimulationRandom(seed)` (`keyed_normal(purpose, key)`, `stream(name)`), `boarding_time`, `passenger_weight` — keyed per R7 |
| `runtime_config.py` | `TrafficProfile`, `DispatcherName`, `TrafficParams`, `WeightDistribution`, `DispatcherParams`, `Esp32Params`, `GuiParams`, `RuntimeConfig.to_dict`; `load_runtime_config` / `parse_runtime_config` (R9 merge over defaults) |

Runtime files: `config/runtime_config.schema.json` (byte copy of the plan's draft),
`config/runtime_config.default.json`; documented in `docs/runtime-config.md`.

Guard tests: `tests/contract/test_contract_untouched.py` (SHA-256 of `contracts/`),
`tests/unit/model/test_no_global_random.py`, `tests/unit/model/test_no_file_writes.py` (AST scans).

## Where we are

- Current phase: **Phase 8 — Polish**, everything done except the last task.
- Next task: **T030** — run the full `quickstart.md` validation (§1–§6), including
  `git diff --exit-code main -- contracts/`, and record the results in the PR description. It needs the
  feature PR, so it waits until the user asks for the PR. §4 and §5 were already run (T023, T025).
- After T030 the feature is complete; the PR must also raise the partner items below.
- No pull request is open. Open one only when the user asks.

## Decisions and reasons

**Clarify (spec.md, session 2026-12-03)**
- Q1 boarding time = keyed on (seed, original request id), one z per passenger, the serving elevator's
  mean/std/min, same value for boarding and alighting — results must not depend on draw order or on which
  elevator a dispatcher picks.
- Q2 tie-break = first elevator in config.json order; ids are never compared as text — "E10" vs "E2" text
  order is surprising and the config order is explicit. Constitution, CLAUDE.md and `docs/spec-source.md`
  were amended to match.
- Q3 passenger weight = Normal clamped to [min, max], defaults 75/15/40/150 — simple and bounded.
- Q4 runtime config = all keys optional, defaults from a committed default file, resolved values recorded
  per run — runs stay reproducible without a full file.

**Plan (plan.md, research.md)**
- OQ-2: randomness wording changed to "keyed on the original request id" (matches Q1).
- OQ-3: Dispatcher gets `configure(config: SimulationConfig)` before `assign(...)`, matching the contract's
  message order; `assign` before `configure` is an error (constitution 1.1.0, CLAUDE.md).
- OQ-4: the engine always fills `persons` and `load_kg` in ElevatorState (needed for capacity checks).
- R2 Floors keeps its contract form; R3 frozen slots dataclasses + tuples; R4 strict JSON; R5 validate
  single messages with a wrapper schema over the contract's `$defs` (never copy the contract);
  R6 rules 1–5, 7 on the raw dict (keeps JSON paths), rules 6, 8 on model objects.

**Analyze**
- Run 1 (9 fixes applied): C1 merge each test task with its implementation (constitution: every task ends
  green); M1 define "truncated at min" as censoring `max(min, x)`; M2 add CSV-row message tests;
  M3 add write-safety tests; M4 mark shared files [S].
  L1: the plan's FR-016 check names the hash guard (T008) plus the git diff check (plan.md).
  L2: Violation has no built-in sort order; code sorts with explicit keys (T004).
  L3: the cross-process randomness test runs sys.executable, not uv run (T024).
  L4: the SC-006 timing test warms up first, then times only parse_simulation_config (T012).
- Run 2: F1 quickstart §2 needs `eligible_elevators`, so T013 runs a reduced §2 and T017 the full one;
  U1 add the AST no-write guard; I1 align the plan's test tree. F2 (shared ownership) not changed in files —
  the user notes it in the PR.

**Made during implementation (all after an ECC review)**
- `Floors.to_contract()` returns a list ascending (equality by value); range/list form is kept.
- Real-valued fields come back as floats (`1000` → `1000.0`): equal values, not byte-identical JSON text.
- Messages reject non-finite `time_s`/`load_kg` (Python `json` accepts `Infinity`; the schema allows it).
- Whole-number floats in integer fields become `int`; non-whole floats and bools are rejected.
- The no-write guard cannot catch `Path.replace` (indistinguishable from `str.replace`); `os.replace` is caught.
- Default schema path is the repo's `contracts/` (R5); pass `schema_path` for other layouts.
- Rules 6/8 return paths relative to the message (`/src`, `/dst`, `/elevator_id`, `""`); config violations
  stay absolute (`/building/...`). A Response for another request_id is reported with `rule=None`.
  All rule results use one sort key: rule number (unnumbered last), then numeric path.
- Request rule 6: `src == dst` → `/dst`; a floor no elevator stops at → `/src` or `/dst` (checked once
  when equal); each floor served but no single elevator for both → `""`.
- Runtime config: errors come in three rounds (keys, then values, then weight `min ≤ mean ≤ max`), all
  `Violation("runtime", None, path, …)`; the defaults file is validated on its own first and its errors
  name the defaults file. A file holding JSON `null` is rejected (not "no file"). NaN/inf from Python
  callers are rejected. Numbers keep their JSON type so `to_dict()` of the defaults prints the default
  file exactly (quickstart §4 verified); `port`/`timeout_ms` become ints. `DispatcherParams` itself
  rejects a `Remote` fallback.
- `contract._pointer_from_parts` became public `json_pointer` (reused by the runtime loader).
- Keyed randomness follows R7 exactly, with one fix: for the single top 53-bit value,
  `(2**53 - 1) + 0.5` rounds to `2**53` in a float, so u would be 1.0 and `inv_cdf` would fail; u is capped
  at `1 - 2**-53` (`rng._uniform_from_bits`). research.md R7 was amended to the capped formula.
- `keyed_normal` rejects a `purpose` containing `|` or equal to `"stream"` (reserved for `stream(name)`),
  so no two inputs hash the same text. Seeds must be `int` (not bool); keys must be `str`.
- Golden values pinned in `test_rng.py` (seed 42: weight z for R17 = -1.7388273312798717) catch drift
  across Python versions or platforms; the cross-process test runs `sys.executable` with `PYTHONPATH`
  set to `src` and a different `PYTHONHASHSEED`.
- Quickstart §5 (seed 42, R17, E1): `0.9412167020030902 48.917590030801925` in two processes;
  seed 43 differs.
- T026's API test parses the ```python blocks of `contracts/python-api.md` (28 classes, 11 functions,
  36 methods, exact counts) and checks export, own docstring and complete type hints both ways
  (every documented name is exported, every export is documented). Update the counts when the doc grows.
- `README.md` (was empty) now covers the model package, links and quickstart; it says only feature 001
  is implemented.
- T028: coverage 99% → 100% (direct `Floors` list checks; `_merge` lost guards that the earlier
  defaults validation made unreachable).
- T029 final review (python-reviewer + code-reviewer): no CRITICAL/HIGH; all 8 contract rules match
  CONTRACT.md §13; size limits met (largest module 329 lines, longest function 33). One MEDIUM fixed:
  `parse_simulation_config` now rejects NaN/inf from Python callers (the schema allows inf), reported like
  messages before the rules run.
- T029 MEDIUM/LOW findings left open on purpose (decide in a later feature if needed):
  validation happens at the `from_contract` / `parse_*` boundary only — most dataclasses do not
  re-validate when built directly (exceptions: `Floors`, `Passenger`, `DispatcherParams`);
  runtime-config numbers keep their JSON type (`int` stays `int`); `read_json` has no file-size cap;
  `Building._index` is a private mutable dict; `Floors.issubset`/`missing_from` overlap with the rule
  helpers in `rules.py` (both are public API, so kept).

## Waiting for the partner (raise in the feature 001 PR)

1. **OQ-1** — the `runtime_config.json` five-section layout and key names
   (`config/runtime_config.schema.json`, `docs/runtime-config.md`) are a new shared interface.
2. **Constitution 1.1.0** — MINOR bump (not PATCH): tie-break by config order, keyed randomness wording,
   Dispatcher `configure` before `assign`, engine always fills `persons`/`load_kg`. Needs both partners.
3. **Shared model files [S]** — every `assignment_3.model` module except `passenger.py` ([A], Track A) is
   shared and editable by both tracks (analyze finding F2).

## Working rules (from CLAUDE.md)

Commit after every task; push at the end of every phase and when the user stops for the day; PR only on
request. Never edit `contracts/`. Ask before touching the other track's files. Windows/PowerShell.

## Prompt to continue

```text
/speckit-implement Continue feature 001-core-model-and-config with T030 (Phase 8) once the user asks for the PR. Read docs/HANDOFF.md
and CLAUDE.md first. Work through tasks.md in order. For each task: write the failing test first (ECC TDD
workflow), implement the minimum to pass, run `uv run pytest` and `uv run ruff check`, then run the ECC
code-review agent on the diff and fix its findings. Tick the task in tasks.md and commit with a
conventional commit message. Push at the end of each phase. Stop after each phase of tasks.md and
summarize what was done and what is next.
```
