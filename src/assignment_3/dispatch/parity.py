"""Golden parity vectors and soak inputs: file I/O and replay (feature 004, T014).

Covers assignment item 11 (the dispatcher gives identical answers in Python and on the ESP32),
spec FR-021 and research R9. The file format is in
``specs/004-dispatchers/contracts/parity-vectors.md``: JSON lines, a header first, then the
contract messages in protocol order, each ``Request`` followed by its expected ``Response`` and a
``score_gap`` annotation.

Writing is byte-stable: compact JSON, LF endings, a final newline, ``to_contract()`` key order.
Strict files (``numbers: "exact"``, and soak inputs of the ``parity`` building) refuse any number
of a contract line that is not a multiple of 1/1024, is not below 2**14, or is not written exactly.

This module imports only the standard library, ``assignment_3.model`` and
``assignment_3.dispatch.common``; the dispatcher registry is imported lazily by the default
replay path.
"""

import importlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal, Protocol, cast

from assignment_3.dispatch.common import Decision
from assignment_3.model import (
    ConfigError,
    DispatcherName,
    DispatcherParams,
    ElevatorState,
    Request,
    Response,
    SimulationConfig,
    parse_simulation_config,
)

_REGISTRY_MODULE: Final = "assignment_3.dispatch.registry"
_EXACT_LIMIT: Final = 2**14
_EXACT_STEP: Final = 1024
_HEADER_KEYS: Final = (
    "parity_vector",
    "algorithm",
    "params",
    "scenario",
    "building",
    "numbers",
    "near_ties",
)
_INPUTS_KEYS: Final = ("parity_inputs", "scenario", "building", "source")
_GAP_KEYS: Final = ("request_id", "best", "second", "relative_gap", "near_tie")
_EXACT_BUILDINGS: Final = ("parity", "custom")


class DispatcherRegistryMissingError(RuntimeError):
    """The default replay path needs the dispatcher registry (feature 003), which is missing."""


class Replayable(Protocol):
    """The part of a dispatcher that a replay uses."""

    def configure(self, config: SimulationConfig) -> None:
        """Start or reset the dispatcher with a configuration."""

    def assign(self, request: Request, elevator_states: Sequence[ElevatorState]) -> Response:
        """Choose an elevator for the request."""


@dataclass(frozen=True, slots=True)
class VectorHeader:
    """Line 1 of a parity vector file.

    Attributes:
        parity_vector: Format version (1).
        algorithm: The dispatcher algorithm; never ``Remote``.
        params: ``{"alpha": x}`` for CostInsertion, else ``{}``.
        scenario: Scenario name.
        building: ``parity``, ``custom`` or ``example``.
        numbers: ``exact`` for ``parity`` and ``custom``; ``shortest`` for ``example``.
        near_ties: Number of ``score_gap`` lines flagged ``near_tie``.
    """

    parity_vector: int
    algorithm: DispatcherName
    params: Mapping[str, float]
    scenario: str
    building: Literal["parity", "custom", "example"]
    numbers: Literal["exact", "shortest"]
    near_ties: int

    def to_json(self) -> dict[str, Any]:
        """Return the header line as a dict in file key order."""
        return {
            "parity_vector": self.parity_vector,
            "algorithm": self.algorithm.value,
            "params": dict(self.params),
            "scenario": self.scenario,
            "building": self.building,
            "numbers": self.numbers,
            "near_ties": self.near_ties,
        }


