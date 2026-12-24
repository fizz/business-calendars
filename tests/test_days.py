import contextlib
import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from business_calendars import (
    business_days_in_month,
    countries,
    is_business_day,
    load,
    next_business_day,
)
from business_calendars.cli import main

D = dt.date


def run(*words):
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
        code = main(list(words))
    return code, printed.getvalue().strip()


class WeekendTest(unittest.TestCase):
    def test_each_country_has_its_own_weekend(self):
        friday, sunday = D(2026, 11, 6), D(2026, 11, 8)
        for code, friday_works, sunday_works in (("us", True, False), ("eg", False, True), ("ps", False, True),
                                                 ("ly", False, True), ("hk", True, False), ("bn", False, False)):
            with self.subTest(code):
                self.assertEqual(is_business_day(friday, load(code))[0], friday_works)
                self.assertEqual(is_business_day(sunday, load(code))[0], sunday_works)

    def test_saturday_is_a_workday_where_only_sunday_is_off(self):
        self.assertEqual(is_business_day(D(2026, 11, 7), load("hk")), (True, "business day"))

    def test_a_shop_can_keep_its_own_days_off(self):
        # A Christian shop in Palestine closes on Sunday and keeps the country's holidays.
        shop = load("ps:sun")
        self.assertEqual(is_business_day(D(2026, 11, 8), shop), (False, "Sunday"))
        self.assertTrue(is_business_day(D(2026, 11, 6), shop)[0])
        self.assertFalse(is_business_day(D(2026, 12, 25), shop)[0])

    def test_days_off_can_be_a_list(self):
        week = load("ps:fri,sun")
        self.assertEqual([is_business_day(D(2026, 11, day), week)[0] for day in (5, 6, 7, 8, 9)],
                         [True, False, True, False, True])

    def test_a_make_up_workday_beats_the_weekend(self):
        made_up = load("cn")[0].workdays
        self.assertTrue(made_up)
        for day in made_up:
            self.assertGreaterEqual(day.weekday(), 5)
            self.assertTrue(is_business_day(day, load("cn"))[0])


class SeveralCountriesTest(unittest.TestCase):
    def test_a_day_counts_only_when_everyone_works(self):
        both = load("us", "eg")
        week = [is_business_day(D(2026, 11, day), both)[0] for day in range(2, 9)]
        self.assertEqual(week, [True, True, True, True, False, False, False])

    def test_the_reason_names_who_is_off(self):
        self.assertEqual(is_business_day(D(2026, 11, 8), load("us", "eg")), (False, "us: Sunday"))
        self.assertEqual(is_business_day(D(2026, 11, 7), load("us", "eg")), (False, "us: Saturday; eg: Saturday"))

    def test_one_make_up_workday_does_not_call_in_the_other_country(self):
        day = min(load("cn")[0].workdays)
        self.assertFalse(is_business_day(day, load("cn", "us"))[0])


class HolidayTest(unittest.TestCase):
    def test_holidays_are_not_business_days(self):
        self.assertEqual(is_business_day(D(2026, 11, 11), load("us")), (False, "Veterans Day"))

    def test_next_business_day_skips_a_monday_holiday(self):
        self.assertEqual(next_business_day(D(2027, 1, 15), load("us")), D(2027, 1, 19))

    def test_business_days_in_month(self):
        # November 2026: 21 weekdays, less Veterans Day and Thanksgiving.
        self.assertEqual(business_days_in_month(2026, 11, load("us")), 19)

    def test_a_year_without_data_is_an_error_not_a_business_day(self):
        with self.assertRaisesRegex(ValueError, "2040"):
            is_business_day(D(2040, 1, 2), load("us"))


class OwnFileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, content):
        page = self.folder / name
        page.write_text(json.dumps(content))
        return str(page)

    def test_your_own_file(self):
        page = self.write("office.json", {"weekend": ["Friday"], "holidays": [{"date": "2026-11-09", "name": "Moving day"}]})
        self.assertEqual(is_business_day(D(2026, 11, 9), load(page)), (False, "Moving day"))
        self.assertTrue(is_business_day(D(2026, 11, 7), load(page))[0])

    def test_a_plain_list_must_say_its_weekend(self):
        page = self.write("old.json", [{"date": "2026-11-09", "name": "Moving day"}])
        with self.assertRaisesRegex(ValueError, "weekend"):
            load(page)
        self.assertFalse(is_business_day(D(2026, 11, 8), load(page + ":sat,sun"))[0])


    def test_a_colon_in_a_path_is_not_a_weekend(self):
        page = self.write("c:office.json", {"weekend": ["Friday"]})
        self.assertFalse(is_business_day(D(2026, 11, 6), load(page))[0])


class ReleaseNotesTest(unittest.TestCase):
    def notes(self, old, new):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        pages = []
        for name, content in (("old.json", old), ("new.json", new)):
            pages.append(Path(folder.name, name))
            pages[-1].write_text(json.dumps(content))
        script = Path(__file__).parent.parent / "scripts" / "compare.py"
        done = subprocess.run([sys.executable, script, *pages, "--label", "PS"], check=False, capture_output=True, text=True)
        return done.returncode, done.stdout.splitlines()

    def test_a_new_year_is_one_line(self):
        old = {"weekend": ["Friday"], "years": [2025, 2026], "holidays": [{"date": "2025-01-01", "name": "a"}, {"date": "2026-01-01", "name": "a"}]}
        new = {"weekend": ["Friday"], "years": [2026, 2027], "holidays": [{"date": "2026-01-01", "name": "a"}, {"date": "2027-01-01", "name": "a"}]}
        self.assertEqual(self.notes(old, new), (1, ["- PS: now covers 2026, 2027"]))

    def test_a_changed_date_and_a_changed_weekend_are_listed(self):
        old = {"weekend": ["Saturday", "Sunday"], "years": [2026], "holidays": []}
        new = {"weekend": ["Friday", "Saturday"], "years": [2026], "holidays": [{"date": "2026-03-20", "name": "Eid"}]}
        self.assertEqual(self.notes(old, new), (1, ["- PS: weekend is now Friday, Saturday, was Saturday, Sunday", "- PS: added 2026-03-20 Eid"]))

    def test_the_same_file_has_no_notes(self):
        same = {"weekend": ["Friday"], "years": [2026], "holidays": []}
        self.assertEqual(self.notes(same, same), (0, []))


class CountriesTest(unittest.TestCase):
    def test_every_country_loads_with_a_weekend_and_three_years(self):
        self.assertGreaterEqual(len(countries()), 250)
        for code in countries():
            with self.subTest(code):
                (one,) = load(code)
                self.assertTrue(1 <= len(one.weekend) <= 2)
                self.assertEqual(len(one.years), 3)


class CommandTest(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(run("--when", "2026-11-02", "us")[0], 0)
        self.assertEqual(run("--when", "2026-11-11", "us"), (1, "2026-11-11 Veterans Day"))
        self.assertEqual(run("--count", "2026-11", "US"), (0, "19"))

    def test_bad_input_is_exit_2(self):
        for words in (["--when", "2026-11-02", "atlantis"], ["--when", "2026-11-02", "us:someday"],
                      ["--when", "2040-01-02", "us"], ["--when", "soon", "us"], ["--count", "2026-13", "us"]):
            with self.subTest(words):
                self.assertEqual(run(*words)[0], 2)

    def test_no_country_is_assumed(self):
        with self.assertRaises(SystemExit) as stop:
            run("--when", "2026-11-02")
        self.assertEqual(stop.exception.code, 2)

    def test_list_shows_each_weekend(self):
        code, printed = run("--list")
        self.assertEqual(code, 0)
        self.assertRegex(printed, r"(?m)^ps\s+Palestine\s+Friday, Saturday$")


if __name__ == "__main__":
    unittest.main()
