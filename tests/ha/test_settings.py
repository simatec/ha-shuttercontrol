"""Tests of the configuration check."""

from __future__ import annotations

import json
from typing import Any

import pytest

from custom_components.shuttercontrol.const import DEFAULT_AREA, DEFAULT_CONFIG
from custom_components.shuttercontrol.settings import (
    InvalidConfig,
    runtime_config,
    stored_config,
    validate_config,
)

from .conftest import shutter


def test_defaults_are_valid() -> None:
    """The default configuration passes unchanged."""
    assert validate_config(DEFAULT_CONFIG) == DEFAULT_CONFIG
    assert validate_config({}) == DEFAULT_CONFIG


def test_conversion() -> None:
    """Other notations of the same value are converted."""
    config = validate_config(
        {
            "W_shutterDownLiving": "7:05",
            "LateAllDownTime": "22:15:00",
            "astroDelayUp": "-15",
            "satIsWeek": "true",
            "latitude": "52,5",
            "longitude": None,
            "HolidayDP": None,
            "unknownKey": 1,
            "events": [shutter(" Kitchen ", heightDown=0, heightDownSun="30,5", tempInside="", LateDown="false")],
        }
    )
    assert config["W_shutterDownLiving"] == "07:05"
    assert config["LateAllDownTime"] == "22:15"
    assert config["astroDelayUp"] == -15
    assert config["satIsWeek"] is True
    assert config["latitude"] == 52.5
    assert config["longitude"] == ""
    assert config["HolidayDP"] == ""
    assert config["unknownKey"] == 1
    row = config["events"][0]
    assert row["shutterName"] == "Kitchen"
    # a height of 0 has to be the text "0", the core takes the number for a missing value
    assert row["heightDown"] == "0"
    assert row["heightDownSun"] == "30.5"
    assert row["tempInside"] == ""
    assert row["LateDown"] is False


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"W_shutterDownLiving": "25:00"}, "W_shutterDownLiving"),
        ({"W_shutterDownLiving": ""}, "W_shutterDownLiving"),
        ({"astroDelayUp": "abc"}, "astroDelayUp"),
        ({"astroDelayUp": None}, "astroDelayUp"),
        ({"shutterStateRound": 0}, "shutterStateRound"),
        ({"alarmFrostLevel": -1}, "alarmFrostLevel"),
        ({"satIsWeek": "maybe"}, "satIsWeek"),
        ({"SummerStart": "1.3"}, "SummerStart"),
        ({"XMasEnd": "06.13."}, "XMasEnd"),
        ({"latitude": 91}, "latitude"),
        ({"HolidayDP": "hm-rpc.0.X.STATE"}, "HolidayDP"),
        ({"livingAutomatic": "x"}, "livingAutomatic"),
        ({"events": "x"}, "events"),
        ({"events": [1]}, "events"),
        ({"events": [shutter("")]}, "name is missing"),
        ({"events": [shutter("a b"), shutter("a.b", "cover.b")]}, "not unique"),
        ({"events": [shutter(entity="")]}, "the entity is missing"),
        ({"events": [shutter(entity="light.a")]}, "cannot be driven"),
        ({"events": [shutter(triggerID="nothing")]}, "triggerID"),
        ({"events": [shutter(heightUp="x")]}, "heightUp"),
        ({"events": [shutter(heightUp="120")]}, "heightUp"),
        ({"events": [shutter(entity="number.a", heightUp="-1")]}, "heightUp"),
        ({"events": [shutter(LateDown="x")]}, "LateDown"),
        ({"events": [shutter(deviceType="roof")]}, "deviceType"),
        ({"events": [shutter(awningTiltEntity="light.tilt")]}, "cannot be driven"),
        ({"events": [shutter(awningTiltMiddle="120")]}, "awningTiltMiddle"),
        ({"events": [shutter(awningTiltSun="x")]}, "awningTiltSun"),
        ({"events": [shutter(awningTiltWait="0")]}, "awningTiltWait"),
        ({"events": [shutter(awningTravelTime="0")]}, "awningTravelTime"),
        ({"events": [shutter(awningAlarmHold="-1")]}, "awningAlarmHold"),
        ({"events": [shutter(awningRetracted="101")]}, "awningRetracted"),
        ({"events": [shutter(deviceType="awning", heightUp="100", heightDownSun="100")]}, "same position 100"),
        ({"events": [shutter(deviceType="awning", awningRetracted="30")]}, "same position 30"),
        (
            {"events": [shutter(deviceType="awning", awningRetracted="0", heightUp="100", heightDownSun="100")]},
            "same position 100",
        ),
        ({"events": [shutter(entity="number.a", deviceType="awning", awningTiltEntity="number.a")]}, "different"),
        ({"events": [shutter(blindTiltEntity="light.tilt")]}, "cannot be driven"),
        ({"events": [shutter(blindTiltDown="120")]}, "blindTiltDown"),
        ({"events": [shutter(blindTiltVent="-1")]}, "blindTiltVent"),
        ({"events": [shutter(blindTiltSun="x")]}, "blindTiltSun"),
        ({"events": [shutter(blindTiltWait="0")]}, "blindTiltWait"),
        ({"events": [shutter(entity="number.a", deviceType="blind", blindTiltEntity="number.a")]}, "different"),
        ({"pauseEntity": "nothing"}, "pauseEntity"),
        ({"pauseCatchUp": "x"}, "pauseCatchUp"),
        ({"catchUp": 5}, "catchUp"),
        ({"logbook": None}, "logbook"),
        ({"lightsensorUpMax": "25:00"}, "lightsensorUpMax: a time as HH:MM or nothing"),
        ({"lightsensorUpMax": "05:00"}, "later than lightsensorUpTime"),
        ({"lightsensorUpMax": 5}, "lightsensorUpMax: a time as HH:MM or nothing"),
        ({"lightsensorUpMax": "06:00", "lightsensorUpTime": 5}, "lightsensorUpTime: a time"),
        ({"W_shutterDownLivingMin": "x"}, "W_shutterDownLivingMin: a time"),
        ({"WE_shutterDownSleepMin": "21:01"}, "WE_shutterDownSleepMin: the earliest closing 21:01"),
        ({"areas": [{"id": "area1", "name": "a", "W_shutterDownMin": "20:30"}]}, r"Area 1 \(a\): W_shutterDownMin"),
        ({"areas": [{"id": "area1", "name": "a", "WE_shutterDownMin": "x"}]}, "WE_shutterDownMin: a time"),
        ({"areas": [{"id": "area1", "name": "a", "W_shutterDown": ""}]}, "W_shutterDown: a time"),
        ({"events": [shutter(tolerance="-1")]}, "tolerance"),
        ({"events": [shutter(tolerance="101")]}, "tolerance"),
        ({"events": [shutter(tolerance="x")]}, "tolerance"),
        ({"events": [shutter(sunElevationMin="91")]}, "sunElevationMin"),
        ({"events": [shutter(sunElevationMax="x")]}, "sunElevationMax"),
        ({"events": [shutter(sunElevationMin="30", sunElevationMax="30")]}, "greater than sunElevationMin"),
        ({"events": [shutter(sunProtectStartDely="-1")]}, "sunProtectStartDely"),
        ({"events": [shutter(manualEnd="-5")]}, "manualEnd"),
        ({"events": [shutter(manualHoldsUp="x")]}, "manualHoldsUp"),
        ({"events": [shutter(neverRaiseOnClose="x")]}, "neverRaiseOnClose"),
        ({"events": [shutter(sunConditionEntity="x")]}, "sunConditionEntity"),
        ({"events": [shutter(sleepEntity="x")]}, "sleepEntity"),
        ({"events": [shutter(closeLockEntity="x")]}, "closeLockEntity"),
        ({"events": [shutter(pauseEntity="x")]}, "pauseEntity"),
        ({"events": [shutter(triggerIDTilted="x")]}, "triggerIDTilted"),
        ({"events": [shutter(triggerID="binary_sensor.a", triggerIDTilted="binary_sensor.a")]}, "different entities"),
    ],
)
def test_invalid(changes: dict[str, Any], message: str) -> None:
    """Problems are named."""
    with pytest.raises(InvalidConfig, match=message):
        validate_config({**DEFAULT_CONFIG, **changes})


