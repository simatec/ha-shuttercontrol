"""Seeded random scenarios: random configuration, 1-5 shutters and random events over 1-3 days."""

from __future__ import annotations

from datetime import datetime
import json
import random
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
UP = ["living", "living-auto", "sleep", "sleep-auto", "children", "children-auto", "sunrise", "goldenhour End",
      "lightsensor", "manual-only", "off"]  # fmt: skip
DOWN = ["living", "living-auto", "sleep", "sleep-auto", "children", "children-auto", "sunset", "elevation",
        "goldenhour", "lightsensor", "manual-only", "off"]  # fmt: skip
SUN = ["in- & outside temperature", "only direction", "in- & outside temperature and direction",
       "outside temperature and direction", "only outside temperature", "only inside temperature", "off"]  # fmt: skip
BUTTONS = ["closeAll", "openAll", "closeLiving", "openLiving", "closeSleep", "openSleep", "closeChildren",
           "openChildren", "sunProtect", "sunProtectSleep", "sunProtectChildren", "sunProtectLiving", "autoAll"]  # fmt: skip
SWITCHES = ["Holiday", "schoolfree", "autoLiving", "autoSleep", "autoChildren", "Xmas"]
DRIVE = ["off", "onlyUp", "onlyDown", "upDown"]
ALARMS = ["Wind1", "Wind2", "Rain", "Frost", "Fire"]
DATES = [(2024, 6, 3), (2024, 7, 12), (2024, 8, 23), (2024, 3, 20), (2024, 12, 5), (2024, 12, 23), (2025, 1, 5),
         (2024, 10, 26), (2025, 3, 29), (2024, 9, 29), (2024, 2, 28), (2024, 11, 29)]  # fmt: skip


def _hhmm(rng: random.Random, low: int, high: int) -> str:
    """Time between two hours, often on a round value so that events fall on the same minute."""
    minute = rng.choice([0, 0, 0, 15, 30, 30, 45, rng.randrange(60)])
    return f"{rng.randrange(low, high):02d}:{minute:02d}"


def _config(rng: random.Random) -> dict[str, Any]:
    config: dict[str, Any] = {
        "latitude": rng.choice(["52.5", "48,1", "51.0", 47.4]),
        "longitude": rng.choice(["13.4", "11,6", "7.1", 8.5]),
        "shutterStateRound": rng.choice([1, 1, 1, 5, 10]),
        "currentShutterState": rng.random() < 0.3,
        "currentShutterStateTime": rng.choice([60, 60, 30, 5, 0, "20", 90]),
        "blockManuMode": rng.random() < 0.4,
        "satIsWeek": rng.random() < 0.3,
        "noGoTime": rng.choice([0, 0, 0, 5, 30, 120]),
        "astroDelayUp": rng.choice([0, 0, 30, -20, 60]),
        "astroDelayDown": rng.choice([0, 0, 30, -20, 60]),
        "driveDelayUpAstro": rng.choice([10, 5, 0, 1, 30]),
        "sunProtEndElevation": rng.choice([10, 10, 5, 20, 0]),
        "LateAllDown": rng.random() < 0.5,
        "LateAllDownTime": _hhmm(rng, 21, 24),
        "betweenPositionTime": _hhmm(rng, 19, 24),
        "lightsensorDown": rng.choice([400, 400, 50]),
        "lightsensorUp": rng.choice([500, 500, 100]),
        "lightsensorDownTime": _hhmm(rng, 14, 21),
        "lightsensorUpTime": _hhmm(rng, 4, 9),
        "publicHolidays": rng.random() < 0.4,
        "publicHolInstance": rng.choice(["feiertage.0", "feiertage.0", ""]),
        "schoolfree": rng.random() < 0.3,
        "schoolfreeInstance": "schulferien.0",
        "SummerStart": rng.choice(["01.03.", "15.05.", "01.10."]),
        "SummerEnd": rng.choice(["30.09.", "31.08.", "01.03."]),
    }
    for area in ("Living", "Sleep", "Children"):
        low = area.lower()
        config[f"{low}Automatic"] = low + rng.choice(["Time", "SunriseSunset", "GoldenHour"])
        config[f"driveDelayUp{area}"] = rng.choice([10, 5, 0, 1, 20])
        config[f"schoolfree{area}Area"] = rng.random() < 0.5
        for week in ("W", "WE"):
            earliest = _hhmm(rng, 4, 8)
            config[f"{week}_shutterUp{area}Min"] = earliest
            config[f"{week}_shutterUp{area}Max"] = earliest if rng.random() < 0.1 else _hhmm(rng, 6, 10)
            config[f"{week}_shutterDown{area}"] = _hhmm(rng, 16, 23)
        if rng.random() < 0.3:
            config[f"triggerAuto{area}"] = f"auto.{low}"
    if rng.random() < 0.3:
        config["HolidayDP"] = "dp.holiday"
    if rng.random() < 0.3:
        config["schoolfreeDP"] = "dp.schoolfree"
    if rng.random() < 0.5:
        config["lightsensorUpDown"] = "lux.global"
    for alarm in ALARMS:
        if rng.random() < 0.35:
            config[f"alarm{alarm}"] = f"alarm.{alarm.lower()}"
        config[f"alarm{alarm}Level"] = rng.choice([100, 100, 0, 50, "80"])
    return config


