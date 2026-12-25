"""Say whether a day is a business day, for people, shell scripts and CI.

  business-calendars eg                    is tomorrow a workday in Egypt?
  business-calendars morocco               a name works too; write saudi-arabia for two words
  business-calendars --any us in           is anyone at work tomorrow?
  business-calendars --all us in           is everyone at work tomorrow?
  business-calendars --when 2026-12-25 ps:sun   a shop in Palestine that closes on Sunday
  business-calendars --count 2026-11 in    business days in a month
  business-calendars --list                every country and its weekend

Prints a line with the date and the reason for each country that decides the answer.
Exit 0 for a business day, 1 for any other day,
2 on bad input. With --count and --list, exit 0.
"""

import argparse
import datetime as dt
import json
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
    for one in calendars:
        if year in one.unconfirmed:
            print(f"business-calendars: {one.name}: {year} is unconfirmed, so make-up workdays can be missing", file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="business-calendars", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("calendars", nargs="*", metavar="COUNTRY", help="country codes, country names or your own JSON files; add :sun or :fri,sat to replace the weekend")
    who = ap.add_mutually_exclusive_group()
    who.add_argument("--any", dest="who", action="store_const", const="any", help="a business day when at least one of the calendars works")
    who.add_argument("--all", dest="who", action="store_const", const="all", help="a business day only when all of the calendars work")
    ap.add_argument("--tz", default="UTC", help="time zone that decides today and tomorrow (default UTC)")
    ap.add_argument("--when", default="tomorrow", help="tomorrow (default), today, or YYYY-MM-DD")
    ap.add_argument("--count", metavar="YYYY-MM", help="print the month's business-day count instead")
    ap.add_argument("--list", action="store_true", help="print every country and its weekend")
    args = ap.parse_args(argv)
    if args.list:
        print_countries(dt.datetime.now(ZoneInfo(args.tz)).date())
        return 0
    if not args.calendars:
        ap.error("name at least one country, for example: business-calendars eg")

    try:
        calendars = load(*args.calendars)
        if args.count:
            year, month = (int(part) for part in args.count.split("-"))
            print(business_days_in_month(year, month, calendars, args.who))
            warn_unconfirmed(calendars, year)
            return 0
        today = dt.datetime.now(ZoneInfo(args.tz)).date()
        day = {
            "today": today,
            "tomorrow": today + dt.timedelta(days=1),
        }.get(args.when) or dt.date.fromisoformat(args.when)
        works, reasons = answers(day, calendars, args.who)
    except (OSError, ValueError, KeyError) as e:
        for line in str(e).splitlines():
            print(f"business-calendars: {line}", file=sys.stderr)
        return 2

    for reason in reasons:
        print(f"{day.isoformat()} {reason}")
    warn_unconfirmed(calendars, day.year)
    return 0 if works else 1


if __name__ == "__main__":
    sys.exit(main())