def test_area_without_times() -> None:
    """An area that only does the sun protection keeps its times."""
    area = {"id": "area1", "name": "Terrace", "automatic": "SunProtect", "W_shutterDown": "20:10"}
    row = shutter(typeUp="area1", typeDown="area1-auto")
    changes = {"areas": [area], "livingAutomatic": "livingSunProtect", "events": [row]}
    config = validate_config({**DEFAULT_CONFIG, **changes})
    assert config["areas"][0]["automatic"] == "SunProtect"
    assert config["areas"][0]["W_shutterDown"] == "20:10"
    assert config["livingAutomatic"] == "livingSunProtect"
    with pytest.raises(InvalidConfig, match="W_shutterDown: a time"):
        validate_config({**DEFAULT_CONFIG, "areas": [{**area, "W_shutterDown": "x"}]})


def test_assigned_area() -> None:
    """A device can belong to an area without using its times, the area has to exist."""
    changes = {"areas": [{"id": "area1", "name": "Terrace"}]}
    for value, expected in (("area1", "area1"), ("sleep", "sleep"), ("", ""), (None, "")):
        row = shutter(typeUp="lightsensor", typeDown="elevation", area=value)
        assert validate_config({**DEFAULT_CONFIG, **changes, "events": [row]})["events"][0]["area"] == expected
    with pytest.raises(InvalidConfig, match="area: 'area2' does not exist"):
        validate_config({**DEFAULT_CONFIG, **changes, "events": [shutter(area="area2")]})


