"""The committed sample request files are exactly what the command produces (T008, item 7).

One file per profile in ``data/samples/``, made from ``contracts/example.config.json`` (seed 42)
and ``data/samples/<profile>.runtime.json``. If generation ever changes, this test says so.
"""

import json
from pathlib import Path

import pytest

from assignment_3.generator import cli
from assignment_3.model import Request, TrafficProfile, load_simulation_config, request_violations

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "contracts" / "example.config.json"
SAMPLES = REPO / "data" / "samples"
PROFILES = [profile.value for profile in TrafficProfile]


def test_the_example_config_has_seed_42() -> None:
    assert json.loads(EXAMPLE.read_text(encoding="utf-8"))["seed"] == 42


@pytest.mark.parametrize("profile", PROFILES)
def test_runtime_file_sets_only_the_profile(profile: str) -> None:
    data = json.loads((SAMPLES / f"{profile}.runtime.json").read_text(encoding="utf-8"))
    assert data == {"traffic": {"profile": profile}}


@pytest.mark.parametrize("profile", PROFILES)
def test_sample_matches_a_fresh_run(profile: str, tmp_path: Path) -> None:
    fresh = tmp_path / "requests.csv"
    runtime = SAMPLES / f"{profile}.runtime.json"
    assert cli.main(["--config", str(EXAMPLE), "--runtime", str(runtime), "--out", str(fresh)]) == 0
    assert (SAMPLES / f"{profile}.requests.csv").read_bytes() == fresh.read_bytes()


@pytest.mark.parametrize("profile", PROFILES)
def test_every_sample_row_is_servable(profile: str) -> None:
    building = load_simulation_config(EXAMPLE).building
    lines = (SAMPLES / f"{profile}.requests.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "request_id,time_s,src,dst"
    assert len(lines) > 600  # about 720 requests at the default 0.2/s for 3600 s
    for line in lines[1:]:
        request_id, time_s, src, dst = line.split(",")
        request = Request(request_id, float(time_s), int(src), int(dst))
        assert request_violations(request, building) == ()
