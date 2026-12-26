"""Own areas: they do the same as the base areas, without the irregularities of single base areas."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Any

import pytest

from custom_components.shuttercontrol.const import DEFAULT_AREA
from custom_components.shuttercontrol.core.acknowledge import control_buttons, control_switches
from custom_components.shuttercontrol.core.areas import expand_areas, own_area_button
from custom_components.shuttercontrol.core.shutter_brightness_sensor import is_in_night_position
from custom_components.shuttercontrol.core.types import ShutterSettings

PARITY = Path(__file__).parents[1] / "parity"
sys.path[:0] = [str(PARITY), str(PARITY / "recorder")]

from scenarios import FRIDAY, MONDAY, SATURDAY, SUNDAY, all_scenarios, press, put, restart, row, scenario  # noqa: E402
from virtual_host import run_scenario  # noqa: E402


def area(number: int = 1, **settings: Any) -> dict[str, Any]:
    """An own area that only knows its times."""
    return {**DEFAULT_AREA, "id": f"area{number}", "name": f"Room {number}", "automatic": "Time", **settings}


def shutters(*areas: str, **settings: Any) -> list[dict[str, Any]]:
    """One shutter per value of typeUp and typeDown."""
    return [row(f"{name}_{n}", typeUp=name, typeDown=name, **settings) for n, name in enumerate(areas)]


def run(
    day: str,
    begin: str,
    end: str,
    rows: list[dict[str, Any]],
    events: list[tuple[str, dict[str, Any]]] | None = None,
    areas: list[dict[str, Any]] | None = None,
    config: dict[str, Any] | None = None,
    states: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the core with own areas, the seconds of the drives are counted from the begin."""
    settings = {"areas": areas or [area()], "driveDelayUpLiving": 2, **(config or {})}
    expand_areas(settings)
    return run_scenario(scenario("", day, begin, end, rows, events, settings, states))


