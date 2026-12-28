"""Tests of the configuration check."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.const import DEFAULT_CONFIG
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
        ({"events": [shutter(entity="")]}, "entity of the shutter is missing"),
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
    ],
)
def test_invalid(changes: dict[str, Any], message: str) -> None:
    """Problems are named."""
    with pytest.raises(InvalidConfig, match=message):
        validate_config({**DEFAULT_CONFIG, **changes})


def test_levels_of_number_entities() -> None:
    """Only covers are limited to 100, number entities may work with 0-255."""
    for entity in ("number.a", "input_number.a"):
        row = shutter(entity=entity, heightUp="255", heightDownSun="128.5")
        config = validate_config({"alarmFrostLevel": 255, "alarmWind1Level": "200", "events": [row]})
        assert config["events"][0]["heightUp"] == "255"
        assert config["alarmFrostLevel"] == 255


def test_all_problems_are_reported() -> None:
    """The user gets all problems at once."""
    with pytest.raises(InvalidConfig, match=r"SummerStart.*; Shutter 1"):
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


def test_shutter_of_an_older_version() -> None:
    """Rows without the settings of awnings are valid and stay shutters."""
    old = {key: value for key, value in shutter().items() if key != "deviceType" and not key.startswith("awning")}
    saved = validate_config({"events": [old]})["events"][0]
    assert "deviceType" not in saved
    assert {key: saved[key] for key in old} == old
