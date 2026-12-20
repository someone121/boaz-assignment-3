"""Make ``tests/dispatch/fake_esp32.py`` importable (``--import-mode=importlib`` does not)."""

import sys
from pathlib import Path

_DISPATCH = str(Path(__file__).resolve().parents[1] / "dispatch")
if _DISPATCH not in sys.path:
    sys.path.insert(0, _DISPATCH)
