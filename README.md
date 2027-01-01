# business-calendars

Is tomorrow a business day? In Cairo, a Friday isn't, and a Sunday is. Most code says `weekday < 5` and gets both wrong.

`business-calendars` knows the weekend, the holidays and the make-up workdays of 250 countries and territories. You say the day, and then whose day it is.

```console
$ uvx business-calendars 2026-11-06 eg
2026-11-06 eg (Egypt): weekend (Friday)
$ uvx business-calendars 2026-11-08 eg
2026-11-08 eg (Egypt): business day
```

The day is `today`, `tomorrow` or a date. `today` and `tomorrow` go by UTC, unless you add `--tz`. Without a day or a country, you get an error that says what to type.

Exit code 0 is a business day, 1 is any other day, and 2 is bad input, so a script can use it:

```sh
uvx business-calendars tomorrow eg --tz Africa/Cairo && ./send-the-report
```

## More than one country

Is anyone at work, or is everyone? On Thanksgiving, a team in the US and India gets two answers:

```console
$ uvx business-calendars 2026-11-26 any us in
2026-11-26 in (India): business day
$ uvx business-calendars 2026-11-26 all us in
2026-11-26 us (United States): Thanksgiving Day
```

`any` lists who works, and `all` lists who is off. Use `any` before you shut something down, and `all` before you book a meeting. With more than one country you must pick one. A wrong guess turns off a server that somebody in India is using.

You don't have to name a country. `uvx business-calendars 2027-01-01 any` lists every country at work that day, and `all` lists every country that is off.

## Codes and names

The codes are ISO 3166-1, and some of them surprise you: `ag` is not Algeria, and `mo` is not Morocco. A name works too. For two words, write a hyphen between them:

```console
$ uvx business-calendars 2026-05-27 all algeria saudi-arabia ae
2026-05-27 dz (Algeria): Eid al-Adha (estimated) (عيد الأضحى (تقديري))
2026-05-27 sa (Saudi Arabia): Eid al-Adha Holiday (عطلة عيد الأضحى)
2026-05-27 ae (United Arab Emirates): Eid al-Adha (عيد الأضحى)
```

Each country gets its own line, with the name next to the code. So if you type `ag` for Algeria, the answer says Antigua and Barbuda.

A code that doesn't exist is an error, and the message lists the countries you could mean:

```console
$ uvx business-calendars tomorrow all jo ku uk
business-calendars: no country or calendar file named 'ku': did you mean kw (Kuwait)?
business-calendars: no country or calendar file named 'uk': did you mean gb (United Kingdom) or ua (Ukraine)?
business-calendars: run business-calendars list for every country and its code
```

## More than one week in a country

A country's weekend is not everyone's weekend. Palestine rests on Friday and Saturday, and Christian shops there close on Sunday. Put your own days off after the country, and keep its holidays:

```console
$ uvx business-calendars 2026-11-08 ps:sun
2026-11-08 ps (Palestine): weekend (Sunday)
$ uvx business-calendars 2026-11-08 ps
2026-11-08 ps (Palestine): business day
```

`ps:fri,sun` works too.

## Weekend days that are workdays

China moves some workdays to a weekend to make a holiday longer. So do Hungary, Vietnam and others. Those days count as business days:

```console
$ uvx business-calendars 2026-01-04 cn
2026-01-04 cn (China): business day
```

Governments announce these days one year at a time. China published 2027 in November 2026. Until a year is known, the answer comes with a warning:

```console
$ uvx business-calendars 2027-11-02 hu
2027-11-02 hu (Hungary): business day
business-calendars: hu: 2027 is unconfirmed, so make-up workdays can be missing
```

## Weekends that change

Nepal rested on Saturday only. In April 2026 a fuel shortage made its government add Sunday, so the same weekday has two answers in one year:

```console
$ uvx business-calendars 2026-03-29 np
2026-03-29 np (Nepal): business day
$ uvx business-calendars 2026-04-12 np
2026-04-12 np (Nepal): weekend (Sunday)
```

## Count and list

```console
$ uvx business-calendars count 2026-11 us
19
$ uvx business-calendars list | grep Palestine
ps  Palestine                                     Friday, Saturday
```

## Python

```python
import datetime
from business_calendars import load, is_business_day, next_business_day

team = load("us", "eg")
is_business_day(datetime.date(2026, 11, 8), team, "all")    # (False, 'us (United States): weekend (Sunday)')
is_business_day(datetime.date(2026, 11, 8), team, "any")    # (True, 'eg (Egypt): business day')
next_business_day(datetime.date(2026, 11, 5), team, "all")  # datetime.date(2026, 11, 9)
```

It uses only the standard library.

## GitHub Actions

Run a job only on the evening before a day when somebody works:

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
          when: tomorrow
          who: any us in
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

Pass the path in place of a country: `business-calendars tomorrow office.json`. A file must say its weekend, because there is no weekend that everyone shares.

If your weekend changed, add the old one and its last day: `"earlier_weekends": [{ "until": "2026-06-30", "days": ["Friday", "Saturday"] }]`.

Terraform reads the same files:

```hcl
locals {
  holidays = [for h in jsondecode(file("${path.module}/us.json")).holidays : h.date]
}
```

## Where the days come from

The holidays come from [python-holidays](https://github.com/vacanza/holidays) (MIT), observed dates included. Each name is in English, with the country's own name after it. Some dates follow the moon, so python-holidays estimates them and the real day can move.

python-holidays sets a weekend for 30 countries and assumes Saturday and Sunday for the other 220. That is wrong for Palestine, Libya and Somalia, which rest on Friday and Saturday, for the Vatican, which rests on Sunday only, and for Nepal before April 2026. This package corrects all five, and `scripts/build.py` has the source for each.

Unicode keeps its own list of weekends, and it doesn't agree everywhere. It has Sunday only for India and Uganda, and Thursday and Friday for Afghanistan. Where they differ, I kept python-holidays, except for Libya. If your country's weekend is wrong here, open an issue with a link to a source, such as a labor law or a government notice.

Each calendar has last year, this year and next year. A date outside those years is an error, not a business day.

Countries add holidays in the middle of a year: Juneteenth was signed on 2021-06-17 and observed the next day. So the `Refresh` workflow rebuilds the calendars every day. When a date changes, it runs the tests and opens a pull request that lists the changed dates. I read it, and the merge publishes the next patch version.

### holidaydb

[holidaydb](https://holidaydb.com) updates its data every day. Its terms give each account a non-transferable license, so this repo does not publish holidaydb data. With an API key, you can build your own file and compare it:

```sh
HOLIDAYDB_API_KEY=... uv run scripts/holidaydb.py us-holidaydb.json --country US
python scripts/compare.py us-holidaydb.json src/business_calendars/calendars/us.json --label US
business-calendars today us-holidaydb.json:sat,sun
```

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src uv run --no-project --with holidays python -m unittest tests.test_build -v
```

The second line needs [uv](https://docs.astral.sh/uv/). One of its tests fails on the day python-holidays gets one of those five weekends right, so that the correction can go.

## License

MIT.
