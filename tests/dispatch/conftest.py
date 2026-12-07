"""Make the helper modules in this directory importable from the test modules.

pyproject sets ``--import-mode=importlib``, so test modules cannot ``import builders`` (or later
``fake_esp32``) from their own directory. Putting this directory on ``sys.path`` fixes that.
"""

import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
