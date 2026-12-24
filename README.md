# business-calendars

Is tomorrow a business day? In Cairo, a Friday isn't, and a Sunday is. Most code says `weekday < 5` and gets both wrong.

`business-calendars` knows the weekend, the holidays and the make-up workdays of 250 countries and territories. No country is the default: you say whose days you mean.

```console
$ uvx business-calendars --when 2026-11-06 eg
2026-11-06 Friday
$ uvx business-calendars --when 2026-11-08 eg
2026-11-08 business day
```

Exit code 0 is a business day, 1 is any other day, and 2 is bad input, so a script can use it:

```sh
uvx business-calendars --tz Africa/Cairo eg && ./send-the-report
```

## More than one country

A day counts only when everyone is at work. A team in the US and Egypt shares Monday to Thursday:

```console
$ uvx business-calendars --when 2026-11-08 us eg
2026-11-08 us: Sunday
```

## More than one week in a country

A country's weekend is not everyone's weekend. Palestine rests on Friday and Saturday, and Christian shops there close on Sunday. Put your own days off after the country, and keep its holidays:

```console
$ uvx business-calendars --when 2026-11-08 ps:sun
2026-11-08 Sunday
$ uvx business-calendars --when 2026-11-08 ps
2026-11-08 business day
```

`ps:fri,sun` works too.

## Weekend days that are workdays

China moves some workdays to a weekend to make a holiday longer. So do Hungary, Vietnam and others. Those days count as business days:

```console
$ uvx business-calendars --when 2026-01-04 cn
2026-01-04 business day
```

## Count and list

```console
$ uvx business-calendars --count 2026-11 us
19
$ uvx business-calendars --list | grep Palestine
ps  Palestine                                     Friday, Saturday
```

## Python

```python
import datetime
from business_calendars import load, is_business_day, next_business_day

team = load("us", "eg")
is_business_day(datetime.date(2026, 11, 8), team)   # (False, 'us: Sunday')
next_business_day(datetime.date(2026, 11, 5), team)  # datetime.date(2026, 11, 9)
```

It uses only the standard library.

## GitHub Actions

Run a job only on the evening before a business day:

```yaml
on:
  schedule:
    - cron: '7 1 * * *'   # 01:07 UTC

jobs:
  ask:
    runs-on: ubuntu-latest
    steps:
      - id: day
        uses: fizz/business-calendars@<commit SHA> # vX.Y.Z
        with:
          calendars: us in
          when: tomorrow
          tz: America/Chicago

      - if: steps.day.outputs.business == 'true'
        run: echo "Tomorrow, ${{ steps.day.outputs.date }}, is a business day."
```

Outputs: `business` (`true` or `false`), `date`, and `reason`.

Pin a commit SHA, not a tag. Dependabot's `github-actions` updater moves the pin when a release changes a calendar, so a new holiday comes to your repo as a pull request that you review.

## Your own calendar

```json
{
  "weekend": ["Friday"],
  "holidays": [{ "date": "2026-11-09", "name": "Moving day" }],
  "workdays": [{ "date": "2026-11-13", "name": "Inventory" }]
}
```

Pass the path in place of a country: `business-calendars office.json`. A file must say its weekend, because there is no weekend that everyone shares.

Terraform reads the same files:

```hcl
locals {
  holidays = [for h in jsondecode(file("${path.module}/us.json")).holidays : h.date]
}
```

## Where the days come from

The holidays come from [python-holidays](https://github.com/vacanza/holidays) (MIT), observed dates included, in each country's own language. Some dates follow the moon, so python-holidays estimates them and the real day can move.

python-holidays sets a weekend for 30 countries and assumes Saturday and Sunday for the other 220. That is wrong for Palestine and Libya, which rest on Friday and Saturday, so this package corrects both.

Unicode keeps its own list of weekends, and it doesn't agree everywhere. It has Sunday only for India and Uganda, and Thursday and Friday for Afghanistan. Where they differ, I kept python-holidays, except for Libya. If your country's weekend is wrong here, open an issue.

Each calendar has last year, this year and next year. A date outside those years is an error, not a business day.

Countries add holidays in the middle of a year: Juneteenth was signed on 2021-06-17 and observed the next day. So the `Refresh` workflow rebuilds the calendars every day. When a date changes, it commits the calendars, tags the next patch version and publishes a release that lists the changed dates.

### holidaydb

[holidaydb](https://holidaydb.com) updates its data every day. Its terms give each account a non-transferable license, so this repo does not publish holidaydb data. With an API key, you can build your own file and compare it:

```sh
HOLIDAYDB_API_KEY=... uv run scripts/holidaydb.py us-holidaydb.json --country US
python scripts/compare.py us-holidaydb.json src/business_calendars/calendars/us.json --label US
business-calendars us-holidaydb.json:sat,sun
```

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT.
