"""Port of the sun part of SunCalc 2.1.4 (https://github.com/mourner/suncalc).

All angles are in degrees, the azimuth is north-based and clockwise (0 = N, 90 = E, 180 = S).
The formulas are kept in the order of the original, so the results only differ by the rounding of
the math library.

The original:

Copyright (c) 2026, Volodymyr Agafonkin
All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are
permitted provided that the following conditions are met:

   1. Redistributions of source code must retain the above copyright notice, this list of
      conditions and the following disclaimer.

   2. Redistributions in binary form must reproduce the above copyright notice, this list
      of conditions and the following disclaimer in the documentation and/or other materials
      provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY
EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR
TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import math
from math import acos, atan2, cos, fmod, isnan, pi, sin, tan

from .js import NAN, js_round

RAD = pi / 180

DAY_MS = 1000 * 60 * 60 * 24
J1970 = 2440588
J2000 = 2451545
J0 = 0.0009

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MILLISECOND = timedelta(milliseconds=1)

# sun times configuration (angle, morning name, evening name)
TIMES: tuple[tuple[float, str, str], ...] = (
    (-0.833, "sunrise", "sunset"),
    (-0.3, "sunriseEnd", "sunsetStart"),
    (-6, "dawn", "dusk"),
    (-12, "nauticalDawn", "nauticalDusk"),
    (-18, "nightEnd", "night"),
    (6, "goldenHourEnd", "goldenHour"),
)


def _asin(value: float) -> float:
    """Math.asin: NaN outside of [-1, 1] instead of an exception."""
    return math.asin(value) if -1 <= value <= 1 else NAN


def _div(left: float, right: float) -> float:
    """The / operator: division by zero gives Infinity or NaN."""
    if right == 0:
        if left == 0 or isnan(left):
            return NAN
        return math.copysign(math.inf, left) * math.copysign(1, right)
    return left / right


def _value_of(date: datetime) -> int:
    """date.valueOf(): whole milliseconds since the epoch."""
    return (date - _EPOCH) // _MILLISECOND


def _from_julian(j: float, like: datetime) -> datetime | None:
    """Return the instant in the time zone of `like` (a JavaScript Date is shown in local time)."""
    ms = (j + 0.5 - J1970) * DAY_MS
    if not math.isfinite(ms):
        return None
    return (_EPOCH + timedelta(milliseconds=int(ms))).astimezone(like.tzinfo)


def _to_days(ms: float) -> float:
    return ms / DAY_MS - 0.5 + J1970 - J2000


def _delta_t(d: float) -> float:
    """TT - UT in seconds (Espenak & Meeus polynomial fits)."""
    y = 2000 + d / 365.2425
    if y < 1920:
        t = y - 1900
        return -2.79 + t * (1.494119 + t * (-0.0598939 + t * (0.0061966 - t * 0.000197)))
    if y < 1941:
        t = y - 1920
        return 21.20 + t * (0.84493 + t * (-0.076100 + t * 0.0020936))
    if y < 1961:
        t = y - 1950
        return 29.07 + t * (0.407 + t * (-1 / 233 + t / 2547))
    if y < 1986:
        t = y - 1975
        return 45.45 + t * (1.067 + t * (-1 / 260 - t / 718))
    if y < 2005:
        t = y - 2000
        return 63.86 + t * (0.3345 + t * (-0.060374 + t * (0.0017275 + t * (0.000651814 + t * 0.00002373599))))
    if y < 2050:
        t = y - 2000
        return 62.92 + t * (0.32217 + t * 0.005589)
    t = (y - 1820) / 100
    return -20 + 32 * t * t - 0.5628 * (2150 - y)


def _to_days_tt(d: float) -> float:
    return d + _delta_t(d) / 86400


def _azimuth(h: float, phi: float, dec: float) -> float:
    return fmod(atan2(sin(h), cos(h) * sin(phi) - tan(dec) * cos(phi)) / RAD + 540, 360)


def _altitude(h: float, phi: float, dec: float) -> float:
    return _asin(sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(h))


def _sidereal_time(d: float, lw: float) -> float:
    return RAD * (280.46061837 + 360.98564736629 * d) - lw


def _astro_refraction(h: float) -> float:
    if h < 0:  # formula valid for positive altitudes only
        h = 0
    return 0.0002967 / tan(h + 0.00312536 / (h + 0.08901179))


def _sun_coords(d: float) -> tuple[float, float]:
    """Return right ascension and declination of the sun (Meeus ch. 25), d = days since J2000 (TT)."""
    t = d / 36525
    l0 = RAD * (280.46646 + t * (36000.76983 + t * 0.0003032))
    m = RAD * (357.52911 + t * (35999.05029 - t * 0.0001537))
    sin_m = sin(m)
    cos_m = cos(m)
    c = RAD * (
        (1.914602 - t * (0.004817 + t * 0.000014)) * sin_m
        + (0.019993 - 0.000101 * t) * 2 * sin_m * cos_m
        + 0.000289 * sin_m * (3 - 4 * sin_m * sin_m)
    )
    om = RAD * (125.04 - 1934.136 * t)
    lon = l0 + c - RAD * (0.00569 + 0.00478 * sin(om))
    e = RAD * (23.439291 - t * (0.0130042 + t * (0.00000016 - t * 0.000000504))) + RAD * 0.00256 * cos(om)
    return atan2(cos(e) * sin(lon), cos(lon)), _asin(sin(e) * sin(lon))


def get_position(date: datetime, lat: float, lng: float) -> dict[str, float]:
    """Return azimuth and apparent altitude of the sun in degrees."""
    lw = RAD * -lng
    phi = RAD * lat
    d = _to_days(_value_of(date))

    ra, dec = _sun_coords(_to_days_tt(d))
    hour_angle = _sidereal_time(d, lw) - ra
    h = _altitude(hour_angle, phi, dec)
    return {
        "azimuth": _azimuth(hour_angle, phi, dec),
        "altitude": (h + _astro_refraction(h)) / RAD,
    }


def _wrap_pi(a: float) -> float:
    return a - 2 * pi * js_round(a / (2 * pi))


def _solar_transit(dt: float, lw: float) -> float:
    for _ in range(3):
        dt -= _wrap_pi(_sidereal_time(dt, lw) - _sun_coords(_to_days_tt(dt))[0]) / (2 * pi)
    return dt


def _get_set_j(
    h0: float, a: float, b: float, sa: float, sb: float, dt: float, lw: float, phi: float, dec_t: float
) -> float:
    """Time the sun reaches altitude h0 between a and b, NaN if it does not cross h0 there."""
    s0 = sin(h0)
    rising = sa < sb
    if not (sa - s0) * (sb - s0) <= 0:
        return NAN

    cos_h0 = _div(s0 - sin(phi) * sin(dec_t), cos(phi) * cos(dec_t))
    if cos_h0 <= -1:
        angle = pi
    elif cos_h0 >= 1:
        angle = 0.0
    else:
        angle = acos(cos_h0)
    d = dt + (-angle if rising else angle) / (2 * pi)
    dx = b - a

    while True:
        ra, dec = _sun_coords(_to_days_tt(d))
        hour_angle = _sidereal_time(d, lw) - ra
        k = cos(phi) * cos(dec)
        f = sin(phi) * sin(dec) + k * cos(hour_angle) - s0
        if (f < 0) == rising:
            a = d
        else:
            b = d

        step = _div(f, 2 * pi * k * sin(hour_angle))
        if a < d + step < b and abs(step) <= abs(dx) / 2:
            dx = step
            d += step
            if abs(step) < 1e-5:
                return d
        else:
            dx = (b - a) / 2
            d = a + dx
            if b - a < 1e-8:
                return d


def get_times(date: datetime, lat: float, lng: float) -> dict[str, datetime | None]:
    """Return the sun times of the solar day containing `date`, in the time zone of `date`.

    A time that does not occur (polar day or night) is None. The optional observer height and UTC
    offset of SunCalc are not used by the adapter and not ported.
    """
    lw = RAD * -lng
    phi = RAD * lat
    lon = J0 + lw / (2 * pi)
    dt = _solar_transit(js_round(_to_days(_value_of(date)) - lon) + lon, lw)
    dec = _sun_coords(_to_days_tt(dt))[1]

    # sine of the altitude at transit and at the nadirs either side, bracketing every rise and set
    s_noon = cos(phi - dec)
    s_nadir1 = -cos(phi + _sun_coords(_to_days_tt(dt - 0.5))[1])
    s_nadir2 = -cos(phi + _sun_coords(_to_days_tt(dt + 0.5))[1])

    start = dt - 0.5
    end = start + 1

    result = {
        "solarNoon": _from_julian(dt + J2000, date),
        "nadir": _from_julian(dt - 0.5 + J2000, date),
    }
    for angle, rise_name, set_name in TIMES:
        h0 = angle * RAD
        jrise = _get_set_j(h0, dt - 0.5, dt, s_nadir1, s_noon, dt, lw, phi, dec)
        jset = _get_set_j(h0, dt, dt + 0.5, s_noon, s_nadir2, dt, lw, phi, dec)
        result[rise_name] = _from_julian(jrise + J2000, date) if start <= jrise < end else None
        result[set_name] = _from_julian(jset + J2000, date) if start <= jset < end else None
    return result
