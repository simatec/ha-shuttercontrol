"""Tests of the websocket commands."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.shuttercontrol.const import DEFAULT_CONFIG
from homeassistant.core import HomeAssistant

from .conftest import StubCore, make_entry, setup, shutter


async def test_config(hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator) -> None:
    """Read, change and save the configuration."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "shuttercontrol/config/get"})
    result = (await client.receive_json())["result"]
    assert result["defaults"] == DEFAULT_CONFIG
    assert result["entry_id"] == loaded.entry_id
    assert result["version"] == "0.10.0"
    config = result["config"]
    assert config == {**DEFAULT_CONFIG, "lastDevice": 1, "events": [shutter(id="device1")]}

    config["events"].append({**shutter("Bath", "cover.bath"), "currentAction": "up", "heightDown": 0})
    config["astroDelayUp"] = 12
    await client.send_json_auto_id({"type": "shuttercontrol/config/save", "config": config})
    response = await client.receive_json()
    assert response["success"] and response["result"] == {"success": True}
    await hass.async_block_till_done()
    assert loaded.options["astroDelayUp"] == 12
    assert loaded.options["events"][1] == {**shutter("Bath", "cover.bath"), "id": "device2", "heightDown": "0"}
    assert len(StubCore.instances) == 2
    assert hass.states.get("switch.bath_automatic_up") is not None


async def test_invalid_config(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """A wrong configuration is refused and changes nothing."""
    client = await hass_ws_client(hass)
    before = dict(loaded.options)
    config = {**DEFAULT_CONFIG, "events": [shutter(), shutter("Kitchen", "cover.b")]}
    await client.send_json_auto_id({"type": "shuttercontrol/config/save", "config": config})
    response = await client.receive_json()
    assert response["error"]["code"] == "invalid_config"
    assert "not unique" in response["error"]["message"]
    assert dict(loaded.options) == before
    assert len(StubCore.instances) == 1


async def test_states(hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator) -> None:
    """First all states, then the changes, also over a reload."""
    client = await hass_ws_client(hass)
    host = loaded.runtime_data
    await client.send_json_auto_id({"type": "shuttercontrol/states/subscribe"})
    response = await client.receive_json()
    assert response["success"]
    subscription = response["id"]
    event = await client.receive_json()
    assert event["id"] == subscription
    assert event["event"]["running"] is True
    assert set(event["event"]["states"]["control.closeAll"]) == {"val", "ack", "ts", "lc"}

    await host.set_state("shutters.autoLevel.Kitchen", 30, True)
    event = (await client.receive_json())["event"]
    assert list(event["states"]) == ["shutters.autoLevel.Kitchen"]
    assert event["states"]["shutters.autoLevel.Kitchen"]["val"] == 30
    host.del_object("shutters.autoLevel.Kitchen")
    assert (await client.receive_json())["event"]["removed"] == ["shutters.autoLevel.Kitchen"]

    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    running = []
    while not running or running[-1] is not True:
        event = (await client.receive_json())["event"]
        if "running" in event:
            running.append(event["running"])
            assert "control.closeAll" in event["states"]
    assert running[0] is False
    await loaded.runtime_data.set_state("control.Holiday", True, True)
    assert (await client.receive_json())["event"]["states"]["control.Holiday"]["val"] is True

    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": subscription})
    assert (await client.receive_json())["success"]


@pytest.mark.parametrize(
    ("state_id", "val", "error"),
    [
        ("control.closeAll", True, None),
        ("control.Xmas", False, None),
        ("shutters.autoSun.Kitchen", False, None),
        ("control.pause", True, "pause"),
        ("shutters.pause.Kitchen", True, "pause"),
        ("shutters.pause.Nothing", True, "not_found"),
        ("shutters.pause.Kitchen", 1, "invalid_format"),
        ("shutters.autoSun.Nothing", False, "not_found"),
        ("shutters.autoLevel.Kitchen", True, "not_found"),
        ("info.Sunrise", True, "not_found"),
        ("control.closeAll", "x", "invalid_format"),
    ],
)
async def test_set_state(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    state_id: str,
    val: Any,
    error: str | None,
) -> None:
    """Commands of the overview."""
    host = loaded.runtime_data
    await host.set_state("shutters.autoSun.Kitchen", True, True)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "shuttercontrol/state/set", "state_id": state_id, "val": val})
    response = await client.receive_json()
    pause = error == "pause"  # acknowledged by the host
    if error and not pause:
        assert response["error"]["code"] == error
        return
    assert response["success"]
    state = await host.get_state(state_id)
    assert (state.val, state.ack) == (val, pause)


