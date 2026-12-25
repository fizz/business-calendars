# /// script
# requires-python = ">=3.11"
# dependencies = ["holidays"]
# ///
"""Build one calendar for each country from python-holidays (MIT), observed dates included.

The holidays dependency is left unpinned on purpose: this script exists to pick up
the newest data, including holidays a country adds in the middle of a year.

Usage: uv run scripts/build.py [--out DIR] [--years 2025 2026 2027] [PS EG ...]
Countries default to all of them. Years default to last year, this year and next.
Prints one line per file that changed.
"""

import argparse
import datetime as dt
import inspect
import json
import re
import sys
from importlib.metadata import version
from pathlib import Path

import holidays
from holidays.registry import COUNTRIES

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CALENDARS = Path(__file__).parent.parent / "src" / "business_calendars" / "calendars"

# python-holidays falls back to Saturday and Sunday when nobody told it a country's
# weekend. These are the ones it gets wrong, each with its source. A weekend that
# changed has one entry for each period: the last day of the period, and the weekend.
NOW = dt.date.max
WEEKENDS = {
    "LY": [(NOW, {4, 5})],  # Unicode CLDR 49, weekData.json
    "PS": [(NOW, {4, 5})],  # the maintainer
    # https://www.trade.gov/country-commercial-guides/somalia-business-travel and https://moi.gov.so/contact.php
    "SO": [(NOW, {4, 5})],
    # Regolamento del Personale della Curia Romana (2025), article 49:
    # https://www.vatican.va/content/leo-xiv/it/motu_proprio/documents/20251123-regolamento-personale-curia-romana.html
    "VA": [(NOW, {6})],
    # https://kathmandupost.com/national/2026/04/05/government-announces-two-day-weekend-amid-fuel-crisis
    "NP": [(dt.date(2026, 4, 5), {5}), (NOW, {5, 6})],
}
# Governments that stopped moving workdays to a weekend, with the source.
STOPPED_MOVING = {"TW"}  # a law of 2025: https://www.taipeitimes.com/News/taiwan/archives/2026/05/22/2003857776
NAMES = {"CI": "Côte d'Ivoire", "CW": "Curaçao", "RE": "Réunion", "BL": "Saint Barthélemy", "AX": "Åland Islands",
         "HM": "Heard Island and McDonald Islands", "SH": "Saint Helena, Ascension and Tristan da Cunha",
         "BQ": "Bonaire, Sint Eustatius and Saba"}


def country_name(code):
    if code in NAMES:
        return NAMES[code]
    kind = next(entry[0] for entry in COUNTRIES.values() if entry[1] == code)
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", kind)
    return re.sub(r"\b(And|Of|The)\b", lambda word: word[0].lower(), words)


def weekends(code, years):
    """(last day, weekend) for each period, oldest first. The last one is the weekend now."""
    if code in WEEKENDS:
        return [(until, week) for until, week in WEEKENDS[code] if until.year >= years[0]]
    return upstream_weekends(code, years)


def upstream_weekends(code, years):
    """The same periods, as python-holidays has them."""
    found, periods = holidays.country_holidays(code), []
    day = dt.date(years[0], 1, 1)
    while day.year <= years[-1]:
        week = found._get_weekend(day)
        if periods and periods[-1][1] == week:
            periods.pop()
        periods.append((day, week))
        day += dt.timedelta(days=1)
    return periods


def unconfirmed(code, years):
    """Years that still need a government notice.

    Some governments move workdays to a weekend, and announce it one year at a time.
    python-holidays keeps each notice in a "special" table under its year. A year is
    unconfirmed when it has no entry and one of the two years before it moved workdays.
    """
    if code in STOPPED_MOVING:
        return []
    module = sys.modules[type(holidays.country_holidays(code)).__mro__[1].__module__]
    noticed = set()
    for _, kind in inspect.getmembers(module, inspect.isclass):
        for name, table in vars(kind).items():
            if name.startswith("special_") and isinstance(table, dict):
                noticed.update(table)
    moved = {day.year for day in holidays.country_holidays(code, years=range(years[0] - 2, years[-1] + 1)).weekend_workdays}
    return [year for year in years if year not in (noticed | moved) and moved & {year - 1, year - 2}]


def languages(code):
    """The country's own language and the English to use: its own English when it has one."""
    found = holidays.country_holidays(code)
    own = found.default_language
    if own is None or own.startswith("en"):
        return own, own
    return own, next(name for name in found.supported_languages if name.startswith("en"))


def build(code, years):
    # Without an explicit language, python-holidays follows the machine's LANG, so
    # two machines build different names for the same dates.
    own, english = languages(code)
    days, english_days, workdays = {}, {}, set()
    for year in years:
        found = holidays.country_holidays(code, years=year, observed=True, language=own)
        days.update({day.isoformat(): name for day, name in found.items() if day.year == year})
        workdays.update(day for day in found.weekend_workdays if day.year == year)
        found = holidays.country_holidays(code, years=year, observed=True, language=english)
        english_days.update({day.isoformat(): name for day, name in found.items() if day.year == year})
    if days.keys() != english_days.keys():
        raise ValueError(f"{code}: python-holidays has other dates in {english} than in {own}")
    *earlier, (_, weekend) = weekends(code, years)
    return {
        "country": country_name(code),
        "weekend": [WEEKDAYS[n] for n in sorted(weekend)],
        "earlier_weekends": [{"until": until.isoformat(), "days": [WEEKDAYS[n] for n in sorted(week)]} for until, week in earlier],
        "years": list(years),
        "unconfirmed": unconfirmed(code, years),
        "workdays": [{"date": day.isoformat(), "name": "make-up workday"} for day in sorted(workdays)],
        "holidays": [{"date": day, "name": english_days[day]} | ({"local_name": days[day]} if days[day] != english_days[day] else {})
                     for day in sorted(days)],
    }


def default_years():
    """Last year, this year and next, in UTC, so every machine builds the same years."""
    this_year = dt.datetime.now(dt.timezone.utc).year
    return [this_year - 1, this_year, this_year + 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("countries", nargs="*", help="ISO 3166-1 alpha-2 codes (default: every country)")
    ap.add_argument("--out", type=Path, default=CALENDARS)
    ap.add_argument("--years", nargs="*", type=int)
    args = ap.parse_args()

    years = args.years or default_years()
    args.out.mkdir(parents=True, exist_ok=True)
    for code in args.countries or holidays.list_supported_countries(include_aliases=False):
        page = args.out / f"{code.lower()}.json"
        text = json.dumps(build(code.upper(), years), indent=1, ensure_ascii=False) + "\n"
        if not page.exists() or page.read_text(encoding="utf-8") != text:
            page.write_text(text, encoding="utf-8")
            print(f"{page.name} changed (python-holidays {version('holidays')}, years {years})")


if __name__ == "__main__":
    main()
