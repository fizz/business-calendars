"""Tests for scripts/build.py. They need python-holidays:

  PYTHONPATH=src uv run --no-project --with holidays python -m unittest tests.test_build
"""

import datetime as dt
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).parent.parent / "scripts" / "build.py"
HAVE_HOLIDAYS = importlib.util.find_spec("holidays") is not None


def read_script():
    spec = importlib.util.spec_from_file_location("build_calendars", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


@unittest.skipUnless(HAVE_HOLIDAYS, "needs python-holidays")
class CorrectedWeekendTest(unittest.TestCase):
    YEARS = [2025, 2026, 2027]

    def test_each_weekend_we_correct_is_still_wrong_in_python_holidays(self):
        build = read_script()
        for code in build.WEEKENDS:
            with self.subTest(code):
                ours = [week for _, week in build.weekends(code, self.YEARS)]
                theirs = [week for _, week in build.upstream_weekends(code, self.YEARS)]
                self.assertNotEqual(ours, theirs, f"python-holidays has {code}'s weekend now: remove it from WEEKENDS")

    def test_a_country_we_do_not_correct_keeps_the_weekend_of_python_holidays(self):
        build = read_script()
        self.assertEqual(build.weekends("EG", self.YEARS), build.upstream_weekends("EG", self.YEARS))


@unittest.skipUnless(HAVE_HOLIDAYS, "needs python-holidays")
class YearsTest(unittest.TestCase):
    def test_the_new_year_starts_in_utc_on_every_machine(self):
        build = read_script()
        last_hour = dt.datetime(2026, 12, 31, 23, 30, tzinfo=dt.timezone.utc)
        clock = mock.Mock(wraps=dt.datetime)
        clock.now.side_effect = lambda zone=None: last_hour.astimezone(zone) if zone else dt.datetime(2027, 1, 1, 1, 30)
        with mock.patch.object(build.dt, "datetime", clock):
            self.assertEqual(build.default_years(), [2025, 2026, 2027])


@unittest.skipUnless(HAVE_HOLIDAYS, "needs python-holidays")
class NamesTest(unittest.TestCase):
    def test_a_holiday_has_an_english_name_and_the_countrys_own(self):
        christmas = [day for day in read_script().build("JO", [2026])["holidays"] if day["date"] == "2026-12-25"]
        self.assertEqual(christmas, [{"date": "2026-12-25", "name": "Christmas Day", "local_name": "عيد الميلاد المجيد"}])

    def test_a_name_that_is_the_same_in_both_languages_is_there_once(self):
        first = read_script().build("US", [2026])["holidays"][0]
        self.assertEqual(first, {"date": "2026-01-01", "name": "New Year's Day"})


if __name__ == "__main__":
    unittest.main()
