"""Make the helper modules in this directory importable from the test modules.

pyproject sets ``--import-mode=importlib``, so test modules cannot ``import builders`` (or later
``fake_esp32``) from their own directory. Putting this directory on ``sys.path`` fixes that.
"""

import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from collections.abc import Iterator, Sequence  # noqa: E402
from contextlib import ExitStack  # noqa: E402

import pytest  # noqa: E402
from fake_esp32 import Behaviour, FakeEsp32, ServerFactory  # noqa: E402


@pytest.fixture
def fake_esp32() -> Iterator[ServerFactory]:
    """Factory for started fake ESP32 servers; every server is stopped at teardown."""
    with ExitStack() as stack:

        def make(
            script: Sequence[Behaviour] = (), *, default: Behaviour | None = None
        ) -> FakeEsp32:
            """Create and start a fake server with the given script and default behaviour."""
            server = FakeEsp32(script, default=default)
            server.start()
            stack.callback(server.stop)
            return server

        yield make