def _number(rng: random.Random, value: float) -> Any:
    """The configuration contains numbers as strings and as numbers."""
    return value if rng.random() < 0.15 else str(value)


def _shutter(rng: random.Random, index: int) -> dict[str, Any]:
    inverted = rng.random() < 0.2
    contact = rng.random() < 0.55
    kind = rng.choice(["bool", "bool", "num"])
    row = {
        "shutterName": rng.choice([f"S{index}", f"Room {index}", f"R.{index};x, y"]),
        "name": f"dev.s{index}",
        "enabled": rng.choice([True] * 12 + ["true", False]),
        "typeUp": rng.choice(UP[:9] + ["living", "sunrise"] if rng.random() < 0.9 else UP),
        "typeDown": rng.choice(DOWN[:10] + ["living", "sunset"] if rng.random() < 0.9 else DOWN),
        "heightUp": _number(rng, 0 if inverted else 100),
        "heightDown": _number(rng, 100 if inverted else 0),
        "heightDownSun": _number(rng, rng.choice([30, 50, 70])),
        "triggerID": f"win.{rng.choice([index, index, 1])}" if contact else "",
        "triggerState": rng.choice(["false", "false", "true", "none"]) if kind == "bool" else "0",
        "triggerStateTilted": "none" if kind == "bool" else rng.choice(["1", "1", "none"]),
        "triggerDrive": _number(rng, rng.choice([100, 0, 40]) if inverted else rng.choice([100, 100, 40])),
        "triggerDriveTildet": _number(rng, rng.choice([50, 25])),
        "triggerChange": rng.choice(DRIVE),
        "autoDrive": rng.choice(DRIVE),
        "driveAfterClose": rng.random() < 0.5,
        "trigDelyUp": _number(rng, rng.choice([0, 0, 3, 60])),
        "trigDelyDown": _number(rng, rng.choice([0, 0, 3, 60])),
        "useOpenWindowLevel": rng.random() < 0.4,
        "ignoreTriggerAutoState": rng.random() < 0.3,
        "elevation": _number(rng, rng.choice([8, 4, 0, 15])),
        "type": rng.choice(SUN),
        "direction": _number(rng, rng.choice([90, 120, 180, 200, 270, 10, 350])),
        "directionRange": _number(rng, rng.choice([50, 50, 90, 30, 180])),
        "tempInside": _number(rng, 23),
        "tempOutside": _number(rng, rng.choice([23, 20.5])),
        "tempSensor": rng.choice(["temp.in", "temp.in", "temp.in", "temp.in2", ""]),
        "outsideTempSensor": rng.choice(["temp.out", "temp.out", "temp.out", ""]),
        "lightSensor": rng.choice(["lux.sun", "lux.sun", "lux.global", ""]),
        "valueLight": _number(rng, rng.choice([15, 20000])),
        "hysteresisOutside": _number(rng, rng.choice([5, 10, 0])),
        "hysteresisInside": _number(rng, rng.choice([5, 10])),
        "hysteresisLight": _number(rng, rng.choice([5, 40])),
        "sunProtectEndDely": _number(rng, rng.choice([0, 0, 2, 15])),
        "KeepSunProtect": rng.random() < 0.2,
        "heatProtection": rng.random() < 0.3,
        "tempHeatProtection": _number(rng, rng.choice([28, 30])),
        "LateDown": rng.random() < 0.5,
        "inSummerNotDown": rng.random() < 0.15,
        "betweenPosition": rng.random() < 0.35,
        "betweenPositionLevel": _number(rng, rng.choice([50, 20])),
        "useXmasLevel": rng.random() < 0.4,
        "XmasLevel": _number(rng, rng.choice([25, 0])),
        "lightValueDown": rng.choice(["", "", "100", "1000", 30, "12,5"]),
        "lightValueUp": rng.choice(["", "", "200", "2000", 50]),
    }
    for alarm in ALARMS:
        row[f"enableAlarm{alarm}"] = rng.random() < 0.5
    if rng.random() < 0.03:
        # rows of old configurations
        for key in rng.sample(["triggerDriveTildet", "sunProtectEndtimerid", "lightValueDown", "currentAction"], 2):
            row[key] = None
    return row


