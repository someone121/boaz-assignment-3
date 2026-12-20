"""Rerun the assignment item 12 comparison and collect every run's ``metrics.json``.

For each building, seed, traffic profile, arrival rate and dispatcher this does what the two
command-line tools do, in one process:

1. write a ``config.json`` (the building's file, with only ``seed`` replaced for extra seeds)
   and a ``runtime_config.json`` (profile, rate, dispatcher);
2. generate ``requests.csv`` like ``python -m assignment_3.generator``;
3. run it like ``python -m assignment_3.engine`` (``load_engine``, ``run_to_completion``,
   ``write_outputs``) and read back the ``metrics.json`` it wrote.

All three dispatchers of a case get the same ``requests.csv``. The result is one CSV row per
run, written to ``--out`` (default ``docs/results/item12_runs.csv``).

Usage::

    uv run python scripts/item12_results.py                      # the seeds of docs/RESULTS.md
    uv run python scripts/item12_results.py --extra-seeds 1 2 3  # plus three more seeds
"""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path

from assignment_3.engine import load_engine
from assignment_3.generator import generate_requests, write_requests_csv
from assignment_3.model import load_runtime_config, load_simulation_config

ROOT = Path(__file__).resolve().parents[1]
#: Building name -> config file. The file's own seed is the base seed of docs/RESULTS.md.
BUILDINGS = {
    "example": ROOT / "contracts" / "example.config.json",
    "four-car": ROOT / "tests" / "engine" / "fixtures" / "four_cars.config.json",
}
PROFILES = ("up_peak", "down_peak", "lunch", "inter_floor")
RATES = (0.05, 0.1, 0.2)
DISPATCHERS = ("FCFS", "SCAN", "CostInsertion")
FIELDS = (
    "building",
    "seed",
    "profile",
    "rate",
    "dispatcher",
    "requests",
    "delivered",
    "failed_attempts",
    "wait_avg",
    "wait_p95",
    "total_avg",
    "total_p95",
)


def run_case(
    work: Path, config_file: Path, profile: str, rate: float, dispatcher: str
) -> dict[str, object]:
    """Run one dispatcher on one case and return the fields of its ``metrics.json``.

    Args:
        work: An empty folder for this run's files.
        config_file: The ``config.json`` to use.
        profile: ``traffic.profile``.
        rate: ``traffic.arrival_rate_per_s``.
        dispatcher: ``dispatcher.name``.

    Returns:
        The ``metrics.json`` object.
    """
    runtime_file = work / "runtime_config.json"
    runtime_file.write_text(
        json.dumps(
            {
                "traffic": {"profile": profile, "arrival_rate_per_s": rate},
                "dispatcher": {"name": dispatcher},
            }
        ),
        encoding="utf-8",
    )
    requests_file = work / "requests.csv"
    if not requests_file.exists():  # the same requests for every dispatcher of a case
        config = load_simulation_config(config_file)
        traffic = load_runtime_config(runtime_file).traffic
        write_requests_csv(requests_file, generate_requests(config, traffic))
    engine = load_engine(config_file, requests_file, runtime_file)
    engine.run_to_completion()
    out = work / dispatcher
    engine.write_outputs(out)
    return json.loads((out / "metrics.json").read_text(encoding="utf-8"))


def config_with_seed(base: Path, seed: int, folder: Path) -> Path:
    """Write ``base`` with ``seed`` replaced into ``folder`` and return the new file."""
    data = json.loads(base.read_text(encoding="utf-8"))
    data["seed"] = seed
    path = folder / f"{base.stem}.seed{seed}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def main() -> None:
    """Run every case and write the CSV."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extra-seeds", type=int, nargs="*", default=[])
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "results" / "item12_runs.csv")
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for building, base in BUILDINGS.items():
            base_seed = json.loads(base.read_text(encoding="utf-8"))["seed"]
            for seed in [base_seed, *args.extra_seeds]:
                config_file = base if seed == base_seed else config_with_seed(base, seed, tmp_path)
                for profile in PROFILES:
                    for rate in RATES:
                        work = tmp_path / f"{building}-{seed}-{profile}-{rate}"
                        work.mkdir()
                        for dispatcher in DISPATCHERS:
                            m = run_case(work, config_file, profile, rate, dispatcher)
                            rows.append(
                                {
                                    "building": building,
                                    "seed": seed,
                                    "profile": profile,
                                    "rate": rate,
                                    "dispatcher": dispatcher,
                                    "requests": m["requests"],
                                    "delivered": m["delivered"],
                                    "failed_attempts": m["failed_attempts"],
                                    "wait_avg": m["wait"]["avg"],
                                    "wait_p95": m["wait"]["p95"],
                                    "total_avg": m["total"]["avg"],
                                    "total_p95": m["total"]["p95"],
                                }
                            )
                        print(building, seed, profile, rate, "done", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} runs -> {args.out}")


if __name__ == "__main__":
    main()