def drives(result: dict[str, Any]) -> list[tuple[int, str, Any]]:
    """Drives as (seconds, shutter, level)."""
    return [(entry[1] // 1000, entry[2].removeprefix("dev."), entry[3]) for entry in result["trace"] if entry[0] == "D"]


def clock(result: dict[str, Any], begin: str) -> list[tuple[str, str, Any]]:
    """Drives with the time as HH:MM."""
    hours, minutes = map(int, begin.split(":"))
    start = (hours * 60 + minutes) * 60 + 17
    return [
        (f"{(start + seconds) // 3600 % 24:02d}:{(start + seconds) // 60 % 60:02d}", name, level)
        for seconds, name, level in drives(result)
    ]


def info(result: dict[str, Any], state_id: str) -> Any:
    """Value of an own state at the end."""
    return result["states"][state_id][0]


# ---- equivalence ------------------------------------------------------------------------------------------


def _only_sleep(text: str) -> str:
    """All shutters, buttons and switches of a scenario use the sleep area."""
    text = re.sub(r'"type(Up|Down)": "(?:living|children)(-auto)?"', r'"type\1": "sleep\2"', text)
    return re.sub(r'"control\.(open|close|sunProtect|auto)(?:Living|Children)"', r'"control.\1Sleep"', text)


def _own_area(text: str) -> str:
    """The same with an own area."""
    text = re.sub(r'"type(Up|Down)": "sleep(-auto)?"', r'"type\1": "area1\2"', text)
    text = re.sub(r'"control\.(open|close|sunProtect|auto)Sleep"', r'"control.\1Area1"', text)
    text = re.sub(r'"(WE?_shutter(?:Up|Down)|driveDelayUp|triggerAuto|name)Sleep', r'"\1Area1', text)
    return text.replace('"schoolfreeSleepArea"', '"schoolfreeArea1Area"').replace("sleepAutomatic", "area1Automatic")


def _normalized(result: dict[str, Any]) -> str:
    return json.dumps([[entry for entry in result["trace"] if entry[0] in "DE"], result["final"]]).replace(
        "Area1Time", "SleepTime"
    )


_AREA_SCENARIOS = [
    entry for entry in all_scenarios() if re.search(r'"type(?:Up|Down)": "(?:living|sleep|children)', json.dumps(entry))
]


@pytest.mark.parametrize("original", _AREA_SCENARIOS, ids=lambda entry: entry["name"])
def test_same_as_sleep_area(original: dict[str, Any]) -> None:
    """Every scenario of the original with an area: a shutter in "area1" is driven like one in "sleep"."""
    text = _only_sleep(json.dumps(original))
    defaults = json.loads((PARITY / "defaults.json").read_text())["native"]
    sleep = json.loads(text)
    own = json.loads(_own_area(text))
    # the settings of the sleep area that the scenario does not change
    base = {key: value for key, value in defaults.items() if "sleep" in key.lower() and "Enum" not in key}
    base_own = json.loads(_own_area(json.dumps(base)))
    config = {"areas": [area()], "nameArea1": "Room 1", **base_own, **own["config"]}
    if str(config["area1Automatic"]).startswith("sleep"):
        config["area1Automatic"] = config["area1Automatic"].replace("sleep", "area1")
    own["config"] = config
    for event in own["timeline"]:
        if "config" in (change := event.get("restart") or {}) and "area1Automatic" in change["config"]:
            change["config"]["area1Automatic"] = change["config"]["area1Automatic"].replace("sleep", "area1")
    assert _normalized(run_scenario(own)) == _normalized(run_scenario(sleep))


# ---- times ------------------------------------------------------------------------------------------------

TIMES = area(WE_shutterUpMax="08:00", W_shutterUpMax="06:45", W_shutterDown="20:10", WE_shutterDown="21:20")
HOLIDAYS = {"publicHolidays": True, "publicHolInstance": "hol"}


@pytest.mark.parametrize(
    ("day", "config", "states", "expected"),
    [
        (MONDAY, {}, {}, ("06:45", "20:10")),
        (FRIDAY, {}, {}, ("06:45", "21:20")),
        (SATURDAY, {}, {}, ("08:00", "21:20")),
        (SUNDAY, {}, {}, ("08:00", "20:10")),
        (FRIDAY, {"satIsWeek": True}, {}, ("06:45", "20:10")),
        (SATURDAY, {"satIsWeek": True}, {}, ("06:45", "21:20")),
        (MONDAY, {}, {"control.Holiday": True}, ("08:00", "21:20")),
        (MONDAY, HOLIDAYS, {"hol.heute.boolean": True}, ("08:00", "20:10")),
        (MONDAY, HOLIDAYS, {"hol.morgen.boolean": True}, ("06:45", "21:20")),
        # school holidays only count for areas that use them
        (MONDAY, {}, {"control.schoolfree": True}, ("06:45", "20:10")),
        (MONDAY, {"areas": [{**TIMES, "schoolfree": True}]}, {"control.schoolfree": True}, ("08:00", "21:20")),
        (
            MONDAY,
            {"areas": [{**TIMES, "schoolfree": True}], "schoolfree": True, "schoolfreeInstance": "school"},
            {"school.info.today": True, "school.info.tomorrow": False},
            ("08:00", "20:10"),
        ),
    ],
)
def test_week_and_weekend(day: str, config: dict[str, Any], states: dict[str, Any], expected: tuple[str, str]) -> None:
    """The times of the week or of the weekend are used."""
    result = run(day, "00:10", "23:50", shutters("area1"), None, [TIMES], config, {"dev.area1_0": 50, **states})
    assert clock(result, "00:10") == [(expected[0], "area1_0", 100), (expected[1], "area1_0", 0)]
    assert (info(result, "info.upTimeArea1"), info(result, "info.downTimeArea1")) == expected


@pytest.mark.parametrize("day", [MONDAY, SATURDAY])
@pytest.mark.parametrize("automatic", ["SunriseSunset", "GoldenHour"])
def test_astro(automatic: str, day: str) -> None:
    """The astro time counts between the earliest and the latest time."""

    def times(**settings: Any) -> tuple[Any, Any]:
        limits = {
            f"{week}_shutter{key}": value
            for week in ("W", "WE")
            for key, value in {"UpMin": "00:01", "UpMax": "12:00", "Down": "23:58", **settings}.items()
        }
        result = run(day, "00:10", "00:12", shutters("area1"), None, [area(automatic=automatic, **limits)])
        return info(result, "info.upTimeArea1"), info(result, "info.downTimeArea1")

    up, down = times()
    assert "04:00" < up < "07:00"
    assert "20:00" < down < "23:00"
    assert times(UpMin="09:00") == ("09:00", down)
    assert times(UpMax="03:00") == ("03:00", down)
    assert times(Down="18:00") == (up, "18:00")


@pytest.mark.parametrize("day", [MONDAY, SATURDAY])
def test_astro_time_equals_earliest(day: str) -> None:
    """The gap of the sleep and children area does not exist: the time is set, not kept from the day before."""
    free = area(automatic="SunriseSunset", W_shutterUpMin="00:01", WE_shutterUpMin="00:01")
    free |= {"W_shutterUpMax": "12:00", "WE_shutterUpMax": "12:00"}
    sunrise = info(run(day, "00:10", "00:12", [], None, [free]), "info.upTimeArea1")
    exact = free | {"W_shutterUpMin": sunrise, "WE_shutterUpMin": sunrise}
    assert info(run(day, "00:10", "00:12", [], None, [exact]), "info.upTimeArea1") == sunrise


# ---- automatic group and delays ---------------------------------------------------------------------------


def test_auto_group() -> None:
    """Shutters of "area1-auto" follow after the others, but only while the switch is on."""
    rows = shutters("area1-auto", "area1", "area1")
    areas = [area(driveDelayUp=5)]
    states = {entry["name"]: 0 for entry in rows}
    off = run(MONDAY, "06:29", "07:00", rows, None, areas, None, states)
    assert [name for _, name, _ in drives(off)] == ["area1_1", "area1_2"]

    on = run(MONDAY, "06:29", "07:00", rows, [("06:29:30", put("control.autoArea1", True))], areas, None, states)
    start = drives(on)[0][0]
    # after the group its number of shutters times the delay, as in the base areas
    assert [(time - start, name) for time, name, _ in drives(on)] == [
        (0, "area1_1"), (5, "area1_2"), (20, "area1-auto_0"),
    ]  # fmt: skip
    assert on["states"]["control.autoArea1"] == [True, True]  # acknowledged


def test_auto_trigger_entity() -> None:
    """The entity switches the automatic group."""
    rows = shutters("area1-auto")
    events = [("06:20", put("trigger", True)), ("12:00", put("trigger", False))]
    result = run(MONDAY, "06:00", "23:00", rows, events, [area(triggerAuto="trigger")], None, {rows[0]["name"]: 0})
    assert clock(result, "06:00") == [("06:30", "area1-auto_0", 100)]
    assert info(result, "control.autoArea1") is False


def test_delay_after_the_areas_before() -> None:
    """Every area waits for the shutters of all areas before it that drive at the same time."""
    rows = shutters("living", "sleep", "sleep", "children", "area1", "area1-auto", "area2", "area2-auto")
    rows.append({**row("disabled", typeUp="area1"), "enabled": False})
    same = {"W_shutterUpLivingMax": "06:30", "W_shutterUpSleepMax": "06:30", "W_shutterUpChildrenMax": "06:30"}
    same |= {f"{name}Automatic": f"{name}Time" for name in ("living", "sleep", "children")}
    states = {entry["name"]: 0 for entry in rows}

    def starts(config: dict[str, Any], second: dict[str, Any] | None = None, **more: Any) -> dict[str, int]:
        result = run(MONDAY, "06:29", "07:10", rows, None, [area(), second or area(2)], config, states | more)
        return {name: time - 43 for time, name, _ in drives(result)}

    # living 1, sleep 2, children 1 -> 4 shutters of 2 seconds, area2 behind area1
    times = starts(same)
    assert (times["area1_4"], times["area2_6"]) == (8, 10)
    # the automatic group of area1 counts when it is on
    assert starts(same, **{"control.autoArea1": True})["area2_6"] == 12
    # an area at another time does not count, also when it is between two others
    assert starts(same | {"W_shutterUpSleepMax": "06:20"})["area1_4"] == 4
    # the base areas do not wait for own areas
    assert {k: v for k, v in times.items() if not k.startswith("area")} == {
        "living_0": 0, "sleep_1": 2, "sleep_2": 12, "children_3": 6,
    }  # fmt: skip


def test_delay_is_the_same_every_day() -> None:
    """The delay of the sleep area is multiplied again on every run, the one of an own area is not."""
    rows = [{**entry, "typeDown": "off"} for entry in shutters("living", "area1")]
    config = {"W_shutterUpLivingMax": "06:30", "livingAutomatic": "livingTime"}
    events = [
        (f"{day} 12:00", put(entry["name"], 0)) for day in (0, 1) for entry in rows
    ]
    result = run(MONDAY, "06:00", "2 12:00", rows, events, None, config, {entry["name"]: 0 for entry in rows})
    ups = [(time % 86400, name) for time, name, level in drives(result) if level == 100]
    assert ups == [(1783, "living_0"), (1785, "area1_1")] * 3


# ---- buttons ----------------------------------------------------------------------------------------------


def test_buttons() -> None:
    """Every area has its buttons, the buttons for all shutters include the own areas."""
    rows = shutters("living", "area1", "area1-auto", "area2", heightDownSun="30")
    events = [
        ("12:00", press("closeArea1")),
        ("12:10", press("openArea1")),
        ("12:20", press("sunProtectArea1")),
        ("12:30", press("closeAll")),
        ("12:40", press("openArea2")),
        ("12:50", press("closeArea9")),
    ]
    result = run(MONDAY, "11:50", "13:00", rows, events, [area(), area(2)])
    assert clock(result, "11:50") == [
        ("12:00", "area1_1", 0), ("12:00", "area1-auto_2", 0),
        ("12:10", "area1_1", 100), ("12:10", "area1-auto_2", 100),
        ("12:20", "area1_1", 30), ("12:20", "area1-auto_2", 30),
        ("12:30", "living_0", 0), ("12:30", "area1_1", 0), ("12:30", "area1-auto_2", 0), ("12:30", "area2_3", 0),
        ("12:40", "area2_3", 100),
    ]  # fmt: skip
    assert result["states"]["control.closeArea1"] == [True, True]
    assert not [entry for entry in result["trace"] if entry[0] == "E"]


def test_scenarios_use_the_area() -> None:
    """The comparison with the sleep area is not empty."""
    assert len(_AREA_SCENARIOS) > 100
    text = _own_area(_only_sleep(json.dumps(_AREA_SCENARIOS)))
    assert '"area1-auto"' in text and '"control.closeArea1"' in text and '"control.autoArea1"' in text
    assert not re.search(r'"type(Up|Down)": "(living|sleep|children)', text)


def test_lists() -> None:
    """The lists of the buttons and switches follow the configuration."""
    config = {"areas": [area(3)]}
    assert control_buttons(config)[-3:] == ["closeArea3", "openArea3", "sunProtectArea3"]
    assert control_switches(config)[-1] == "autoArea3"
    assert own_area_button(config, "openArea3") == ("open", "area3")
    assert own_area_button(config, "openArea1") is None
    assert own_area_button(config, "openAll") is None
    assert "autoChildren" in control_switches({})[-1]


# ---- windows, alarm, light sensor -------------------------------------------------------------------------


def test_window_and_drive_after_close() -> None:
    """The shutter stays open while the window is open and follows when it is closed."""
    rows = shutters("area1", triggerID="window", driveAfterClose=True, triggerChange="upDown")
    events = [("19:00", put("window", True)), ("21:00", put("window", False))]
    result = run(MONDAY, "18:00", "22:00", rows, events, [TIMES], None, {"window": False})
    assert clock(result, "18:00") == [("21:00", "area1_0", 0)]


def test_alarm() -> None:
    """No drive while an alarm is active, the missed one follows afterwards."""
    rows = shutters("area1", enableAlarmWind1=True)
    events = [("19:00", put("wind", True)), ("21:00", put("wind", False))]
    result = run(MONDAY, "18:00", "22:00", rows, events, [TIMES], {"alarmWind1": "wind"}, {"wind": False})
    assert clock(result, "18:00") == [("21:00", "area1_0", 0)]


def test_down_drive_counts_as_night() -> None:
    """The light sensor opens a shutter that an own area has closed, also after the action was changed (#794)."""
    values = {"currentAction": "triggered_Tilted", "triggerAction": "triggered_Tilted"}
    assert is_in_night_position(ShutterSettings({**values, "lastAutoAction": "Down_Area12Time"}))
    assert not is_in_night_position(ShutterSettings({**values, "lastAutoAction": "up_Area12Time"}))

    rows = [row("x", typeUp="lightsensor", typeDown="area1", lightValueUp="500")]
    config = {"lightsensorUpDown": "light", "lightsensorUpTime": "05:00"}
    events = [("1 05:30", put("light", 900))]
    result = run(MONDAY, "18:00", "1 06:00", rows, events, [TIMES], config, {"light": 0})
    assert [level for _, _, level in drives(result)] == [0, 100]


def test_restart_without_the_area() -> None:
    """A deleted area leaves no job behind, the shutter uses its new type."""
    rows = shutters("area1")
    config = {"areas": []}
    moved = [{**rows[0], "typeUp": "off", "typeDown": "off"}]
    result = run(MONDAY, "12:00", "22:00", rows, [("13:00", restart(config=config, shutters=moved))], [TIMES])
    assert drives(result) == []
