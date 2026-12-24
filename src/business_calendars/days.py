"""Load calendars and answer business-day questions. Standard library only."""

import calendar as _cal
import datetime as dt
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

BUILT_IN = Path(__file__).parent / "calendars"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass(frozen=True)
class Calendar:
    """The days that one country, or one shop, does not work."""

    name: str
    weekend: frozenset  # weekday numbers, Monday is 0
    holidays: dict = field(default_factory=dict)  # date -> name
    workdays: dict = field(default_factory=dict)  # weekend dates that are worked, date -> name
    years: frozenset = frozenset()  # empty when the file does not say

    def day_off(self, day):
        """Why nobody works on day, or None when it is a workday."""
        if self.years and day.year not in self.years:
            raise ValueError(f"{self.name} has no holidays for {day.year}, only for {min(self.years)} to {max(self.years)}")
        if day in self.holidays:
            return self.holidays[day]
        if day.weekday() in self.weekend and day not in self.workdays:
            return WEEKDAYS[day.weekday()]
        return None


def countries():
    """The code of every built-in calendar."""
    return sorted(page.stem for page in BUILT_IN.glob("*.json"))


def _weekend(names):
    """Weekday numbers for names such as "sun" or "Friday"."""
    numbers = set()
    for name in names:
        found = [n for n, day in enumerate(WEEKDAYS) if len(name) >= 3 and day.lower().startswith(name.lower())]
        if not found:
            raise ValueError(f"{name!r} is not a weekday")
        numbers.add(found[0])
    return frozenset(numbers)


def _dates(entries, unnamed):
    return {dt.date.fromisoformat(entry["date"]): entry.get("name", unnamed) for entry in entries}


def _load_one(spec):
    place, days_off = str(spec), ""
    if own_week := re.fullmatch(r"(.+):([A-Za-z,]+)", place):
        place, days_off = own_week.groups()
    page = BUILT_IN / f"{place.lower()}.json"
    if not (place.isalpha() and page.exists()):
        page = Path(place)
        if not page.is_file():
            raise ValueError(f"no country code or calendar file named {place!r}")
    content = json.loads(page.read_text(encoding="utf-8"))
    if isinstance(content, list):
        content = {"holidays": content}
    weekend = days_off.split(",") if days_off else content.get("weekend")
    if weekend is None:
        raise ValueError(f"{place} does not say its weekend: add it to the file, or write {place}:sat,sun")
    return Calendar(
        name=page.stem,
        weekend=_weekend(weekend),
        holidays=_dates(content.get("holidays", []), "holiday"),
        workdays=_dates(content.get("workdays", []), "workday"),
        years=frozenset(content.get("years", [])),
    )


def load(*specs):
    """One Calendar for each country code or file. "ps:sun" replaces the weekend of "ps"."""
    if not specs:
        raise ValueError("name at least one country or calendar file")
    return [_load_one(spec) for spec in specs]


def is_business_day(day, calendars):
    """Return (is_business_day, reason). Everyone must work for the day to count."""
    off = [(one.name, one.day_off(day)) for one in calendars]
    off = [(name, reason) for name, reason in off if reason]
    if not off:
        return True, "business day"
    if len(calendars) == 1:
        return False, off[0][1]
    return False, "; ".join(f"{name}: {reason}" for name, reason in off)


def next_business_day(day, calendars):
    """The first business day after day."""
    for _ in range(366):
        day += dt.timedelta(days=1)
        if is_business_day(day, calendars)[0]:
            return day
    raise ValueError("no business day in the next 366 days")


def business_days_in_month(year, month, calendars):
    """How many days of the month everyone works."""
    last = _cal.monthrange(year, month)[1]
    return sum(is_business_day(dt.date(year, month, d), calendars)[0] for d in range(1, last + 1))
