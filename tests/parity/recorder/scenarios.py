"""Hand made scenarios: every feature and every documented option of the original adapter."""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
import json
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
SUN = ["in- & outside temperature", "only direction", "in- & outside temperature and direction",
       "outside temperature and direction", "only outside temperature", "only inside temperature", "off"]  # fmt: skip
BUTTONS = ["closeAll", "openAll", "closeLiving", "openLiving", "closeSleep", "openSleep", "closeChildren",
           "openChildren", "sunProtect", "sunProtectSleep", "sunProtectChildren", "sunProtectLiving", "autoAll"]  # fmt: skip
MONDAY = "2024-06-10"
FRIDAY = "2024-06-14"
SATURDAY = "2024-06-15"
SUNDAY = "2024-06-16"

type Row = dict[str, Any]


def row(title: str, /, **settings: Any) -> Row:
    """A shutter that does nothing on its own, apart from the given settings."""
    base = {
        "typeUp": "off",
        "typeDown": "off",
        "type": "off",
        "LateDown": False,
        "KeepSunProtect": False,
        "driveAfterClose": False,
        "useXmasLevel": False,
        "triggerState": "false",
    }
    return {"shutterName": title, "name": f"dev.{title}", **base, **settings}


def scenario(
    name: str,
    day: str,
    begin: str,
    end: str,
    shutters: list[Row],
    events: list[tuple[str, dict[str, Any]]] | None = None,
    config: dict[str, Any] | None = None,
    states: dict[str, Any] | None = None,
    **more: Any,
) -> dict[str, Any]:
    """Times are local: 'HH:MM', 'HH:MM:SS' or 'n HH:MM' for the n-th day after the first one."""

    def at(text: str) -> datetime:
        days, _, clock = text.rpartition(" ")
        parts = [int(part) for part in clock.split(":")]
        moment = datetime.fromisoformat(day) + timedelta(days=int(days or 0))
        return moment.replace(hour=parts[0], minute=parts[1], second=parts[2] if len(parts) > 2 else 0, tzinfo=TZ)

    # an offset, so the events do not fall on the same millisecond as the jobs
    start = at(begin).replace(second=17)
    timeline = [{"t": at(when).timestamp() - start.timestamp() + 0.25, **event} for when, event in events or []]
    timeline.sort(key=lambda event: event["t"])
    settings = {"latitude": "52.5", "longitude": "13.4", "publicHolidays": False, **(config or {})}
    initial: dict[str, Any] = {entry["name"]: 100 for entry in shutters if entry.get("name")}
    initial.update(states or {})
    return {
        "name": name,
        "start": start.isoformat(),
        "duration": int(at(end).timestamp() - start.timestamp()),
        "config": settings,
        "shutters": shutters,
        "states": initial,
        "timeline": timeline,
        **more,
    }


def put(state_id: str, value: Any, **options: Any) -> dict[str, Any]:
    return {"set": [state_id, value, options] if options else [state_id, value]}


def move(name: str, level: Any) -> dict[str, Any]:
    return {"move": [f"dev.{name}", level]}


def press(button: str) -> dict[str, Any]:
    return put(f"control.{button}", True)


def restart(**change: Any) -> dict[str, Any]:
    return {"restart": change}


def _areas() -> Iterator[dict[str, Any]]:
    times = {
        f"{week}_shutterUp{area}{limit}": value
        for area, shift in (("Living", 0), ("Sleep", 1), ("Children", 2))
        for week, limit, value in (
            ("W", "Min", f"0{5 + shift}:00"),
            ("W", "Max", f"0{6 + shift}:30"),
            ("WE", "Min", f"0{7 + shift}:10"),
            ("WE", "Max", f"0{8 + shift}:40"),
        )
    } | {
        f"{week}_shutterDown{area}": value
        for area, shift in (("Living", 0), ("Sleep", -1), ("Children", -2))
        for week, value in (("W", f"{21 + shift}:05"), ("WE", f"{23 + shift}:15"))
    }
    everyone = [
        row(f"{area}{index}{suffix}", typeUp=area + suffix, typeDown=area + suffix)
        for area in ("living", "sleep", "children")
        for suffix in ("", "-auto")
        for index in (1, 2)
    ]
    auto = {f"control.auto{area}": True for area in ("Living", "Sleep", "Children")}
    for mode in ("Time", "SunriseSunset", "GoldenHour"):
        config = times | {f"{area}Automatic": area + mode for area in ("living", "sleep", "children")}
        yield scenario(f"areas {mode} week", MONDAY, "0:00", "23:59", everyone, None, config, auto)
        yield scenario(f"areas {mode} friday to monday", FRIDAY, "0:00", "3 12:00", everyone[::3], None, config, auto)
        yield scenario(f"areas {mode} without auto", MONDAY, "0:00", "23:59", everyone[::2], None, config)
        yield scenario(
            f"areas {mode} saturday is week",
            FRIDAY,
            "0:00",
            "2 23:59",
            everyone[::4],
            None,
            config | {"satIsWeek": True},
        )
        for days in ("Living", "Sleep", "Children"):
            school = {"schoolfree": True, "schoolfreeInstance": "ferien.0", f"schoolfree{days}Area": True} | {
                f"schoolfree{area}Area": False for area in ("Living", "Sleep", "Children") if area != days
            }
            yield scenario(
                f"areas {mode} school free {days}", MONDAY, "0:00", "23:59", everyone[::2], None,
                config | school, {"ferien.0.info.today": True, "ferien.0.info.tomorrow": True},
            )  # fmt: skip
        yield scenario(
            f"areas {mode} public holiday", MONDAY, "0:00", "2 23:59", everyone[::2],
            [("1 0:00:05", put("feiertage.0.heute.boolean", True)), ("1 0:00:05", put("feiertage.0.morgen.boolean", False)),
             ("2 0:00:05", put("feiertage.0.heute.boolean", False))],
            config | {"publicHolidays": True, "publicHolInstance": "feiertage.0"},
            {"feiertage.0.heute.boolean": False, "feiertage.0.morgen.boolean": True},
        )  # fmt: skip
        yield scenario(
            f"areas {mode} holiday switch", MONDAY, "0:00", "1 23:59", everyone[::2],
            [("3:00", put("control.Holiday", True)), ("12:00", put("control.Holiday", False)),
             ("1 1:00", put("control.schoolfree", True)), ("1 10:00", put("control.schoolfree", False))],
            config | {"schoolfreeLivingArea": True},
        )  # fmt: skip
    yield scenario(
        "areas same time", MONDAY, "0:00", "23:59", everyone, None,
        {f"{area}Automatic": f"{area}Time" for area in ("living", "sleep", "children")}
        | {f"W_shutterUp{area}Max": "07:00" for area in ("Living", "Sleep", "Children")}
        | {f"W_shutterDown{area}": "21:00" for area in ("Living", "Sleep", "Children")},
        auto,
    )  # fmt: skip
    # sunrise 04:44 and sunset 21:27 in Berlin on this day, both limits exactly on it
    for key, value in (("Max", "04:44"), ("Min", "04:44")):
        limits = {f"W_shutterUp{area}{key}": value for area in ("Living", "Sleep", "Children")}
        limits |= {
            f"W_shutterUp{area}{'Min' if key == 'Max' else 'Max'}": "04:00" if key == "Max" else "06:00"
            for area in ("Living", "Sleep", "Children")
        }
        limits |= {f"W_shutterDown{area}": "21:27" for area in ("Living", "Sleep", "Children")}
        limits |= {f"WE_{name[2:]}": time for name, time in limits.items()}
        for day in (MONDAY, SUNDAY, SATURDAY):
            yield scenario(
                f"areas limit is astro time {key} {day}", day, "0:00", "23:59", everyone[::4], None,
                limits | {"astroDelayUp": 0, "astroDelayDown": 0},
            )  # fmt: skip
    yield scenario(
        "areas no limit matches", SATURDAY, "0:00", "1 23:59", everyone[::2], None,
        {f"WE_shutterUp{area}{limit}": time for area in ("Living", "Sleep", "Children") for limit, time in (("Min", "04:44"), ("Max", "06:00"))}
        | {"astroDelayUp": 0},
    )  # fmt: skip
    for area in ("living", "sleep", "children"):
        title = area.capitalize()
        yield scenario(
            f"trigger auto {area}", MONDAY, "0:00", "2 0:30", [row("A", typeUp=f"{area}-auto", typeDown=f"{area}-auto")],
            [("12:00", put(f"auto.{area}", True)), ("1 12:00", put(f"auto.{area}", False)), ("1 13:00", put(f"control.auto{title}", True))],
            {f"triggerAuto{title}": f"auto.{area}"}, {f"auto.{area}": False},
        )  # fmt: skip
        yield scenario(
            f"drive delay {area} 0", MONDAY, "0:00", "23:59",
            [row(name, typeUp=area, typeDown=area) for name in ("A", "B", "C")], None, {f"driveDelayUp{title}": 0},
        )  # fmt: skip


