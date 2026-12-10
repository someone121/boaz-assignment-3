# Public API Contract: `assignment_3.model` (feature 001)

This is the interface feature 001 exposes to every later feature (generator, dispatchers, engine, GUI,
comms). It is a **shared interface** (constitution, Governance): after merge, changes need approval
from both partners in a PR. Everything listed is importable from `assignment_3.model`; anything
else is internal. Every public class and method has type hints and a docstring.

Legend: **[A]** owned by Track A, **[S]** shared foundation used and editable by both tracks (changes after
merge need approval from both partners). Items: assignment item numbers.

File ownership: `passenger.py` is [A]; every other module of `assignment_3.model` (`floors.py`,
`building.py`, `messages.py`, `errors.py`, `jsonio.py`, `contract.py`, `rules.py`, `config_loader.py`,
`runtime_config.py`, `rng.py`) is [S].

## Floors and configuration classes — items 4, 6

```python
class FloorsForm(StrEnum):
    RANGE = "range"
    LIST = "list"

@dataclass(frozen=True, slots=True)
class Floors:                                                     # [S]
    """Set of integer floors in contract form: inclusive range or explicit list."""
    form: FloorsForm
    lowest: int
    highest: int

    @classmethod
    def from_range(cls, min_floor: int, max_floor: int) -> "Floors": ...   # ValueError if max < min
    @classmethod
    def from_list(cls, floors: Iterable[int]) -> "Floors": ...            # ValueError if empty/duplicates
    @classmethod
    def from_contract(cls, data: Mapping[str, int] | Sequence[int]) -> "Floors": ...
    def to_contract(self) -> dict[str, int] | list[int]: ...             # original form preserved
    @property
    def values(self) -> tuple[int, ...]: ...                              # ascending
    def __contains__(self, floor: object) -> bool: ...                    # O(1) for both forms
    def __iter__(self) -> Iterator[int]: ...                              # ascending
    def __len__(self) -> int: ...
    def issubset(self, other: "Floors") -> bool: ...
    def missing_from(self, other: "Floors") -> tuple[int, ...]: ...       # floors of self not in other (rule 2 message)

@dataclass(frozen=True, slots=True)
class BoardingTimeParams:                                          # [S]
    mean: float
    std: float
    min: float

@dataclass(frozen=True, slots=True)
class Elevator:                                                    # [S]
    id: str
    floors: Floors
    initial_floor: int
    max_weight_kg: float
    max_persons: int
    door_open_s: float
    door_close_s: float
    max_speed_floors_per_s: float
    acceleration_floors_per_s2: float
    boarding_time_s: BoardingTimeParams

    def stops_at(self, floor: int) -> bool: ...
    def serves(self, src: int, dst: int) -> bool: ...                     # stops at both
    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Elevator": ...
    def to_contract(self) -> dict[str, Any]: ...

class BuildingType(StrEnum):
    OFFICE = "office"; RESIDENTIAL = "residential"; HOTEL = "hotel"; HOSPITAL = "hospital"; MIXED = "mixed"

@dataclass(frozen=True, slots=True)
class BuildingMetadata:                                            # [S]
    building_type: BuildingType | None = None
    lobby_floor: int | None = None
    occupants: int | None = None
    timezone: str | None = None
    notes: str | None = None

@dataclass(frozen=True, slots=True)
class Building:                                                    # [S]
    name: str
    floors: Floors
    elevators: tuple[Elevator, ...]
    address: str | None = None
    metadata: BuildingMetadata | None = None

    def elevator(self, elevator_id: str) -> Elevator: ...                 # KeyError if unknown
    def has_elevator(self, elevator_id: str) -> bool: ...
    def index_of(self, elevator_id: str) -> int: ...                      # config order = tie-break order
    def eligible_elevators(self, src: int, dst: int) -> tuple[Elevator, ...]: ...  # config order
    @property
    def lobby_floor(self) -> int | None: ...

@dataclass(frozen=True, slots=True)
class SimulationConfig:                                            # [S]
    seed: int
    building: Building

    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "SimulationConfig": ...  # assumes already validated
    def to_contract(self) -> dict[str, Any]: ...                          # output validates against the schema
```

`SimulationConfig` is the value passed to `Dispatcher.configure(config)` (constitution 1.1.0, Principle IV),
and `to_contract()` is the exact JSON message RemoteDispatcher sends to the ESP32 first. The Dispatcher
interface itself belongs to the dispatch feature, not to this one.

## Messages — items 4, 6 (contract sections 8–10)

```python
@dataclass(frozen=True, slots=True)
class Request:                                                     # [S]
    request_id: str
    time_s: float
    src: int
    dst: int
    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Request": ...     # validates (schema) first
    def to_contract(self) -> dict[str, Any]: ...

@dataclass(frozen=True, slots=True)
class Response:                                                    # [S]
    request_id: str
    elevator_id: str
    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "Response": ...
    def to_contract(self) -> dict[str, str]: ...

@dataclass(frozen=True, slots=True)
class ElevatorState:                                               # [S]
    elevator_id: str
    time_s: float
    floor: int
    queue: tuple[int, ...]
    persons: int | None = None
    load_kg: float | None = None
    @property
    def is_idle(self) -> bool: ...                                        # queue is empty
    @classmethod
    def from_contract(cls, data: Mapping[str, Any]) -> "ElevatorState": ...
    def to_contract(self) -> dict[str, Any]: ...                          # omits None optionals
```

## Run-time domain — item 4