@dataclass(frozen=True, slots=True)
class ScoreGap:
    """The near-tie annotation of one request (diagnostic; never sent to a dispatcher).

    Attributes:
        request_id: The request annotated.
        best: Smallest score of the deciding step.
        second: Second smallest score, or ``None`` with one candidate.
        relative_gap: Relative gap of the two scores, or ``None``.
        near_tie: Whether the gap is below ``NEAR_TIE_REL``.
    """

    request_id: str
    best: float | None
    second: float | None
    relative_gap: float | None
    near_tie: bool

    @classmethod
    def from_decision(cls, decision: Decision) -> "ScoreGap":
        """Build the annotation from a dispatcher's ``Decision``."""
        return cls(
            request_id=decision.request_id,
            best=decision.best,
            second=decision.second,
            relative_gap=decision.relative_gap,
            near_tie=decision.near_tie,
        )

    def to_json(self) -> dict[str, Any]:
        """Return the ``score_gap`` line as a dict."""
        return {
            "score_gap": {
                "request_id": self.request_id,
                "best": self.best,
                "second": self.second,
                "relative_gap": self.relative_gap,
                "near_tie": self.near_tie,
            }
        }


VectorLine = SimulationConfig | ElevatorState | Request | Response | ScoreGap
InputsLine = SimulationConfig | ElevatorState | Request


