"""The part of node-schedule / cron-parser the core needs: daily jobs and '*/n' jobs in local time."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time as dt_time, timedelta
import re

_VALUE = re.compile(r"^\d{1,2}$")
_STEP = re.compile(r"^\*/([1-9]\d?)$")
_LIMITS = (59, 59, 23)


@dataclass(frozen=True, slots=True)
class CronTime:
    """A parsed cron expression: allowed seconds, minutes and hours."""

    seconds: tuple[int, ...]
    minutes: tuple[int, ...]
    hours: tuple[int, ...]

    @classmethod
    def parse(cls, expression: str) -> CronTime | None:
        """Parse 'minute hour * * *' or 'second minute hour * * *'. Returns None when it is invalid."""
        fields = str(expression).split()
        if len(fields) == 5:
            fields.insert(0, "0")
        if len(fields) != 6 or fields[3:] != ["*", "*", "*"]:
            return None
        values: list[tuple[int, ...]] = []
        for field, limit in zip(fields[:3], _LIMITS, strict=True):
            if field == "*":
                values.append(tuple(range(limit + 1)))
            elif step := _STEP.match(field):
                values.append(tuple(range(0, limit + 1, int(step[1]))))
            elif _VALUE.match(field) and int(field) <= limit:
                values.append((int(field),))
            else:
                return None
        return cls(*values)

    def next_after(self, after: datetime) -> datetime:
        """First execution after the given time (timezone aware, in the local time zone).

        Daylight saving time as in cron-parser: a time in the skipped hour is executed one hour later on
        the clock, a time in the repeated hour only once. A job of every hour runs in both of them.
        """
        zone = after.tzinfo
        assert zone is not None
        if len(self.hours) == 24:
            return self._next_every_hour(after)

        after_utc = after.astimezone(UTC)
        day: date = after.date()
        while True:
            candidates = (
                datetime.combine(day, dt_time(hour, minute, second), tzinfo=zone).astimezone(UTC)
                for hour in self.hours
                for minute in self.minutes
                for second in self.seconds
            )
            found = min((time for time in candidates if time > after_utc), default=None)
            if found is not None:
                return found.astimezone(zone)
            day += timedelta(days=1)

    def _next_every_hour(self, after: datetime) -> datetime:
        zone = after.tzinfo
        # start of the current minute; zone offsets are whole minutes, so this is safe in UTC
        minute = after.astimezone(UTC).replace(second=0, microsecond=0)
        after_utc = after.astimezone(UTC)
        while True:
            if minute.astimezone(zone).minute in self.minutes:
                for second in self.seconds:
                    if (time := minute.replace(second=second)) > after_utc:
                        return time.astimezone(zone)
            minute += timedelta(minutes=1)