def _window(row: dict[str, Any], rng: random.Random) -> Any:
    if row["triggerState"] == "0":
        return rng.choice([0, 0, 1, 2])
    return rng.choice([True, False])


ACTIONS = ["", "none", "up", "down", "middle", "sunProtect", "OpenInSunProtect", "Manu_Mode", "manu_sunProtect",
           "triggered", "Xmas", "frost", "wind1"]  # fmt: skip


def _device_name(name: str) -> str:
    return "".join("_" if char in ".;, " else char for char in name)


def _stored(rng: random.Random, shutters: list[dict[str, Any]], states: dict[str, Any]) -> str:
    """Runtime states of an earlier run, also of a shutter that does not exist any more."""
    stored = {}
    sun = ["OpenInSunProtect", "sunProtect", "sunProtect", "manu_sunProtect", "triggered"] * 3
    for row in shutters:
        if rng.random() < 0.8:
            level = states[row["name"]]
            stored[_device_name(row["shutterName"])] = {
                "shutterName": row["shutterName"],
                "currentAction": rng.choice(ACTIONS + sun),
                "currentHeight": level if rng.random() < 0.8 else rng.choice([0, 100, "100", ""]),
                "triggerAction": rng.choice(ACTIONS + sun),
                "triggerHeight": rng.choice([0, 100, 30, level]),
                "oldHeight": level if rng.random() < 0.8 else 50,
                "firstCompleteUp": rng.choice([True, False]),
                "alarmTriggerLevel": rng.choice([0, 100, ""]),
                "alarmTriggerAction": rng.choice(["up", "down", "none", "sunProtect", "sunProtect"]),
                "lastAutoAction": rng.choice(["", "none", "down_Sunprotect", "Down_LivingTime", "up_Brightness"]),
            }
    if rng.random() < 0.4:
        stored["Old_one"] = {"shutterName": "Old one", "currentAction": "up"}
        for channel in ("autoUp", "autoDown", "autoSun", "autoState", "autoLevel"):
            states[f"shutters.{channel}.Old_one"] = {"autoState": "up", "autoLevel": 100}.get(channel, True)
    return json.dumps(stored) if rng.random() < 0.95 else "{broken"


