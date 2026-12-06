# Runtime configuration (`runtime_config.json`)

> **Status: awaiting partner approval (plan OQ-1).** The five-section layout and the key names below are a
> new shared interface between Track A and Track B. Both partners approve them in the feature 001 pull
> request. Until then, treat names as provisional.

`config.json` holds only `seed` and `building` (the frozen class contract). Every other run parameter
lives in the project-owned `runtime_config.json`, described here. The schema is the plan's draft
`specs/001-core-model-and-config/contracts/runtime_config.schema.json`, copied to `config/`.

| File | Role |
|---|---|
| `config/runtime_config.default.json` | Committed defaults. Complete: every key is present. |
| `config/runtime_config.schema.json` | JSON Schema 2020-12 for the fully resolved file. Every key required, no extra keys. |
| your `runtime_config.json` | Optional. Any subset of the keys below. |

Code: `src/assignment_3/model/runtime_config.py` is a **shared [S] module**: both tracks read it, and a change
needs both partners' approval.

## Keys

| Key | Meaning | Type / range | Default | Consumed by |
|---|---|---|---|---|
| `traffic.profile` | Arrival pattern of passengers | `up_peak`, `down_peak`, `lunch`, `inter_floor` | `up_peak` | Request generator (Track B) |
| `traffic.arrival_rate_per_s` | Mean number of new requests per second | number > 0 | `0.2` | Request generator (Track B) |
| `traffic.duration_s` | Length of the generated request stream, in seconds | number > 0 | `3600` | Request generator (Track B) |
| `passenger_weight_kg.mean` | Mean passenger weight (kg) | number > 0 | `75` | Engine capacity check (Track A), via keyed randomness |
| `passenger_weight_kg.std` | Standard deviation of the weight (kg) | number ≥ 0 | `15` | Engine (Track A) |
| `passenger_weight_kg.min` | Lowest weight; draws below are clamped up | number > 0, ≤ `mean` | `40` | Engine (Track A) |
| `passenger_weight_kg.max` | Highest weight; draws above are clamped down | number ≥ `mean` | `150` | Engine (Track A) |
| `dispatcher.name` | Dispatch algorithm for the run | `FCFS`, `SCAN`, `CostInsertion`, `Remote` | `CostInsertion` | Dispatcher selection (Track B) |
| `dispatcher.alpha` | Weight of the cost term in CostInsertion | number ≥ 0 | `1.0` | CostInsertion (Track B) |
| `dispatcher.fallback` | Local dispatcher used when `Remote` times out or fails | `FCFS`, `SCAN`, `CostInsertion` (never `Remote`) | `CostInsertion` | RemoteDispatcher (Track B) |
| `esp32.host` | ESP32 address for the TCP link | non-empty string | `"192.168.4.1"` | RemoteDispatcher (Track B) |
| `esp32.port` | ESP32 TCP port | integer 1–65535 | `5000` | RemoteDispatcher (Track B) |
| `esp32.timeout_ms` | Longest wait for one ESP32 reply before falling back | integer > 0 | `200` | RemoteDispatcher (Track B) |
| `gui.speed_factor` | Initial GUI speed: simulated seconds per real second (the GUI can change it live) | number > 0 | `1.0` | GUI (Track A) |

"Consumed by" names components, because the features that build them have no numbers yet.

The weight distribution is Normal(`mean`, `std`) clamped to [`min`, `max`], fixed in clarification Q3. The
other defaults are starting values to be tuned in the item 12 experiments. Change them by editing the
default file, never in code.

## Defaults and overrides

1. With no file, or with `{}`, every value comes from `config/runtime_config.default.json`.
2. A user file is merged **section by section**. A key you give replaces the default for that key only.
   The rest of the section keeps its defaults. For example, this changes only the arrival rate:

   ```json
   { "traffic": { "arrival_rate_per_s": 0.5 } }
   ```

3. The merged result must pass `config/runtime_config.schema.json`. Then the code checks
   `passenger_weight_kg.min ≤ mean ≤ max`.
4. Problems raise a `RuntimeConfigError`, with the JSON path of each field (e.g. `/esp32/port`).
   All problems of one kind are reported together, in three rounds:
   - **key problems** — an unknown key (top level or inside a section), a section that is not an object,
     or a document that is not an object (a file holding `null` or a list is not the same as no file);
   - **value problems** — wrong types, out-of-range values, a `Remote` fallback;
   - **the weight check** `min ≤ mean ≤ max`.

   Fixing one round can show the next. Problems in the defaults file itself are reported against that
   file. A file that is missing, unreadable, not valid UTF-8 or not strict JSON (duplicate keys, `NaN`)
   raises `ConfigFileError`; so does an invalid schema file.
5. Loading never writes any file. `RuntimeConfig.to_dict()` gives the fully resolved values. Save them with
   a run's outputs; loading that file again gives the same `RuntimeConfig`.

```python
from assignment_3.model import load_runtime_config

config = load_runtime_config("runtime_config.json")   # or load_runtime_config() for defaults only
config.traffic.arrival_rate_per_s, config.dispatcher.name, config.to_dict()
```

## Adding keys

A later feature that needs a new parameter adds it through its own pull request. It updates three places
together: `config/runtime_config.schema.json`, `config/runtime_config.default.json`, and this table. Both
partners approve the change, because the module is shared.
