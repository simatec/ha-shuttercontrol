"""Own areas and renamed base areas in Home Assistant."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.shuttercontrol.const import DEFAULT_AREA, DEFAULT_CONFIG, DOMAIN, DOWN_TYPES, UP_TYPES
from custom_components.shuttercontrol.core.areas import AREA_BUTTONS, AREA_SWITCH, AREA_TIMES, expand_areas
from custom_components.shuttercontrol.settings import InvalidConfig, runtime_config, stored_config, validate_config
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import StubCore, make_entry, settle, setup, shutter
from .test_end_to_end import SimulatedCover, noon, run_for, value  # noqa: F401 (noon: autouse)

OFFICE = {"id": "area1", "name": "Office"}


def entities(hass: HomeAssistant, token: str) -> dict[str, tuple[str, str]]:
    """Entity id and name of the entities of an area by state id."""
    result = {}
    for entry in er.async_entries_for_config_entry(er.async_get(hass), "test_entry"):
        state_id = entry.unique_id.removeprefix(f"{DOMAIN}_")
        if state_id.endswith(token) and not state_id.startswith("shutters."):
            result[state_id] = (entry.entity_id, hass.states.get(entry.entity_id).attributes["friendly_name"])
    return result


# ---- configuration ----------------------------------------------------------------------------------------


def test_defaults() -> None:
    """Older configurations get the new keys, missing values of an area are completed."""
    new = ("nameLiving", "nameSleep", "nameChildren", "iconLiving", "iconSleep", "iconChildren", "areas", "lastArea")
    old = {key: value for key, value in DEFAULT_CONFIG.items() if key not in new}
    assert stored_config(old) == DEFAULT_CONFIG
    assert runtime_config(old) == DEFAULT_CONFIG
    assert stored_config({"areas": None})["areas"] == []
    assert validate_config({"areas": [OFFICE]})["areas"] == [{**DEFAULT_AREA, **OFFICE}]


def test_flat_keys_match_the_base_areas() -> None:
    """The core finds every setting of an own area below the name it has for the base areas."""
    config: dict[str, Any] = {"areas": [{**DEFAULT_AREA, **OFFICE}]}
    expand_areas(config)
    base = {key.replace("Sleep", "Area1").replace("sleep", "area1") for key in DEFAULT_CONFIG if "sleep" in key.lower()}
    # not used by the core
    unused = {"iconArea1", "driveHeightUpArea1", "driveHeightDownArea1", "area1Enum", "area1EnumAuto"}
    assert set(config) - {"areas"} == base - unused
    assert config["area1Automatic"] == "area1SunriseSunset"
    assert (config["W_shutterUpArea1Min"], config["WE_shutterDownArea1"]) == ("06:00", "21:00")


def test_conversion() -> None:
    """Notations are converted as for the base areas."""
    raw = {**OFFICE, "name": " Office ", "icon": "my_set:Desk-1"}
    raw |= {"W_shutterDown": "8:05", "driveDelayUp": "2,5", "schoolfree": "true"}
    config = validate_config({"nameLiving": " Lounge ", "iconLiving": " mdi:sofa ", "areas": [raw]})
    assert config["nameLiving"] == "Lounge"
    assert config["iconLiving"] == "mdi:sofa"
    area = config["areas"][0]
    assert area["icon"] == "my_set:Desk-1"
    assert (area["name"], area["W_shutterDown"], area["driveDelayUp"], area["schoolfree"]) == (
        "Office", "08:05", 2.5, True,
    )  # fmt: skip
    types = ["living", "sleep-auto", "area1", "area1-auto", ""]
    for key, more in (("typeUp", UP_TYPES), ("typeDown", DOWN_TYPES)):
        rows = [shutter(f"s{n}", f"cover.s{n}", **{key: name}) for n, name in enumerate((*types, *more))]
        assert validate_config({"areas": [OFFICE], "events": rows})


@pytest.mark.parametrize(
    ("config", "message"),
    [
        ({"areas": "x"}, "a list of areas"),
        ({"areas": ["x"]}, "a list of areas"),
        ({"areas": [{**OFFICE, "name": " "}]}, "Area 1: the name is missing"),
        ({"areas": [{**OFFICE, "name": "x" * 51}]}, "longer than 50"),
        ({"nameSleep": "x" * 51}, "nameSleep: the name is longer"),
        ({"areas": [OFFICE, {"id": "area2", "name": "OFFICE"}]}, "'OFFICE' is not unique"),
        ({"nameChildren": "office", "areas": [OFFICE]}, "'Office' is not unique"),
        ({"nameChildren": "a", "nameLiving": "A"}, "not unique"),
        ({"iconSleep": "bed"}, "iconSleep: an icon"),
        ({"iconSleep": "mdi:" + "x" * 97}, "iconSleep: an icon"),
        ({"areas": [{**OFFICE, "icon": "mdi:<b>"}]}, "icon: an icon"),
        ({"areas": [{**OFFICE, "id": "area0"}]}, "'area0' is no valid id"),
        ({"areas": [{**OFFICE, "id": "living"}]}, "no valid id"),
        ({"areas": [{"name": "Office"}]}, "no valid id"),
        ({"areas": [OFFICE, {**OFFICE, "name": "B"}]}, "id 'area1' is not unique"),
        ({"areas": [{**OFFICE, "automatic": "area1Time"}]}, r"Area 1 \(Office\): automatic"),
        ({"areas": [{**OFFICE, "WE_shutterUpMax": "24:00"}]}, "WE_shutterUpMax: a time"),
        ({"areas": [{**OFFICE, "driveDelayUp": "x"}]}, "driveDelayUp: a number"),
        ({"areas": [{**OFFICE, "driveDelayUp": -1}]}, "must not be negative"),
        ({"areas": [{**OFFICE, "triggerAuto": "x"}]}, "no entity id"),
        ({"areas": [{**OFFICE, "schoolfree": "x"}]}, "schoolfree: true or false"),
        ({"areas": [{"id": f"area{n}", "name": f"A{n}"} for n in range(1, 22)]}, "more than 20"),
        ({"events": [shutter(typeUp="area1")]}, r"Device 1 \(Kitchen\): typeUp: 'area1' does not exist"),
        ({"areas": [OFFICE], "events": [shutter(typeDown="area2-auto")]}, "typeDown: 'area2-auto' does not exist"),
        ({"events": [shutter(typeUp="sunset")]}, "'sunset' does not exist"),
    ],
)
def test_invalid(config: dict[str, Any], message: str) -> None:
    """Problems are named."""
    with pytest.raises(InvalidConfig, match=message):
        validate_config(config)


# ---- entities ---------------------------------------------------------------------------------------------


async def test_add_rename_delete(
    hass: HomeAssistant, stub_core: type[StubCore], hass_ws_client: WebSocketGenerator
) -> None:
    """The entities of an own area come, keep their ids when it is renamed and disappear with it."""
    entry = await setup(hass, make_entry(shutter()))
    client = await hass_ws_client(hass)

    async def save(**changes: Any) -> None:
        await client.send_json_auto_id({"type": "shuttercontrol/config/save", "config": changes})
        response = await client.receive_json()
        assert response["success"], response
        await settle(hass)

    before = {entity.unique_id for entity in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert entities(hass, "Area1") == {}

    await save(areas=[OFFICE], events=[shutter(typeUp="area1")])
    expected = {f"control.{name}Area1" for name in (*AREA_BUTTONS, AREA_SWITCH)}
    expected |= {f"info.{name}Area1" for name in AREA_TIMES}
    created = entities(hass, "Area1")
    assert set(created) == expected == set(entry.runtime_data.states) & expected
    assert created["control.openArea1"] == (
        "button.shuttercontrol_open_office",
        "ShutterControl Open Office",
    )
    assert created["info.downTimeArea1"][1] == "ShutterControl Down time Office"

    # commands
    await client.send_json_auto_id(
        {"type": "shuttercontrol/state/set", "state_id": "control.autoArea1", "val": True}
    )
    assert (await client.receive_json())["success"]
    await client.send_json_auto_id(
        {"type": "shuttercontrol/state/set", "state_id": "control.autoArea2", "val": True}
    )
    assert not (await client.receive_json())["success"]
    await hass.services.async_call("button", "press", {"entity_id": created["control.openArea1"][0]}, blocking=True)
    await settle(hass)
    assert stub_core.instances[-1].values("shuttercontrol.0.control.openArea1") == [True]

    await save(areas=[{**OFFICE, "name": "Study {x}"}])
    renamed = entities(hass, "Area1")
    assert renamed["control.openArea1"] == (created["control.openArea1"][0], "ShutterControl Open Study {x}")
    # the switch keeps its value
    assert hass.states.get(renamed["control.autoArea1"][0]).state == "on"

    # an area in use cannot be deleted
    await client.send_json_auto_id({"type": "shuttercontrol/config/save", "config": {"areas": []}})
    assert "does not exist" in (await client.receive_json())["error"]["message"]

    await save(areas=[], events=[shutter()])
    assert entities(hass, "Area1") == {}
    assert not [state_id for state_id in entry.runtime_data.states if "Area1" in state_id]
    after = {entity.unique_id for entity in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert after == before

    # a new area with the same id starts from the beginning
    await save(areas=[OFFICE])
    assert hass.states.get(entities(hass, "Area1")["control.autoArea1"][0]).state == "off"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_number_of_a_deleted_area(
    hass: HomeAssistant, stub_core: type[StubCore], hass_ws_client: WebSocketGenerator
) -> None:
    """The highest number is kept, an import cannot lower it: entities of a deleted area are never inherited."""
    entry = await setup(hass, make_entry(shutter()))
    client = await hass_ws_client(hass)

    async def save(**changes: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"{DOMAIN}/config/save", "config": changes})
        assert (await client.receive_json())["success"]
        await hass.async_block_till_done()
        return dict(entry.options)

    assert (await save(areas=[OFFICE, {"id": "area3", "name": "Attic"}]))["lastArea"] == 3
    assert (await save(areas=[]))["lastArea"] == 3
    assert (await save(areas=[OFFICE], lastArea=0))["lastArea"] == 3


async def test_rename_base_area(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """The entities stay the same, only their names change."""
    entry = await setup(hass, make_entry(shutter()))
    before = entities(hass, "Sleep")
    others = entities(hass, "Living")
    assert before["control.closeSleep"] == (
        "button.shuttercontrol_close_sleep_area",
        "ShutterControl Close sleep area",
    )
    for name in ("Attic", ""):
        hass.config_entries.async_update_entry(entry, options={**entry.options, "nameSleep": name})
        assert await hass.config_entries.async_reload(entry.entry_id)
        await settle(hass)
        after = entities(hass, "Sleep")
        assert {key: entity for key, (entity, _) in after.items()} == {k: entity for k, (entity, _) in before.items()}
        assert entities(hass, "Living") == others
        if name:
            assert sorted(text.removeprefix("ShutterControl ") for _, text in after.values()) == [
                "Automatic mode Attic", "Close Attic", "Down time Attic",
                "Open Attic", "Sun protection Attic", "Up time Attic",
            ]  # fmt: skip
        else:
            assert after == before
    await hass.config_entries.async_unload(entry.entry_id)


# ---- with the real core -----------------------------------------------------------------------------------


async def test_drives(hass: HomeAssistant, freezer: FrozenDateTimeFactory, caplog: pytest.LogCaptureFixture) -> None:
    """Button and scheduled drive of an own area move the cover, the times are shown."""
    cover = SimulatedCover(hass)
    area = {**DEFAULT_AREA, **OFFICE, "automatic": "Time", "W_shutterDown": "12:20"}
    entry = await setup(hass, make_entry(shutter(typeUp="area1", typeDown="area1"), areas=[area]))
    await run_for(hass, freezer, 12)
    assert hass.states.get("sensor.shuttercontrol_down_time_office").state == "12:20"
    assert hass.states.get("sensor.shuttercontrol_up_time_office").state == "06:30"

    for action, position in (("close", 0), ("open", 100)):
        await hass.services.async_call(
            "button", "press", {"entity_id": f"button.shuttercontrol_{action}_office"}, blocking=True
        )
        await run_for(hass, freezer, 40)
        assert cover.position == position
    assert value(entry, "control.closeArea1") is True
    assert entry.runtime_data.states["control.closeArea1"].ack is True

    await run_for(hass, freezer, 1200, 5)
    assert cover.commands == [0, 100, 0]
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    assert "Office down" in caplog.text
    await hass.config_entries.async_unload(entry.entry_id)
    assert "ERROR" not in caplog.text


async def test_area_without_times(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The times of an area that only does the sun protection are unknown, also after a change of the mode."""
    SimulatedCover(hass)
    area = {**DEFAULT_AREA, **OFFICE, "automatic": "Time", "W_shutterDown": "12:20"}
    events = [shutter(typeUp="area1", typeDown="area1")]
    entry = await setup(hass, make_entry(*events, areas=[area]))
    await run_for(hass, freezer, 12)
    names = ("office", "living_area")
    sensors = [f"sensor.shuttercontrol_{way}_time_{name}" for way in ("up", "down") for name in names]
    assert "unknown" not in [hass.states.get(sensor).state for sensor in sensors]

    changed = {**entry.options, "areas": [{**area, "automatic": "SunProtect"}], "livingAutomatic": "livingSunProtect"}
    hass.config_entries.async_update_entry(entry, options=validate_config(changed))
    await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 12)
    assert [hass.states.get(sensor).state for sensor in sensors] == ["unknown"] * 4
    await hass.config_entries.async_unload(entry.entry_id)