def test_levels_of_number_entities() -> None:
    """Only covers are limited to 100, number entities may work with 0-255."""
    for entity in ("number.a", "input_number.a"):
        row = shutter(entity=entity, heightUp="255", heightDownSun="128.5")
        config = validate_config({"alarmFrostLevel": 255, "alarmWind1Level": "200", "events": [row]})
        assert config["events"][0]["heightUp"] == "255"
        assert config["alarmFrostLevel"] == 255


WRONG = (5, 5.5, -1, True, [], ["a"], {}, {"a": 1}, "x", "99:99", "-", float("nan"), float("inf"), None)


@pytest.mark.parametrize("value", WRONG, ids=repr)
def test_values_of_a_wrong_type(value: Any) -> None:
    """An import may contain anything: every setting is either accepted or named, nothing else is raised."""

    def check(config: dict[str, Any], key: str) -> None:
        try:
            validate_config(config)
        except InvalidConfig as err:
            if key in ("shutterName", "name"):
                key = "name is missing"
            driven = key.endswith("TiltEntity") and "cannot be driven" in str(err)
            assert key in str(err) or driven or key in ("id", "events", "areas"), key

    for key in DEFAULT_CONFIG:
        check({key: value}, key)
    for key in shutter():
        check({"events": [shutter(**{"shutterName": "a", "name": "cover.a", key: value})]}, key)
    for key in DEFAULT_AREA:
        check({"areas": [{**DEFAULT_AREA, "id": "area1", "name": "a", key: value}]}, key)


def test_all_problems_are_reported() -> None:
    """The user gets all problems at once."""
    with pytest.raises(InvalidConfig, match=r"SummerStart.*; Device 1"):
        validate_config({"SummerStart": "x", "events": [shutter("")]})


def test_disabled_shutter_without_entity() -> None:
    """A disabled shutter may be incomplete."""
    assert validate_config({"events": [shutter(entity="", enabled=False)]})


def test_runtime_fields_and_copies() -> None:
    """The core gets a private copy, its fields are never stored."""
    options = {"events": [shutter(currentAction="up", currentHeight="")]}
    config = runtime_config(options)
    config["events"][0]["currentAction"] = "down"
    config["latitude"] = 1
    assert options["events"][0]["currentAction"] == "up"
    assert "currentAction" not in stored_config(options)["events"][0]
    assert "currentHeight" not in stored_config({"events": [config["events"][0]]})["events"][0]
    # a missing setting reads as undefined, a missing entity as not configured
    assert runtime_config({"events": [{"shutterName": "a"}]})["events"][0]["triggerID"] == ""
    assert runtime_config({"events": [{"shutterName": "a"}]})["events"][0]["heightUp"] is None


def test_awning() -> None:
    """Numbers are strings, empty targets stay empty, a missing type stays missing."""
    row = shutter(
        deviceType="awning", awningTiltEntity="number.tilt", awningTiltMiddle=0, awningTiltUp=-45.5, awningTiltSun=" "
    )
    saved = validate_config({"events": [row]})["events"][0]
    assert (saved["awningTiltMiddle"], saved["awningTiltUp"], saved["awningTiltSun"]) == ("0", "-45.5", "")
    # the tilt of the cover itself
    row = shutter(deviceType="awning", awningTiltEntity="cover.kitchen")
    assert validate_config({"events": [row]})["events"][0]["awningTiltEntity"] == ""


