"""Say whether a day is a business day, for people, shell scripts and CI.

  business-calendars tomorrow eg           is tomorrow a workday in Egypt?
  business-calendars tomorrow morocco      a name works too; write saudi-arabia for two words
  business-calendars tomorrow any us in    is anyone at work tomorrow?
  business-calendars tomorrow all us in    is everyone at work tomorrow?
  business-calendars tomorrow any          who in the world is at work tomorrow?
  business-calendars 2026-12-25 ps:sun     a shop in Palestine that closes on Sunday
  business-calendars count 2026-11 in      business days in a month
  business-calendars list                  every country and its weekend

Prints a line with the date and the reason for each country that decides the answer.
Exit 0 for a business day, 1 for any other day,
2 on bad input. With count and list, exit 0.
"""

import argparse
import datetime as dt
import json
import re
import sys
from zoneinfo import ZoneInfo

from .days import (
    BUILT_IN,
    WEEKDAYS,
    answers,
    business_days_in_month,
    countries,
    load,
)


def print_countries(today):
    for code in countries():
        content = json.loads((BUILT_IN / f"{code}.json").read_text(encoding="utf-8"))
        weekend = sorted(load(code)[0].weekend_on(today))
        print(f"{code}  {content['country']:<44}  {', '.join(WEEKDAYS[number] for number in weekend)}")


def warn_unconfirmed(calendars, year):
    if names := ", ".join(one.name for one in calendars if year in one.unconfirmed):
        print(f"business-calendars: {names}: {year} is unconfirmed, so make-up workdays can be missing", file=sys.stderr)


def day_named(when, today):
    """The day that the first word names."""
    if when in ("today", "tomorrow"):
        return today + dt.timedelta(days=when == "tomorrow")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
        return dt.date.fromisoformat(when)
    if when == "now" or re.match(r"(\d{4}-\d{2}-\d{2}[T ])?\d{1,2}:\d{2}", when):
        raise ValueError(f"{when!r} is a time, and times are not supported yet: ask about a day, such as today or 2026-12-25")
    raise ValueError("say the day first: today, tomorrow or a date such as 2026-12-25, for example: business-calendars tomorrow eg")


def people(words):
    """(any, all or None, the calendars) for the words after the day."""
    must_work = words[0] if words and words[0] in ("any", "all") else None
    places = words[1:] if must_work else words
    if stray := [word for word in places if word in ("any", "all")]:
        raise ValueError(f"{stray[0]!r} goes before the countries, one time, for example: business-calendars tomorrow {stray[0]} us in")
    return must_work, load(*(places or (countries() if must_work else ())))


def answer(words, today):
    """Print the answer to words and return the exit code."""
    first, *rest = words or [""]
    if first == "list":
        if rest:
            raise ValueError("list takes no other words")
        print_countries(today)
        return 0
    if first == "count":
        if not rest or not re.fullmatch(r"\d{4}-\d{2}", rest[0]):
            raise ValueError("say the month after count, for example: business-calendars count 2026-11 us")
        year, month = (int(part) for part in rest[0].split("-"))
        must_work, calendars = people(rest[1:])
        print(business_days_in_month(year, month, calendars, must_work))
        warn_unconfirmed(calendars, year)
        return 0
    day = day_named(first, today)
    must_work, calendars = people(rest)
    works, reasons = answers(day, calendars, must_work)
    for reason in reasons:
        print(f"{day.isoformat()} {reason}")
    # A holiday stays a holiday, so a missing make-up workday can't change that answer.
    warn_unconfirmed([one for one in calendars if day not in one.holidays], day.year)
    return 0 if works else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="business-calendars", description=__doc__, allow_abbrev=False,
                                 usage="business-calendars DAY [any|all] [COUNTRY ...] [--tz ZONE]",
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="*", metavar="DAY [any|all] COUNTRY",
                    help="the day is today, tomorrow or YYYY-MM-DD; a country is a code, a name or your own JSON file; add :sun or :fri,sat to replace its weekend; any or all with no country asks every country")
    ap.add_argument("--tz", default="UTC", metavar="ZONE", help="time zone that decides today and tomorrow (default UTC)")
    args = ap.parse_intermixed_args(argv)
    try:
        return answer(args.words, dt.datetime.now(ZoneInfo(args.tz)).date())
    except (OSError, ValueError, KeyError) as e:
        for line in str(e).splitlines():
            print(f"business-calendars: {line}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
