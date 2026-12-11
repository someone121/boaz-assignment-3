"""Build a dispatcher by name (FR-024). Feature 004 adds SCAN, CostInsertion and Remote."""

from __future__ import annotations

from collections.abc import Callable

from assignment_3.dispatch.base import Dispatcher
from assignment_3.dispatch.cost_insertion import CostInsertionDispatcher
from assignment_3.dispatch.fcfs import FcfsDispatcher
from assignment_3.dispatch.remote import LocalDispatcher, RemoteDispatcher
from assignment_3.dispatch.scan import ScanDispatcher
from assignment_3.model import DispatcherName, DispatcherParams, Esp32Params

#: One factory per implemented dispatcher: ``(params, esp32) -> new, unconfigured instance``.
_Factory = Callable[[DispatcherParams, Esp32Params | None], Dispatcher]

_LOCAL_FACTORIES: dict[DispatcherName, Callable[[DispatcherParams], LocalDispatcher]] = {
    DispatcherName.FCFS: lambda _params: FcfsDispatcher(),
    DispatcherName.SCAN: lambda _params: ScanDispatcher(),
    DispatcherName.COST_INSERTION: lambda params: CostInsertionDispatcher(alpha=params.alpha),
}


def _remote(params: DispatcherParams, esp32: Esp32Params | None) -> Dispatcher:
    """Build a RemoteDispatcher whose fallback is the local dispatcher ``params.fallback``.

    The fallback gets the same ``alpha`` (research R10). ``DispatcherParams`` (feature 001)
    already refuses a ``Remote`` fallback, so ``params.fallback`` is always a local name.
    """
    if esp32 is None:  # create_dispatcher checks first; repeated here for the type checker
        raise Esp32SettingsMissingError
    return RemoteDispatcher(esp32, fallback=_LOCAL_FACTORIES[params.fallback](params))


def _local(make: Callable[[DispatcherParams], LocalDispatcher]) -> _Factory:
    """Adapt a local factory to the ``(params, esp32)`` shape; local dispatchers ignore esp32."""
    return lambda params, _esp32: make(params)


_FACTORIES: dict[DispatcherName, _Factory] = {
    **{name: _local(make) for name, make in _LOCAL_FACTORIES.items()},
    DispatcherName.REMOTE: _remote,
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


class Esp32SettingsMissingError(ValueError):
    """``create_dispatcher`` was asked for 'Remote' without esp32 settings."""

    def __init__(self) -> None:
        """Create the error with the fixed message (research R10)."""
        super().__init__(
            "dispatcher 'Remote' needs the esp32 settings (host, port, timeout_ms); "
            "pass esp32=runtime.esp32"
        )

    def __reduce__(self) -> tuple[type[Esp32SettingsMissingError], tuple[()]]:
        """Rebuild with no arguments when pickled (the message is fixed)."""
        return (type(self), ())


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
        Esp32SettingsMissingError: If ``params.name`` is Remote and ``esp32`` is ``None``.
        UnknownDispatcherError: If ``params.name`` has no implementation yet.
    """
    if params.name is DispatcherName.REMOTE and esp32 is None:
        raise Esp32SettingsMissingError
    factory = _FACTORIES.get(params.name)
    if factory is None:
        raise UnknownDispatcherError(params.name, available_dispatchers())
    return factory(params, esp32)
