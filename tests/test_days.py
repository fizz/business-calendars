import contextlib
import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from business_calendars import (
    business_days_in_month,
    countries,
    is_business_day,
    load,
    next_business_day,
)
from business_calendars.cli import main
from business_calendars.days import BUILT_IN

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
                                                 ("ly", False, True), ("so", False, True), ("hk", True, False), ("bn", False, False)):
            with self.subTest(code):
                self.assertEqual(is_business_day(friday, load(code))[0], friday_works)
                self.assertEqual(is_business_day(sunday, load(code))[0], sunday_works)

    def test_saturday_is_a_workday_where_only_sunday_is_off(self):
        self.assertEqual(is_business_day(D(2026, 11, 7), load("hk")), (True, "hk (Hong Kong): business day"))

    def test_the_vatican_rests_on_sunday_only(self):
        self.assertTrue(is_business_day(D(2026, 11, 7), load("va"))[0])
        self.assertEqual(is_business_day(D(2026, 11, 8), load("va")), (False, "va (Vatican City): weekend (Sunday)"))

    def test_a_shop_can_keep_its_own_days_off(self):
        # A Christian shop in Palestine closes on Sunday and keeps the country's holidays.
        shop = load("ps:sun")
        self.assertEqual(is_business_day(D(2026, 11, 8), shop), (False, "ps (Palestine): weekend (Sunday)"))
        self.assertTrue(is_business_day(D(2026, 11, 6), shop)[0])
        self.assertFalse(is_business_day(D(2026, 12, 25), shop)[0])

    def test_days_off_can_be_a_list(self):
        week = load("ps:fri,sun")
        self.assertEqual([is_business_day(D(2026, 11, day), week)[0] for day in (5, 6, 7, 8, 9)],
                         [True, False, True, False, True])

    def test_a_weekend_can_change_in_the_middle_of_a_year(self):
        # Nepal rested on Saturday only, and added Sunday from April 6, 2026.
        nepal = load("np")
        self.assertEqual(is_business_day(D(2026, 4, 4), nepal), (False, "np (Nepal): weekend (Saturday)"))
        self.assertTrue(is_business_day(D(2026, 4, 5), nepal)[0])
        self.assertEqual(is_business_day(D(2026, 4, 12), nepal), (False, "np (Nepal): weekend (Sunday)"))

    def test_your_own_days_off_replace_the_earlier_weekend_too(self):
        self.assertTrue(is_business_day(D(2026, 4, 4), load("np:sun"))[0])

    def test_a_make_up_workday_beats_the_weekend(self):
        made_up = load("cn")[0].workdays
        self.assertTrue(made_up)
        for day in made_up:
            self.assertGreaterEqual(day.weekday(), 5)
            self.assertTrue(is_business_day(day, load("cn"))[0])


class ShippedNamesTest(unittest.TestCase):
    def test_every_holiday_starts_with_a_name_in_latin_letters(self):
        for page in BUILT_IN.glob("*.json"):
            for day in json.loads(page.read_text(encoding="utf-8"))["holidays"]:
                odd = [letter for letter in day["name"] if letter.isalpha() and not unicodedata.name(letter).startswith("LATIN")]
                self.assertEqual(odd, [], f"{page.stem} {day}")


