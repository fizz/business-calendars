"""Say whether a day is a business day, for people, shell scripts and CI.

  business-calendars eg us                 is tomorrow a workday in Egypt and the US?
  business-calendars --when 2026-12-25 ps:sun   a shop in Palestine that closes on Sunday
  business-calendars --count 2026-11 in    business days in a month
  business-calendars --list                every country and its weekend

Prints the date and the reason. Exit 0 for a business day, 1 for any other day,
2 on bad input. With --count and --list, exit 0.
"""

import argparse
import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo

from .days import BUILT_IN, business_days_in_month, countries, is_business_day, load


def print_countries():
    for code in countries():
        content = json.loads((BUILT_IN / f"{code}.json").read_text(encoding="utf-8"))
        print(f"{code}  {content['country']:<44}  {', '.join(content['weekend'])}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="business-calendars", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("calendars", nargs="*", metavar="COUNTRY", help="country codes or your own JSON files; add :sun or :fri,sat to replace the weekend")
    ap.add_argument("--tz", default="UTC", help="time zone that decides today and tomorrow (default UTC)")
    ap.add_argument("--when", default="tomorrow", help="tomorrow (default), today, or YYYY-MM-DD")
    ap.add_argument("--count", metavar="YYYY-MM", help="print the month's business-day count instead")
    ap.add_argument("--list", action="store_true", help="print every country and its weekend")
    args = ap.parse_args(argv)
    if args.list:
        print_countries()
        return 0
    if not args.calendars:
        ap.error("name at least one country, for example: business-calendars eg us")

    try:
        calendars = load(*args.calendars)
        if args.count:
            year, month = (int(part) for part in args.count.split("-"))
            print(business_days_in_month(year, month, calendars))
            return 0
        today = dt.datetime.now(ZoneInfo(args.tz)).date()
        day = {
            "today": today,
            "tomorrow": today + dt.timedelta(days=1),
        }.get(args.when) or dt.date.fromisoformat(args.when)
        works, reason = is_business_day(day, calendars)
    except (OSError, ValueError, KeyError) as e:
        print(f"business-calendars: {e}", file=sys.stderr)
        return 2

    print(f"{day.isoformat()} {reason}")
    return 0 if works else 1


if __name__ == "__main__":
    sys.exit(main())
