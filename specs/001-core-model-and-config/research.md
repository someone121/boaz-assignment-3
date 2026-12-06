# Research: Core Domain Model and Configuration (001)

All Technical Context items were resolvable from CLAUDE.md, the constitution, the contract and the
clarified spec; no NEEDS CLARIFICATION remain. Each decision below records what was chosen, why, and
what was rejected.

## R1. Where the code lives (layering)

- **Decision**: Everything in this feature goes in the `model` layer: `src/assignment_3/model/`
  (domain classes, contract validation, config loaders, keyed randomness).
- **Rationale**: Constitution III fixes the layers as `model / generator / dispatch / engine / gui / comms`.
  Loading and validating configuration produces model objects and is needed by every other layer, so
  it is part of the foundation, not a new layer.
- **Alternatives rejected**: separate `config/` and `rng/` packages (would add layers the constitution
  does not list); putting randomness in `engine` (the generator, a Track B component, also needs it).

## R2. Floors representation

- **Decision**: An immutable `Floors` value that remembers its contract form (range or list). A range is
  stored as `(min, max)` with O(1) membership and is expanded lazily only when the full ascending tuple is
  requested. A list is stored as a sorted tuple plus a frozenset.
- **Rationale**: keeps `{min, max}` ranges cheap, gives O(1) membership in both forms, and preserves the
  original form so `SimulationConfig.to_dict()` reproduces the contract input (needed later to send the
  SimulationConfig to the ESP32 unchanged).
- **Alternatives rejected**: always expanding to a set (loses the original form); a plain `range` object
  (cannot represent explicit lists).

## R3. Immutability

- **Decision**: `@dataclass(frozen=True, slots=True)` for every model class; collections stored as tuples.
  Optional fields are `None` when absent.
- **Rationale**: FR-009 (configuration objects never change after loading); frozen values are safe to
  share between the engine, the dispatchers and the GUI, and they compare and hash by value, which makes tests simple.
- **Alternatives rejected**: pydantic or attrs models (extra dependency, which Constitution VII
  forbids without need); mutable dataclasses (accidental mutation would break determinism).

## R4. JSON parsing details

- **Decision**: Read files with encoding `utf-8-sig` (a BOM is tolerated). Parse with an
  `object_pairs_hook` that rejects duplicate keys, and a `parse_constant` that rejects `NaN`/`Infinity`.
  Whole-number floats in integer fields (e.g. `1.0`, which JSON Schema 2020-12 accepts as an integer)
  are normalized to `int` when building the model.
- **Rationale**: edge cases in the spec (BOM accepted, duplicate keys ambiguous); `NaN` would compare
  unpredictably and break determinism.
- **Alternatives rejected**: the default `json.load` (silently keeps the last duplicate key).

## R5. Structural validation against the frozen contract

- **Decision**: `jsonschema.Draft202012Validator` with the schema loaded read-only from
  `contracts/elevator-contract.schema.json`. The path is resolved relative to the repository root
  (`Path(__file__).parents[3] / "contracts" / ...`) and can be overridden by a `schema_path` argument.
  Single message types are validated by building a small wrapper schema
  `{"$schema": ..., "$defs": <contract $defs>, "$ref": "#/$defs/<Name>"}` per definition, created once and cached.
  All errors come from `iter_errors`, sorted by (JSON path, message) so the output is deterministic. For `oneOf`
  errors (Floors), the most specific sub-error from `error.context` is reported (via
  `jsonschema.exceptions.best_match`), so an unknown key inside a floor range is named, not just
  "not valid under any of the given schemas".
- **Rationale**: FR-010/FR-015; the contract must not be copied (a copy could drift) or edited.
- **Alternatives rejected**: copying the schema into the package as a resource (two sources of truth);
  hand-written structural checks (duplicates the contract, error-prone).

## R6. Semantic rules (contract section 13)

- **Decision**: Rules 1–5 and 7 run on the parsed JSON dict *after* the schema passes and *before*
  model objects are built, so every violation carries a JSON path. All violations are collected; each
  `Violation` carries its rule number. To avoid follow-on errors, rules 2 and 3 skip an elevator whose own floor
  range already failed rule 4, and rules 2 and 7 skip checks against a building range that failed rule 4.
  Rules 6 and 8 are functions over model objects (`Request`/`Response` + `Building`) that return
  violations, because they apply to messages at run time, not to the config file.
- **Rationale**: FR-011–FR-014; reporting everything at once with paths is what makes a broken config
  quick to fix; skipping the follow-on errors keeps each message about a real problem.
- **Alternatives rejected**: validating inside model constructors (would stop at the first error and
  lose JSON paths).

## R7. Keyed, order-independent randomness

