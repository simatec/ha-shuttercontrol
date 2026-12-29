"""Days of the core in virtual time: the world of tests/parity with the reasons of the drives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sys
from typing import Any

PARITY = Path(__file__).parents[1] / "parity"
sys.path[:0] = [path for path in (str(PARITY), str(PARITY / "recorder")) if path not in sys.path]

from scenarios import MONDAY, TZ, move, press, put, restart, row, scenario  # noqa: E402
from virtual_host import NS, VirtualHost, World  # noqa: E402

__all__ = [
    "MONDAY", "NS", "TIMES", "TZ", "Day", "VirtualHost", "World",
    "day", "move", "press", "put", "restart", "row", "scenario", "shutter",
    "switch", "window",
]  # fmt: skip

# all areas have fixed times: opening at 07:00, closing at 21:00
TIMES = {
    **{f"{area.lower()}Automatic": f"{area.lower()}Time" for area in ("Living", "Sleep", "Children")},
    **{f"{week}_shutterUp{area}Max": "07:00" for week in ("W", "WE") for area in ("Living", "Sleep", "Children")},
    **{f"{week}_shutterDown{area}": "21:00" for week in ("W", "WE") for area in ("Living", "Sleep", "Children")},
}


@dataclass
class Day:
    """What has happened."""

    world: World
    result: dict[str, Any]

    @property
    def drives(self) -> list[tuple[str, Any, str]]:
        """Drives as "HH:MM", level and reason (name first with several shutters)."""
        names = {row["shutterName"] for row in self.rows}
        return [
            (*([] if len(names) == 1 else [name]), datetime.fromtimestamp(ms / 1000, TZ).strftime("%H:%M"), level, why)
            for ms, name, level, why in self.world.reasons
        ]

    @property
    def rows(self) -> list[dict[str, Any]]:
        return self.world.adapter.shutter_settings

    def row(self, name: str = "A") -> dict[str, Any]:
        """Runtime state of a shutter at the end."""
        return next(row for row in self.rows if row["shutterName"] == name)

    def time(self, ms: int) -> str:
        return datetime.fromtimestamp(ms / 1000, TZ).strftime("%d %H:%M:%S")

    def level(self, name: str = "A") -> Any:
        """Real position at the end."""
        return self.world.position[f"dev.{name}"]

    def messages(self, *levels: str) -> list[str]:
        return [entry[3] for entry in self.result["trace"] if entry[0] == "L" and (not levels or entry[2] in levels)]


def day(
    shutters: dict[str, Any] | list[dict[str, Any]],
    *events: tuple[str, dict[str, Any]],
    begin: str = "6:00",
    end: str = "23:00",
    date: str = MONDAY,
    config: dict[str, Any] | None = None,
    states: dict[str, Any] | None = None,
    **more: Any,
) -> Day:
    """Run a part of a day. An error in a task of the core fails the test."""
    rows = [shutters] if isinstance(shutters, dict) else shutters
    world = World(scenario("test", date, begin, end, rows, list(events), {**TIMES, **(config or {})}, states, **more))
    result = world.run()
    errors = [entry for entry in result["trace"] if entry[0] == "E" or entry[:1] == ["L"] and entry[2] == "error"]
    assert not errors
    return Day(world, result)


def shutter(name: str = "A", **settings: Any) -> dict[str, Any]:
    """A shutter that opens and closes with the living area."""
    return row(name, **{"typeUp": "living", "typeDown": "living", **settings})


def window(name: str = "A", **settings: Any) -> dict[str, Any]:
    """A shutter with a window contact: closed "0", tilted "1", open "2"."""
    contact = {
        "triggerID": f"win.{name}",
        "triggerState": "0",
        "triggerStateTilted": "1",
        "triggerChange": "upDown",
        "triggerDrive": "100",
        "triggerDriveTildet": "50",
        "autoDrive": "onlyUp",
        "driveAfterClose": True,
    }
    return shutter(name, **{**contact, **settings})


def switch(name: str, value: bool) -> dict[str, Any]:
    """An own switch, acknowledged like by the entity."""
    return put(name, value, ack=True)