def _sun(rng: random.Random) -> dict[str, Any]:
    """A day with a lot of changes around the thresholds of the sun protection."""
    begin = datetime(*rng.choice(DATES[:3]), rng.choice([0, 6, 9]), 0, 17, tzinfo=TZ)
    duration = 86400 - begin.hour * 3600
    config = _config(rng) | {
        "currentShutterState": False,
        "noGoTime": 0,
        "sunProtEndElevation": rng.choice([10, 10, 25]),
        "latitude": "52.5",
        "longitude": "13.4",
    }
    for alarm in ALARMS:
        if rng.random() < 0.7:
            config[f"alarm{alarm}"] = ""
    shutters = []
    kinds = rng.sample(SUN[:6], 3)
    for index in range(1, 4):
        row = _shutter(rng, index)
        row |= {"enabled": True, "type": kinds[index - 1], "KeepSunProtect": rng.random() < 0.05}
        row |= {
            "typeUp": rng.choice(["living", "sunrise", "off", "lightsensor"]),
            "heightDownSun": rng.choice(["30", "50"]),
        }
        row |= {"tempSensor": "temp.in", "outsideTempSensor": rng.choice(["temp.out"] * 4 + [""])}
        row |= {"direction": rng.choice(["120", "180", "240"]), "directionRange": rng.choice(["50", "90"])}
        row |= {"lightSensor": rng.choice(["lux.sun", "lux.sun", ""]), "valueLight": "20000"}
        if row["triggerID"]:
            row |= {"driveAfterClose": rng.random() < 0.7, "autoDrive": rng.choice(DRIVE)}
        shutters.append(row)
    states: dict[str, Any] = {row["name"]: rng.choice([100, 100, 100, 0, 30, 50]) for row in shutters}
    contacts = sorted({row["triggerID"] for row in shutters} - {""})
    for contact in contacts:
        owner = next(row for row in shutters if row["triggerID"] == contact)
        states[contact] = _window(owner, rng)
    values = {
        "temp.in": [21, 22, 23.5, 25, 26],
        "temp.out": [17, 21, 23.4, 25, 29, 31],
        "lux.sun": [0, 9000, 15000, 30000, 50000],
    }
    weight = {"temp.in": [1, 1, 2, 5, 5], "temp.out": [1, 1, 2, 5, 4, 4], "lux.sun": [1, 2, 2, 5, 5]}
    for sensor, options in values.items():
        states[sensor] = rng.choices(options, weight[sensor])[0]
    for alarm in ALARMS:
        if config.get(f"alarm{alarm}"):
            states[config[f"alarm{alarm}"]] = rng.random() < 0.3
    if rng.random() < 0.5:
        states["shutters.currentStates"] = _stored(rng, shutters, states)
    timeline: list[dict[str, Any]] = []
    for _ in range(rng.choice([15, 40, 80])):
        at = round(rng.uniform(5, duration), 3)
        what = rng.random()
        if what < 0.6:
            sensor = rng.choice(list(values))
            timeline.append({"t": at, "set": [sensor, rng.choices(values[sensor], weight[sensor])[0]]})
        elif what < 0.8 and contacts:
            contact = rng.choice(contacts)
            owner = next(row for row in shutters if row["triggerID"] == contact)
            timeline.append({"t": at, "set": [contact, _window(owner, rng)]})
        elif what < 0.85:
            timeline.append({"t": at, "move": [rng.choice(shutters)["name"], rng.choice([0, 100, 100, 100, 30, 50])]})
        elif what < 0.93:
            alarm = config.get(f"alarm{rng.choice(ALARMS)}")
            if alarm:
                timeline.append({"t": at, "set": [alarm, rng.random() < 0.4]})
        elif what < 0.97:
            timeline.append(
                {"t": at, "set": [f"control.{rng.choice(['openAll', 'autoAll', 'sunProtect', 'closeAll'])}", True]}
            )
        elif at < duration - 600:
            timeline.append({"t": at, "restart": {"down": 2}})
    return _finish(rng, begin, duration, config, shutters, states, timeline)


