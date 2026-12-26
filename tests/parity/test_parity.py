"""The port does exactly what the original adapter does.

The fixtures hold what ioBroker.shuttercontrol 3.0.3 itself did in these scenarios (see recorder/README.md): every drive
command, every write of an own state, every log message and the runtime states at the end, with the time in milliseconds.

Intended deviations since version 0.4.0, their scenarios are compared with fixtures/deviations.ndjson.gz instead:
- no button closes a shutter during a fire alarm
- the frost position also applies at christmas
- an alarm that is not enabled for a shutter does not move it
- the drive at the end of the golden hour is made up for after an alarm
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "recorder")]

from compare import digest, strict_equal, summary  # noqa: E402
from scenarios import all_scenarios  # noqa: E402
from virtual_host import run_scenario  # noqa: E402


def _load(name: str) -> dict[str, dict[str, Any]]:
    lines = gzip.decompress((HERE / "fixtures" / name).read_bytes()).decode().splitlines()
    return {entry["name"]: entry for entry in map(json.loads, lines)}


HAND_MADE = {scenario["name"]: scenario for scenario in all_scenarios()}
RECORDED = _load("scenarios.ndjson.gz")
RANDOM = _load("random.ndjson.gz")
DEVIATIONS = _load("deviations.ndjson.gz") if (HERE / "fixtures" / "deviations.ndjson.gz").exists() else {}


def deviations(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Parts of the summaries that are not the same."""
    return [key for key in ("drives", "final", "subjects", "states") if not strict_equal(expected[key], actual[key])]


def _check(scenario: dict[str, Any], expected: dict[str, Any]) -> None:
    actual = summary(run_scenario(scenario))
    if (deviation := DEVIATIONS.get(expected["name"])) is not None:
        assert deviations(expected, actual), "this scenario does not deviate any more: record_deviations.py"
        expected = deviation
    for index in range(max(len(expected["drives"]), len(actual["drives"]))):
        left = expected["drives"][index] if index < len(expected["drives"]) else None
        right = actual["drives"][index] if index < len(actual["drives"]) else None
        assert strict_equal(left, right), f"drive {index} [ms, shutter, level]: original {left}, port {right}"
    assert strict_equal(expected["final"], actual["final"])
    changed = [
        subject
        for subject in sorted(expected["subjects"].keys() | actual["subjects"].keys())
        if expected["subjects"].get(subject) != actual["subjects"].get(subject)
    ]
    assert not changed, f"other writes or messages than the original (details: recorder/live.py): {changed}"
    assert expected["states"] == actual["states"]


def test_every_scenario_is_recorded() -> None:
    """A changed scenario needs a new recording."""
    assert {name: digest(scenario) for name, scenario in HAND_MADE.items()} == {
        name: entry["scenario"] for name, entry in RECORDED.items()
    }


@pytest.mark.parametrize("name", HAND_MADE)
def test_scenario(name: str) -> None:
    _check(HAND_MADE[name], RECORDED[name])


@pytest.mark.parametrize("name", RANDOM)
def test_random_scenario(name: str) -> None:
    _check(RANDOM[name]["scenario"], RANDOM[name])
