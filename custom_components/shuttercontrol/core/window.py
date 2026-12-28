"""The window contact of a shutter and the drives that wait until it is closed."""

from __future__ import annotations

from dataclasses import dataclass

from .blind import OPEN_ACTIONS, is_blind
from .host import Host
from .js import js_str, parse_float
from .permission import more_open
from .types import ShutterSettings


@dataclass(slots=True, frozen=True)
class Window:
    """State of the contact."""

    configured: bool
    # the state that is configured as "closed"
    closed: bool
    # closed or tilted: the automatic may drive
    released: bool
    auto_drive: object
    # without the closed state nobody knows whether the window is open
    known: bool

    def allows(self, *, opening: bool) -> bool:
        """The automatic may drive in this direction."""
        blocked = ("onlyDown", "off") if opening else ("onlyUp", "off")
        return not self.configured or self.released or self.auto_drive not in blocked


async def read_window(adapter: Host, row: ShutterSettings) -> Window:
    """Read the contact of the shutter."""
    state = await adapter.get_foreign_state(row["triggerID"]) if row["triggerID"] != "" else None
    value = js_str(state.val) if state is not None and state.val is not None else ""
    closed = js_str(row["triggerState"])
    tilted = closed if row["triggerStateTilted"] == "none" else js_str(row["triggerStateTilted"])
    return Window(
        configured=row["triggerID"] != "",
        closed=value == closed,
        released=value in (closed, tilted),
        auto_drive=row["autoDrive"],
        known=closed not in ("none", "undefined"),
    )


def store_drive(row: ShutterSettings, level: float, action: str, source: str = "schedule") -> None:
    """Drive to this position when the window is closed (setting driveAfterClose)."""
    row["triggerHeight"] = level
    row["triggerAction"] = action
    row.stored_drive = source


def drop_stored_closing(row: ShutterSettings) -> None:
    """The day has begun and the shutter is open: a closing of the evening does not wait for the window any longer."""
    if row.stored_drive != "schedule" or js_str(row["currentAction"]).startswith("triggered"):
        return
    current, stored = parse_float(row["currentHeight"]), parse_float(row["triggerHeight"])
    # a blind can be open with the position of the closed one
    turned = is_blind(row) and current == stored and row["currentAction"] in OPEN_ACTIONS
    if turned or more_open(row, current, stored):
        row["triggerHeight"] = row["currentHeight"]
        row["triggerAction"] = row["currentAction"]
        row.stored_drive = None


def skip_opening(row: ShutterSettings, level: float, action: str, before: object = None) -> None:
    """The opening is not carried out and not made up for.

    If the window has moved the shutter, closing it brings the shutter back to the position before. That is the closed
    one of the night, but the day has begun. `before`: action before the opening, for the window may only have turned the
    slats.
    """
    current, stored = parse_float(row["currentHeight"]), parse_float(row["triggerHeight"])
    turned = is_blind(row) and current == stored and js_str(before).startswith("triggered")
    if turned or more_open(row, current, stored):
        row["triggerHeight"] = level
        row["triggerAction"] = action
