"""The port does exactly what the original adapter does.

The fixtures hold what ioBroker.shuttercontrol 3.0.3 itself did in these scenarios (see recorder/README.md): every drive
command, every write of an own state, every log message and the runtime states at the end, with the time in milliseconds.

Intended deviations since version 0.4.0, their scenarios are compared with fixtures/deviations.ndjson.gz instead:
- no button closes a shutter during a fire alarm
- the frost position also applies at christmas
- an alarm that is not enabled for a shutter does not move it
- the drive at the end of the golden hour is made up for after an alarm
Since version 0.8.0:
- a wait for the ventilation height, for the other shutters or for the delay of a window is void after an alarm, a
  button or a manual drive
- a window that opens or closes during a fire, wind or rain alarm does not move the shutter, the end of the alarm looks
  at the window
- no button closes a shutter whose window is open while autoDrive does not allow it, and no button moves one with an
  active wind or rain alarm; both are made up for
- an opening that was blocked by the window is made up for, a stored drive survives "tilted", and closing the window
  after a blocked opening does not close the shutter
- the intermediate position that was blocked by an alarm is made up for, and a button during a fire alarm waits for its
  end
- a closing that still waits for the window is void as soon as the light sensor would open the shutter
- a shutter at a target that is no multiple of shutterStateRound is at this target, not moved manually
- the end of an alarm leads to the last decision (before or during the alarm) and nowhere else: positions on the way to
  the level of the alarm are no manual drive, a shutter that no alarm has moved is not moved by the end, a shutter above
  the position for the open window is not lowered to it, a fire alarm that has ended is not driven to again
- the nightly reset does not end an alarm that is still active
- the closing that replaces the intermediate position also replaces it while an alarm or a window holds the shutter, and
  the end of the frost alarm moves a shutter that was closed to the frost level meanwhile
- an opening that was not carried out because of the window is not followed by a drive to the closed position when the
  window is closed, the window may be tilted or opened further during the delay
- a drive that waits for the window is also carried out when the shutter was never moved before or after a restart
- a shutter that was never moved before its first alarm returns to where it was when the alarm ends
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
