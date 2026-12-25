"""Shared types of the shuttercontrol core."""

from __future__ import annotations

from dataclasses import dataclass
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
    """One row of config['events'] plus the runtime fields the core stores in it."""


class AdapterConfig(Settings):
    """The `native` section of the adapter, `events` holds the ShutterSettings rows."""
