"""Error types for configuration loading and contract validation (research.md R10)."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ViolationSource = Literal["parse", "schema", "semantic", "runtime"]


@dataclass(frozen=True, slots=True)
class Violation:
    """One problem found while reading or validating a file or message.

    Attributes:
        source: Which stage found it: ``parse``, ``schema``, ``semantic`` or ``runtime``.
        rule: Contract section 13 rule number (1-8) when a contract rule is broken, else ``None``
            (e.g. a Response whose ``request_id`` does not match its Request).
        path: JSON pointer to the offending value, ``""`` for the document root. Config
            violations point from the ``config.json`` root (``/building/...``); message
            violations (rules 6 and 8, single-message schema checks) point from the root of
            that message (``/src``, ``/elevator_id``).
        message: Human-readable reason.
    """

    source: ViolationSource
    rule: int | None
    path: str
    message: str

    def __str__(self) -> str:
        """Format as ``[source rule N] path: message`` (``<root>`` for an empty path)."""
        label = self.source if self.rule is None else f"{self.source} rule {self.rule}"
        return f"[{label}] {self.path or '<root>'}: {self.message}"


class ConfigError(Exception):
    """Base error: a file or message failed to load or validate.

    It always carries every violation found, so callers see all problems at once (FR-014).
    """

    def __init__(self, violations: Iterable[Violation], path: Path | None = None) -> None:
        """Create the error.

        Args:
            violations: All violations found, in the order they should be reported.
            path: The file the violations refer to, if any.

        Raises:
            ValueError: If ``violations`` is empty.
        """
        self.violations: tuple[Violation, ...] = tuple(violations)
        if not self.violations:
            raise ValueError("a ConfigError needs at least one violation")
        self.path: Path | None = path
        super().__init__(self._format())

    def __reduce__(self) -> tuple[type["ConfigError"], tuple[tuple[Violation, ...], Path | None]]:
        """Rebuild from violations and path, so pickling and copying keep the error intact."""
        return (type(self), (self.violations, self.path))

    def _format(self) -> str:
        where = f" in {self.path}" if self.path is not None else ""
        count = len(self.violations)
        noun = "problem" if count == 1 else "problems"
        header = f"{type(self).__name__}: {count} {noun}{where}"
        return "\n".join([header, *(f"  {violation}" for violation in self.violations)])


class ConfigFileError(ConfigError):
    """The file is missing or unreadable, or is not strict, valid JSON."""


class ContractValidationError(ConfigError):
    """A config file or message breaks the class contract (schema or semantic rules)."""


class RuntimeConfigError(ConfigError):
    """The runtime configuration has unknown keys or invalid values."""
