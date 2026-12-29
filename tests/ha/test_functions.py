"""The functions of version 0.8.0 with the real core and the entities of Home Assistant."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.shuttercontrol.const import EVENT_MOVED
from homeassistant.core import HomeAssistant, ServiceCall, callback

from .conftest import make_entry, settle, setup, shutter
from .test_end_to_end import COVER, SimulatedCover, noon, run_for, value  # noqa: F401

FLAG = "input_boolean.flag"
WIND = "binary_sensor.wind"
CLOSE = {"livingAutomatic": "livingTime", "W_shutterDownLiving": "12:05", "W_shutterUpLivingMax": "05:00"}
OPEN = {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": "12:05"}
LIVING = {"typeUp": "living", "typeDown": "living"}
ACTION = "sensor.kitchen_last_automatic_action"


async def switch(hass: HomeAssistant, entity_id: str, state: bool) -> None:
    """Turn a switch of ShutterControl on or off."""
    await hass.services.async_call(
        "switch", "turn_on" if state else "turn_off", {"entity_id": entity_id}, blocking=True
    )


async def unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Stop the integration."""
    await hass.config_entries.async_unload(entry.entry_id)


async def test_schedule_with_reason(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The drive of a schedule has an event and an attribute."""
    cover = SimulatedCover(hass)
    moved = async_capture_events(hass, EVENT_MOVED)
    entry = await setup(hass, make_entry(shutter(**LIVING), **CLOSE))
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == [0]
    assert [(event.data["reason"], event.data["position"], event.data["action"]) for event in moved] == [
        ("schedule", 0, "down")
    ]
    assert hass.states.get(ACTION).attributes["reason"] == "schedule"
    cover.move(50)
    await run_for(hass, freezer, 40)
    assert (hass.states.get(ACTION).state, hass.states.get(ACTION).attributes["reason"]) == ("Manu_Mode", "manual")
    await unload(hass, entry)


@pytest.mark.parametrize("source", ["switch.shuttercontrol_pause", "switch.kitchen_pause", "global", "row"])
@pytest.mark.parametrize("catch_up", [False, True])
async def test_pause(hass: HomeAssistant, freezer: FrozenDateTimeFactory, source: str, catch_up: bool) -> None:
    """No schedule moves the shutter; buttons still work; the missed drive is made up for if wanted."""
    cover = SimulatedCover(hass)
    hass.states.async_set(FLAG, "off")
    row = shutter(**LIVING, pauseEntity=FLAG if source == "row" else "")
    options = {**CLOSE, "pauseCatchUp": catch_up, "pauseEntity": FLAG if source == "global" else ""}
    entry = await setup(hass, make_entry(row, **options))
    await run_for(hass, freezer, 10)

    async def pause(state: bool) -> None:
        if source.startswith("switch"):
            await switch(hass, source, state)
        else:
            hass.states.async_set(FLAG, "on" if state else "off")
        await run_for(hass, freezer, 5)

    await pause(True)
    if not source.startswith("switch"):
        hass.states.async_set(FLAG, "unavailable")  # the last known value counts
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == []
    await pause(False)
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == ([0] if catch_up else [])
    if catch_up:
        assert hass.states.get(ACTION).attributes["reason"] == "pause_end"
    await unload(hass, entry)


async def test_pause_over_a_reload(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The switch and the missed drive survive it."""
    cover = SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(**LIVING), **CLOSE, pauseCatchUp=True))
    await run_for(hass, freezer, 10)
    await switch(hass, "switch.kitchen_pause", True)
    await run_for(hass, freezer, 360, 5)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == []
    await switch(hass, "switch.kitchen_pause", False)
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == [0]
    await unload(hass, entry)


