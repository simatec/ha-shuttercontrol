"""Comparison of two traces."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from typing import Any

# messages of the platform, not of the ported logic
_PLATFORM_LOGS = ("invalid id",)
# additional fields of the stored runtime states, the original forgets these drives with a restart
_ADDED = ("storedDrive", "afterAlarm")


def strict_equal(left: Any, right: Any) -> bool:
    """Same value and same type (JavaScript number = int or float)."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(strict_equal(value, right[key]) for key, value in left.items())
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(map(strict_equal, left, right))
    return type(left) is type(right) and left == right


def _entry(entry: list[Any]) -> list[Any]:
    """The stored runtime states are compared as object: null and a missing value are the same there."""
    if entry[0] == "W" and entry[2] == "shutters.currentStates" and isinstance(entry[3], str):
        parsed = json.loads(entry[3])
        content = {
            name: {key: value for key, value in (row or {}).items() if value is not None and key not in _ADDED}
            for name, row in parsed.items()
        }
        return [*entry[:3], content, *entry[4:]]
    return entry


def _final(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Runtime states at the end. Python has one value (None) for null and undefined."""
    return {
        name: {key: value for key, value in row.items() if value is not None} for name, row in result["final"].items()
    }


def split(trace: list[list[Any]]) -> dict[str, list[list[Any]]]:
    """Trace by subject: drives, one list per own state, log messages.

    The order inside of a list counts. Writes of different states in the same millisecond have no defined order.
    """
    result: dict[str, list[list[Any]]] = defaultdict(list)
    for raw in trace:
        entry = _entry(raw)
        if entry[0] == "D":
            result["drives"].append(entry[1:])
        elif entry[0] == "L":
            if not any(text in entry[3] for text in _PLATFORM_LOGS):
                # the original ends some messages with a blank and others not
                result[f"log {entry[2]}"].append([entry[1], entry[3].rstrip()])
        elif entry[0] == "E":
            result["errors"].append([entry[1], entry[2]])
        else:
            result[f"{entry[0]} {entry[2]}" if entry[0] == "W" else entry[0]].append(entry[1:])
    return result


def differences(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Readable list of differences, the first one per subject."""
    result = []
    left, right = split(expected["trace"]), split(actual["trace"])
    for subject in sorted(left.keys() | right.keys()):
        a, b = left.get(subject, []), right.get(subject, [])
        if strict_equal(a, b):
            continue
        for index in range(max(len(a), len(b))):
            x = a[index] if index < len(a) else None
            y = b[index] if index < len(b) else None
            if not strict_equal(x, y):
                result.append(
                    f"{subject} #{index} ({len(a)}/{len(b)}): original {json.dumps(x)} != port {json.dumps(y)}"
                )
                break
    for part in ("final", "states"):
        before, after = (_final(expected), _final(actual)) if part == "final" else (expected[part], actual[part])
        for key in sorted(before.keys() | after.keys()):
            a, b = before.get(key), after.get(key)
            if part == "states" and key == "shutters.currentStates":
                continue
            if not strict_equal(a, b):
                result.append(f"{part} {key}: original {json.dumps(a)} != port {json.dumps(b)}")
    return result


def _canonical(value: Any) -> Any:
    """JavaScript knows one kind of number only: 50 and 50.0 are the same."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return value


def digest(value: Any) -> str:
    """Short checksum of a JSON value."""
    text = json.dumps(_canonical(value), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def summary(result: dict[str, Any]) -> dict[str, Any]:
    """Compact form of a trace for the fixtures.

    The drives and the runtime states at the end are kept, every other subject as number of entries and checksum.
    """
    subjects = split(result["trace"])
    states = {key: value for key, value in result["states"].items() if key != "shutters.currentStates"}
    return {
        "drives": _canonical(subjects.pop("drives", [])),
        "final": _canonical(_final(result)),
        "states": digest(states),
        "subjects": {key: [len(entries), digest(entries)] for key, entries in sorted(subjects.items())},
    }
