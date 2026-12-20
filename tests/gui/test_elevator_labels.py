"""The GUI calls them "elevators" in every text the user sees, never "cars".

Code identifiers keep the word (``CarButtons``, ``add_car``, the ``car`` column id); only labels,
titles, headings, messages and help text change.
"""

from __future__ import annotations

import ast
import json
import re
import tkinter
from pathlib import Path

import pytest
from tests.gui.conftest import EXAMPLE_CONFIG, FakeEngine

from assignment_3.gui import cli
from assignment_3.gui.app import App
from assignment_3.gui.cars import CarEditRefused, CarList
from assignment_3.gui.session import RunSession, RunSource
from assignment_3.gui.theme import DARK
from assignment_3.model import parse_runtime_config

GUI = Path(__file__).resolve().parents[2] / "src" / "assignment_3" / "gui"
WORD = re.compile(r"(?i)\bcars?\b")

#: String literals that contain "car" but are never shown: (file, literal) and why.
INTERNAL = {
    ("panel.py", "car"),  # the requests table's column id; its heading is "Elevator"
    ("panel.py", "car-"),  # Treeview colour tag prefix
    ("layout.py", "a layout needs at least one car, got "),  # ValueError for programmers
    ("layout.py", "car index "),  # IndexError for programmers
    ("layout.py", " cars"),  # the same IndexError
}


def _docstrings(tree: ast.AST) -> set[int]:
    """Ids of the docstring nodes: module, class and function docstrings, and constant ones."""
    found: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for index, statement in enumerate(body):
            is_text = (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            )
            # the first statement of a module/class/function, or a string right after an assignment
            after_assignment = index > 0 and isinstance(body[index - 1], ast.Assign | ast.AnnAssign)
            if is_text and (index == 0 or after_assignment):
                found.add(id(statement.value))
    return found


def _visible_car_strings() -> list[str]:
    """Every non-docstring string literal in the GUI that says "car" and is not internal."""
    hits = []
    for path in sorted(GUI.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = _docstrings(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docs
                and WORD.search(node.value)
                and (path.name, node.value) not in INTERNAL
            ):
                hits.append(f"{path.name}:{node.lineno}: {node.value!r}")
    return hits


def test_no_user_visible_text_in_the_gui_says_car() -> None:
    assert _visible_car_strings() == []


def test_the_scan_finds_a_visible_car_string(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Guards the scan itself: a label that says "car" is found, a docstring is not.
    (tmp_path / "widget.py").write_text(
        '"""Module docstring about a car."""\n'
        'LABEL = "Remove car"\n'
        '"""Constant docstring, car."""\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(f"{__name__}.GUI", tmp_path)
    assert _visible_car_strings() == ["widget.py:2: 'Remove car'"]


def _session() -> RunSession:
    document = json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8"))
    cars = CarList.from_document(document)
    runtime = parse_runtime_config({})
    return RunSession(RunSource(Path(EXAMPLE_CONFIG)), runtime, cars, FakeEngine(cars.config))


@pytest.mark.gui
def test_buttons_heading_and_dialog_titles_say_elevator(tk_root: tkinter.Toplevel) -> None:
    session = _session()
    app = App(tk_root, session, theme=DARK)
    try:
        texts = [
            b.cget("text")
            for b in (app.cars.add_button, app.cars.edit_button, app.cars.remove_button)
        ]
        assert texts == ["Add elevator", "Edit elevator", "Remove elevator"]
        assert app.requests.tree.heading("car")["text"] == "Elevator"
        app._open_add_dialog()
        assert app.car_dialog is not None
        assert app.car_dialog.window.title().startswith("Add elevator ")
        session.inspect("E1")
        app._open_edit_dialog()
        assert app.car_dialog.window.title() == "Edit elevator E1"
    finally:
        app.close()


def test_session_messages_say_elevator() -> None:
    session = _session()
    unknown = session.inspect("E99")
    assert unknown.message is not None
    assert unknown.message.title == "No such elevator"
    assert unknown.message.lines == ("Elevator E99 is not in the building.",)
    while session.cars.count > 1:
        assert session.remove_car(confirmed=True).ok
    refused = session.remove_car(confirmed=True)
    assert refused.message is not None
    assert refused.message.title == "Elevator change refused"
    assert refused.message.lines == ("a building needs at least 1 elevator",)


def test_car_list_refusals_say_elevator() -> None:
    cars = CarList.from_document(json.loads(Path(EXAMPLE_CONFIG).read_text(encoding="utf-8")))
    with pytest.raises(CarEditRefused) as missing:
        cars.draft_for_edit("E99")
    assert missing.value.lines == ("there is no elevator 'E99'",)


def test_cli_help_says_elevator(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli._parser().parse_args(["--help"])
    assert "3-elevator demo building" in " ".join(capsys.readouterr().out.split())