async def test_alarm_during_the_pause(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The alarm moves the shutter, afterwards it returns."""
    cover = SimulatedCover(hass, position=0)
    hass.states.async_set(WIND, "off")
    entry = await setup(
        hass, make_entry(shutter(**LIVING, enableAlarmWind1=True), alarmWind1=WIND, livingAutomatic="livingTime")
    )
    await run_for(hass, freezer, 10)
    entry.runtime_data.async_user_command("control.closeAll", True)
    await run_for(hass, freezer, 40)
    before = list(cover.commands)
    await switch(hass, "switch.shuttercontrol_pause", True)
    hass.states.async_set(WIND, "on")
    await run_for(hass, freezer, 40)
    assert cover.commands == [*before, 100]
    assert hass.states.get(ACTION).attributes["reason"] == "alarm_wind"
    hass.states.async_set(WIND, "off")
    await run_for(hass, freezer, 60)
    assert cover.commands == [*before, 100, 0]
    assert hass.states.get(ACTION).attributes["reason"] == "alarm_end"
    await unload(hass, entry)


@pytest.mark.parametrize("unavailable", [False, True])
async def test_sleep(hass: HomeAssistant, freezer: FrozenDateTimeFactory, unavailable: bool) -> None:
    """The opening waits until nobody sleeps any more."""
    cover = SimulatedCover(hass, position=0)
    hass.states.async_set(FLAG, "on")
    entry = await setup(hass, make_entry(shutter(**LIVING, sleepEntity=FLAG), **OPEN))
    await run_for(hass, freezer, 10)
    if unavailable:
        hass.states.async_set(FLAG, "unavailable")
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == []
    hass.states.async_set(FLAG, "off")
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == [100]
    assert hass.states.get(ACTION).attributes["reason"] == "sleep_end"
    await unload(hass, entry)


@pytest.mark.parametrize(("door", "still_open", "shut"), [(FLAG, "on", "off"), ("lock.garage", "unlocked", "locked")])
async def test_lock_of_the_closing(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, door: str, still_open: str, shut: str
) -> None:
    """The closing waits until the garage is closed, also if its state is lost for a while."""
    cover = SimulatedCover(hass, position=100)
    hass.states.async_set(door, still_open)
    entry = await setup(hass, make_entry(shutter(**LIVING, closeLockEntity=door), **CLOSE))
    await run_for(hass, freezer, 10)
    hass.states.async_set(door, "unavailable")
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == []
    hass.states.async_set(door, shut)
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == [0]
    assert hass.states.get(ACTION).attributes["reason"] == "lock_end"
    await unload(hass, entry)


async def test_nobody_known_to_sleep(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """An entity that never had a value does not block the opening."""
    cover = SimulatedCover(hass, position=0)
    entry = await setup(hass, make_entry(shutter(**LIVING, sleepEntity=FLAG), **OPEN))
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == [100]
    await unload(hass, entry)


@pytest.mark.parametrize("catch_up", [False, True])
@pytest.mark.parametrize("moved", [False, True])
async def test_catch_up(hass: HomeAssistant, freezer: FrozenDateTimeFactory, catch_up: bool, moved: bool) -> None:
    """A closing that was missed while the integration was not running, unless somebody moved the shutter."""
    cover = SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(**LIVING), **CLOSE, catchUp=catch_up))
    await run_for(hass, freezer, 60, 2)
    await unload(hass, entry)
    if moved:
        cover.position = 60
        cover.report("open")
    freezer.tick(600)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await run_for(hass, freezer, 120, 2)
    assert cover.commands == ([0] if catch_up and not moved else [])
    if cover.commands:
        assert hass.states.get(ACTION).attributes["reason"] == "catch_up"
    # nothing was missed: a reload sends nothing
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 120, 2)
    assert len(cover.commands) == (catch_up and not moved)
    await unload(hass, entry)


async def test_catch_up_waits_for_the_cover(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """After a restart the cover is often available later."""
    cover = SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(**LIVING), **CLOSE, catchUp=True))
    await run_for(hass, freezer, 60, 2)
    await unload(hass, entry)
    hass.states.async_set(COVER, "unavailable")
    freezer.tick(600)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == []
    cover.report("open")
    await run_for(hass, freezer, 60, 2)
    assert cover.commands == [0]
    await unload(hass, entry)


async def test_end_of_the_manual_mode_over_a_reload(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The time goes on after the restart, then the position of the schedule applies."""
    cover = SimulatedCover(hass)
    row = shutter(**LIVING, manualHoldsDown=True, manualEnd="10")
    entry = await setup(hass, make_entry(row, **CLOSE))
    await run_for(hass, freezer, 20)
    cover.move(60)
    await run_for(hass, freezer, 60, 2)
    assert value(entry, "shutters.autoState.Kitchen") == "Manu_Mode"
    await run_for(hass, freezer, 300, 5)
    assert cover.commands == []  # held
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 60, 5)
    assert cover.commands == []
    await run_for(hass, freezer, 300, 5)
    assert cover.commands == [0]
    assert hass.states.get(ACTION).attributes["reason"] == "manual_end"
    assert "manualSince" not in entry.options["events"][0]
    await unload(hass, entry)


