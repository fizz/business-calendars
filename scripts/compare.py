"""Compare two calendar files and print the added and removed dates as Markdown.

Used for release notes (old vs new) and for cross-checking a calendar from one
source against another, such as holidaydb against python-holidays.

Usage: python scripts/compare.py OLD.json NEW.json [--label US]
Exit 0 when the files agree, 1 when they differ.
"""

import argparse
import json
import sys
from pathlib import Path


def read(path):
    p = Path(path)
    content = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    if isinstance(content, list):
        content = {"holidays": content}
    dates = {h["date"]: h["name"] for h in content["holidays"]}
    dates.update({w["date"]: w["name"] for w in content.get("workdays", [])})
    return dates, content


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--label", default="")
    args = ap.parse_args(argv)

    (old, old_page), (new, new_page) = read(args.old), read(args.new)
    old_weekend, new_weekend = old_page.get("weekend"), new_page.get("weekend")
    old_years, new_years = old_page.get("years"), new_page.get("years")
    earlier = [one for one in new_page.get("earlier_weekends", []) if one not in old_page.get("earlier_weekends", [])]
    confirmed = sorted((set(old_page.get("unconfirmed", [])) - set(new_page.get("unconfirmed", []))) & set(new_years or []))
    rolled = bool(old_years and new_years and old_years != new_years)
    if rolled:  # every date of a new year is new, so say it once
        shared = {str(year) for year in set(old_years) & set(new_years)}
        old = {day: name for day, name in old.items() if day[:4] in shared}
        new = {day: name for day, name in new.items() if day[:4] in shared}
    moved = bool(old_weekend and new_weekend and old_weekend != new_weekend)
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    renamed = sorted(d for d in set(old) & set(new) if old[d] != new[d])
    if not (added or removed or renamed or moved or rolled or earlier or confirmed):
        return 0

    prefix = f"{args.label}: " if args.label else ""
    if rolled:
        print(f"- {prefix}now covers {', '.join(map(str, new_years))}")
    if moved:
        print(f"- {prefix}weekend is now {', '.join(new_weekend)}, was {', '.join(old_weekend)}")
    for one in earlier:
        print(f"- {prefix}weekend was {', '.join(one['days'])} until {one['until']}")
    for year in confirmed:
        print(f"- {prefix}{year} is confirmed")
    for d in added:
        print(f"- {prefix}added {d} {new[d]}")
    for d in removed:
        print(f"- {prefix}removed {d} {old[d]}")
    for d in renamed:
        print(f"- {prefix}renamed {d} {old[d]} → {new[d]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