def test_blind() -> None:
    """The same as for awnings: numbers of a number entity have its range, nothing means that the slats stay."""
    row = shutter(
        deviceType="blind", blindTiltEntity="input_number.tilt", blindTiltDown=-90, blindTiltUp=" ", blindTiltSun=30.5,
        blindTiltWait=45,
    )  # fmt: skip
    saved = validate_config({"events": [row]})["events"][0]
    assert [saved[f"blindTilt{key}"] for key in ("Down", "Up", "Sun", "Wait")] == ["-90", "", "30.5", "45"]
    row = shutter(deviceType="blind", blindTiltEntity="cover.kitchen")
    assert validate_config({"events": [row]})["events"][0]["blindTiltEntity"] == ""


def test_shutter_of_an_older_version() -> None:
    """Rows without the settings of awnings are valid and stay shutters."""
    new = ("id", "deviceType", "awning", "blind")
    old = {key: value for key, value in shutter().items() if not key.startswith(new)}
    saved = validate_config({"events": [old]})["events"][0]
    assert "deviceType" not in saved
    assert {key: saved[key] for key in old} == old


NEW_CONFIG = {
    "pauseEntity": "input_boolean.pause",
    "pauseCatchUp": True,
    "lightsensorUpMax": "09:30",
    "W_shutterDownLivingMin": "18:00",
    "WE_shutterDownChildrenMin": "21:00",
    "catchUp": True,
    "logbook": True,
}
NEW_ROW = {
    "tolerance": "3",
    "sunConditionEntity": "binary_sensor.sunny",
    "sunElevationMin": "-1.5",
    "sunElevationMax": "45",
    "sunProtectStartDely": "10",
    "neverRaiseOnClose": True,
    "pauseEntity": "input_boolean.pause",
    "sleepEntity": "input_boolean.sleep",
    "closeLockEntity": "lock.garage",
    "triggerIDTilted": "binary_sensor.tilted",
    "triggerTiltedState": "off",
    "manualHoldsUp": True,
    "manualHoldsDown": True,
    "manualEnd": "90",
}


def test_new_settings_are_kept() -> None:
    """Export and import: what was stored is stored again without a change."""
    area = {"id": "area1", "name": "Office", "W_shutterDownMin": "19:00"}
    saved = validate_config({**NEW_CONFIG, "areas": [area], "events": [shutter(**NEW_ROW)]})
    assert {key: saved[key] for key in NEW_CONFIG} == NEW_CONFIG
    assert {key: saved["events"][0][key] for key in NEW_ROW} == NEW_ROW
    assert (saved["areas"][0]["W_shutterDownMin"], saved["areas"][0]["WE_shutterDownMin"]) == ("19:00", "")
    exported = json.loads(json.dumps(stored_config(saved)))
    assert validate_config(exported) == saved


def test_notations_of_new_settings() -> None:
    """Times and numbers are converted, no value stays no value."""
    row = shutter(tolerance=0, sunElevationMin=" ", sunElevationMax="40,5", manualEnd="", triggerTiltedState=" ")
    config = validate_config(
        {"lightsensorUpMax": "8:05", "W_shutterDownSleepMin": None, "WE_shutterDownSleepMin": "21:00", "events": [row]}
    )
    assert (config["lightsensorUpMax"], config["W_shutterDownSleepMin"]) == ("08:05", "")
    row = config["events"][0]
    assert (row["tolerance"], row["sunElevationMin"], row["sunElevationMax"]) == ("0", "", "40.5")
    assert (row["manualEnd"], row["triggerTiltedState"]) == ("", "on")


def test_configuration_of_an_older_panel() -> None:
    """Without all new keys: valid, everything is off, the rows are not extended by functions."""
    old = {key: value for key, value in DEFAULT_CONFIG.items() if key not in NEW_CONFIG and "DownL" not in key}
    row = {key: value for key, value in shutter().items() if key not in (*NEW_ROW, "id")}
    saved = validate_config({**old, "areas": [{"id": "area1", "name": "Office"}], "events": [row]})
    assert {key: saved[key] for key in NEW_CONFIG} == {key: DEFAULT_CONFIG[key] for key in NEW_CONFIG}
    assert {key: saved["events"][0][key] for key in row} == row
    core = runtime_config(saved)["events"][0]
    assert (core["triggerID"], core["pauseEntity"], core["neverRaiseOnClose"]) == ("", "", None)


def test_new_runtime_fields_are_not_stored() -> None:
    """Fields of the running core."""
    fields = {"dueAction": "up", "dueLevel": 100, "dueTime": 5, "dueMissed": True, "manualSince": 7}
    assert not fields.keys() & stored_config({"events": [shutter(**fields)]})["events"][0].keys()