@pytest.mark.parametrize(
    ("condition", "commands"), [("on", [30]), ("off", []), (None, [30]), ("on, then unavailable", [30])]
)
async def test_condition_of_the_sun_protection(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, condition: str | None, commands: list[int]
) -> None:
    """It has to be on, without a value it is ignored."""
    cover = SimulatedCover(hass)
    hass.states.async_set("sensor.outside", "20")
    if condition is not None:
        hass.states.async_set(FLAG, condition[:3].strip(","))
    values: dict[str, Any] = {**LIVING, "type": "only outside temperature", "outsideTempSensor": "sensor.outside"}
    row = shutter(**values, tempOutside="25", sunConditionEntity=FLAG, KeepSunProtect=False)
    entry = await setup(hass, make_entry(row, livingAutomatic="livingTime"))
    await run_for(hass, freezer, 20)
    # opened by the automatic
    entry.runtime_data.async_user_command("control.openAll", True)
    await run_for(hass, freezer, 30)
    if condition and "unavailable" in condition:
        hass.states.async_set(FLAG, "unavailable")
    before = list(cover.commands)
    hass.states.async_set("sensor.outside", "30")
    await run_for(hass, freezer, 60)
    assert cover.commands == [*before, *commands]
    if condition in ("on", "off"):
        # evaluated at once
        hass.states.async_set(FLAG, "off" if condition == "on" else "on")
        await run_for(hass, freezer, 60)
        assert cover.commands == [*before, *commands, 100 if condition == "on" else 30]
    await unload(hass, entry)


