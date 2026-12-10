# Contract: Request Generator API and CLI (feature 002, item 7)

The public surface of `assignment_3.generator`. Feature 003 (simulator tests) and feature 004 (experiment runs)
may rely on exactly this. Everything else in the package is private.

## Python API

```python
from assignment_3.generator import (
    DEFAULT_OUTPUT, MAX_EXPECTED_REQUESTS, PROFILE_SHARES, STREAM_NAME,
    RequestGenerationError, TripKind, TripTable,
    generate_requests, lobby_floor, requests_csv_text, write_requests_csv,
)
```

### Constants

```python
STREAM_NAME: Final[str] = "generator.requests"
MAX_EXPECTED_REQUESTS: Final[int] = 1_000_000
DEFAULT_OUTPUT: Final[Path] = Path("data/requests.csv")
PROFILE_SHARES: Final[Mapping[TrafficProfile, tuple[tuple[TripKind, float], ...]]]  # data-model.md table
```

### `class TripKind(StrEnum)`

`FROM_LOBBY = "from_lobby"`, `TO_LOBBY = "to_lobby"`, `BETWEEN = "between"`, `ANY = "any"`.

### `def lobby_floor(building: Building) -> int`

The metadata's `lobby_floor` if given; else `0` if it is a building floor; else the lowest building floor.

### `@dataclass(frozen=True, eq=False) class TripTable`

```python
lobby: int
pairs: Mapping[TripKind, tuple[tuple[int, int], ...]]

@classmethod
def for_building(cls, building: Building) -> "TripTable": ...
@property
def is_empty(self) -> bool: ...
```

Every list is sorted by `(src, dst)` and holds only servable pairs (`src ≠ dst`, at least one elevator stops at
both). `pairs[TripKind.ANY]` is the union of the other three.

### `class RequestGenerationError(Exception)`

`str(error)` is a one-line, user-readable message.

### `def generate_requests(config: SimulationConfig, traffic: TrafficParams) -> tuple[Request, ...]`

Pure: no file access, no global state. Same arguments → equal result on every call and machine.

- Ids `R1…Rn` in order; `time_s` strictly increasing, two decimals, in `[0, traffic.duration_s)`.
- Every request satisfies `request_violations(request, config.building) == ()`.

Raises `RequestGenerationError` when `traffic.arrival_rate_per_s * traffic.duration_s > MAX_EXPECTED_REQUESTS`
(checked first) or when the building has no servable pair.

### `def requests_csv_text(requests: Sequence[Request]) -> str`

The full file text: header `request_id,time_s,src,dst`, one row per request in the given order,
`time_s` as `f"{time_s:.2f}"`, `\n` line endings, final newline. Does not sort. Raises `ValueError` for a row
that cannot be written plainly: an empty `request_id` or one with a comma, quote or line break, or a negative or
non-finite `time_s` (the contract allows any non-empty `request_id`).

### `def write_requests_csv(path: Path | str, requests: Sequence[Request]) -> Path`

Creates missing parent folders, writes `requests_csv_text(requests)` as UTF-8 (no BOM) atomically (temporary file
in the same folder + replace), returns the path written. Raises `ValueError` (from the text, before anything is
created) or `OSError`; no partial file is left and an existing file is unchanged.

## Command line

```text
python -m assignment_3.generator --config PATH [--runtime PATH] [--out PATH]
```

| Option | Required | Default | Meaning |
|---|---|---|---|
| `--config` | yes | — | `config.json` (seed + building), loaded with `load_simulation_config` |
| `--runtime` | no | committed defaults | `runtime_config.json`; only its `traffic` section is used |
| `--out` | no | `data/requests.csv` | output file |

| Exit | When | Output |
|---|---|---|
| 0 | file written | stdout: `wrote <n> requests (<profile>) to <path>` |
| 1 | invalid config/runtime (every reported problem), generation error, write error | stderr: one `error: <message>` line per problem; nothing written |
| 2 | bad arguments | argparse usage message on stderr |

`assignment_3.generator.cli.main(argv: Sequence[str] | None = None) -> int` runs the command and returns the exit
code (used by tests and by `__main__`).
