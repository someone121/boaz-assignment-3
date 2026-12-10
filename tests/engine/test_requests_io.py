"""Tests for reading requests.csv (T010, contracts/files.md, research R6/R8, FR-019)."""

from pathlib import Path

import pytest

from assignment_3.engine.api import RequestFileError, RowProblem
from assignment_3.engine.requests_io import parse_request_rows, read_requests
from assignment_3.model import Request

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = "request_id,time_s,src,dst"


def _file(tmp_path: Path, *rows: str, header: str = HEADER, ending: str = "\n") -> Path:
    path = tmp_path / "requests.csv"
    path.write_bytes(("\n".join([header, *rows]) + ending).encode("utf-8"))
    return path


def _problems(path: Path) -> list[str]:
    with pytest.raises(RequestFileError) as caught:
        read_requests(path)
    assert caught.value.path == path
    return [str(problem) for problem in caught.value.problems]


# --- valid files ---------------------------------------------------------------------------


def test_valid_file_gives_requests_in_file_order(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1,3.10,0,7", "R2,9.85,0,12", "R20,9.85,-2,1", "R3,9.85,4,0")
    assert read_requests(path) == (
        Request("R1", 3.1, 0, 7),
        Request("R2", 9.85, 0, 12),
        Request("R20", 9.85, -2, 1),  # same time: ids compared as text, "R20" < "R3"
        Request("R3", 9.85, 4, 0),
    )


def test_header_only_gives_no_requests(tmp_path: Path) -> None:
    assert read_requests(_file(tmp_path)) == ()
    assert read_requests(FIXTURES / "empty.csv") == ()


def test_bom_and_blank_last_line_are_accepted(tmp_path: Path) -> None:
    path = tmp_path / "bom.csv"
    path.write_bytes(("﻿" + HEADER + "\nR1,0,1,2\n\n").encode("utf-8"))
    assert read_requests(path) == (Request("R1", 0.0, 1, 2),)


def test_file_without_final_newline_is_accepted(tmp_path: Path) -> None:
    assert read_requests(_file(tmp_path, "R1,0.5,1,2", ending="")) == (Request("R1", 0.5, 1, 2),)


def test_re_request_like_id_without_its_base_or_with_k_1_is_allowed(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1,0,1,2", "R1-1,0,1,2", "X5-2,0,1,2")
    assert [r.request_id for r in read_requests(path)] == ["R1", "R1-1", "X5-2"]


# --- one problem per check ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (["R7,7.00,0"], "line 2: expected 4 fields, found 3"),
        (["R7,7.00,0,1,9"], "line 2: expected 4 fields, found 5"),
        ([",8.00,0,3"], "line 2: request_id is empty"),
        (["R8,abc,0,3"], "line 2 (R8): time_s 'abc' is not a number"),
        (["R8,1e3,0,3"], "line 2 (R8): time_s '1e3' is not a number"),
        (["R8,inf,0,3"], "line 2 (R8): time_s 'inf' is not a number"),
        (["R8,nan,0,3"], "line 2 (R8): time_s 'nan' is not a number"),
        (["R8,-1.5,0,3"], "line 2 (R8): time_s '-1.5' is negative"),
        (["R8,1.0,7.0,3"], "line 2 (R8): src '7.0' is not an integer"),
        (["R8,1.0,7,x"], "line 2 (R8): dst 'x' is not an integer"),
        (["M2,4.00,0,3"], "line 2 (M2): ids of the form M<n> are reserved for manual requests"),
    ],
)
def test_each_row_check_reports_line_id_and_message(
    tmp_path: Path, rows: list[str], message: str
) -> None:
    assert _problems(_file(tmp_path, *rows)) == [message]


def test_duplicate_id_names_the_first_line(tmp_path: Path) -> None:
    path = _file(tmp_path, "R3,0,1,2", "R4,1,1,2", "R3,2,1,2")
    assert _problems(path) == ["line 4 (R3): duplicate request_id, first on line 2"]


def test_out_of_order_rows_name_the_previous_row(tmp_path: Path) -> None:
    path = _file(tmp_path, "R13,5.0,1,2", "R14,4.0,1,2")
    assert _problems(path) == ["line 3 (R14): out of order after line 2 (R13)"]


def test_same_time_ids_must_be_in_text_order(tmp_path: Path) -> None:
    path = _file(tmp_path, "R2,1.0,1,2", "R10,1.0,1,2")  # "R10" < "R2" as text
    assert _problems(path) == ["line 3 (R10): out of order after line 2 (R2)"]