class SeveralCountriesTest(unittest.TestCase):
    def week(self, who):
        return [is_business_day(D(2026, 11, day), load("us", "eg"), who)[0] for day in range(2, 9)]

    def test_all_needs_everyone_at_work(self):
        self.assertEqual(self.week("all"), [True, True, True, True, False, False, False])

    def test_any_needs_one_of_them_at_work(self):
        self.assertEqual(self.week("any"), [True, True, True, True, True, False, True])

    def test_any_names_who_works(self):
        thanksgiving = D(2026, 11, 26)
        self.assertEqual(is_business_day(thanksgiving, load("us", "in"), "any"), (True, "in (India): business day"))
        self.assertEqual(is_business_day(thanksgiving, load("us", "in"), "all"), (False, "us (United States): Thanksgiving Day"))

    def test_a_wrong_code_that_is_a_real_country_gives_itself_away(self):
        # Typed for Algeria, Morocco and the Emirates, on Eid al-Adha.
        self.assertEqual(is_business_day(D(2026, 5, 27), load("ag", "mo", "ua"), "all"),
                         (True, "ag (Antigua and Barbuda): business day; mo (Macau): business day; ua (Ukraine): business day"))

    def test_several_countries_must_say_any_or_all(self):
        for who in (None, "most"):
            with self.subTest(who), self.assertRaisesRegex(ValueError, "any or all"):
                is_business_day(D(2026, 11, 2), load("us", "eg"), who)

    def test_any_or_all_has_a_name_in_python(self):
        both = load("us", "in")
        self.assertEqual(is_business_day(D(2026, 11, 26), both, must_work="any"), (True, "in (India): business day"))
        self.assertEqual(next_business_day(D(2026, 11, 25), both, must_work="all"), D(2026, 11, 27))
        self.assertEqual(business_days_in_month(2026, 11, both, must_work="all"), 18)

    def test_nobody_is_not_everybody(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            is_business_day(D(2026, 11, 2), [])

    def test_counting_and_the_next_day_take_any_or_all_too(self):
        both = load("us", "in")
        self.assertEqual([business_days_in_month(2026, 11, both, who) for who in ("all", "any")], [18, 21])
        self.assertEqual(next_business_day(D(2026, 11, 25), both, "all"), D(2026, 11, 27))
        self.assertEqual(next_business_day(D(2026, 11, 25), both, "any"), D(2026, 11, 26))

    def test_a_holiday_has_its_english_name_and_then_the_countrys_own(self):
        self.assertEqual(is_business_day(D(2026, 12, 25), load("us", "jo", "il"), "any"),
                         (False, "us (United States): Christmas Day; jo (Jordan): Christmas Day (عيد الميلاد المجيد); il (Israel): weekend (Friday)"))

    def test_the_reason_names_who_is_off(self):
        self.assertEqual(is_business_day(D(2026, 11, 8), load("us", "eg"), "all"), (False, "us (United States): weekend (Sunday)"))
        self.assertEqual(is_business_day(D(2026, 11, 7), load("us", "eg"), "all"), (False, "us (United States): weekend (Saturday); eg (Egypt): weekend (Saturday)"))

    def test_one_make_up_workday_does_not_call_in_the_other_country(self):
        day = min(load("cn")[0].workdays)
        self.assertFalse(is_business_day(day, load("cn", "us"), "all")[0])


class CountryNameTest(unittest.TestCase):
    def complaint(self, *specs):
        with self.assertRaises(ValueError) as stop:
            load(*specs)
        return str(stop.exception)

    def test_a_name_works_like_its_code(self):
        for name, code in (("tunisia", "tn"), ("Morocco", "ma"), ("Saudi Arabia", "sa"), ("saudi-arabia", "sa"),
                           ("Cote d'Ivoire", "ci"), ("Côte d’Ivoire", "ci"), ("CURACAO", "cw"), ("guinea", "gn")):
            with self.subTest(name):
                self.assertEqual(load(name), load(code))

    def test_a_name_can_have_its_own_days_off(self):
        self.assertEqual(load("palestine:sun"), load("ps:sun"))

    def test_every_name_finds_its_own_country(self):
        for code in countries():
            with self.subTest(code):
                (one,) = load(code)
                self.assertEqual(load(one.country)[0].name, code)

    def test_every_unknown_country_is_in_one_message(self):
        said = self.complaint("ps", "tun", "jo", "ku")
        self.assertIn("'tun': did you mean tn (Tunisia)?", said)
        self.assertIn("'ku': did you mean kw (Kuwait)?", said)
        self.assertNotIn("'jo'", said)
        self.assertEqual(said.count("business-calendars list"), 1)

    def test_it_lists_every_country_you_could_mean(self):
        self.assertIn("'tu': did you mean tn (Tunisia), tr (Turkey), tm (Turkmenistan), tc (Turks and Caicos Islands) or tv (Tuvalu)?",
                      self.complaint("tu"))

    def test_initials_come_before_a_name_that_starts_the_same(self):
        self.assertIn("'uk': did you mean gb (United Kingdom) or ua (Ukraine)?", self.complaint("uk"))
        self.assertIn("'uae': did you mean ae (United Arab Emirates)?", self.complaint("uae"))

    def test_a_later_word_or_a_misspelling_is_enough(self):
        self.assertIn("'korea': did you mean kp (North Korea) or kr (South Korea)?", self.complaint("korea"))
        self.assertIn("'morroco': did you mean ma (Morocco)?", self.complaint("morroco"))

    def test_no_guess_when_nothing_or_too_much_fits(self):
        for name in ("en", "s", "islands", "123", "office.json"):
            with self.subTest(name):
                said = self.complaint(name)
                self.assertIn(f"{name!r}", said)
                self.assertNotIn("did you mean", said)
                self.assertIn("business-calendars list", said)


class HolidayTest(unittest.TestCase):
    def test_holidays_are_not_business_days(self):
        self.assertEqual(is_business_day(D(2026, 11, 11), load("us")), (False, "us (United States): Veterans Day"))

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
        self.assertEqual(is_business_day(D(2026, 11, 9), load(page)), (False, "office: Moving day"))
        self.assertTrue(is_business_day(D(2026, 11, 7), load(page))[0])

    def test_a_plain_list_must_say_its_weekend(self):
        page = self.write("old.json", [{"date": "2026-11-09", "name": "Moving day"}])
        with self.assertRaisesRegex(ValueError, "weekend"):
            load(page)
        self.assertFalse(is_business_day(D(2026, 11, 8), load(page + ":sat,sun"))[0])

    def test_your_own_file_can_change_its_weekend(self):
        page = self.write("office.json", {"weekend": ["Friday"], "earlier_weekends": [
            {"until": "2026-06-30", "days": ["Sunday"]}, {"until": "2025-12-31", "days": ["Monday"]}]})
        for day, reason in ((D(2025, 12, 29), "Monday"), (D(2026, 6, 28), "Sunday"), (D(2026, 7, 3), "Friday")):
            with self.subTest(day):
                self.assertEqual(is_business_day(day, load(page)), (False, f"office: weekend ({reason})"))
        self.assertTrue(is_business_day(D(2026, 7, 5), load(page))[0])

    def test_an_unconfirmed_year_says_so(self):
        page = self.write("office.json", {"weekend": ["Sunday"], "years": [2026, 2027], "unconfirmed": [2027]})
        self.assertEqual(run("2026-11-02", page), (0, "2026-11-02 office: business day"))
        for words in (["2027-11-02"], ["count", "2027-11"]):
            code, printed = run(*words, page)
            self.assertEqual(code, 0)
            self.assertIn("office: 2027 is unconfirmed", printed)

    def test_a_holiday_needs_no_unconfirmed_warning(self):
        page = self.write("office.json", {"weekend": ["Sunday"], "years": [2027], "unconfirmed": [2027],
                                          "holidays": [{"date": "2027-01-01", "name": "New Year's Day"}]})
        self.assertEqual(run("2027-01-01", page), (1, "2027-01-01 office: New Year's Day"))
        self.assertNotIn("unconfirmed", run("2027-01-01", "any")[1])

    def test_one_warning_names_every_unconfirmed_calendar(self):
        pages = [self.write(f"{name}.json", {"weekend": ["Sunday"], "years": [2027], "unconfirmed": [2027]}) for name in ("desk", "shop")]
        for words in (["2027-11-02", "any"], ["count", "2027-11", "any"]):
            with self.subTest(words):
                printed = run(*words, *pages)[1]
                self.assertEqual(printed.count("unconfirmed"), 1)
                self.assertIn("desk, shop: 2027 is unconfirmed, so make-up workdays can be missing", printed)

    def test_your_own_file_goes_by_its_file_name(self):
        page = self.write("office.json", {"weekend": ["Friday"]})
        self.assertEqual(is_business_day(D(2026, 11, 6), load("us", page), "any"), (True, "us (United States): business day"))
        self.assertEqual(is_business_day(D(2026, 11, 6), load("us", page), "all"), (False, "office: weekend (Friday)"))

    def test_your_own_file_wins_over_a_country_name(self):
        page = self.write("jordan", {"weekend": ["Monday"]})
        with contextlib.chdir(Path(page).parent):
            self.assertFalse(is_business_day(D(2026, 11, 2), load("jordan"))[0])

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

    def test_a_year_that_is_confirmed_is_listed(self):
        old = {"weekend": ["Friday"], "years": [2027], "unconfirmed": [2027], "holidays": []}
        new = {"weekend": ["Friday"], "years": [2027], "unconfirmed": [], "holidays": []}
        self.assertEqual(self.notes(old, new), (1, ["- PS: 2027 is confirmed"]))

    def test_a_new_earlier_weekend_is_listed(self):
        old = {"weekend": ["Friday"], "years": [2027], "holidays": []}
        new = {**old, "earlier_weekends": [{"until": "2027-03-31", "days": ["Sunday"]}]}
        self.assertEqual(self.notes(old, new), (1, ["- PS: weekend was Sunday until 2027-03-31"]))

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
        self.assertEqual(run("2026-11-02", "us")[0], 0)
        self.assertEqual(run("2026-11-11", "us"), (1, "2026-11-11 us (United States): Veterans Day"))
        self.assertEqual(run("count", "2026-11", "US"), (0, "19"))

    def test_bad_input_is_exit_2(self):
        for words in (["2026-11-02", "atlantis"], ["2026-11-02", "us:someday"], ["2026-11-02", "us", "eg"], ["2040-01-02", "us"],
                      ["2026-02-30", "us"], ["count", "2026-13", "us"], ["count", "us"], ["count", "2026-11"], ["list", "us"],
                      ["2026-11-02", "2026-11-03", "us"], ["today", "us", "--tz", "Mars/Olympus"], ["list", "--tz", "Mars/Olympus"]):
            with self.subTest(words):
                self.assertEqual(run(*words)[0], 2)

    def test_the_day_comes_first(self):
        for words in (["us"], ["any", "us", "in"], ["us", "2026-11-02"], ["soon", "us"], ["20261102", "us"], ["2026-W45-1", "us"]):
            with self.subTest(words):
                code, said = run(*words)
                self.assertEqual(code, 2)
                self.assertIn("say the day first: today, tomorrow or a date such as 2026-12-25", said)

    def test_a_time_says_that_times_do_not_work_yet(self):
        for when in ("now", "2026-12-24T14:00", "2026-12-24T14:00-05:00", "2026-12-24 14:00", "14:00"):
            with self.subTest(when):
                code, said = run(when, "us")
                self.assertEqual(code, 2)
                self.assertIn("times are not supported yet", said)

    def test_no_country_is_assumed(self):
        for words in (["2026-11-02"], ["count", "2026-11"]):
            with self.subTest(words):
                code, said = run(*words)
                self.assertEqual(code, 2)
                self.assertIn("name at least one country", said)

    def test_any_and_all(self):
        self.assertEqual(run("2026-11-26", "any", "us", "in"), (0, "2026-11-26 in (India): business day"))
        self.assertEqual(run("2026-11-26", "all", "us", "in"), (1, "2026-11-26 us (United States): Thanksgiving Day"))
        self.assertEqual(run("count", "2026-11", "any", "us", "in"), (0, "21"))
        self.assertEqual(run("2026-11-26", "any", "in")[0], 0)

    def test_any_alone_asks_every_country(self):
        code, said = run("2026-12-25", "any")
        self.assertEqual(code, 0)
        self.assertIn("2026-12-25 jp (Japan): business day", said.splitlines())
        self.assertNotIn("(United States)", said)
        self.assertEqual((code, said), run("2026-12-25", "any", *countries()))

    def test_all_alone_asks_every_country(self):
        code, said = run("2026-12-25", "all")
        self.assertEqual(code, 1)
        self.assertIn("2026-12-25 us (United States): Christmas Day", said.splitlines())
        self.assertNotIn("(Japan)", said)

    def test_counting_takes_any_alone_too(self):
        self.assertEqual(run("count", "2026-11", "any"), run("count", "2026-11", "any", *countries()))

    def test_any_and_all_come_before_the_countries(self):
        for words in (["2026-11-26", "us", "any", "in"], ["2026-11-26", "us", "in", "all"], ["2026-11-26", "any", "all", "us"]):
            with self.subTest(words):
                code, said = run(*words)
                self.assertEqual(code, 2)
                self.assertIn("goes before the countries", said)

    def test_today_and_tomorrow_follow_the_time_zone(self):
        for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
            today = dt.datetime.now(ZoneInfo(zone)).date()
            for words in (["today", "us", "--tz", zone], ["today", "--tz", zone, "us"], ["--tz", zone, "today", "us"]):
                with self.subTest(words):
                    self.assertEqual(run(*words)[1].split()[0], today.isoformat())
            self.assertEqual(run("tomorrow", "us", "--tz", zone)[1].split()[0], (today + dt.timedelta(days=1)).isoformat())

    def test_the_old_options_are_gone(self):
        for words in (["--when", "2026-11-02", "us"], ["2026-11-02", "--any", "us", "in"], ["2026-11-02", "--all", "us"],
                      ["--count", "2026-11", "us"], ["--list"]):
            with self.subTest(words), self.assertRaises(SystemExit) as stop:
                run(*words)
            self.assertEqual(stop.exception.code, 2)

    def test_each_country_has_its_own_line(self):
        self.assertEqual(run("2026-11-07", "all", "us", "eg", "hk"),
                         (1, "2026-11-07 us (United States): weekend (Saturday)\n2026-11-07 eg (Egypt): weekend (Saturday)"))
        self.assertEqual(run("2026-05-27", "all", "ag", "mo"),
                         (0, "2026-05-27 ag (Antigua and Barbuda): business day\n2026-05-27 mo (Macau): business day"))

    def test_two_holidays_on_one_day_stay_on_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder, "office.json")
            page.write_text(json.dumps({"weekend": ["Friday"], "holidays": [{"date": "2026-11-09", "name": "Moving day; Inventory"}]}))
            self.assertEqual(run("2026-11-09", str(page)), (1, "2026-11-09 office: Moving day; Inventory"))

    def test_list_shows_each_weekend(self):
        code, printed = run("list")
        self.assertEqual(code, 0)
        self.assertRegex(printed, r"(?m)^ps\s+Palestine\s+Friday, Saturday$")

    def test_no_words_is_an_error_that_shows_how(self):
        code, said = run()
        self.assertEqual(code, 2)
        self.assertIn("say the day first", said)


if __name__ == "__main__":
    unittest.main()