@dataclass(frozen=True, slots=True)
class InputsHeader:
    """Line 1 of a soak inputs file.

    Attributes:
        parity_inputs: Format version (1).
        scenario: Scenario name.
        building: ``parity`` or ``example``.
        source: How the file was captured.
    """

    parity_inputs: int
    scenario: str
    building: Literal["parity", "example"]
    source: str

    def to_json(self) -> dict[str, Any]:
        """Return the header line as a dict in file key order."""
        return {
            "parity_inputs": self.parity_inputs,
            "scenario": self.scenario,
            "building": self.building,
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class ReplayResult:
    """The outcome of replaying one request.

    Attributes:
        expected: The recorded ``Response``.
        actual: The replayed dispatcher's ``Response``.
        recorded_gap: The recorded ``score_gap`` annotation.
        actual_gap: The annotation from the replayed dispatcher's ``last_decision()``;
            ``None`` if it has none.
    """

    expected: Response
    actual: Response
    recorded_gap: ScoreGap
    actual_gap: ScoreGap | None


# ------------------------------------------------------------------------------ the parity building

_PARITY_DOCUMENT: Final[dict[str, Any]] = {
    "seed": 42,
    "building": {
        "name": "Ariel Tower",
        "address": "1 Science Park, Ariel",
        "floors": {"min": -2, "max": 20},
        "metadata": {
            "building_type": "office",
            "lobby_floor": 0,
            "occupants": 900,
            "timezone": "Asia/Jerusalem",
        },
        "elevators": [
            {
                "id": "E1",
                "floors": {"min": -2, "max": 20},
                "initial_floor": 0,
                "max_weight_kg": 1000,
                "max_persons": 13,
                "door_open_s": 2.0,
                "door_close_s": 2.5,
                "max_speed_floors_per_s": 0.75,
                "acceleration_floors_per_s2": 0.25,
                "boarding_time_s": {"mean": 1.25, "std": 0.25, "min": 0.25},
            },
            {
                "id": "E2",
                "floors": [0, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
                "initial_floor": 10,
                "max_weight_kg": 1600,
                "max_persons": 20,
                "door_open_s": 1.75,
                "door_close_s": 2.25,
                "max_speed_floors_per_s": 1.25,
                "acceleration_floors_per_s2": 0.375,
                "boarding_time_s": {"mean": 1.0, "std": 0.25, "min": 0.25},
            },
        ],
    },
}


def parity_config() -> SimulationConfig:
    """Return the parity building: the example building rounded to multiples of 1/8.

    The one definition of the strict vectors' building (parity-vectors.md, "Parity building"),
    validated against the contract schema.

    Returns:
        A new, validated configuration.
    """
    return parse_simulation_config(json.loads(json.dumps(_PARITY_DOCUMENT)))


# ------------------------------------------------------------------------------ number rule


def _exact_problem(value: float) -> str | None:
    """Return why a float breaks the strict number rule, or ``None`` if it keeps it."""
    if not math.isfinite(value):
        return "is not finite"
    if abs(value) >= _EXACT_LIMIT:
        return f"is not below {_EXACT_LIMIT}"
    if (value * _EXACT_STEP) != math.floor(value * _EXACT_STEP):
        return "is not a multiple of 1/1024"
    if Decimal(repr(value)) != Decimal(value):
        return "is not written exactly"
    return None


def _floats_in(value: Any) -> list[float]:
    """Collect every float (ints and bools are fine) in a JSON-like value."""
    if isinstance(value, float):
        return [value]
    if isinstance(value, Mapping):
        return [x for item in value.values() for x in _floats_in(item)]
    if isinstance(value, list | tuple):
        return [x for item in value for x in _floats_in(item)]
    return []


def _check_exact(index: int, line: Any) -> None:
    """Raise ``ValueError`` if a contract line breaks the strict number rule."""
    if isinstance(line, ScoreGap):
        return
    for number in _floats_in(line.to_contract()):
        problem = _exact_problem(number)
        if problem is not None:
            raise ValueError(
                f"line {index + 2}: number {number!r} breaks the exact number rule: it {problem}"
            )


# ------------------------------------------------------------------------------ headers


def _validate_vector_header(head: VectorHeader) -> None:
    """Raise ``ValueError`` for a header that breaks the parity-vectors.md rules."""
    if not _is_int(head.parity_vector) or head.parity_vector != 1:
        raise ValueError(f"unsupported parity_vector version: {head.parity_vector!r}")
    if not isinstance(head.scenario, str):
        raise ValueError(f"scenario must be a string, got {head.scenario!r}")
    if head.algorithm is DispatcherName.REMOTE:
        raise ValueError("algorithm Remote cannot have parity vectors")
    if head.building not in ("parity", "custom", "example"):
        raise ValueError(f"unknown building: {head.building!r}")
    expected_numbers = "exact" if head.building in _EXACT_BUILDINGS else "shortest"
    if head.numbers != expected_numbers:
        raise ValueError(
            f"numbers must be {expected_numbers!r} for building {head.building!r}, "
            f"got {head.numbers!r}"
        )
    _check_params(head)
    if not _is_int(head.near_ties) or head.near_ties < 0:
        raise ValueError(f"near_ties must be an integer >= 0, got {head.near_ties!r}")


def _is_int(value: object) -> bool:
    """Return whether the value is an ``int`` but not a ``bool``."""
    return isinstance(value, int) and not isinstance(value, bool)


def _check_params(head: VectorHeader) -> None:
    """Raise ``ValueError`` if ``params`` do not fit the algorithm (alpha rules included)."""
    if not isinstance(head.params, Mapping):
        raise ValueError(f"params must be an object, got {head.params!r}")
    if head.algorithm is not DispatcherName.COST_INSERTION:
        if head.params:
            raise ValueError(f"params of {head.algorithm.value} must be empty")
        return
    alpha = head.params.get("alpha")
    if (
        set(head.params) != {"alpha"}
        or isinstance(alpha, bool)
        or not isinstance(alpha, int | float)
    ):
        raise ValueError('params of CostInsertion must be {"alpha": <number>}')
    if not math.isfinite(alpha) or alpha < 0:
        raise ValueError(f"alpha must be finite and >= 0, got {alpha!r}")
    problem = _exact_problem(alpha) if head.numbers == "exact" else None
    if isinstance(alpha, float) and problem is not None:
        raise ValueError(f"alpha {alpha!r} breaks the exact number rule: it {problem}")


def _validate_inputs_header(head: InputsHeader) -> None:
    """Raise ``ValueError`` for an inputs header that is not valid."""
    if not _is_int(head.parity_inputs) or head.parity_inputs != 1:
        raise ValueError(f"unsupported parity_inputs version: {head.parity_inputs!r}")
    for name in ("scenario", "source"):
        if not isinstance(getattr(head, name), str):
            raise ValueError(f"{name} must be a string, got {getattr(head, name)!r}")
    if head.building not in ("parity", "example"):
        raise ValueError(f"inputs building must be 'parity' or 'example', got {head.building!r}")


def _check_near_ties(head: VectorHeader, lines: Sequence[VectorLine]) -> None:
    """Raise ``ValueError`` if ``near_ties`` differs from the flagged ``score_gap`` lines."""
    flagged = sum(1 for line in lines if isinstance(line, ScoreGap) and line.near_tie)
    if flagged != head.near_ties:
        raise ValueError(f"near_ties is {head.near_ties} but {flagged} score_gap lines are flagged")


# ------------------------------------------------------------------------------ writing


def _dump(row: Mapping[str, Any]) -> str:
    """Return one compact JSON line (without the newline)."""
    return json.dumps(row, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _line_json(line: VectorLine) -> dict[str, Any]:
    """Return the JSON object of one stream line."""
    return line.to_json() if isinstance(line, ScoreGap) else dict(line.to_contract())


def _write_rows(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write the rows as UTF-8 JSON lines with LF endings and a final newline."""
    text = "".join(_dump(row) + "\n" for row in rows)
    path.write_bytes(text.encode("utf-8"))


def write_vector(path: Path, header: VectorHeader, lines: Sequence[VectorLine]) -> None:
    """Write a parity vector file (byte-stable).

    Args:
        path: The file to create or overwrite.
        header: The header; validated first.
        lines: The stream in protocol order.

    Raises:
        ValueError: On an invalid header, a ``near_ties`` count that does not match, or, for
            ``numbers: "exact"``, a contract-line number that breaks the strict number rule.
            Nothing is written then.
    """
    _validate_vector_header(header)
    _check_near_ties(header, lines)
    if header.numbers == "exact":
        for index, line in enumerate(lines):
            _check_exact(index, line)
    _write_rows(path, [header.to_json(), *(_line_json(line) for line in lines)])


def write_inputs(path: Path, header: InputsHeader, lines: Sequence[InputsLine]) -> None:
    """Write a soak inputs file (byte-stable).

    Args:
        path: The file to create or overwrite.
        header: The header; validated first.
        lines: ``SimulationConfig``, ``ElevatorState`` and ``Request`` lines in protocol order.

    Raises:
        ValueError: On an invalid header, or, for ``building: "parity"``, a number that breaks the
            strict number rule. Nothing is written then.
    """
    _validate_inputs_header(header)
    if header.building == "parity":
        for index, line in enumerate(lines):
            _check_exact(index, line)
    _write_rows(path, [header.to_json(), *(_line_json(line) for line in lines)])


# ------------------------------------------------------------------------------ reading


def _read_rows(path: Path) -> list[Mapping[str, Any]]:
    """Parse every line of the file into a JSON object; errors name the 1-based line number."""
    text = path.read_bytes().decode("utf-8")
    if not text:
        raise ValueError(f"{path}: the file is empty")
    raw_lines = text.split("\n")
    if raw_lines[-1] == "":
        raw_lines.pop()
    rows: list[Mapping[str, Any]] = []
    for number, raw in enumerate(raw_lines, start=1):
        if "\r" in raw:
            raise ValueError(f"line {number}: carriage return found; files must use LF endings")
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number}: not valid JSON ({exc.msg})") from exc
        if not isinstance(row, dict):
            raise ValueError(f"line {number}: not a JSON object")
        rows.append(row)
    return rows


def _gap_number(number: int, value: Any) -> float | None:
    """Return a score-gap number as a float, or ``None``; reject anything else."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"line {number}: score_gap values must be finite numbers or null")
    return float(value)


def _score_gap(number: int, row: Mapping[str, Any]) -> ScoreGap:
    """Build a ``ScoreGap`` from a ``score_gap`` line."""
    body = row["score_gap"]
    if set(row) != {"score_gap"} or not isinstance(body, dict) or tuple(body) != _GAP_KEYS:
        raise ValueError(f"line {number}: malformed score_gap line")
    if not isinstance(body["request_id"], str):
        raise ValueError(f"line {number}: score_gap request_id must be a string")
    if not isinstance(body["near_tie"], bool):
        raise ValueError(f"line {number}: score_gap near_tie must be a boolean")
    best, second, relative_gap = (
        _gap_number(number, body[key]) for key in ("best", "second", "relative_gap")
    )
    return ScoreGap(body["request_id"], best, second, relative_gap, body["near_tie"])


def _decode(number: int, row: Mapping[str, Any], *, with_answers: bool) -> VectorLine:
    """Identify a body line by its keys (parity-vectors.md) and build it."""
    try:
        if "score_gap" in row and with_answers:
            return _score_gap(number, row)
        if "building" in row and "parity_vector" not in row and "parity_inputs" not in row:
            return parse_simulation_config(row)
        if "queue" in row:
            return ElevatorState.from_contract(row)
        if "src" in row:
            return Request.from_contract(row)
        if with_answers and set(row) == {"request_id", "elevator_id"}:
            return Response.from_contract(row)
    except ConfigError as exc:
        raise ValueError(f"line {number}: invalid contract message: {exc}") from exc
    raise ValueError(f"line {number}: unknown line (keys: {', '.join(row)})")


def _vector_header(row: Mapping[str, Any]) -> VectorHeader:
    """Build the vector header from line 1."""
    if tuple(row) != _HEADER_KEYS:
        raise ValueError("line 1: header keys are not the parity_vector header keys")
    try:
        algorithm = DispatcherName(row["algorithm"])
    except ValueError:
        raise ValueError(f"line 1: unknown algorithm {row['algorithm']!r}") from None
    return VectorHeader(
        parity_vector=row["parity_vector"],
        algorithm=algorithm,
        params=dict(row["params"]) if isinstance(row["params"], dict) else row["params"],
        scenario=row["scenario"],
        building=row["building"],
        numbers=row["numbers"],
        near_ties=row["near_ties"],
    )


def read_vector(path: Path) -> tuple[VectorHeader, tuple[VectorLine, ...]]:
    """Read a parity vector file.

    Args:
        path: The file to read.

    Returns:
        The validated header and the stream lines.

    Raises:
        ValueError: On an unknown or malformed line (naming its 1-based line number), an inputs
            file, an invalid header, or a ``near_ties`` count that does not match.
    """
    rows = _read_rows(path)
    if "parity_inputs" in rows[0]:
        raise ValueError("line 1: this is a soak inputs file, not a parity vector file")
    if "parity_vector" not in rows[0]:
        raise ValueError("line 1: not a parity vector header")
    head = _vector_header(rows[0])
    _validate_vector_header(head)
    lines = tuple(_decode(n, row, with_answers=True) for n, row in enumerate(rows[1:], start=2))
    _check_near_ties(head, lines)
    return head, lines


def read_inputs(path: Path) -> tuple[InputsHeader, tuple[InputsLine, ...]]:
    """Read a soak inputs file.

    Args:
        path: The file to read.

    Returns:
        The validated header and the ``SimulationConfig``, ``ElevatorState`` and ``Request`` lines.

    Raises:
        ValueError: On an unknown or malformed line (naming its 1-based line number), a vector
            file, or an invalid header.
    """
    rows = _read_rows(path)
    if "parity_vector" in rows[0]:
        raise ValueError("line 1: this is a parity vector file, not a soak inputs file")
    if tuple(rows[0]) != _INPUTS_KEYS:
        raise ValueError("line 1: not a soak inputs header")
    first = rows[0]
    head = InputsHeader(
        first["parity_inputs"], first["scenario"], first["building"], first["source"]
    )
    _validate_inputs_header(head)
    lines = tuple(_decode(n, row, with_answers=False) for n, row in enumerate(rows[1:], start=2))
    return head, cast(tuple[InputsLine, ...], lines)


# ------------------------------------------------------------------------------ replay


def _registry_factory(head: VectorHeader) -> Replayable:
    """Build the dispatcher of a header through the registry (imported lazily)."""
    message = (
        f"the dispatcher registry ({_REGISTRY_MODULE}, feature 003) is missing; "
        "pass make_dispatcher=... to replay_vector instead"
    )
    try:
        registry = importlib.import_module(_REGISTRY_MODULE)
    except ModuleNotFoundError as exc:
        if exc.name != _REGISTRY_MODULE:
            raise
        raise DispatcherRegistryMissingError(message) from exc
    create = getattr(registry, "create_dispatcher", None)
    if create is None:
        raise DispatcherRegistryMissingError(message)
    # The fallback is unused by local dispatchers; vectors never cover Remote.
    params = DispatcherParams(
        name=head.algorithm,
        alpha=float(head.params.get("alpha", 1.0)),
        fallback=DispatcherName.FCFS,
    )
    dispatcher: Replayable = create(params)
    return dispatcher


def _actual_gap(dispatcher: Replayable, request_id: str) -> ScoreGap | None:
    """Read the dispatcher's last decision as a ``ScoreGap``, if it reports one.

    Raises:
        ValueError: If the decision belongs to another request (a stale decision).
    """
    last_decision = getattr(dispatcher, "last_decision", None)
    if not callable(last_decision):
        return None
    decision = last_decision()
    if decision is None:
        return None
    if decision.request_id != request_id:
        raise ValueError(
            f"stale decision: last_decision() is for {decision.request_id!r}, not {request_id!r}"
        )
    return ScoreGap.from_decision(decision)


def _recorded_answer(
    lines: Sequence[VectorLine], index: int, asked: Request
) -> tuple[Response, ScoreGap]:
    """Return the Response and ScoreGap that must follow the request ``asked`` at ``index``."""
    where = f"line {index + 2}: request {asked.request_id!r}"
    answer = lines[index + 1] if index + 1 < len(lines) else None
    if not isinstance(answer, Response) or answer.request_id != asked.request_id:
        got = f" (found response for {answer.request_id!r})" if isinstance(answer, Response) else ""
        raise ValueError(f"{where} is not followed by its response{got}")
    annotation = lines[index + 2] if index + 2 < len(lines) else None
    if not isinstance(annotation, ScoreGap) or annotation.request_id != asked.request_id:
        raise ValueError(f"{where} is not followed by its score_gap line")
    return answer, annotation


def replay_vector(
    path: Path, *, make_dispatcher: Callable[[VectorHeader], Replayable] | None = None
) -> tuple[ReplayResult, ...]:
    """Replay a parity vector file against a dispatcher (parity-vectors.md, "Replay rule").

    ``configure`` is called on every ``SimulationConfig`` line; the ``ElevatorState`` lines since
    the last request are collected and passed to ``assign`` on each ``Request``.

    Args:
        path: The vector file.
        make_dispatcher: Builds the dispatcher from the header. ``None`` uses the registry's
            ``create_dispatcher`` (feature 003), imported lazily.

    Returns:
        One ``ReplayResult`` per request, in file order.

    Raises:
        DispatcherRegistryMissingError: If ``make_dispatcher`` is ``None`` and the registry is
            missing.
        ValueError: If the file is malformed or a request lacks its response or score gap.
    """
    head, lines = read_vector(path)
    dispatcher = (make_dispatcher or _registry_factory)(head)
    results: list[ReplayResult] = []
    states: list[ElevatorState] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if isinstance(line, SimulationConfig):
            dispatcher.configure(line)
            states = []
        elif isinstance(line, ElevatorState):
            states.append(line)
        elif isinstance(line, Request):
            expected, recorded = _recorded_answer(lines, index, line)
            actual = dispatcher.assign(line, tuple(states))
            states = []
            results.append(
                ReplayResult(expected, actual, recorded, _actual_gap(dispatcher, line.request_id))
            )
            index += 2
        else:
            raise ValueError(
                f"line {index + 2}: unexpected {type(line).__name__} for {line.request_id!r}"
            )
        index += 1
    return tuple(results)