async def test_holds(hass: HomeAssistant, stub_core: type[StubCore], hass_ws_client: WebSocketGenerator) -> None:
    """The panel is told what holds a device, also by an entity that is not available."""
    pause, own_pause, sleep = "input_boolean.pause", "input_boolean.own_pause", "input_boolean.sleep"
    door = "lock.garage"
    rows = [
        shutter(pauseEntity=own_pause, sleepEntity=sleep, closeLockEntity=door),
        shutter("Bath room", "cover.bath"),
        shutter("Roof", "cover.roof", deviceType="awning", sleepEntity=sleep, closeLockEntity=door),
    ]
    hass.states.async_set(door, "locked")
    for entity_id in (pause, own_pause, sleep):
        hass.states.async_set(entity_id, "off")
    entry = await setup(hass, make_entry(*rows, pauseEntity=pause))
    for entity_id in (pause, own_pause, sleep, door):
        await entry.runtime_data.get_condition(entity_id)  # the core subscribes them
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "shuttercontrol/states/subscribe"})
    assert (await client.receive_json())["success"]

    async def receive() -> tuple[bool, list[str], list[str]]:
        """Next message with holds: all paused, paused devices, devices of sleeping persons."""
        while "held" not in (event := (await client.receive_json())["event"]):
            pass
        held = event["held"]
        assert list(held) == ["Kitchen", "Bath_room", "Roof"]
        return (
            event["paused"],
            [name for name, hold in held.items() if hold["paused"]],
            [name for name, hold in held.items() if hold["sleep"]],
        )

    everything = ["Kitchen", "Bath_room", "Roof"]
    assert await receive() == (False, [], [])
    for state, locked in (("unlocked", ["Kitchen"]), ("locked", [])):
        hass.states.async_set(door, state)
        held = (await client.receive_json())["event"]["held"]
        assert [name for name, hold in held.items() if hold["locked"]] == locked
    hass.states.async_set(sleep, "on")
    assert await receive() == (False, [], ["Kitchen"])
    hass.states.async_set(sleep, "unavailable")
    hass.states.async_set(own_pause, "on")
    assert await receive() == (False, ["Kitchen"], ["Kitchen"])
    entry.runtime_data.async_user_command("shutters.pause.Bath_room", True)
    assert await receive() == (False, ["Kitchen", "Bath_room"], ["Kitchen"])
    hass.states.async_set(pause, "on")
    assert await receive() == (True, everything, ["Kitchen"])
    hass.states.async_set(pause, "off")
    assert await receive() == (False, ["Kitchen", "Bath_room"], ["Kitchen"])
    entry.runtime_data.async_user_command("control.pause", True)
    assert await receive() == (True, everything, ["Kitchen"])

    # the last known values also count after a restart
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await receive() == (True, everything, ["Kitchen"])
    await hass.config_entries.async_unload(entry.entry_id)


async def test_drive(hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator) -> None:
    """A manual drive of a configured shutter."""
    calls = async_mock_service(hass, "cover", "set_cover_position")
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "shuttercontrol/drive", "name": "cover.kitchen", "level": 25})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert calls[0].data["position"] == 25
    assert StubCore.instances[0].changes("cover.kitchen") == [25]
    assert StubCore.instances[0].person_drives == [("cover.kitchen", 25)]
    await client.send_json_auto_id({"type": "shuttercontrol/drive", "name": "cover.other", "level": 25})
    assert (await client.receive_json())["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "message",
    [
        {"type": "shuttercontrol/config/get"},
        {"type": "shuttercontrol/config/save", "config": {}},
        {"type": "shuttercontrol/states/subscribe"},
        {"type": "shuttercontrol/state/set", "state_id": "control.closeAll", "val": True},
        {"type": "shuttercontrol/drive", "name": "cover.kitchen", "level": 1},
        {"type": "shuttercontrol/tilt", "name": "cover.kitchen", "tilt": 1},
        {"type": "shuttercontrol/stop", "name": "cover.kitchen"},
    ],
)
async def test_admin_only(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    message: dict[str, Any],
) -> None:
    """Other users have no access."""
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id(message)
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_not_loaded(hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator) -> None:
    """Commands need the running integration."""
    client = await hass_ws_client(hass)
    await hass.config_entries.async_unload(loaded.entry_id)
    for message in (
        {"type": "shuttercontrol/state/set", "state_id": "control.closeAll", "val": True},
        {"type": "shuttercontrol/drive", "name": "cover.kitchen", "level": 1},
        {"type": "shuttercontrol/tilt", "name": "cover.kitchen", "tilt": 1},
        {"type": "shuttercontrol/stop", "name": "cover.kitchen"},
    ):
        await client.send_json_auto_id(message)
        assert (await client.receive_json())["error"]["code"] == "not_loaded"
