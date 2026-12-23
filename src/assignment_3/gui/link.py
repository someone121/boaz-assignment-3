"""The ESP32 status shown with the Remote method (009 FR-001 - FR-004, item 11).

Display-free and read-only: it turns the counters of ``RemoteDispatcher`` into one line of text
and never touches the link or an answer.
"""

from __future__ import annotations

from dataclasses import dataclass

from assignment_3.dispatch import RemoteDispatcher

__all__ = ["LinkMonitor", "LinkStatus"]


@dataclass(frozen=True, slots=True)
class LinkStatus:
    """What the window says about the ESP32.

    Attributes:
        text: The status, for example ``connected, 12 answers``.
        warning: The ESP32 is not the one answering now.
    """

    text: str
    warning: bool


class LinkMonitor:
    """Follows the ESP32's answers during one run.

    The dispatcher's counters are never reset (004 FR-025), so the monitor remembers their
    values at the start of the run and shows the difference.
    """

    def __init__(self) -> None:
        """Start without a dispatcher: no status."""
        self._remote: RemoteDispatcher | None = None
        self._base = (0, 0)

    def restart(self, dispatcher: object | None) -> None:
        """Begin a new run with its counts at zero.

        Args:
            dispatcher: The run's dispatcher; only a ``RemoteDispatcher`` has a status.
        """
        self._remote = dispatcher if isinstance(dispatcher, RemoteDispatcher) else None
        self._base = self._totals()

    def status(self) -> LinkStatus | None:
        """Return the status now, or ``None`` when the method is not Remote.

        An open link does not prove that the board is deciding: after a timeout or a reply that
        cannot be used it stays open. So the latest call tells whether to warn.
        """
        if self._remote is None:
            return None
        totals = self._totals()
        calls, answered = totals[0] - self._base[0], totals[1] - self._base[1]
        missed_latest = self._remote.last_call_answered is False
        return _describe(self._remote.link_state == "up", missed_latest, calls, answered)

    def _totals(self) -> tuple[int, int]:
        """Return the calls made and the calls the ESP32 answered since the program started."""
        if self._remote is None:
            return 0, 0
        stats = self._remote.stats()
        return stats.requests, stats.remote_answers


def _describe(up: bool, missed_latest: bool, calls: int, answered: int) -> LinkStatus:
    """Word the status (the table of plan.md D3)."""
    share = f"{answered} of {calls} answered"
    if not up:
        text = f"disconnected, {share}" if answered else "not connected, PC decides"
        return LinkStatus(text, warning=True)
    if missed_latest:
        return LinkStatus(f"no valid answer, {share}", warning=True)
    if calls == 0:
        return LinkStatus("connected, no calls yet", warning=False)
    if answered < calls:
        return LinkStatus(f"connected, {share}", warning=False)
    noun = "answer" if answered == 1 else "answers"
    return LinkStatus(f"connected, {answered} {noun}", warning=False)
