"""Layer boundary test (feature 004, T003; FR-001, constitution III).

The dispatch layer may depend only on ``assignment_3.model``. A fresh interpreter imports every
module of ``assignment_3.dispatch`` and inspects ``sys.modules``.
"""

import os
import subprocess
import sys

_CHILD_CODE = """
import importlib
import pkgutil
import sys

import assignment_3.model  # baseline: whatever the model package itself pulls in

baseline = set(sys.modules)

import assignment_3.dispatch as package

imported = ["assignment_3.dispatch"]
for info in pkgutil.iter_modules(package.__path__, "assignment_3.dispatch."):
    importlib.import_module(info.name)
    imported.append(info.name)


def under(name, root):
    return name == root or name.startswith(root + ".")


allowed = ("assignment_3", "assignment_3.model", "assignment_3.dispatch")
namespace = [k for k in sys.modules if under(k, "assignment_3")]
foreign = sorted(
    k for k in namespace
    if k != "assignment_3" and not any(under(k, root) for root in allowed[1:])
)
engine = sorted(k for k in sys.modules if under(k, "assignment_3.engine"))
added = sorted(set(sys.modules) - baseline)
unexpected = sorted(
    k for k in added
    if not under(k, "assignment_3.dispatch")
    and k.partition(".")[0] not in sys.stdlib_module_names
)
print("IMPORTED=" + ",".join(imported))
print("ENGINE=" + ",".join(engine))
print("FOREIGN=" + ",".join(foreign))
print("UNEXPECTED=" + ",".join(unexpected))
"""


def _run_child() -> dict[str, list[str]]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)
    done = subprocess.run(
        [sys.executable, "-c", _CHILD_CODE],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert done.returncode == 0, done.stderr
    fields: dict[str, list[str]] = {}
    for line in done.stdout.splitlines():
        key, _, value = line.partition("=")
        fields[key] = [item for item in value.split(",") if item]
    return fields


def test_dispatch_depends_only_on_model() -> None:
    fields = _run_child()
    imported = fields["IMPORTED"]
    assert imported
    assert "assignment_3.dispatch.common" in imported
    assert fields["ENGINE"] == []
    assert fields["FOREIGN"] == []
    assert fields["UNEXPECTED"] == []