def test_re_request_id_of_another_row_clashes(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1-2,0,1,2", "R1,1,1,2")  # the base may come later
    assert _problems(path) == ["line 2 (R1-2): clashes with the re-request id of R1 (line 3)"]


@pytest.mark.parametrize(
    "header", ["request_id,time_s,src", "id,time_s,src,dst", "Request_ID,time_s,src,dst"]
)
def test_wrong_header_is_reported(tmp_path: Path, header: str) -> None:
    assert _problems(_file(tmp_path, "R1,0,1,2", header=header)) == [
        "line 1: header must be request_id,time_s,src,dst"
    ]


def test_empty_file_reports_the_missing_header(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    assert _problems(path) == ["line 1: header must be request_id,time_s,src,dst"]


# --- every problem at once ------------------------------------------------------------------


def test_bad_fixture_reports_every_row_problem_in_line_order() -> None:
    assert _problems(FIXTURES / "bad_requests.csv") == [
        "line 3 (R2): time_s 'abc' is not a number",
        "line 6 (R1): duplicate request_id, first on line 2",
        "line 7 (M2): ids of the form M<n> are reserved for manual requests",
        "line 8 (R5): src '7.0' is not an integer",
        "line 9 (R6): out of order after line 7 (M2)",
        "line 10 (R1-2): clashes with the re-request id of R1 (line 2)",
        "line 11: expected 4 fields, found 3",
        "line 12: request_id is empty",
    ]


def test_parse_request_rows_returns_good_rows_with_lines_and_all_problems() -> None:
    rows, problems = parse_request_rows(FIXTURES / "bad_requests.csv")
    assert [(line, request.request_id) for line, request in rows] == [
        (2, "R1"),
        (4, "R3"),
        (5, "R4"),
        (6, "R1"),
        (7, "M2"),
        (9, "R6"),
        (10, "R1-2"),
    ]
    assert rows[1] == (4, Request("R3", 1.0, 4, 4))  # rule 6 is not checked here (T011)
    assert all(isinstance(problem, RowProblem) for problem in problems)
    assert [problem.line for problem in problems] == [3, 6, 7, 8, 9, 10, 11, 12]


def test_parse_request_rows_on_a_valid_file_has_no_problems() -> None:
    rows, problems = parse_request_rows(FIXTURES / "small_requests.csv")
    assert problems == ()
    assert [line for line, _ in rows] == list(range(2, 12))


# --- review hardening (T010) ----------------------------------------------------------------


def test_non_utf8_file_is_one_problem_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "latin1.csv"
    path.write_bytes((HEADER + "\n").encode() + b"R\xe91,0,1,2\n")
    assert _problems(path) == ["file is not valid UTF-8 (byte 27)"]


def test_unreadable_csv_is_one_problem_not_a_crash(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1," + "1" * 200_000 + ",1,2")
    problems = _problems(path)
    assert len(problems) == 1
    assert problems[0].startswith("line 2: cannot read the CSV: ")


def test_huge_numbers_are_rejected_with_a_short_echo(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1," + "9" * 400 + ",1,2", "R2,1," + "7" * 5000 + ",2")
    assert _problems(path) == [
        "line 2 (R1): time_s '99999999999999999...' is not a number",
        "line 3 (R2): src '77777777777777777...' is not an integer",
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("R1,1,٣,2", "line 2 (R1): src '٣' is not an integer"),
        ("R1,١.٥,1,2", "line 2 (R1): time_s '١.٥' is not a number"),
        ("R1,+1,1,2", "line 2 (R1): time_s '+1' is not a number"),
        ("R1,1,+1,2", "line 2 (R1): src '+1' is not an integer"),
        (" R1,1,1,2", "line 2 ( R1): request_id has leading or trailing spaces"),
        ("R\x011,1,1,2", "line 2 (R\x011): request_id contains a control character"),
    ],
)
def test_only_plain_ascii_numbers_and_clean_ids_are_accepted(
    tmp_path: Path, row: str, message: str
) -> None:
    assert _problems(_file(tmp_path, row)) == [message]


def test_unicode_digit_manual_like_id_is_not_reserved(tmp_path: Path) -> None:
    assert [r.request_id for r in read_requests(_file(tmp_path, "M٣,0,1,2"))] == ["M٣"]


def test_minus_zero_time_becomes_zero(tmp_path: Path) -> None:
    (request,) = read_requests(_file(tmp_path, "R1,-0,1,2"))
    assert str(request.time_s) == "0.0"


def test_line_numbers_follow_physical_lines_after_a_multi_line_field(tmp_path: Path) -> None:
    path = _file(tmp_path, '"R\n1",1,0,1', "R2,abc,0,1")
    problems = _problems(path)
    assert "line 4 (R2): time_s 'abc' is not a number" in problems


def test_duplicate_of_a_row_with_bad_fields_is_still_reported(tmp_path: Path) -> None:
    path = _file(tmp_path, "R1,abc,1,2", "R1,1,1,2", "R1-2,2,1,2")
    assert _problems(path) == [
        "line 2 (R1): time_s 'abc' is not a number",
        "line 3 (R1): duplicate request_id, first on line 2",
        "line 4 (R1-2): clashes with the re-request id of R1 (line 2)",
    ]


def test_crlf_and_quoted_fields_are_read(tmp_path: Path) -> None:
    path = tmp_path / "crlf.csv"
    path.write_bytes(b'request_id,time_s,src,dst\r\n"a,b",0.5,"1",2\r\n')
    assert read_requests(path) == (Request("a,b", 0.5, 1, 2),)
