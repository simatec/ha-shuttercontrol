"""Two contacts of one window: one tells "open", the other one "tilted". The core sees a single contact."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, replace
import json
from typing import TYPE_CHECKING, Any, ClassVar

from homeassistant.core import callback

from .core.js import js_str
from .core.types import State
from .foreign import contact_value

if TYPE_CHECKING:
    from .hass_host import HassHost

# changes of both contacts within this time count as one (seconds)
CONTACT_SETTLE = 1

# not possible in an entity id
_PREFIX = "contact:"


def is_contact(state_id: str) -> bool:
    """Return True for the id of a combined contact."""
    return state_id.startswith(_PREFIX)


@dataclass(frozen=True, slots=True)
class WindowContact:
    """A window with a second contact for "tilted". The first one is optional."""

    # states the core gets
    CLOSED: ClassVar[str] = "closed"
    TILTED: ClassVar[str] = "tilted"
    OPEN: ClassVar[str] = "open"

    # entity and its value (as text of the core) that means "closed"
    entity_id: str
    closed: str
    # second entity and its value that means "tilted"
    tilted_entity_id: str
    tilted: str

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> WindowContact | None:
        """Contacts of a row with a converted triggerState, None without a second contact."""
        if not (tilted_entity_id := row.get("triggerIDTilted")):
            return None
        closed, tilted = row.get("triggerState"), row.get("triggerTiltedState")
        return cls(
            row.get("triggerID") or "",
            js_str("none" if closed in (None, "") else closed),
            tilted_entity_id,
            contact_value(tilted_entity_id, "on" if tilted in (None, "") else tilted),
        )

    @classmethod
    def from_id(cls, contact_id: str) -> WindowContact:
        """Contacts of an id. It contains everything, so the same contacts always have the same id."""
        return cls(*json.loads(contact_id.removeprefix(_PREFIX)))

    @property
    def contact_id(self) -> str:
        """Id that replaces the entity in the row of the core."""
        return _PREFIX + json.dumps([self.entity_id, self.closed, self.tilted_entity_id, self.tilted])

    @property
    def entity_ids(self) -> tuple[str, ...]:
        """The configured entities."""
        return (self.entity_id, self.tilted_entity_id) if self.entity_id else (self.tilted_entity_id,)

    def value(self, states: Mapping[str, State]) -> str | None:
        """Combined state of the last known values, None if it is not known whether the window is closed."""

        def known(entity_id: str) -> str | None:
            state = states.get(entity_id)
            return None if state is None or state.val is None else js_str(state.val)

        tilted = known(self.tilted_entity_id)
        if self.entity_id:
            if (first := known(self.entity_id)) is None:
                return None
            if first != self.closed:
                return self.OPEN
        elif tilted is None:
            return None
        return self.TILTED if tilted == self.tilted else self.CLOSED


# the further open, the greater
_OPENNESS = {None: -1, WindowContact.CLOSED: 0, WindowContact.TILTED: 1, WindowContact.OPEN: 2}


@dataclass(slots=True)
class _Tracked:
    contact: WindowContact
    # runs while the contacts may still change
    timer: asyncio.TimerHandle | None = None
    # the core has seen a state that was not announced yet
    seen: bool = False


class ContactCombiner:
    """Follows the contacts and writes the combined state into the foreign states of the host."""

    def __init__(self, host: HassHost) -> None:
        """Initialize without contacts."""
        self._host = host
        self._tracked: dict[str, _Tracked] = {}

    @callback
    def track(self, contact_id: str) -> None:
        """Follow both entities and take over their current state."""
        if contact_id in self._tracked:
            return
        contact = WindowContact.from_id(contact_id)
        for entity_id in contact.entity_ids:
            self._host.track(entity_id)
        self._tracked[contact_id] = _Tracked(contact)
        states = self._host.foreign
        if (value := contact.value(states)) is None:
            return
        if (cached := states.get(contact_id)) is None:
            # first contact: there is no change to be reported
            changed = max(states[entity_id].lc for entity_id in contact.entity_ids if entity_id in states)
            states[contact_id] = State(value, True, self._host.now_ms(), changed, "")
        elif cached.val != value:
            # changed while the integration was not running
            self._host.write_contact(contact_id, value)

    def read(self, contact_id: str) -> State | None:
        """State for the core. A window that is just being opened counts as open at once."""
        self.track(contact_id)
        state = self._host.foreign.get(contact_id)
        tracked = self._tracked[contact_id]
        if state is None or tracked.timer is None:
            return state
        value = tracked.contact.value(self._host.foreign)
        if _OPENNESS[value] <= _OPENNESS[state.val]:
            return state
        tracked.seen = True
        return replace(state, val=value)

    @callback
    def changed(self, entity_id: str) -> None:
        """An entity has a new value."""
        for contact_id, tracked in self._tracked.items():
            if entity_id not in tracked.contact.entity_ids or tracked.timer is not None:
                continue
            value = tracked.contact.value(self._host.foreign)
            cached = self._host.foreign.get(contact_id)
            if value is None or (cached is not None and cached.val == value):
                continue
            if cached is None:
                self._host.write_contact(contact_id, value)
            else:
                tracked.timer = self._host.hass.loop.call_later(CONTACT_SETTLE, self._settled, contact_id, tracked)

    @callback
    def _settled(self, contact_id: str, tracked: _Tracked) -> None:
        tracked.timer = None
        value = tracked.contact.value(self._host.foreign)
        seen, tracked.seen = tracked.seen, False
        # opened and closed again: the core may have skipped a drive because of it, so this is a change, too
        if seen or value != self._host.foreign[contact_id].val:
            self._host.write_contact(contact_id, value)

    @callback
    def stop(self) -> None:
        """Stop the timers. The entities are released by the host."""
        for tracked in self._tracked.values():
            if tracked.timer is not None:
                tracked.timer.cancel()
        self._tracked.clear()
