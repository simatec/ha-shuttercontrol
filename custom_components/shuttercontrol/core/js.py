"""JavaScript semantics the ported logic depends on.

The original backend compares strings, numbers and booleans loosely and rounds with Math.round.
These helpers reproduce that behaviour, so the ported modules decide exactly like the adapter.
"""

from __future__ import annotations

import math
import re
from typing import Any

NAN = math.nan

_FLOAT_PREFIX = re.compile(r"^\s*([+-]?(?:Infinity|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?))")
_INT_PREFIX = re.compile(r"^\s*([+-]?\d+)")
_NUMBER = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_DEVICE_NAME = re.compile(r"[.;, ]")


def norm(value: float) -> int | float:
    """Return integral floats as int, so 50.0 and 50 are printed the same way as in JavaScript."""
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return value


def is_nan(value: Any) -> bool:
    """Return True for NaN."""
    return isinstance(value, float) and math.isnan(value)


def is_finite(value: Any) -> bool:
    """Number.isFinite: only real, finite numbers."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def js_str(value: Any) -> str:
    """String(value) / template literal. None is printed as 'undefined' (missing setting)."""
    if value is None:
        return "undefined"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
        return str(norm(value))
    return str(value)


def parse_float(value: Any) -> int | float:
    """parseFloat(String(value)): numeric prefix or NaN."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return norm(value)
    match = _FLOAT_PREFIX.match(js_str(value))
    if not match:
        return NAN
    return norm(float(match.group(1).replace("Infinity", "inf")))


def parse_int(value: Any) -> int | float:
    """parseInt(String(value)): integer prefix or NaN."""
    match = _INT_PREFIX.match(js_str(value))
    return int(match.group(1)) if match else NAN


def to_number(value: Any) -> int | float:
    """Number(value) with None handled like undefined (NaN). Used for arithmetic and </> comparisons."""
    if value is None:
        return NAN
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return norm(value)
    text = str(value).strip()
    if text == "":
        return 0
    return norm(float(text)) if _NUMBER.match(text) else NAN


def js_round(value: float) -> int | float:
    """Math.round: halves are rounded towards positive infinity (Python rounds them to even)."""
    if not is_finite(value):
        return value
    floor = math.floor(value)
    return floor + 1 if value - floor >= 0.5 else floor


def round_level(value: Any, step: Any) -> int | float:
    """Math.round(value / shutterStateRound) * shutterStateRound."""
    number = to_number(value)
    divisor = to_number(step)
    if is_nan(number) or is_nan(divisor) or divisor == 0:
        return NAN
    return norm(js_round(number / divisor) * divisor)


def loose_eq(left: Any, right: Any) -> bool:
    """The == operator. None stands for both undefined and null."""
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, str) and isinstance(right, str):
        return left == right
    if isinstance(left, bool) and isinstance(right, bool):
        return left is right
    return to_number(left) == to_number(right)


def strict_eq(left: Any, right: Any) -> bool:
    """The === operator (1 === true is false, 1 === 1.0 is true)."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    return type(left) is type(right) and left == right


def truthy(value: Any) -> bool:
    """JavaScript truthiness for scalars (NaN is falsy, '0' and 'false' are truthy)."""
    return bool(value) and not is_nan(value)


def device_name(name: Any) -> str:
    """shutterName.replace(/[.;, ]/g, '_') - name used in the state ids."""
    return _DEVICE_NAME.sub("_", str(name))


def is_enabled(shutter: Any) -> bool:
    """d.enabled === true || d.enabled === 'true'."""
    return shutter["enabled"] is True or shutter["enabled"] == "true"