def _astro() -> Iterator[dict[str, Any]]:
    astro = [
        row("sun", typeUp="sunrise", typeDown="sunset"),
        row("golden", typeUp="goldenhour End", typeDown="goldenhour"),
        row("elevation", typeUp="sunrise", typeDown="elevation", elevation="4"),
        row("elevation2", typeUp="goldenhour End", typeDown="elevation", elevation=12),
    ]
    yield scenario("astro", MONDAY, "0:00", "1 23:59", astro)
    for delay in (-45, 0, 90, 300):
        yield scenario(
            f"astro delay {delay}",
            MONDAY,
            "0:00",
            "23:59",
            astro,
            None,
            {"astroDelayUp": delay, "astroDelayDown": delay},
        )
    yield scenario(
        "astro delay as text", MONDAY, "0:00", "23:59", astro, None, {"astroDelayUp": "15", "astroDelayDown": "-15"}
    )
    yield scenario("astro winter", "2024-12-20", "0:00", "1 23:59", astro)
    yield scenario(
        "system coordinates",
        MONDAY,
        "0:00",
        "23:59",
        astro,
        None,
        {"latitude": "", "longitude": ""},
        system={"latitude": 47.5, "longitude": 8.5},
    )
    yield scenario("decimal comma", MONDAY, "0:00", "23:59", astro, None, {"latitude": "47,5", "longitude": " 8,5 "})
    yield scenario(
        "no coordinates", MONDAY, "0:00", "23:59", astro, None, {"latitude": "", "longitude": None}, system={}
    )
    yield scenario(
        "invalid coordinates",
        MONDAY,
        "0:00",
        "12:00",
        astro,
        None,
        {"latitude": "91", "longitude": "13"},
        system={"latitude": "x", "longitude": 5},
    )
    yield scenario("polar day", MONDAY, "0:00", "23:59", astro, None, {"latitude": "70", "longitude": "25"})
    yield scenario("polar night", "2024-12-20", "0:00", "23:59", astro, None, {"latitude": "70", "longitude": "25"})
    yield scenario(
        "southern hemisphere", MONDAY, "0:00", "23:59", astro, None, {"latitude": "-33.9", "longitude": "18.4"}
    )
    yield scenario(
        "other side of the world", MONDAY, "0:00", "1 12:00", astro, None, {"latitude": "40", "longitude": "-150"}
    )
    for day, title in (("2025-03-29", "summer"), ("2025-10-25", "winter")):
        everything = [*astro, row("living", typeUp="living", typeDown="living")]
        yield scenario(f"change to {title} time", day, "0:00", "2 12:00", everything)
        yield scenario(
            f"change to {title} time at night", day, "12:00", "1 12:00", everything, None,
            {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": "02:30", "WE_shutterUpLivingMax": "02:30", "LateAllDown": True, "LateAllDownTime": "02:15"},
        )  # fmt: skip


def _special_times() -> Iterator[dict[str, Any]]:
    late = {"LateAllDown": True, "LateAllDownTime": "22:15"}
    for contact, value in (("none", None), ("closed", False), ("open", True)):
        for drive in ("off", "onlyUp", "onlyDown", "upDown"):
            if contact == "none" and drive != "off":
                continue
            yield scenario(
                f"late down window {contact} autoDrive {drive}", MONDAY, "20:00", "23:59",
                [row("A", LateDown=True, triggerID="win" if value is not None else "", autoDrive=drive, driveAfterClose=True, triggerChange="upDown"),
                 row("B", LateDown=True), row("C", LateDown=False), row("D", LateDown=True, triggerID="win" if value is not None else "", autoDrive=drive)],
                [("23:00", put("win", False)), ("23:30", put("win", True))], late, {"win": value} if value is not None else {},
            )  # fmt: skip
    yield scenario(
        "late down switched off", MONDAY, "20:00", "23:59", [row("A", LateDown=True)], None, {"LateAllDown": False}
    )
    yield scenario(
        "late down alarm", MONDAY, "20:00", "1 6:00", [row("A", LateDown=True, enableAlarmWind1=True), row("B", LateDown=True, enableAlarmFrost=True)],
        [("23:00", put("wind", False)), ("23:20", put("frost", False))],
        late | {"alarmWind1": "wind", "alarmFrost": "frost", "alarmWind1Level": 80, "alarmFrostLevel": 20}, {"wind": True, "frost": True},
    )  # fmt: skip
    for contact in ("", "win"):
        for state in (False, True):
            if state and not contact:
                continue
            for drive in ("off", "upDown") if contact else ("off",):
                yield scenario(
                    f"between position {contact or 'no window'} {'open' if state else 'closed'} {drive}", MONDAY, "17:00", "23:59",
                    [row(kind, typeDown=kind, betweenPosition=True, betweenPositionLevel="40", triggerID=contact, autoDrive=drive, driveAfterClose=True)
                     for kind in ("living", "sleep", "children", "sunset", "goldenhour", "elevation")],
                    [("23:15", put("win", False))],
                    {"betweenPositionTime": "22:30", "W_shutterDownLiving": "19:00", "W_shutterDownSleep": "20:00", "W_shutterDownChildren": "23:00"},
                    {"win": state},
                )  # fmt: skip
    yield scenario(
        "between position already down", MONDAY, "17:00", "23:59",
        [row("A", typeDown="living", betweenPosition=True), row("B", typeDown="living", betweenPosition=True, triggerID="win"),
         row("C", typeDown="living", betweenPosition=True, enableAlarmRain=True), row("D", typeDown="living", betweenPosition=True, enableAlarmFrost=True)],
        [("21:59:30", put("dev.A", 0)), ("21:59:30", put("dev.B", 0)), ("20:00", put("rain", True)), ("20:30", put("frost", True)), ("23:00", put("rain", False))],
        {"W_shutterDownLiving": "19:00", "currentShutterState": True, "alarmRain": "rain", "alarmFrost": "frost", "alarmRainLevel": 90, "alarmFrostLevel": 10},
        {"win": False, "rain": False, "frost": False},
    )  # fmt: skip
    yield scenario(
        "between position alarm without drive", MONDAY, "17:00", "23:59", [row("A", typeDown="living", betweenPosition=True, enableAlarmRain=True, triggerID="win", autoDrive="upDown")],
        [("20:00", put("rain", True)), ("23:00", put("rain", False)), ("23:30", put("win", False))], {"W_shutterDownLiving": "19:00", "alarmRain": "rain", "alarmRainLevel": 90}, {"win": True, "rain": False},
    )  # fmt: skip
    xmas_rows = [row(kind, typeUp="living", typeDown=kind, useXmasLevel=True, XmasLevel="25", LateDown=True, betweenPosition=kind == "living")
                 for kind in ("living", "sleep", "children", "sunset", "goldenhour", "elevation")]  # fmt: skip
    yield scenario("xmas period", "2024-12-24", "0:00", "1 23:59", xmas_rows, None, late)
    yield scenario(
        "xmas start and end", "2024-11-30", "0:00", "2 23:59", xmas_rows[:2],
        [("1 12:00", put("control.Xmas", False)), ("2 12:00", put("control.Xmas", "true"))], {"XMasEnd": "01.12."},
    )  # fmt: skip
    yield scenario(
        "xmas by switch",
        MONDAY,
        "12:00",
        "1 23:59",
        xmas_rows[:3],
        [("13:00", put("control.Xmas", True)), ("1 0:10", restart()), ("1 12:00", put("control.Xmas", 0))],
    )
    yield scenario(
        "xmas switched while stopped",
        MONDAY,
        "12:00",
        "23:59",
        xmas_rows[:2],
        None,
        None,
        {"control.Xmas": {"val": 1, "ack": False}},
    )
    yield scenario(
        "xmas level not used",
        "2024-12-24",
        "12:00",
        "23:59",
        [row("A", typeDown="living", XmasLevel="25"), row("B", typeDown="living", useXmasLevel="true", XmasLevel="0")],
    )
    yield scenario(
        "xmas period invalid",
        "2024-12-24",
        "12:00",
        "23:59",
        xmas_rows[:2],
        None,
        {"XMasStart": "", "XMasEnd": "32.12."},
    )
    for start, end in (("01.03.", "30.09."), ("01.10.", "30.06."), ("01.07.", "30.09.")):
        yield scenario(
            f"summer not down {start}-{end}", MONDAY, "17:00", "23:59",
            [row(kind, typeDown=kind, inSummerNotDown=True) for kind in ("living", "sleep", "children", "sunset", "goldenhour", "elevation")]
            + [row("late", inSummerNotDown=True, LateDown=True), row("normal", typeDown="living")],
            None, late | {"SummerStart": start, "SummerEnd": end},
        )  # fmt: skip
    for minutes in (0, 30, 600):
        yield scenario(
            f"noGoTime {minutes}", MONDAY, "0:00", "12:00",
            [row(kind, typeUp=kind, typeDown=kind) for kind in ("living", "sleep", "children", "sunrise", "goldenhour End")],
            [("4:50", put("dev.living", 50)), ("5:45", put("dev.sleep", 50)), ("5:45", put("dev.children", 50))],
            {"noGoTime": minutes}, {f"dev.{kind}": 0 for kind in ("living", "sleep", "children", "sunrise", "goldenhour End")},
        )  # fmt: skip
    for name in ("invalid", "24:30", "12:75", "7:5"):
        yield scenario(
            f"invalid time {name}", MONDAY, "0:00", "23:59", [row("A", typeUp="living", typeDown="living", LateDown=True, betweenPosition=True)],
            None, {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": name, "LateAllDown": True, "LateAllDownTime": name},
        )  # fmt: skip


def _brightness() -> Iterator[dict[str, Any]]:
    config = {
        "lightsensorUpDown": "lux",
        "lightsensorDownTime": "16:00",
        "lightsensorUpTime": "05:00",
        "alarmFrost": "frost",
        "alarmRain": "rain",
        "alarmFrostLevel": 15,
    }
    shutters = [
        row("global", typeUp="lightsensor", typeDown="lightsensor", lightValueDown="", lightValueUp=""),
        row(
            "street",
            typeUp="lightsensor",
            typeDown="lightsensor",
            lightValueDown="1000",
            lightValueUp="2000",
            betweenPosition=True,
        ),
        row("comma", typeUp="lightsensor", typeDown="lightsensor", lightValueDown="50,5", lightValueUp=0),
        row("up", typeUp="lightsensor"),
        row("frost", typeUp="lightsensor", typeDown="lightsensor", enableAlarmFrost=True),
        row("rain", typeUp="lightsensor", typeDown="lightsensor", enableAlarmRain=True),
        row("xmas", typeUp="lightsensor", typeDown="lightsensor", useXmasLevel=True, XmasLevel=20),
        row("summer", typeUp="lightsensor", typeDown="lightsensor", inSummerNotDown=True),
    ]
    day = [("6:00", put("lux", 100)), ("7:00", put("lux", 700)), ("7:10", put("lux", 2500)), ("12:00", put("lux", 20000)), ("15:00", put("lux", 300)),
           ("15:30", put("lux", 5000)), ("18:00", put("lux", 900)), ("20:00", put("lux", 390)), ("20:05", put("lux", 380)), ("21:00", put("lux", 50)),
           ("21:30", put("lux", 0)), ("1 5:30", put("lux", 600)), ("1 6:00", put("lux", 3000))]  # fmt: skip
    base = {"lux": 5, "frost": False, "rain": False}
    yield scenario(
        "brightness day",
        MONDAY,
        "3:00",
        "1 9:00",
        shutters,
        day,
        config,
        base | {f"dev.{entry['shutterName']}": 0 for entry in shutters},
    )
    yield scenario(
        "brightness alarms",
        MONDAY,
        "3:00",
        "1 9:00",
        shutters,
        [*day, ("17:00", put("frost", True)), ("17:00", put("rain", True)), ("1 5:50", put("rain", False))],
        config,
        base,
    )
    yield scenario("brightness winter", "2024-12-20", "12:00", "1 9:00", shutters[:7], day, config, base)
    zero = [("5:30", put("lux", 0)), ("10:00", put("lux", 100)), ("14:00", put("lux", 0)), ("15:55", put("lux", 0))]
    yield scenario("brightness 0 lux before time", MONDAY, "3:00", "23:59", shutters, zero, config, base)
    yield scenario(
        "brightness 0 lux then bright",
        MONDAY,
        "3:00",
        "23:59",
        shutters,
        [*zero, ("15:58", put("lux", 800))],
        config,
        base,
    )
    yield scenario(
        "brightness start dark",
        MONDAY,
        "18:00",
        "23:59",
        shutters,
        [("18:10", put("lux", 3)), ("19:00", put("lux", 1200))],
        config,
        base,
    )
    yield scenario(
        "brightness refresh",
        MONDAY,
        "15:59",
        "23:59",
        shutters[:3],
        [(f"16:{minute}", put("lux", 300)) for minute in range(10, 50, 5)],
        config,
        base,
    )
    for state in (False, True):
        for drive in ("off", "onlyUp", "onlyDown", "upDown"):
            windows = [
                row(
                    "A",
                    typeUp="lightsensor",
                    typeDown="lightsensor",
                    triggerID="win",
                    autoDrive=drive,
                    driveAfterClose=True,
                    triggerChange="upDown",
                ),
                row(
                    "B",
                    typeUp="lightsensor",
                    typeDown="lightsensor",
                    triggerID="win",
                    autoDrive=drive,
                    useOpenWindowLevel=True,
                    triggerDrive="60",
                ),
            ]
            yield scenario(
                f"brightness window {'open' if state else 'closed'} autoDrive {drive}", MONDAY, "15:00", "1 9:00", windows,
                [("17:00", put("lux", 100)), ("19:00", put("win", not state)), ("20:00", put("win", state)), ("1 6:00", put("lux", 9000)), ("1 7:00", put("win", False))],
                config, base | {"win": state, "lux": 8000},
            )  # fmt: skip
    yield scenario(
        "brightness already there", MONDAY, "3:00", "23:59", [row("A", typeUp="lightsensor", typeDown="lightsensor"), row("B", typeUp="lightsensor", typeDown="lightsensor", triggerID="win")],
        [("6:00", put("lux", 9000)), ("17:59", put("dev.A", 0)), ("17:59", put("dev.B", 0)), ("18:00", put("lux", 10))], config | {"currentShutterState": True},
        base | {"dev.A": 100, "dev.B": 100, "win": False},
    )  # fmt: skip


def _windows() -> Iterator[dict[str, Any]]:
    kinds = {
        "none": ({"triggerState": "false"}, False, True, True),
        "tilted": ({"triggerState": "0", "triggerStateTilted": "1"}, 0, 2, 1),
    }
    for tilted, (states, closed, opened, half) in kinds.items():
        for change in ("off", "onlyUp", "onlyDown", "upDown"):
            for after in (False, True):
                settings = states | {
                    "triggerID": "win",
                    "triggerChange": change,
                    "driveAfterClose": after,
                    "triggerDrive": "80",
                    "triggerDriveTildet": "50",
                }
                yield scenario(
                    f"window {tilted} change {change} afterClose {after}", MONDAY, "7:00", "21:00",
                    [row("A", **settings), row("B", **settings, trigDelyUp="3", trigDelyDown="5"), row("C", **settings, ignoreTriggerAutoState=True), row("D", **settings, heightUp="0", heightDown="100")],
                    [("8:00", press("closeAll")), ("9:00", put("win", half)), ("9:10", put("win", opened)), ("9:20", put("win", closed)), ("10:00", put("win", opened)),
                     ("10:00:02", put("win", closed)), ("11:00", put("win", opened)), ("11:30", press("closeAll")), ("11:40", put("win", closed)),
                     ("12:00", put("shutters.autoUp.C", False)), ("12:00", put("shutters.autoDown.C", False)), ("12:00", put("shutters.autoUp.A", False)),
                     ("12:00", put("shutters.autoDown.A", False)), ("12:30", put("win", opened)), ("13:00", put("win", closed)), ("14:00", put("win", opened)),
                     ("14:10", move("B", 20)), ("14:30", put("win", closed)), ("15:00", put("win", half)), ("15:30", put("win", closed))],
                    None, {"win": closed},
                )  # fmt: skip
    ups = ("living", "sleep", "children", "sunrise", "goldenhour End")
    downs = ("living", "sleep", "children", "sunset", "goldenhour")
    for drive in ("off", "onlyUp", "onlyDown", "upDown"):
        for level in (False, True):
            settings = {"triggerID": "win", "triggerState": "0", "triggerStateTilted": "1", "autoDrive": drive, "driveAfterClose": True, "triggerChange": "onlyDown",
                        "useOpenWindowLevel": level, "triggerDrive": "70", "triggerDriveTildet": "35"}  # fmt: skip
            for value in (1, 2):
                yield scenario(
                    f"window {value} at automatic drive {drive} openWindowLevel {level}", MONDAY, "2:00", "1 9:00",
                    [row(up[:3] + down, typeUp=up, typeDown=down, **settings) for up, down in zip(ups, downs, strict=True)] + [row("elev", typeDown="elevation", LateDown=True, **settings)],
                    [("12:00", press("openAll")), ("23:00", put("win", 0))], {"LateAllDown": True, "currentShutterStateTime": 45},
                    {"win": value} | {f"dev.{up[:3]}{down}": 0 for up, down in zip(ups, downs, strict=True)},
                )  # fmt: skip
    vent = {
        "typeDown": "living",
        "triggerID": "win",
        "autoDrive": "upDown",
        "useOpenWindowLevel": True,
        "triggerDrive": "30",
        "triggerChange": "upDown",
    }
    late = {"W_shutterDownLiving": "20:00", "currentShutterStateTime": 60}
    yield scenario(
        "vent closed meanwhile",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent)],
        [("20:00:30", put("win", False)), ("21:00", put("win", True))],
        late,
        {"win": True},
    )
    yield scenario(
        "vent restart meanwhile",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent)],
        [("20:00:30", restart())],
        late,
        {"win": True},
    )
    yield scenario(
        "vent already there",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent)],
        [("20:00:30", put("dev.A", 30))],
        late,
        {"win": True},
    )
    yield scenario(
        "vent slow shutter",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent)],
        None,
        late,
        {"win": True},
        device={"*": {"run": 80, "steps": 4}},
    )
    yield scenario(
        "vent level is closed",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent | {"triggerDrive": "0"})],
        None,
        late,
        {"win": True},
    )
    yield scenario(
        "vent closed value unknown",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent | {"triggerState": "none"}), row("B", **vent | {"triggerDrive": "x"}), row("C", **vent)],
        None,
        late,
    )
    yield scenario(
        "vent frost",
        MONDAY,
        "18:00",
        "22:00",
        [row("A", **vent, enableAlarmFrost=True)],
        None,
        late | {"alarmFrost": "frost", "alarmFrostLevel": 12},
        {"win": True, "frost": True},
    )
    yield scenario(
        "vent xmas and between",
        "2024-12-20",
        "18:00",
        "23:30",
        [row("A", **vent, useXmasLevel=True, XmasLevel="15"), row("B", **vent, betweenPosition=True)],
        None,
        late,
        {"win": True},
    )
    yield scenario(
        "window without value",
        MONDAY,
        "4:00",
        "23:00",
        [row("A", **vent, typeUp="living")],
        [("22:00", put("win", False))],
        late,
    )
    yield scenario("window text states", MONDAY, "18:00", "22:00", [row("A", **vent | {"triggerState": "closed", "triggerStateTilted": "tilted", "triggerDriveTildet": 10})],
                   [("21:00", put("win", "open")), ("21:30", put("win", "closed"))], late, {"win": "tilted"})  # fmt: skip
    yield scenario(
        "window restart while open",
        MONDAY,
        "18:00",
        "23:00",
        [row("A", **vent)],
        [("20:30", put("win", False)), ("21:00", put("win", True)), ("21:30", restart()), ("22:00", put("win", False))],
        late,
        {"win": False},
    )
    yield scenario("two shutters one window", MONDAY, "18:00", "23:00", [row("A", **vent), row("B", **vent), row("C", **vent, enabled=False)],
                   [("20:30", put("win", True)), ("20:30:00", put("win", True)), ("21:00", put("win", False))], late | {"driveDelayUpLiving": 1}, {"win": False})  # fmt: skip


