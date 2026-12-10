"""Build a dispatcher by name (FR-024). Feature 004 adds SCAN, CostInsertion and Remote."""

from __future__ import annotations

from collections.abc import Callable

from assignment_3.dispatch.base import Dispatcher
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.model import DispatcherName, DispatcherParams, Esp32Params

#: One factory per implemented dispatcher: ``(params, esp32) -> new, unconfigured instance``.
_Factory = Callable[[DispatcherParams, Esp32Params | None], Dispatcher]

_FACTORIES: dict[DispatcherName, _Factory] = {
    DispatcherName.FCFS: lambda _params, _esp32: FcfsDispatcher(),
}


class UnknownDispatcherError(ValueError):
    """The requested dispatcher has no implementation yet.

    Attributes:
        name: The dispatcher that was requested.
        available: The dispatchers that can be created.
    """

    def __init__(self, name: DispatcherName, available: tuple[DispatcherName, ...]) -> None:
        """Create the error; the message lists the available dispatchers."""
        self.name = name
        self.available = available
        listed = ", ".join(str(item) for item in available)
        super().__init__(f"dispatcher '{name}' is not available yet; available: {listed}")

    def __reduce__(
        self,
    ) -> tuple[type[UnknownDispatcherError], tuple[DispatcherName, tuple[DispatcherName, ...]]]:
        """Keep ``name`` and ``available`` when pickled."""
        return (type(self), (self.name, self.available))


def available_dispatchers() -> tuple[DispatcherName, ...]:
    """Return the dispatchers that can be created, in ``DispatcherName`` order."""
    return tuple(name for name in DispatcherName if name in _FACTORIES)


def create_dispatcher(params: DispatcherParams, *, esp32: Esp32Params | None = None) -> Dispatcher:
    """Create a new, unconfigured dispatcher of the kind ``params.name``.

    Args:
        params: The dispatcher choice from runtime_config.json; ``alpha`` and ``fallback`` go to
            the dispatchers that use them.
        esp32: The ESP32 link from runtime_config.json, used only by the Remote dispatcher
            (feature 004); every other dispatcher ignores it.

    Returns:
        A new instance; call ``configure`` before ``assign``.

    Raises:
        UnknownDispatcherError: If ``params.name`` has no implementation yet.
    """
    factory = _FACTORIES.get(params.name)
    if factory is None:
        raise UnknownDispatcherError(params.name, available_dispatchers())
    return factory(params, esp32)