def _odd(rng: random.Random, scenario: dict[str, Any]) -> None:
    """Rare situations: earlier runs, missing or invalid settings, changes of the shutter list."""
    states, config, shutters = scenario["states"], scenario["config"], scenario["shutters"]
    if rng.random() < 0.6:
        states["shutters.currentStates"] = _stored(rng, shutters, states)
    if rng.random() < 0.3:
        config["latitude"] = rng.choice(["", None, "abc", "95", 0, "70,5", "-52.5", "82"])
        config["longitude"] = rng.choice(["", None, "13.4", 0, "-120.5"])
        if rng.random() < 0.6:
            scenario["system"] = {"latitude": rng.choice([52.5, "48.1", ""]), "longitude": rng.choice([13.4, "11.6"])}
    for switch in SWITCHES:
        if rng.random() < 0.3:
            states[f"control.{switch}"] = {"val": None}
    if rng.random() < 0.3:
        states["info.Xmas"] = rng.random() < 0.5
    if rng.random() < 0.3:
        # another list of shutters after a change of the configuration
        changed = [dict(row) for row in shutters if rng.random() < 0.7]
        for row in changed:
            if rng.random() < 0.4:
                row["shutterName"] += " new"
        scenario["timeline"] = [event for event in scenario["timeline"] if "restart" not in event]
        at = rng.randrange(3600, scenario["duration"] - 3600)
        scenario["timeline"].append({"t": at, "restart": {"down": 5, "shutters": changed}})
        scenario["timeline"].sort(key=lambda event: event["t"])
    if rng.random() < 0.1:
        for row in shutters:
            row["shutterStateRound"] = 0
        config["shutterStateRound"] = rng.choice([0, "5", None])
    if rng.random() < 0.05:
        shutters[0]["shutterName"] = ""
    if rng.random() < 0.05:
        shutters[0]["name"] = ""
    if rng.random() < 0.05 and len(shutters) > 1:
        shutters[1]["shutterName"] = shutters[0]["shutterName"]
    if rng.random() < 0.05:
        config["SummerStart"] = rng.choice(["", "31.13.", "1.4", None])
    if rng.random() < 0.1:
        config["XMasStart"] = rng.choice(["", "24.12.", "01.01."])
        config["XMasEnd"] = rng.choice(["26.12.", "31.12.", "06.01."])


def generate(seed: int) -> dict[str, Any]:
    """Scenario of a seed."""
    rng = random.Random(seed)
    profile = seed % 4
    if profile == 1:
        scenario = _sun(rng)
    else:
        scenario = _general(rng)
        if profile == 3:
            _odd(rng, scenario)
    return {"name": f"random-{seed}", **scenario}