def _sun_protection() -> Iterator[dict[str, Any]]:
    warm = [("9:00", put("in", 24)), ("9:05", put("out", 26)), ("9:10", put("lux", 40000)), ("12:01", put("lux", 45000)), ("14:00", put("lux", 19500)),
            ("14:30", put("lux", 9000)), ("14:33:30", put("lux", 8000)), ("14:50", put("lux", 50000)), ("16:00", put("out", 22.8)), ("16:10", put("out", 21)),
            ("16:30", put("out", 27)), ("17:00", put("in", 22.5)), ("17:10", put("in", 20)), ("17:30", put("in", 25)), ("20:30", put("in", 26))]  # fmt: skip
    cold = {"in": 20, "out": 15, "lux": 100}
    base = {"tempSensor": "in", "outsideTempSensor": "out", "direction": "180", "directionRange": "60", "tempInside": "23", "tempOutside": "24", "valueLight": "20000",
            "hysteresisOutside": "5", "hysteresisInside": "10", "hysteresisLight": "40"}  # fmt: skip
    for index, kind in enumerate(SUN):
        rows = [
            row("plain", type=kind, **base),
            row("light", type=kind, lightSensor="lux", **base),
            row("delay", type=kind, lightSensor="lux", sunProtectEndDely="12", **base),
            row("keep", type=kind, lightSensor="lux", **base | {"KeepSunProtect": True}),
            row("heat", type=kind, heatProtection=True, tempHeatProtection="25.5", **base),
            row("inverted", type=kind, heightUp="0", heightDown="100", heightDownSun="60", lightSensor="lux", **base),
        ]
        yield scenario(f"sun {index} {kind}", MONDAY, "7:00", "22:00", rows, warm, None, cold)
        yield scenario(f"sun {index} autoSun off", MONDAY, "7:00", "22:00", rows[:2],
                       [*warm, ("8:00", put("shutters.autoSun.plain", False)), ("10:30", put("shutters.autoSun.light", False)), ("14:55", put("shutters.autoSun.plain", True)), ("15:00", put("shutters.autoSun.light", True))], None, cold)  # fmt: skip
        yield scenario(f"sun {index} closed in the morning", MONDAY, "2:00", "22:00", [entry | {"typeUp": "living", "typeDown": "sunset"} for entry in rows[:4]], None,
                       {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": "12:30"},
                       {"in": 25, "out": 27, "lux": 30000} | {f"dev.{entry['shutterName']}": 0 for entry in rows})  # fmt: skip
        yield scenario(f"sun {index} closed and over before opening", MONDAY, "2:00", "22:00", [entry | {"typeUp": "sunrise"} for entry in rows[:3]],
                       [("12:00", put("in", 15)), ("12:01", put("out", 15)), ("12:02", put("lux", 0))], {"astroDelayUp": 600},
                       {"in": 25, "out": 27, "lux": 30000} | {f"dev.{entry['shutterName']}": 0 for entry in rows})  # fmt: skip
        for drive in ("off", "onlyUp", "onlyDown", "upDown"):
            window = {"triggerID": "win", "autoDrive": drive}
            yield scenario(
                f"sun {index} window autoDrive {drive}", MONDAY, "7:00", "22:00",
                [row("after", type=kind, lightSensor="lux", **base | {"driveAfterClose": True}, **window, triggerChange="upDown", triggerDrive="100"), row("no", type=kind, lightSensor="lux", **base, **window),
                 row("vent", type=kind, lightSensor="lux", **base | {"driveAfterClose": True}, **window, triggerChange="upDown", triggerDrive="60", sunProtectEndDely=2)],
                [*warm, ("8:00", put("win", True)), ("11:00", put("win", False)), ("13:30", put("win", True)), ("14:40", put("win", False)), ("15:30", put("win", True)), ("18:00", put("win", False))],
                None, cold | {"win": False},
            )  # fmt: skip
        yield scenario(
            f"sun {index} alarm", MONDAY, "7:00", "22:00", [entry | {"enableAlarmWind1": True} for entry in rows[:2]] + [row("win", type=kind, lightSensor="lux", **base | {"driveAfterClose": True}, triggerID="win", autoDrive="upDown", enableAlarmWind1=True)],
            [("8:30", put("wind", True)), *warm, ("13:00", put("wind", False)), ("13:55", put("wind", True)), ("18:30", put("wind", False))],
            {"alarmWind1": "wind", "alarmWind1Level": 100}, cold | {"wind": False, "win": True},
        )  # fmt: skip
        yield scenario(
            f"sun {index} manual", MONDAY, "7:00", "22:00", rows[:4],
            [*warm, ("10:00", move("plain", 50)), ("11:00", move("light", 100)), ("13:00", press("autoAll")), ("15:00", move("delay", 0)), ("15:30", press("openAll")), ("16:20", move("keep", 30))], None, cold,
        )  # fmt: skip
        stored = {name: {"shutterName": name, "currentAction": action, "currentHeight": 30, "triggerAction": action, "triggerHeight": 30, "oldHeight": 30, "firstCompleteUp": True, "lastAutoAction": "down_Sunprotect"}
                  for name, action in (("plain", ""), ("light", "sunProtect"), ("delay", "none"))}  # fmt: skip
        yield scenario(f"sun {index} restart", MONDAY, "11:00", "22:00", rows[:3], [*warm[3:], ("13:07", restart()), ("14:35", restart(down=600))], None,
                       {"in": 25, "out": 27, "lux": 30000, "shutters.currentStates": json.dumps(stored), "dev.plain": 30, "dev.light": 30, "dev.delay": 30})  # fmt: skip
    for direction, spread in (("90", "50"), ("350", "40"), ("10", "60"), ("270", "95"), (0, 180), ("180", "0")):
        yield scenario(
            f"sun direction {direction}+-{spread}",
            MONDAY,
            "4:00",
            "22:00",
            [row("A", type="only direction", direction=direction, directionRange=spread)],
            None,
            {"sunProtEndElevation": -5},
        )
    yield scenario(
        "sun end elevation",
        MONDAY,
        "4:00",
        "22:00",
        [row("A", type="only direction", direction="180", directionRange="180")],
        None,
        {"sunProtEndElevation": 30},
    )
    yield scenario("sun light 2 minutes", MONDAY, "11:00", "14:00", [row("A", type="only outside temperature", **base | {"lightSensor": "lux"})],
                   [(f"12:{minute:02d}:{second:02d}", put("lux", 100 if (minute * 3 + second // 20) % 4 < 2 else 30000 + minute)) for minute in range(0, 40) for second in (0, 20, 40)], None, {"in": 25, "out": 30, "lux": 0})  # fmt: skip
    yield scenario(
        "sun sensors missing",
        MONDAY,
        "7:00",
        "22:00",
        [row(f"A{index}", type=kind, **base) for index, kind in enumerate(SUN[:6])],
    )
    yield scenario(
        "sun sensors not configured",
        MONDAY,
        "7:00",
        "22:00",
        [
            row(f"A{index}", type=kind, **base | {"tempSensor": "", "outsideTempSensor": ""})
            for index, kind in enumerate(SUN[:6])
        ],
        warm,
        None,
        cold,
    )
    yield scenario(
        "sun and down in the evening",
        MONDAY,
        "7:00",
        "23:00",
        [row(f"A{index}", type=kind, typeDown="sunset", typeUp="living", **base) for index, kind in enumerate(SUN[:6])],
        warm[:3],
        {"astroDelayDown": -120},
        cold,
    )
    yield scenario(
        "sun text values",
        MONDAY,
        "7:00",
        "22:00",
        [row("A", type="in- & outside temperature", **base)],
        [
            ("9:00", put("in", "24.5")),
            ("9:05", put("out", "26")),
            ("16:00", put("out", "x")),
            ("16:10", put("in", None)),
        ],
        None,
        cold,
    )


def _alarms() -> Iterator[dict[str, Any]]:
    names = {"Wind1": 70, "Wind2": 90, "Rain": 80, "Frost": 20, "Fire": 100}
    config = {f"alarm{name}": f"alarm.{name}" for name in names} | {
        f"alarm{name}Level": level for name, level in names.items()
    }
    quiet = {f"alarm.{name}": False for name in names} | {"win": False}
    enabled = {f"enableAlarm{name}": True for name in names}
    window = {"triggerID": "win", "driveAfterClose": True, "triggerDrive": "85"}

    def rows(**more: Any) -> list[Row]:
        return [
            row("open", **enabled, **more),
            row("closed", **enabled, **more),
            row("window", **enabled, **more | window),
            row("window2", **enabled, **more | window | {"driveAfterClose": False}),
            row("inverted", **enabled, **more, heightUp="0", heightDown="100"),
            row("none", **more),
        ]

    levels = {"dev.closed": 0, "dev.window": 0, "dev.window2": 0, "dev.inverted": 0}
    prepare = [("8:00", press("closeAll")), ("8:10", move("open", 100))]
    for name, level in names.items():
        for state in (False, True):
            yield scenario(
                f"alarm {name} window {'open' if state else 'closed'}", MONDAY, "7:00", "15:00", rows(),
                [*prepare, ("8:30", put("win", state)), ("9:00", put(f"alarm.{name}", True)), ("9:30", put(f"alarm.{name}", True)), ("10:00", put(f"alarm.{name}", False)), ("10:30", put(f"alarm.{name}", False)),
                 ("11:00", press("openAll")), ("11:30", put(f"alarm.{name}", True)), ("12:00", press("closeAll")), ("12:30", put(f"alarm.{name}", False)), ("13:00", press("openAll")),
                 ("13:30", put(f"alarm.{name}", True)), ("13:40", restart()), ("14:00", put(f"alarm.{name}", False))],
                config, quiet | levels,
            )  # fmt: skip
        yield scenario(
            f"alarm {name} level reached", MONDAY, "7:00", "15:00", rows(),
            [*prepare, *[("8:20", move(entry, level)) for entry in ("open", "closed", "window", "inverted")], ("9:00", put(f"alarm.{name}", True)), ("10:00", put(f"alarm.{name}", False))],
            config, quiet | levels,
        )  # fmt: skip
        yield scenario(
            f"alarm {name} at automatic drives", MONDAY, "3:00", "1 9:00",
            [row(f"{up[:3]}{down}", typeUp=up, typeDown=down, **enabled) for up, down in
             (("living", "living"), ("sleep", "sleep"), ("children", "children"), ("sunrise", "sunset"), ("goldenhour End", "goldenhour"), ("living-auto", "elevation"), ("lightsensor", "lightsensor"))],
            [("4:00", put(f"alarm.{name}", True)), ("8:00", put(f"alarm.{name}", False)), ("9:00", press("autoAll")), ("10:00", press("openAll")), ("17:00", put(f"alarm.{name}", True)),
             ("20:59", put("lux", 10)), ("23:30", put(f"alarm.{name}", False)), ("1 7:00", put("lux", 9000))],
            config | {"lightsensorUpDown": "lux"}, quiet | {"lux": 2000, "control.autoLiving": True},
        )  # fmt: skip
        for other in names:
            if other == name:
                continue
            for state in (False, True):
                yield scenario(
                    f"alarm {name} and {other} window {'open' if state else 'closed'}", MONDAY, "7:00", "13:00", rows()[:4],
                    [*prepare, ("8:30", put("win", state)), ("9:00", put(f"alarm.{name}", True)), ("9:20", put(f"alarm.{other}", True)), ("10:00", put(f"alarm.{name}", False)), ("10:30", put(f"alarm.{other}", False)),
                     ("11:00", press("openAll")), ("11:10", press("closeAll")), ("11:30", put(f"alarm.{name}", True)), ("11:40", put(f"alarm.{other}", True)), ("12:00", put(f"alarm.{other}", False)), ("12:30", put(f"alarm.{name}", False))],
                    config, quiet | levels,
                )  # fmt: skip
    yield scenario("alarm without saved position", MONDAY, "7:00", "12:00", rows(), [("9:00", put("alarm.Wind1", False)), ("10:00", put("alarm.Rain", False)), ("10:30", put("alarm.Wind2", False)), ("11:00", put("alarm.Frost", False))],
                   config, quiet | levels | {f"alarm.{name}": True for name in ("Wind1", "Wind2", "Rain", "Frost")})  # fmt: skip
    yield scenario(
        "alarm as number",
        MONDAY,
        "7:00",
        "12:00",
        rows(),
        [
            ("9:00", put("alarm.Wind1", 1)),
            ("10:00", put("alarm.Wind1", 0)),
            ("10:30", put("alarm.Rain", "true")),
            ("11:00", put("alarm.Rain", "false")),
        ],
        config,
        quiet | levels,
    )
    yield scenario(
        "alarm during drive",
        MONDAY,
        "7:00",
        "12:00",
        rows()[:3],
        [
            *prepare,
            ("9:00", press("closeAll")),
            ("9:00:08", put("alarm.Wind1", True)),
            ("9:00:30", put("alarm.Wind1", False)),
            ("9:00:35", put("alarm.Wind2", True)),
            ("10:00", put("alarm.Wind2", False)),
        ],
        config,
        quiet | levels,
    )
    yield scenario("alarm window changes", MONDAY, "7:00", "12:00", [entry | {"triggerChange": "upDown"} for entry in rows()[2:4]],
                   [*prepare, ("9:00", put("alarm.Rain", True)), ("9:10", put("win", True)), ("9:20", put("win", False)), ("9:30", put("win", True)), ("10:00", put("alarm.Rain", False)), ("11:00", put("win", False))], config, quiet | levels)  # fmt: skip


def _manual() -> Iterator[dict[str, Any]]:
    day = [("9:00", move("A", 50)), ("9:00", move("B", 50)), ("10:00", move("A", 100)), ("11:00", move("A", 0)), ("12:00", move("A", 30)), ("13:00", put("dev.A", 97)), ("13:30", put("dev.A", 98)),
           ("14:00", put("dev.B", 2)), ("15:00", move("B", 100)), ("16:00", move("A", 42))]  # fmt: skip
    rows = [
        row("A", typeUp="living", typeDown="living"),
        row("B", typeUp="living", typeDown="living", heightUp="0", heightDown="100", heightDownSun="70"),
    ]
    for block in (False, True):
        for step in (1, 5, 10, "5"):
            for check, seconds in ((False, 60), (True, 30), (True, "0"), (True, None)):
                if step != 5 and check:
                    continue
                yield scenario(
                    f"manual block {block} round {step!r} check {check} {seconds}", MONDAY, "3:00", "1 8:00", rows, day,
                    {"blockManuMode": block, "shutterStateRound": step, "currentShutterState": check, "currentShutterStateTime": seconds}, {"dev.A": 0},
                    device={"*": {"run": 25, "steps": 3, "off": 1}},
                )  # fmt: skip
    yield scenario("manual before first opening", MONDAY, "0:00", "14:00", [row("A", typeUp="living"), row("B", typeUp="living"), row("C", typeUp="living")],
                   [("4:00", move("A", 100)), ("4:00", move("B", 60))], {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": "08:00"}, {"dev.A": 0, "dev.B": 0, "dev.C": 0})  # fmt: skip
    yield scenario(
        "manual same level names",
        MONDAY,
        "3:00",
        "14:00",
        [row("A", typeUp="living"), row("A2", name="dev.A", typeUp="living")],
        [("9:00", move("A", 50)), ("11:00", move("A", 100))],
        None,
        {"dev.A": 0},
    )
    yield scenario(
        "manual 0-255",
        MONDAY,
        "3:00",
        "23:00",
        [
            row(
                "A",
                typeUp="living",
                typeDown="living",
                heightUp="255",
                heightDown="0",
                heightDownSun="128",
                type="only direction",
                direction="180",
            )
        ],
        [("9:00", move("A", 200))],
        None,
        {"dev.A": 0},
    )
    yield scenario(
        "shutter without value",
        MONDAY,
        "3:00",
        "1 3:00",
        [row("A", typeUp="living", typeDown="living")],
        [("12:00", press("closeAll")), ("13:00", put("dev.A", 100)), ("14:00", press("closeAll"))],
        None,
        {"dev.A": None},
    )
    yield scenario(
        "shutter text value",
        MONDAY,
        "3:00",
        "1 3:00",
        [row("A", typeUp="living", typeDown="living")],
        [("12:00", put("dev.A", "50"))],
        None,
        {"dev.A": "0"},
    )


def _control() -> Iterator[dict[str, Any]]:
    kinds = [("living", "living"), ("living-auto", "living-auto"), ("sleep", "sleep"), ("sleep-auto", "sleep-auto"), ("children", "children"), ("children-auto", "children-auto"),
             ("sunrise", "sunset"), ("manual-only", "manual-only"), ("living", "sleep")]  # fmt: skip
    rows = [row(f"{up}_{down}", typeUp=up, typeDown=down) for up, down in kinds]
    for index, button in enumerate(BUTTONS):
        start = {f"dev.{entry['shutterName']}": [100, 0, 30, 55][(index + n) % 4] for n, entry in enumerate(rows)}
        yield scenario(
            f"button {button}",
            MONDAY,
            "10:00",
            "14:00",
            rows,
            [
                ("11:00", press(button)),
                ("12:00", press(button)),
                ("13:00", put(f"control.{button}", False)),
                ("13:30", put(f"control.{button}", True, ack=True)),
            ],
            None,
            start,
        )
    alarm = [
        row("A", typeUp="living", typeDown="living", enableAlarmFrost=True),
        row("B", typeUp="living", typeDown="living", enableAlarmFire=True),
        row("C", typeUp="living", typeDown="living", enabled=False),
        row("D", typeUp="living", typeDown="living", enabled="true"),
    ]
    yield scenario("buttons with alarm", MONDAY, "10:00", "17:00", alarm, [("11:00", put("frost", True)), ("11:30", press("closeAll")), ("12:00", press("openAll")), ("12:30", put("fire", True)), ("13:00", press("closeAll")),
                   ("14:00", put("fire", False)), ("15:00", press("closeAll")), ("15:30", press("openAll")), ("16:00", put("frost", False))], {"alarmFrost": "frost", "alarmFire": "fire", "alarmFireLevel": 90, "driveDelayUpLiving": 0}, {"frost": False, "fire": False})  # fmt: skip
    yield scenario(
        "buttons quickly",
        MONDAY,
        "10:00",
        "12:00",
        rows,
        [
            ("11:00", press("closeAll")),
            ("11:00:05", press("openAll")),
            ("11:00:12", press("sunProtect")),
            ("11:00:12", press("autoAll")),
        ],
    )
    yield scenario("switches", MONDAY, "10:00", "16:00", rows[:3], [(f"{11 + index // 6}:{index % 6 * 10:02d}", put(f"control.{switch}", value, **options)) for index, (switch, value, options) in enumerate(
        (switch, value, options) for switch in ("Holiday", "schoolfree", "autoLiving", "autoSleep", "autoChildren", "Xmas") for value, options in ((True, {}), (True, {}), (False, {"ack": True}), ("false", {})))])  # fmt: skip
    yield scenario(
        "switches as text",
        MONDAY,
        "0:00",
        "23:00",
        rows[1:6:2],
        None,
        None,
        {f"control.auto{area}": "true" for area in ("Living", "Sleep", "Children")},
    )
    yield scenario("commands while stopped", MONDAY, "10:00", "12:00", rows[:3], None, None,
                   {"control.closeAll": {"val": True, "ack": False}, "control.Holiday": {"val": True, "ack": False}, "control.autoLiving": {"val": True, "ack": False}, "shutters.autoUp.living_living": {"val": False, "ack": False}})  # fmt: skip
    yield scenario("switches of the shutters", MONDAY, "0:00", "2 0:00", rows[:3], [("0:10", put("shutters.autoUp.living_living", False)), ("10:00", put("shutters.autoDown.living_living", False)), ("1 0:10", put("shutters.autoUp.living_living", True)),
                   ("1 10:00", put("shutters.autoDown.living_living", True))], {"triggerAutoLiving": "auto"}, {f"dev.{entry['shutterName']}": 0 for entry in rows})  # fmt: skip
    yield scenario("holiday data points", MONDAY, "0:00", "1 23:59", [row("A", typeUp="living", typeDown="living")],
                   [("12:00", put("user.holiday", True)), ("12:30", put("user.school", True)), ("1 12:00", put("user.holiday", False)), ("1 12:01", put("user.school", False))],
                   {"HolidayDP": "user.holiday", "schoolfreeDP": "user.school", "schoolfreeLivingArea": True, "WE_shutterUpLivingMin": "09:00", "WE_shutterUpLivingMax": "10:00", "WE_shutterDownLiving": "18:00"}, {"user.holiday": False, "user.school": False})  # fmt: skip
    yield scenario(
        "holiday data points at start",
        MONDAY,
        "0:00",
        "12:00",
        [row("A", typeUp="living", typeDown="living")],
        None,
        {"HolidayDP": "user.holiday", "schoolfreeDP": "user.school"},
        {"user.holiday": True, "user.school": True, "dev.A": 0},
    )
    yield scenario(
        "holiday data points missing",
        MONDAY,
        "0:00",
        "12:00",
        [row("A", typeUp="living")],
        None,
        {
            "HolidayDP": "user.holiday",
            "schoolfreeDP": "user.school",
            "publicHolidays": True,
            "publicHolInstance": "none",
            "schoolfree": True,
            "schoolfreeInstance": "none",
        },
        {"dev.A": 0},
    )


def _lifecycle() -> Iterator[dict[str, Any]]:
    rows = [
        row("A", typeUp="living", typeDown="living"),
        row("B b.c;d", typeUp="sunrise", typeDown="sunset"),
        row("C", typeUp="off", typeDown="off"),
    ]
    yield scenario(
        "restart",
        MONDAY,
        "0:00",
        "1 12:00",
        rows,
        [("8:00", restart()), ("12:00", press("closeAll")), ("12:00:05", restart()), ("20:00", restart(down=10800))],
        None,
        {"dev.A": 0, "dev.B b.c;d": 0},
    )
    yield scenario(
        "restart directly after start",
        MONDAY,
        "0:00",
        "12:00",
        rows,
        [("0:00:18", restart(down=1)), ("0:00:21", restart(down=1))],
    )
    changed = [
        row("A new", name="dev.A", typeUp="living", typeDown="living"),
        rows[2] | {"typeDown": "living"},
        row("E", typeDown="living"),
    ]
    yield scenario(
        "rename, delete and add",
        MONDAY,
        "0:00",
        "23:59",
        rows,
        [("8:00", restart(shutters=changed)), ("12:00", restart(shutters=rows))],
        None,
        {"dev.E": 50},
    )
    yield scenario("all shutters deleted", MONDAY, "0:00", "12:00", rows, [("8:00", restart(shutters=[]))])
    yield scenario("no shutters", MONDAY, "0:00", "12:00", [], [("8:00", press("closeAll"))])
    yield scenario(
        "events missing",
        MONDAY,
        "0:00",
        "12:00",
        [],
        [("9:00", put("lux", 100))],
        {"lightsensorUpDown": "lux"},
        None,
        noEvents=True,
    )
    yield scenario("stored states broken", MONDAY, "0:00", "12:00", rows, None, None, {"shutters.currentStates": "{x"})
    yield scenario("stored states empty", MONDAY, "0:00", "12:00", rows, None, None, {"shutters.currentStates": "{}"})
    yield scenario(
        "no control values",
        MONDAY,
        "0:00",
        "12:00",
        rows,
        None,
        None,
        {
            f"control.{switch}": {"val": None}
            for switch in ("Holiday", "schoolfree", "autoLiving", "autoSleep", "autoChildren", "Xmas")
        }
        | {"info.Xmas": {"val": None}},
    )
    empty = {key: "" for key in ("triggerState", "triggerStateTilted", "typeUp", "typeDown", "heightUp", "heightDown", "triggerDrive", "triggerDriveTildet", "triggerChange", "elevation", "type", "heightDownSun", "direction",
             "directionRange", "tempInside", "tempOutside", "valueLight", "autoDrive", "hysteresisOutside", "hysteresisInside", "hysteresisLight", "XmasLevel", "betweenPositionLevel", "trigDelyUp", "trigDelyDown", "sunProtectEndDely")}  # fmt: skip
    yield scenario(
        "empty settings",
        MONDAY,
        "0:00",
        "23:59",
        [
            row("A", tempSensor="in", outsideTempSensor="out", triggerID="win") | empty,
            row("B", tempSensor="in") | empty,
        ],
        [("12:00", put("win", "x"))],
        None,
        {"in": 25, "out": 30, "win": "none"},
    )
    missing = {key: None for key in ("LateDown", "inSummerNotDown", "KeepSunProtect", "driveAfterClose", "useXmasLevel", "betweenPosition", "useOpenWindowLevel", "enableAlarmWind1", "enableAlarmWind2", "enableAlarmRain", "enableAlarmFrost",
               "enableAlarmFire", "lightValueDown", "lightValueUp", "ignoreTriggerAutoState", "currentAction", "currentHeight", "oldHeight", "firstCompleteUp", "triggerHeight", "triggerAction", "sunProtectEndtimerid", "alarmTriggerAction",
               "alarmTriggerLevel", "lastAutoAction")}  # fmt: skip
    yield scenario(
        "old configuration",
        MONDAY,
        "0:00",
        "1 12:00",
        [row("A", typeUp="living", typeDown="lightsensor", type="only direction", direction="180") | missing],
        [("12:00", put("lux", 100)), ("21:00", put("lux", 50)), ("22:00", restart())],
        {"lightsensorUpDown": "lux"},
        {"lux": 3000},
    )
    yield scenario(
        "numbers in the configuration",
        MONDAY,
        "0:00",
        "1 12:00",
        [
            row(
                "A",
                typeUp="living",
                typeDown="sunset",
                type="only direction",
                heightUp=100,
                heightDown=0,
                heightDownSun=30,
                direction=180,
                directionRange=50,
            )
        ],
        [("20:00", press("openAll")), ("20:30", press("autoAll"))],
    )
    yield scenario(
        "invalid level",
        MONDAY,
        "0:00",
        "23:59",
        [
            row("A", typeUp="living", typeDown="living", heightDown="x"),
            row("B", typeUp="living", typeDown="living", heightUp="100%"),
        ],
        [("9:00", press("closeAll")), ("10:00", press("openAll"))],
    )
    yield scenario(
        "nightly reset",
        MONDAY,
        "1:00",
        "4:00",
        rows,
        [("1:30", move("A", 42)), ("2:29:50", move("A", 80))],
        {"shutterStateRound": 5},
    )
    yield scenario(
        "unknown shutter",
        MONDAY,
        "0:00",
        "23:59",
        [row("A", typeUp="living", typeDown="living")],
        None,
        None,
        None,
        device={"*": {"dead": True}},
    )
    yield scenario(
        "intermediate positions",
        MONDAY,
        "3:00",
        "1 0:00",
        rows,
        [("12:00", move("A", 40))],
        None,
        {"dev.A": 0},
        device={"*": {"run": 60, "steps": 9}},
    )
    yield scenario(
        "polar row and light",
        MONDAY,
        "0:00",
        "12:00",
        [row("A", typeUp="lightsensor")],
        [("7:00", put("lux", 900))],
        {"lightsensorUpDown": "lux", "latitude": "80", "longitude": "20"},
        {"lux": 0, "dev.A": 0},
    )


def _stored_states() -> Iterator[dict[str, Any]]:
    """The end of the sun protection from every state a shutter can be in, taken over from an earlier run."""
    base = {
        "tempSensor": "in",
        "outsideTempSensor": "out",
        "direction": "180",
        "directionRange": "60",
        "tempInside": "23",
        "tempOutside": "24",
        "valueLight": "20000",
        "driveAfterClose": True,
    }
    states = [
        ("sunProtect", 30, "sunProtect", 30), ("sunProtect", 30, "sunProtect", 100), ("triggered", 100, "sunProtect", 100), ("triggered", 100, "sunProtect", 30),
        ("triggered", 100, "manu_sunProtect", 30), ("OpenInSunProtect", 100, "none", 100), ("OpenInSunProtect", 100, "OpenInSunProtect", 100), ("manu_sunProtect", 30, "none", 30),
        ("triggered", 50, "sunProtect", 100),
    ]  # fmt: skip
    for index, kind in enumerate(SUN[:6]):
        for light in ("", "lux"):
            for wind in (False, True):
                rows = [row(f"S{number}{contact}", type=kind, lightSensor=light, sunProtectEndDely=1, triggerID=contact, autoDrive=drive, enableAlarmWind1=wind, typeUp="living", **base)
                        for number in range(len(states)) for contact, drive in (("", "off"), ("win", "upDown"), ("win2", "onlyDown"))]  # fmt: skip
                stored = {}
                for number, (action, height, trigger, trigger_height) in enumerate(states):
                    for contact in ("", "win", "win2"):
                        stored[f"S{number}{contact}"] = {
                            "shutterName": f"S{number}{contact}", "currentAction": action, "currentHeight": height, "triggerAction": trigger, "triggerHeight": trigger_height, "oldHeight": height,
                            "firstCompleteUp": False, "alarmTriggerLevel": 30, "alarmTriggerAction": "sunProtect", "lastAutoAction": "down_Sunprotect",
                        }  # fmt: skip
                yield scenario(
                    f"sun {index} stored states light {light or 'none'} alarm {wind}", MONDAY, "12:30", "18:00", rows,
                    [("13:07", put("out", 20)), ("13:12", put("lux", 100)), ("13:21", put("lux", 90)), ("13:28", put("in", 10)), ("17:00", put("win", False)), ("17:10", put("win2", False)), ("17:20", put("wind", False))],
                    {"alarmWind1": "wind", "alarmWind1Level": 100},
                    {"in": 25, "out": 27, "lux": 30000, "win": True, "win2": True, "wind": wind, "shutters.currentStates": json.dumps(stored)} | {f"dev.{name}": 70 if name[1] == "8" else entry["currentHeight"] for name, entry in stored.items()},
                )  # fmt: skip
    rows = [
        row(
            f"L{number}",
            typeUp="lightsensor",
            typeDown="lightsensor",
            triggerID="win",
            driveAfterClose=True,
            autoDrive=drive,
            enableAlarmRain=number > 1,
        )
        for number, drive in enumerate(("off", "onlyDown", "upDown"))
    ]
    for action, sensor in (("sunProtect", ""), ("OpenInSunProtect", ""), ("sunProtect", "win")):
        entry = {
            "shutterName": "A",
            "currentAction": action,
            "currentHeight": 0,
            "triggerAction": action,
            "triggerHeight": 0,
            "oldHeight": 0,
            "firstCompleteUp": False,
            "lastAutoAction": "down_Brightness",
        }
        yield scenario(
            f"brightness up during sun protection {action} {sensor or 'no window'}", MONDAY, "4:00", "12:00",
            [row("A", typeUp="lightsensor", typeDown="lightsensor", triggerID=sensor), row("B", typeUp="lightsensor", typeDown="lightsensor", triggerID=sensor, enableAlarmRain=True)],
            [("6:00", put("lux", 9000)), ("9:00", put("rain", False))], {"lightsensorUpDown": "lux", "alarmRain": "rain"},
            {"lux": 1, "win": False, "rain": True, "dev.A": 0, "dev.B": 0, "shutters.currentStates": json.dumps({"A": entry, "B": entry | {"shutterName": "B"}})},
        )  # fmt: skip
    middle = {
        "shutterName": "A",
        "currentAction": "middle",
        "currentHeight": 50,
        "triggerAction": "middle",
        "triggerHeight": 50,
        "oldHeight": 50,
        "firstCompleteUp": True,
        "lastAutoAction": "Down_LivingTime",
    }
    yield scenario("between position alarm at start", MONDAY, "20:00", "23:59", [row("A", typeDown="living", betweenPosition=True, enableAlarmRain=True)], [("23:00", put("rain", False))], {"alarmRain": "rain"},
                   {"rain": True, "dev.A": 50, "shutters.currentStates": json.dumps({"A": middle})})  # fmt: skip
    for level in (0, 100):
        stored = {
            f"L{number}": {
                "shutterName": f"L{number}",
                "currentAction": "down",
                "currentHeight": 0,
                "triggerAction": "down",
                "triggerHeight": 0,
                "oldHeight": 0,
                "firstCompleteUp": False,
                "lastAutoAction": "down_Brightness",
            }
            for number in range(3)
        }
        yield scenario(
            f"brightness up with open window, level {level}", MONDAY, "4:00", "12:00", rows, [("6:00", put("lux", 9000)), ("8:00", put("win", False)), ("9:00", put("rain", False))],
            {"lightsensorUpDown": "lux", "lightsensorUpTime": "05:00", "alarmRain": "rain"}, {"lux": 1, "win": True, "rain": True, "shutters.currentStates": json.dumps(stored)} | {f"dev.L{number}": level for number in range(3)},
        )  # fmt: skip


def all_scenarios() -> list[dict[str, Any]]:
    """Every hand made scenario, the names are unique."""
    groups = (
        _areas,
        _astro,
        _special_times,
        _brightness,
        _windows,
        _sun_protection,
        _alarms,
        _manual,
        _control,
        _lifecycle,
        _stored_states,
    )
    result = [item for group in groups for item in group()]
    assert len({item["name"] for item in result}) == len(result)
    return result