async def test_person_during_a_waiting_drive(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """A drive in the panel cancels the staggered closing at once, also when the cover reports nothing yet."""
    first, second = SimulatedCover(hass), SimulatedCover(hass, "cover.bath")
    calls: list[tuple[str, int]] = []

    async def drive(call: ServiceCall) -> None:
        calls.append((call.data["entity_id"], call.data["position"]))

    hass.services.async_register("cover", "set_cover_position", drive)  # nothing is reported
    rows = [shutter(**LIVING), shutter("Bath", "cover.bath", **LIVING)]
    entry = await setup(hass, make_entry(*rows, **CLOSE, driveDelayUpLiving=20))
    await run_for(hass, freezer, 290, 5)
    while not calls:
        await run_for(hass, freezer, 1)
    assert calls == [(first.entity_id, 0)]
    entry.runtime_data.async_user_drive(second.entity_id, 70)
    await run_for(hass, freezer, 60)
    assert calls == [(first.entity_id, 0), (second.entity_id, 70)]
    await unload(hass, entry)


class SlowCover(SimulatedCover):
    """A cover that is on its way until arrive() is called."""

    @callback
    def _set_position(self, call: ServiceCall) -> None:
        self.commands.append(call.data["position"])
        self.target = call.data["position"]
        self.travel(self.position + (self.target - self.position) // 5)

    def travel(self, position: int) -> None:
        """Report a position on the way."""
        state = "opening" if position > self.position else "closing"
        self.position = position
        self.report(state)

    def arrive(self) -> None:
        """Report the end of the drive."""
        self.position = self.target
        self.report("open" if self.target else "closed")


# up at 12:02, down at 12:30
UP_AND_DOWN = {"livingAutomatic": "livingTime", "W_shutterUpLivingMax": "12:02", "W_shutterDownLiving": "12:30"}


@pytest.mark.parametrize("gap", [2, 8, 30, 60, 130])
@pytest.mark.parametrize("who", ["panel", "panel on the way", "remote", "stop on the way", "reversal", "nobody"])
@pytest.mark.parametrize("holds", [True, False])
async def test_person_after_an_own_drive(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, holds: bool, who: str, gap: int
) -> None:
    """A movement by a person holds the shutter, no matter how soon after the own command it happens."""
    slow = who in ("panel on the way", "stop on the way", "reversal")
    cover = (SlowCover if slow else SimulatedCover)(hass, position=0)
    entry = await setup(hass, make_entry(shutter(**LIVING, manualHoldsDown=holds), **UP_AND_DOWN))
    for _ in range(180):
        if cover.commands:
            break
        await run_for(hass, freezer, 1)
    assert cover.commands == [100]
    await run_for(hass, freezer, gap)
    if who.startswith("panel"):
        entry.runtime_data.async_user_drive(COVER, 50)
        await run_for(hass, freezer, 2)
        if slow:
            cover.arrive()
    elif who == "remote":
        cover.move(50)
    elif who == "stop on the way":
        cover.position = 40
        cover.report("open")
    elif who == "reversal":
        cover.travel(10)
        await settle(hass)
        await run_for(hass, freezer, 3)
        cover.position = 5
        cover.report("open")
    await settle(hass)  # the events arrive before the time goes on
    await run_for(hass, freezer, 300, 5)
    person = [50] if who.startswith("panel") else []
    assert cover.commands == [100, *person]
    if who == "nobody":
        assert hass.states.get(ACTION).attributes["reason"] == "schedule"
    else:
        reason = "panel" if person else "manual"
        assert (hass.states.get(ACTION).state, hass.states.get(ACTION).attributes["reason"]) == ("Manu_Mode", reason)
    await run_for(hass, freezer, 1800, 10)
    held = holds and who != "nobody"
    assert cover.commands == [100, *person, *([] if held else [0])]
    await unload(hass, entry)


@pytest.mark.parametrize("gap", [10, 40, 130])
async def test_remote_after_the_panel(hass: HomeAssistant, freezer: FrozenDateTimeFactory, gap: int) -> None:
    """The reason follows the last movement by a person."""
    cover = SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(**LIVING)))
    await run_for(hass, freezer, 20)
    reasons = []
    for step in ("panel", "remote", "panel"):
        if step == "panel":
            entry.runtime_data.async_user_drive(COVER, 50)
        else:
            cover.move(20)
        await settle(hass)
        await run_for(hass, freezer, gap)
        assert hass.states.get(ACTION).state == "Manu_Mode"
        reasons.append(hass.states.get(ACTION).attributes["reason"])
    assert reasons == ["panel", "manual", "panel"]
    await unload(hass, entry)


@pytest.mark.parametrize("source", ["alarm", "window"])
@pytest.mark.parametrize("who", ["panel", "remote"])
async def test_back_to_a_manual_position(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, source: str, who: str
) -> None:
    """The attribute is the reason of the event although the manual mode begins again."""
    cover = SimulatedCover(hass)
    trigger = WIND if source == "alarm" else "binary_sensor.window"
    hass.states.async_set(trigger, "off")
    row = {"enableAlarmWind1": True} if source == "alarm" else {
        "triggerID": trigger, "triggerState": "false", "triggerDrive": "80", "triggerChange": "upDown",
    }
    entry = await setup(hass, make_entry(shutter(**LIVING, **row), alarmWind1=WIND if source == "alarm" else ""))
    await run_for(hass, freezer, 20)
    if who == "panel":
        entry.runtime_data.async_user_drive(COVER, 30)
    else:
        cover.move(30)
    await run_for(hass, freezer, 60)
    assert hass.states.get(ACTION).state == "Manu_Mode"
    moved = async_capture_events(hass, EVENT_MOVED)
    hass.states.async_set(trigger, "on")
    await run_for(hass, freezer, 60)
    hass.states.async_set(trigger, "off")
    await run_for(hass, freezer, 60)
    assert (len(moved), cover.position) == (2, 30)
    assert moved[1].data["reason"] == ("alarm_end" if source == "alarm" else "window_closed")
    assert hass.states.get(ACTION).state == "Manu_Mode"
    assert hass.states.get(ACTION).attributes["reason"] == moved[1].data["reason"]
    # the next movement by a person is one again
    cover.move(60)
    await run_for(hass, freezer, 60)
    assert hass.states.get(ACTION).attributes["reason"] == "manual"
    await unload(hass, entry)
