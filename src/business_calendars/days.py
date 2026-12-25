"""Load calendars and answer business-day questions. Standard library only."""

import calendar as _cal
import datetime as dt
import difflib
import functools
import json
import re
import unicodedata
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
    country: str = ""  # empty when your own file does not say

    @property
    def label(self):
        """The code with its country, so that "ag" can't pass for Algeria."""
        return f"{self.name} ({self.country})" if self.country else self.name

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


def _letters(words):
    """Only the letters, without accents or case: "Côte d'Ivoire" is "cotedivoire"."""
    return "".join(letter for letter in unicodedata.normalize("NFKD", words).casefold() if letter.isalpha())


@functools.cache
def _country_names():
    """The name of every built-in calendar, by code, in the order of the names."""
    names = {code: json.loads((BUILT_IN / f"{code}.json").read_text(encoding="utf-8"))["country"] for code in countries()}
    return dict(sorted(names.items(), key=lambda pair: _letters(pair[1])))


def _suggestions(typed):
    """Codes of the countries that typed can mean: by initials, by the start of a word, or misspelled."""
    typed, names = _letters(typed), _country_names()
    if not typed:
        return []
    words = {code: [_letters(word) for word in re.split(r"[\s,]+", name)] for code, name in names.items()}
    initials = [code for code, parts in words.items()
                if len(parts) > 1 and typed == "".join(part[0] for part in parts if part not in ("and", "of", "the"))]
    starts = [code for code, name in names.items()
              if _letters(name).startswith(typed) or any(part.startswith(typed) for part in words[code])]
    if found := list(dict.fromkeys(initials + starts)):
        return found if len(found) <= 6 else []
    close = difflib.get_close_matches(typed, [_letters(name) for name in names.values()], n=3, cutoff=0.8)
    return [code for code, name in names.items() if _letters(name) in close]


def _unknown(places):
    lines = []
    for place in places:
        found = [f"{code} ({_country_names()[code]})" for code in _suggestions(place)]
        guess = f": did you mean {' or '.join(filter(None, [', '.join(found[:-1]), found[-1]]))}?" if found else ""
        lines.append(f"no country or calendar file named {place!r}{guess}")
    return "\n".join([*lines, "run business-calendars list for every country and its code"])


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


def _find(spec):
    """(place, its days off, its file) for "ps", "palestine:sun" or "office.json". The file is None when there is none."""
    place, days_off = str(spec), ""
    if own_week := re.fullmatch(r"(.+):([A-Za-z,]+)", place):
        place, days_off = own_week.groups()
    if place.isalpha() and (page := BUILT_IN / f"{place.lower()}.json").exists():
        return place, days_off, page
    if Path(place).is_file():
        return place, days_off, Path(place)
    code = next((code for code, name in _country_names().items() if _letters(name) == _letters(place)), None)
    return place, days_off, code and BUILT_IN / f"{code}.json"


def _load_one(place, days_off, page):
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
        country=content.get("country", ""),
    )


def load(*specs):
    """One Calendar for each country code, country name or file. "ps:sun" replaces the weekend of "ps"."""
    if not specs:
        raise ValueError("name at least one country or calendar file")
    found = [_find(spec) for spec in specs]
    if unknown := [place for place, _, page in found if page is None]:
        raise ValueError(_unknown(dict.fromkeys(unknown)))
    return [_load_one(*one) for one in found]


def answers(day, calendars, must_work=None):
    """Like is_business_day, with a list: one reason for each country that decides the answer."""
    if not calendars:
        raise ValueError("name at least one country or calendar file")
    if must_work not in ("any", "all") and (must_work or len(calendars) > 1):
        raise ValueError("with several calendars, say any or all: does one of them at work make it a business day, or must all of them work?")
    found = [(one.label, one.day_off(day)) for one in calendars]
    off = [f"{label}: {reason}" for label, reason in found if reason]
    works = [f"{label}: business day" for label, reason in found if not reason]
    if not off or (works and must_work == "any"):
        return True, works
    return False, off


def is_business_day(day, calendars, must_work=None):
    """Return (is_business_day, reason).

    With several calendars, must_work is "all" when everyone must work for the day to
    count, or "any" when one of them is enough. There is no default: "all" shuts
    things down while somebody works, and "any" books a meeting on a holiday.
    """
    works, reasons = answers(day, calendars, must_work)
    return works, "; ".join(reasons)


def next_business_day(day, calendars, must_work=None):
    """The first business day after day."""
    for _ in range(366):
        day += dt.timedelta(days=1)
        if is_business_day(day, calendars, must_work)[0]:
            return day
    raise ValueError("no business day in the next 366 days")


def business_days_in_month(year, month, calendars, must_work=None):
    """How many days of the month are business days."""
    last = _cal.monthrange(year, month)[1]
    return sum(is_business_day(dt.date(year, month, d), calendars, must_work)[0] for d in range(1, last + 1))
