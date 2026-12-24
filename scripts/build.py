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
import json
import re
from importlib.metadata import version
from pathlib import Path

import holidays
from holidays.registry import COUNTRIES

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CALENDARS = Path(__file__).parent.parent / "src" / "business_calendars" / "calendars"

# python-holidays falls back to Saturday and Sunday when nobody told it a country's
# weekend. These are the ones it gets wrong, each with its source.
WEEKENDS = {
    "LY": {4, 5},  # Unicode CLDR 49, weekData.json
    "PS": {4, 5},  # the maintainer
}
NAMES = {"CI": "Côte d'Ivoire", "CW": "Curaçao", "RE": "Réunion", "BL": "Saint Barthélemy", "AX": "Åland Islands",
         "HM": "Heard Island and McDonald Islands", "SH": "Saint Helena, Ascension and Tristan da Cunha",
         "BQ": "Bonaire, Sint Eustatius and Saba"}


def country_name(code):
    if code in NAMES:
        return NAMES[code]
    kind = next(entry[0] for entry in COUNTRIES.values() if entry[1] == code)
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", kind)
    return re.sub(r"\b(And|Of|The)\b", lambda word: word[0].lower(), words)


def build(code, years):
    # Name holidays in the country's own default language. Without an explicit
    # language, python-holidays follows the machine's LANG, so two machines build
    # different names for the same dates.
    language = holidays.country_holidays(code).default_language
    days, workdays, weekends = {}, set(), set()
    for year in years:
        found = holidays.country_holidays(code, years=year, observed=True, language=language)
        days.update({day.isoformat(): name for day, name in found.items() if day.year == year})
        workdays.update(day for day in found.weekend_workdays if day.year == year)
        weekends.add(frozenset(WEEKENDS.get(code, found.weekend)))
    if len(weekends) != 1:
        raise SystemExit(f"{code}: the weekend changes between {years[0]} and {years[-1]}, and one file holds one weekend")
    (weekend,) = weekends
    return {
        "country": country_name(code),
        "weekend": [WEEKDAYS[n] for n in sorted(weekend)],
        "years": list(years),
        "workdays": [{"date": day.isoformat(), "name": "make-up workday"} for day in sorted(workdays)],
        "holidays": [{"date": day, "name": days[day]} for day in sorted(days)],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("countries", nargs="*", help="ISO 3166-1 alpha-2 codes (default: every country)")
    ap.add_argument("--out", type=Path, default=CALENDARS)
    ap.add_argument("--years", nargs="*", type=int)
    args = ap.parse_args()

    this_year = dt.date.today().year
    years = args.years or [this_year - 1, this_year, this_year + 1]
    args.out.mkdir(parents=True, exist_ok=True)
    for code in args.countries or holidays.list_supported_countries(include_aliases=False):
        page = args.out / f"{code.lower()}.json"
        text = json.dumps(build(code.upper(), years), indent=1, ensure_ascii=False) + "\n"
        if not page.exists() or page.read_text(encoding="utf-8") != text:
            page.write_text(text, encoding="utf-8")
            print(f"{page.name} changed (python-holidays {version('holidays')}, years {years})")


if __name__ == "__main__":
    main()
