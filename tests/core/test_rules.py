"""Random days with random settings: the rules of priority hold whatever is combined.

Every drive is checked against the world at its moment. The other tests check that the wanted drives happen, this one
that no unwanted one does.
"""

from __future__ import annotations

from itertools import pairwise
import random
from typing import Any

import pytest

from custom_components.shuttercontrol.core import reasons

from .test_waiting_drives import ALARMS
from .virtual import Day, day, move, press, put, restart, shutter, switch

ALARM_REASONS = {*reasons.ALARM_REASONS.values(), reasons.ALARM_END}
WAKES_UP = {
    reasons.SCHEDULE, reasons.LIGHT_SENSOR, reasons.SUN_END, reasons.WINDOW_CLOSED, reasons.PAUSE_END,
    reasons.CATCH_UP, reasons.MANUAL_END, reasons.SLEEP_END,
}  # fmt: skip
HOLDS = {"alarmWind1": "b.wind", "alarmRain": "b.rain"}
SENSORS = {
    "b.wind": (False, True), "b.rain": (False, True), "b.fire": (False, True), "b.frost": (False, True),
    "win.A": ("0", "1", "2"), "win.B": ("0", "2"), "b.sleep": ("off", "on"), "b.pause": ("off", "on"),
    "b.cond": ("on", "off"), "lux": (0, 5, 1000), "t.o": (10, 24, 33), "t.i": (18, 26),
}  # fmt: skip


def clock(rng: random.Random, first: int = 2 * 60 + 40, last: int = 46 * 60) -> str:
    minutes = rng.randrange(first, last)
    return f"{minutes // 1440} {minutes % 1440 // 60}:{minutes % 60:02d}:{rng.randrange(0, 60):02d}"


def random_row(rng: random.Random, name: str) -> dict[str, Any]:
    pick = rng.choice
    row = shutter(
        name,
        typeUp=pick(["living", "sleep", "sunrise", "goldenhour End", "lightsensor"]),
        typeDown=pick(["living", "sleep", "sunset", "goldenhour", "lightsensor", "elevation"]),
        elevation="5",
        heightDown=pick(["0", "20"]),
        heightDownSun="30",
        type=pick(["off", "only direction", "outside temperature and direction", "only outside temperature",
                   "in- & outside temperature"]),
        direction="180", directionRange=pick(["50", "150"]), outsideTempSensor="t.o", tempSensor="t.i", lightSensor="",
        KeepSunProtect=rng.random() < 0.15,
        heatProtection=rng.random() < 0.3, tempHeatProtection="30",
        LateDown=rng.random() < 0.3,
        betweenPosition=rng.random() < 0.3, betweenPositionLevel="40",
        sunConditionEntity=pick(["", "b.cond"]),
        sunElevationMin=pick(["", "20"]), sunElevationMax=pick(["", "55"]),
        sunProtectStartDely=pick(["0", "0", "20"]),
        neverRaiseOnClose=rng.random() < 0.3,
        pauseEntity=pick(["", "b.pause"]), sleepEntity=pick(["", "b.sleep"]),
        manualHoldsUp=rng.random() < 0.3, manualHoldsDown=rng.random() < 0.3, manualEnd=pick(["0", "0", "90"]),
        **{f"enableAlarm{key}": rng.random() < 0.6 for key in ("Wind1", "Rain", "Fire", "Frost")},
    )  # fmt: skip
    if rng.random() < 0.7:
        row |= {
            "triggerID": f"win.{name}", "triggerState": "0", "triggerStateTilted": pick(["none", "1"]),
            "triggerChange": pick(["off", "upDown", "onlyUp", "onlyDown"]), "triggerDrive": pick(["100", "50"]),
            "triggerDriveTildet": "50", "autoDrive": pick(["off", "onlyUp", "onlyDown", "upDown"]),
            "driveAfterClose": rng.random() < 0.6, "useOpenWindowLevel": rng.random() < 0.5,
            "ignoreTriggerAutoState": rng.random() < 0.2,
            "trigDelyUp": pick(["0", "45"]), "trigDelyDown": pick(["0", "45"]),
        }  # fmt: skip
    return row