```python
@dataclass(frozen=True, slots=True)
class Passenger:                                                   # [A]
    original_request_id: str
    original_time_s: float
    src: int
    dst: int
    weight_kg: float
    attempt: int = 1
    @property
    def current_request_id(self) -> str: ...                              # "R17", "R17-2", ...
    def retry(self) -> "Passenger": ...                                   # attempt + 1, all else equal
    def to_request(self, time_s: float) -> Request: ...                   # Request with current id

@dataclass(frozen=True, slots=True)
class Stop:                                                        # [A]
    floor: int
    boarding: tuple[str, ...] = ()
    alighting: tuple[str, ...] = ()
```

## Loading and validation — item 6 [S]

```python
@dataclass(frozen=True, slots=True)
class Violation:
    source: Literal["parse", "schema", "semantic", "runtime"]
    rule: int | None          # 1..8 for contract section 13 rules, else None
    path: str                 # e.g. "/building/elevators/1/initial_floor", "" for the root
    message: str

class ConfigError(Exception):
    path: Path | None
    violations: tuple[Violation, ...]
class ConfigFileError(ConfigError): ...
class ContractValidationError(ConfigError): ...
class RuntimeConfigError(ConfigError): ...

class MessageKind(StrEnum):
    SIMULATION_CONFIG = "SimulationConfig"; ELEVATOR_STATE = "ElevatorState"; REQUEST = "Request"
    RESPONSE = "Response"; REQUESTS_CSV_ROW = "RequestsCsvRow"; OUTPUT_CSV_ROW = "OutputCsvRow"

def load_simulation_config(path: Path | str, *, schema_path: Path | None = None) -> SimulationConfig: ...
def parse_simulation_config(data: Any, *, schema_path: Path | None = None) -> SimulationConfig: ...
    # both: parse → schema → rules 1-5, 7 → model; raise ConfigFileError / ContractValidationError

def schema_violations(kind: MessageKind, data: Any, *, schema_path: Path | None = None) -> tuple[Violation, ...]: ...
def validate_message(kind: MessageKind, data: Any, *, schema_path: Path | None = None) -> None: ...
    # raises ContractValidationError with all schema violations

def config_rule_violations(data: Mapping[str, Any]) -> tuple[Violation, ...]: ...   # rules 1-5, 7 on raw dict
def request_violations(request: Request, building: Building) -> tuple[Violation, ...]: ...           # rule 6
def response_violations(response: Response, request: Request, building: Building) -> tuple[Violation, ...]: ...  # rule 8 (+ unknown id, mismatched request_id)

def load_runtime_config(path: Path | str | None = None, *, defaults_path: Path | None = None) -> RuntimeConfig: ...
def parse_runtime_config(data: Mapping[str, Any] | None, *, defaults_path: Path | None = None) -> RuntimeConfig: ...
```

Ordering guarantee: violations are returned in a deterministic order (schema: by path then message;
semantic: by rule number, then path).

## Runtime configuration classes — item 6 [S]

```python
class TrafficProfile(StrEnum): UP_PEAK = "up_peak"; DOWN_PEAK = "down_peak"; LUNCH = "lunch"; INTER_FLOOR = "inter_floor"
class DispatcherName(StrEnum): FCFS = "FCFS"; SCAN = "SCAN"; COST_INSERTION = "CostInsertion"; REMOTE = "Remote"

@dataclass(frozen=True, slots=True)
class TrafficParams: profile: TrafficProfile; arrival_rate_per_s: float; duration_s: float
@dataclass(frozen=True, slots=True)
class WeightDistribution: mean: float; std: float; min: float; max: float
@dataclass(frozen=True, slots=True)
class DispatcherParams: name: DispatcherName; alpha: float; fallback: DispatcherName
@dataclass(frozen=True, slots=True)
class Esp32Params: host: str; port: int; timeout_ms: int
@dataclass(frozen=True, slots=True)
class GuiParams: speed_factor: float

@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    traffic: TrafficParams
    passenger_weight_kg: WeightDistribution
    dispatcher: DispatcherParams
    esp32: Esp32Params
    gui: GuiParams
    def to_dict(self) -> dict[str, Any]: ...       # fully resolved; loads back to an equal RuntimeConfig
```

File format: [runtime_config.schema.json](runtime_config.schema.json).

## Seeded randomness — supports items 7 and 8 (parameters from item 6)

```python
class SimulationRandom:                                            # [S]
    """The single seeded source of randomness for a run. Create once from config.seed; pass explicitly."""
    def __init__(self, seed: int) -> None: ...
    @property
    def seed(self) -> int: ...
    def keyed_normal(self, purpose: str, key: str) -> float: ...          # standard normal, pure function
    def stream(self, name: str) -> random.Random: ...                     # independent sequential sub-stream

def boarding_time(rng: SimulationRandom, passenger_original_id: str, params: BoardingTimeParams) -> float: ...
    # max(params.min, params.mean + params.std * rng.keyed_normal("boarding", passenger_original_id))
def passenger_weight(rng: SimulationRandom, original_request_id: str, dist: WeightDistribution) -> float: ...
    # min(dist.max, max(dist.min, dist.mean + dist.std * rng.keyed_normal("weight", original_request_id)))
```

Guarantees for consumers:

- Same `(seed, purpose, key)` gives the same float in every run, process and machine; call order is irrelevant.
- `stream(name)` returns a *new* `random.Random` each call, always starting from the same state for that name.
  The caller (e.g. the engine or generator) owns it after the call.
- No module in `assignment_3` may import or call the global `random` functions (enforced by a test that
  scans the source).
