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
    earlier_weekends: tuple = ()  # (last date, weekday numbers), oldest first
    unconfirmed: frozenset = frozenset()  # years whose make-up workdays are not known yet

    def weekend_on(self, day):
        """The weekday numbers of the weekend that applied on day."""
        return next((week for until, week in self.earlier_weekends if day <= until), self.weekend)

    def day_off(self, day):
        """Why nobody works on day, or None when it is a workday."""
        if self.years and day.year not in self.years:
            raise ValueError(f"{self.name} has no holidays for {day.year}, only for {min(self.years)} to {max(self.years)}")
        if day in self.holidays:
            return self.holidays[day]
        if day.weekday() in self.weekend_on(day) and day not in self.workdays:
            return f"weekend ({WEEKDAYS[day.weekday()]})"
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
    return {dt.date.fromisoformat(entry["date"]): _name(entry, unnamed) for entry in entries}


def _name(entry, unnamed):
    name, own = entry.get("name", unnamed), entry.get("local_name")
    return f"{name} ({own})" if own else name


def _load_one(spec):
    place, days_off = str(spec), ""
    if own_week := re.fullmatch(r"(.+):([A-Za-z,]+)", place):
        place, days_off = own_week.groups()
    page = BUILT_IN / f"{place.lower()}.json"
    if not (place.isalpha() and page.exists()):
        page = Path(place)
        if not page.is_file():
            raise ValueError(f"no country code or calendar file named {place!r}: business-calendars --list prints the codes")
    content = json.loads(page.read_text(encoding="utf-8"))
    if isinstance(content, list):
        content = {"holidays": content}
    weekend = days_off.split(",") if days_off else content.get("weekend")
    earlier = [] if days_off else content.get("earlier_weekends", [])
    if weekend is None:
        raise ValueError(f"{place} does not say its weekend: add it to the file, or write {place}:sat,sun")
    return Calendar(
        name=page.stem,
        weekend=_weekend(weekend),
        holidays=_dates(content.get("holidays", []), "holiday"),
        workdays=_dates(content.get("workdays", []), "workday"),
        years=frozenset(content.get("years", [])),
        earlier_weekends=tuple(sorted((dt.date.fromisoformat(one["until"]), _weekend(one["days"])) for one in earlier)),
        unconfirmed=frozenset(content.get("unconfirmed", [])),
    )


def load(*specs):
    """One Calendar for each country code or file. "ps:sun" replaces the weekend of "ps"."""
    if not specs:
        raise ValueError("name at least one country or calendar file")
    return [_load_one(spec) for spec in specs]


def is_business_day(day, calendars, who=None):
    """Return (is_business_day, reason).

    With several calendars, who is "all" when everyone must work for the day to
    count, or "any" when one of them is enough. There is no default: "all" shuts
    things down while somebody works, and "any" books a meeting on a holiday.
    """
    if not calendars:
        raise ValueError("name at least one country or calendar file")
    if who not in ("any", "all") and (who or len(calendars) > 1):
        raise ValueError("with several calendars, say any or all: does one of them at work make it a business day, or must all of them work?")
    off = [(one.name, one.day_off(day)) for one in calendars]
    works = [name for name, reason in off if not reason]
    off = [(name, reason) for name, reason in off if reason]
    if not off:
        return True, "business day"
    if works and who == "any":
        return True, f"business day ({', '.join(works)})"
    if len(calendars) == 1:
        return False, off[0][1]
    return False, "; ".join(f"{name}: {reason}" for name, reason in off)


def next_business_day(day, calendars, who=None):
    """The first business day after day."""
    for _ in range(366):
        day += dt.timedelta(days=1)
        if is_business_day(day, calendars, who)[0]:
            return day
    raise ValueError("no business day in the next 366 days")


def business_days_in_month(year, month, calendars, who=None):
    """How many days of the month are business days."""
    last = _cal.monthrange(year, month)[1]
    return sum(is_business_day(dt.date(year, month, d), calendars, who)[0] for d in range(1, last + 1))