def random_day(seed: int) -> tuple[list[dict[str, Any]], dict[str, Any], list[Any], dict[str, Any]]:
    rng = random.Random(seed)
    rows = [random_row(rng, name) for name in "AB"]
    config = {
        **ALARMS, "lightsensorUpDown": "lux", "lightsensorUpMax": rng.choice(["", "08:30"]),
        "pauseEntity": rng.choice(["", "b.pause"]), "pauseCatchUp": rng.random() < 0.6, "catchUp": rng.random() < 0.6,
        "LateAllDown": True, "LateAllDownTime": "23:00", "betweenPositionTime": "22:00",
        "livingAutomatic": rng.choice(["livingTime", "livingGoldenHour"]), "driveDelayUpAstro": rng.choice([0, 10]),
        "W_shutterDownLivingMin": rng.choice(["", "21:20"]),
    }  # fmt: skip
    events: list[Any] = []
    for sensor, values in SENSORS.items():
        times = sorted(clock(rng) for _ in range(rng.randrange(0, 5)))
        if values == (False, True):
            # alarms last between a minute and some hours
            for time in times[:2]:
                hour, minute, second = time.split(" ")[1].split(":")
                events.append((time, put(sensor, True)))
                end = int(time[0]) * 1440 + int(hour) * 60 + int(minute) + rng.choice([1, 7, 45, 200])
                events.append((f"{end // 1440} {end % 1440 // 60}:{end % 60:02d}:{second}", put(sensor, False)))
        else:
            events += [(time, put(sensor, rng.choice(values))) for time in times]
    for _ in range(rng.randrange(0, 4)):
        events.append((clock(rng), press(rng.choice(["openAll", "closeAll", "sunProtect", "closeLiving", "autoAll"]))))
        events.append((clock(rng), move(rng.choice("AB"), rng.choice([0, 30, 60, 100]))))
        events.append((clock(rng), switch(rng.choice(["control.pause", "shutters.pause.A"]), rng.random() < 0.5)))
    events += [(clock(rng), restart(down=rng.choice([5, 600, 7200]))) for _ in range(rng.randrange(0, 3))]
    states = {
        "win.A": "0", "win.B": "0", "b.sleep": "off", "b.pause": "off", "b.cond": "on", "lux": 0, "t.o": 10, "t.i": 18,
        "b.wind": False, "b.rain": False, "b.fire": False, "b.frost": False, "dev.A": 0, "dev.B": 0,
    }  # fmt: skip
    if random.Random(-seed - 1).random() < 0.1:
        rows[1]["enabled"] = False
    return rows, config, events, states


class History:
    """Values of the world by time."""

    def __init__(self, result: Day) -> None:
        self.values: dict[str, list[tuple[int, Any]]] = result.world.history

    def at(self, entity_id: str, ms: int) -> Any:
        """Value directly before the moment."""
        value = None
        for time, new in self.values.get(entity_id, []):
            if time > ms:
                break
            value = new
        return value


def violations(result: Day) -> list[str]:
    history = History(result)
    rows = {row["shutterName"]: row for row in result.rows}
    config = result.world.adapter.config
    found = []
    last_reason: dict[str, str] = {}
    for ms, name, level, reason in result.world.reasons:
        before, last_reason[name] = last_reason.get(name), reason
        row = rows[name]
        if row["enabled"] is False:
            found.append(f"{result.time(ms)} {name} {level} {reason}: a disabled shutter was moved")

        def value(entity_id: str, ms: int = ms) -> Any:
            return history.at(entity_id, ms) if entity_id else None

        def report(rule: str, ms: int = ms, name: str = name, level: Any = level, reason: str = reason) -> None:
            found.append(f"{result.time(ms)} {name} {level} {reason}: {rule}")

        now = value(f"dev.{name}.real")
        fire = value("b.fire") is True and row["enableAlarmFire"]
        storm = any(value(entity) is True and row[f"enable{key[0].upper()}{key[1:]}"] for key, entity in HOLDS.items())
        paused = value("control.pause") is True or value(f"shutters.pause.{name}") is True or any(
            entity and value(entity) == "on" for entity in (config["pauseEntity"], row["pauseEntity"])
        )
        if fire and level != 100:
            report("closed during a fire alarm")
        if storm and not fire and reason not in ALARM_REASONS:
            report("moved during a storm")
        if paused and reason not in ALARM_REASONS and reason != reasons.BUTTON and not (
            # the way back after an alarm waited for the window
            reason == reasons.WINDOW_CLOSED and before in ALARM_REASONS
        ) and not (
            # a button that waited for the window
            reason == reasons.WINDOW_CLOSED and any(key.startswith("control.") and key != "control.pause"
                                                    for key in history.values)
        ):
            report("moved in a pause")
        asleep = row["sleepEntity"] and value(row["sleepEntity"]) == "on"
        if asleep and reason in WAKES_UP and level > now and level in (30, 100):
            # the others are positions of a closing, neverRaiseOnClose is the setting against that
            report("somebody was woken up")
        window = value(row["triggerID"])
        tilted = row["triggerStateTilted"] if row["triggerStateTilted"] != "none" else "0"
        is_open = row["triggerID"] and window not in ("0", tilted)
        if (
            is_open and row["autoDrive"] in ("off", "onlyUp") and level < now
            and reason not in {*ALARM_REASONS, reasons.WINDOW_OPEN, reasons.VENTILATION}
        ):  # fmt: skip
            report("somebody was locked out")
        if row["neverRaiseOnClose"] and level > now and reason in (reasons.LATE_CLOSING, reasons.INTERMEDIATE):
            frost = value("b.frost") is True and row["enableAlarmFrost"]
            if not frost:
                report("raised by a closing")
    return found


@pytest.mark.parametrize("seed", range(120))
def test_rules(seed: int) -> None:
    rows, config, events, states = random_day(seed)
    result = day(rows, *events, begin="2:00", end="1 23:30", states=states, config=config)
    assert not violations(result)
    # the drives of one moment are not sent twice
    by_name = {name: [entry for entry in result.world.reasons if entry[1] == name] for name in "AB"}
    for drives in by_name.values():
        for before, after in pairwise(drives):
            assert after[0] - before[0] > 1000 or after[2] != before[2], (result.time(after[0]), before, after)
    # no drive without a cause that repeats itself: the manual mode only ends as often as a person has moved a shutter
    moves = sum("move" in event for _, event in events) + sum("restart" in event for _, event in events)
    assert len([entry for entry in result.world.reasons if entry[3] == reasons.MANUAL_END]) <= moves