def _general(rng: random.Random) -> dict[str, Any]:
    days = rng.choice([1, 1, 2, 2, 3])
    begin = datetime(*rng.choice(DATES), rng.choice([0, 0, 3, 7, 12]), rng.choice([0, 0, 13]), 17, tzinfo=TZ)
    duration = days * 86400
    config = _config(rng)
    shutters = [_shutter(rng, n + 1) for n in range(rng.randint(1, 5))]
    used = {row["triggerID"] for row in shutters} - {""}
    states: dict[str, Any] = {}
    for row in shutters:
        states[row["name"]] = rng.choice([100, 100, 0, 0, 30, 42])
    for contact in used:
        owner = next(row for row in shutters if row["triggerID"] == contact)
        if rng.random() < 0.95:
            states[contact] = (
                _window(owner, rng)
                if rng.random() < 0.4
                else (0 if owner["triggerState"] == "0" else owner["triggerState"] == "true")
            )
    sensors = {
        "temp.in": lambda: round(rng.uniform(20, 28), 1),
        "temp.in2": lambda: round(rng.uniform(20, 28), 1),
        "temp.out": lambda: round(rng.uniform(18, 34), 1),
        "lux.sun": lambda: rng.choice([0, 10, 14, 16, 5000, 13000, 19500, 40000, 60000]),
        "lux.global": lambda: rng.choice([0, 0, 20, 80, 150, 390, 400, 450, 600, 5000]),
    }
    for sensor, value in sensors.items():
        if rng.random() < 0.95:
            states[sensor] = value()
    booleans = ["dp.holiday", "dp.schoolfree", "auto.living", "auto.sleep", "auto.children", "feiertage.0.heute.boolean",
                "feiertage.0.morgen.boolean", "schulferien.0.info.today", "schulferien.0.info.tomorrow"]  # fmt: skip
    booleans += [config[f"alarm{alarm}"] for alarm in ALARMS if config.get(f"alarm{alarm}")]
    for boolean in booleans:
        states[boolean] = rng.random() < (0.1 if boolean.startswith("alarm") else 0.35)
    for switch in SWITCHES:
        if rng.random() < 0.5:
            states[f"control.{switch}"] = {"val": rng.random() < 0.5, "ack": rng.random() < 0.9}
    if rng.random() < 0.2:
        row = rng.choice(shutters)
        for channel in ("autoUp", "autoDown", "autoSun"):
            name = _device_name(row["shutterName"])
            states[f"shutters.{channel}.{name}"] = rng.random() < 0.5

    timeline: list[dict[str, Any]] = []
    for _ in range(int(days * rng.choice([4, 10, 25]))):
        moment = rng.choice(
            [rng.uniform(5, duration), rng.uniform(5, duration), float(rng.randrange(0, duration, 1800) + 43)]
        )
        at = round(moment, 3)
        what = rng.random()
        row = rng.choice(shutters)
        if what < 0.25:
            sensor = rng.choice(list(sensors))
            timeline.append({"t": at, "set": [sensor, sensors[sensor]()]})
        elif what < 0.45 and used:
            contact = rng.choice(sorted(used))
            owner = next(entry for entry in shutters if entry["triggerID"] == contact)
            timeline.append({"t": at, "set": [contact, _window(owner, rng)]})
            if rng.random() < 0.6:
                timeline.append({"t": at + rng.choice([2, 40, 600]), "set": [contact, _window(owner, rng)]})
        elif what < 0.57:
            boolean = rng.choice(booleans)
            timeline.append({"t": at, "set": [boolean, rng.random() < 0.6]})
            if boolean.startswith("alarm"):
                timeline.append({"t": at + rng.choice([30, 900, 7200]), "set": [boolean, False]})
        elif what < 0.72:
            level = rng.choice([0, 100, 30, 50, 70, 42, 97, 3])
            timeline.append({"t": at, rng.choice(["move", "set"]): [row["name"], level]})
        elif what < 0.84:
            timeline.append(
                {"t": at, "set": [f"control.{rng.choice(BUTTONS)}", rng.random() < 0.95, {"ack": rng.random() < 0.1}]}
            )
        elif what < 0.92:
            timeline.append(
                {"t": at, "set": [f"control.{rng.choice(SWITCHES)}", rng.random() < 0.5, {"ack": rng.random() < 0.1}]}
            )
        elif what < 0.97:
            name = _device_name(row["shutterName"])
            channel = rng.choice(["autoUp", "autoDown", "autoSun"])
            timeline.append({"t": at, "set": [f"shutters.{channel}.{name}", rng.random() < 0.6]})
        elif at < duration - 600:
            timeline.append({"t": at, "restart": {"down": rng.choice([2, 60, 3600])}})
    # sunny days: the sensors follow the time of day, so the sun protection starts and ends
    if rng.random() < 0.6:
        for day in range(days):
            for hour in range(8, 21):
                at = day * 86400 + hour * 3600 - begin.hour * 3600 + rng.randrange(3000)
                if at <= 5:
                    continue
                warm = 11 <= hour <= 17
                timeline.append(
                    {"t": at, "set": ["temp.out", round(rng.uniform(24, 33) if warm else rng.uniform(17, 24), 1)]}
                )
                timeline.append(
                    {"t": at + 7, "set": ["temp.in", round(rng.uniform(22.5, 26) if warm else rng.uniform(20, 24), 1)]}
                )
                timeline.append(
                    {"t": at + 11, "set": ["lux.sun", rng.randrange(12000, 60000) if warm else rng.randrange(0, 20000)]}
                )
    return _finish(rng, begin, duration, config, shutters, states, timeline)


def _finish(
    rng: random.Random,
    begin: datetime,
    duration: int,
    config: dict[str, Any],
    shutters: list[dict[str, Any]],
    states: dict[str, Any],
    timeline: list[dict[str, Any]],
) -> dict[str, Any]:
    timeline.sort(key=lambda event: event["t"])
    # a restart takes some time, nothing may restart meanwhile
    cleaned = []
    blocked = -1.0
    for event in timeline:
        if "restart" in event:
            if event["t"] < blocked:
                continue
            blocked = event["t"] + event["restart"]["down"] + 1
        cleaned.append(event)
    return {
        "start": begin.isoformat(),
        "duration": duration,
        "config": config,
        "shutters": shutters,
        "states": states,
        "device": {
            "*": {
                "run": rng.choice([1, 15, 20, 45, 80]),
                "steps": rng.choice([0, 0, 1, 4]),
                "off": rng.choice([0] * 8 + [1, -1]),
            }
        },
        "timeline": cleaned,
    }
