"""Read the periods that were typed into the text of an old event ("Name bis 07.03", "vom 01.01-07.01")."""

import re
from datetime import date

_NAME_UNTIL = re.compile(r"^(?P<name>.*\S)\s+bis\s+(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.?$")
_DETAIL_UNTIL = re.compile(r"^bis\s+(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.?$")
_DETAIL_RANGE = re.compile(
    r"^vom\s+(?P<day1>\d{1,2})\.(?P<month1>\d{1,2})\.?\s*-\s*(?P<day2>\d{1,2})\.(?P<month2>\d{1,2})\.?$"
)


def _next_occurrence(start, day, month):
    """Return the first day with this day and month that is not before start."""
    end = date(start.year, month, day)
    return end if end >= start else date(start.year + 1, month, day)


def read_period(name, detail, start):
    """Return ``(name, detail, first_day, last_day)`` of an event typed the old way.

    The period leaves the text: ``last_day`` is None when the event has one day only. A text without a
    period comes back unchanged.
    """
    detail = (detail or "").strip()
    try:
        found = _NAME_UNTIL.match(name.strip())
        if found:
            end = _next_occurrence(start, int(found["day"]), int(found["month"]))
            return found["name"], detail, start, end
        found = _DETAIL_RANGE.match(detail)
        if found:
            begin = date(start.year, int(found["month1"]), int(found["day1"]))
            end = _next_occurrence(begin, int(found["day2"]), int(found["month2"]))
            # the entry stays in its month, so a period that begins in another month keeps the day of the entry
            if begin.month != start.month:
                begin = start
            return name, "", begin, end
        found = _DETAIL_UNTIL.match(detail)
        if found:
            end = _next_occurrence(start, int(found["day"]), int(found["month"]))
            return name, "", start, end
    except ValueError:  # a day that does not exist, such as 31.06.
        pass
    return name, detail, start, None
