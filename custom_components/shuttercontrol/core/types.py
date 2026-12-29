"""Shared types of the shuttercontrol core."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any


@dataclass(slots=True)
class State:
    """A state as the js-controller delivers it. ts and lc are milliseconds since the epoch."""

    val: Any
    ack: bool = False
    ts: int = 0
    lc: int = 0
    from_: str = ""


class Settings(dict[str, Any]):
    """Settings with the original camelCase keys. A missing key reads as None (JS undefined)."""

    def __missing__(self, key: str) -> None:
        return None


class ShutterSettings(Settings):
    """One row of config['events'] plus the runtime fields the core stores in it.

    The attributes only live in memory. They are no keys, so they never get into the configuration or a stored state.
    """

    # number of the last decision by kind, see waits.py
    marks: Mapping[str, int] = MappingProxyType({})
    # a drive that was blocked by the open window is kept in triggerHeight/triggerAction: "schedule", "button" or "alarm"
    # (only the return after an alarm). It is stored with the runtime fields
    stored_drive: str | None = None
    # the window was closed during a pause, the way back is still to be made
    return_after_pause: bool = False
    # see after_alarm.py: who decided about the position after the alarm while it was active ("schedule", "button"),
    # stored with the runtime fields, and level and action before the alarm
    after_alarm: str | None = None
    before_alarm: tuple[Any, Any] | None = None
    # value of the window contact at that time
    before_window: str | None = None
    # a person has decided about the shutter since the start of the integration
    person_decided: bool = False
    # catch_up.py still has to look at the shutter after the start, also at the end of an alarm
    catching_up: bool = False
    # delay before the start of the sun protection: None, handle of the running timer or "0" (expired)
    sun_start_delay: Any = None
    # what starts after this delay: "sun" or "heat" (from the sun protection height to the closed position)
    sun_start_stage: str | None = None
    # A person has moved the shutter away from the sun protection: "manual" until the manual mode ends (manualEnd), then
    # "due" until it is back at the position that applies. Stored with the runtime fields
    sun_return: str | None = None
    # the sun protection should have ended by the elevation, but a pause or a sleeping person blocked it
    sun_end_blocked: bool = False
    # the sun was above the lowest elevation of the shutter at the last check
    sun_was_above: bool | None = None
    # the shutter was moved by somebody else, the check that sets Manu_Mode is still waiting
    manual_pending: bool = False
    # time and level of the last command of the core
    last_drive: int | None = None
    last_sent: float | None = None
    # last reported level before this command
    sent_at: float | None = None
    last_reason: str | None = None
    # the shutter has moved away from the level of the last command
    strayed: bool = False
    # the manual mode only comes from the positions a slow shutter reported on its way
    own_travel: bool = False
    # time and level of the last report of the shutter
    last_report: int | None = None
    last_level: float | None = None
    # running timer: the shutter stands still if there is no new report until then
    rest_timer: Any = None
    # position at which the shutter came to rest away from its target
    rest_level: float | None = None
    # time of the last command in the panel and its target (None: not known)
    panel_drive: int | None = None
    person_target: float | None = None
    # the shutter has arrived there
    panel_done: bool = False
    # time of the last report of a movement by a person
    person_moves: int | None = None
    # running timer of `manualEnd`
    manual_timer: Any = None
    # last known results of pauseEntity, sleepEntity and closeLockEntity
    paused: bool = False
    asleep: bool = False
    locked: bool = False


class AdapterConfig(Settings):
    """The `native` section of the adapter, `events` holds the ShutterSettings rows."""