- **Decision**: One `SimulationRandom(seed)` object is created from `config.seed` and passed explicitly.
  Per-passenger values use a keyed standard-normal value:
  `digest = SHA-256(f"{seed}|{purpose}|{original_request_id}")`, `k = first 8 bytes as big-endian
  unsigned >> 11` (53 bits), `u = min((k + 0.5) / 2**53, 1 - 2**-53)` (strictly inside (0, 1)),
  `z = statistics.NormalDist().inv_cdf(u)`. Purposes are `"boarding"` and `"weight"`, so the two values are
  independent. Boarding time = `max(min, mean + std * z_boarding)`, which equals `mean` exactly when `std == 0`.
  Weight = `min(max, max(min, mean + std * z_weight))`. For sequential needs of later features (e.g.
  the request generator) the same object hands out named sub-streams
  `stream(name) -> random.Random`, seeded from `SHA-256(f"{seed}|stream|{name}")`.
- **Rationale**: FR-021–FR-024 and clarification Q1: a value depends only on (seed, purpose, passenger),
  never on call order, elevator or algorithm. SHA-256 and the inverse CDF are fully specified,
  stable across runs, processes and machines, and could be reproduced in C++ if ever needed. Built-in
  `hash()` is salted per process and is never used.
- **Alternatives rejected**: one shared sequential `random.Random` (depends on order, rejected in Q1);
  `random.Random(str)` seeding (stable in CPython, but depends on a CPython detail); Box–Muller (needs
  two uniforms and trig functions; the inverse CDF is monotone and needs only one).
- **Note**: arguments to `inv_cdf` stay within [2⁻⁵⁴, 1 − 2⁻⁵³], so |z| < ~8.3, which is finite. The cap is
  needed for one value only: for `k = 2**53 - 1`, `k + 0.5` needs 54 bits and rounds up to `2**53` in a
  float, which would give `u = 1.0` and make `inv_cdf` fail. Every other `k` gives exactly
  `(k + 0.5) / 2**53`. (Found in the T024 review; implemented in `rng._uniform_from_bits`.)

## R8. Original request id of a re-request

- **Decision**: `Passenger` stores `original_request_id` explicitly, and keyed values are always taken
  from that field. No code ever parses `"R17-2"` back into `"R17"`.
- **Rationale**: the contract allows any non-empty request id (e.g. `"A-3"`), so splitting on `-` is
  ambiguous. The engine (a later feature) creates the re-request and therefore knows the original.
- **Alternatives rejected**: a regex that strips `-<digits>` (gives the wrong answer for ids that
  already contain such a suffix).

## R9. Runtime configuration format

- **Decision**: Nested JSON with five sections (`traffic`, `passenger_weight_kg`, `dispatcher`, `esp32`,
  `gui`), described by a project-owned JSON Schema `config/runtime_config.schema.json` (every key required,
  `additionalProperties: false`). Defaults live in a committed, complete `config/runtime_config.default.json`.
  Loading: read the user's file (optional) → reject unknown keys → overlay it on the defaults one section at a time
  (a key given by the user replaces the default value; sections are merged, not replaced) → validate the merged
  result against the schema, plus the cross-field checks (`min ≤ mean ≤ max`, and `fallback` not `Remote`) →
  build `RuntimeConfig`. `RuntimeConfig.to_dict()` gives the fully resolved file. The draft schema is in
  [contracts/runtime_config.schema.json](contracts/runtime_config.schema.json); implementation copies it
  to `config/`.
- **Rationale**: clarification Q4 (defaults in a file, not in code; resolved values can be recorded);
  validating with a JSON Schema reuses `jsonschema`, so no new dependency, and gives the same style of error messages as the contract.
- **Alternatives rejected**: a flat key space (less readable, and section names would be repeated as
  prefixes); defaults as Python constants (rejected in Q4); putting the schema in `contracts/` (that folder holds
  only the frozen class contract).

## R10. Error model

- **Decision**: `Violation(source, rule, path, message)` frozen value; `ConfigError(Exception)` carrying
  `path` and a tuple of violations; subclasses `ConfigFileError` (missing / unreadable / bad JSON),
  `ContractValidationError` (schema or semantic) and `RuntimeConfigError`. The message string lists
  every violation, one per line, in deterministic order.
- **Rationale**: FR-014 (report all at once, never return a partial model); a structured type lets tests
  check rule numbers exactly instead of matching text.

## R11. Test approach

- **Decision**: pytest, test-first. `tests/unit/model/` holds the class tests. `tests/contract/` holds the schema and
  semantic-rule tests, parametrized over a catalogue of invalid configs that are built in code from the example
  config (one mutation per case, so each case fails for exactly one reason). There are statistical tests for the boarding
  and weight distributions (10,000 values, fixed seed, so they are deterministic and never flaky) and a timing
  test for SC-006 (100 elevators × 200 floors, under 1 s). Coverage goal ≥ 80% (pytest-cov already in dev deps).
- **Rationale**: Constitution V; mutating one fixture is shorter than many fixture files and keeps each
  case's single cause obvious.
