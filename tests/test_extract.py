"""Tests for fact extraction from inquiry text."""

import unittest
from datetime import date

from lead_qualifier.extract import (extract_budget, extract_contact,
                                    extract_facts, extract_service,
                                    extract_source, extract_timeline)


class TestBudget(unittest.TestCase):
    def test_dollar_budget(self):
        budget = extract_budget("Our budget is $1,200.")
        self.assertTrue(budget["stated"])
        self.assertEqual(str(budget["amount"]), "$1,200.00")
        self.assertEqual(budget["basis"], "project")

    def test_hourly_basis(self):
        budget = extract_budget("We pay $25 per hour.")
        self.assertEqual(budget["basis"], "hourly")
        self.assertEqual(str(budget["amount"]), "$25.00")

    def test_range(self):
        budget = extract_budget("Budget $500-1000 for the project.")
        self.assertTrue(budget["stated"])
        self.assertEqual(str(budget["amount"]), "$500.00")
        self.assertEqual(str(budget["high"]), "$1,000.00")

    def test_asks_price(self):
        budget = extract_budget("What is your price for a website?")
        self.assertFalse(budget["stated"])
        self.assertTrue(budget["asks_price"])

    def test_bare_budget_number(self):
        budget = extract_budget("My budget is 500 for this work.")
        self.assertTrue(budget["stated"])
        self.assertEqual(str(budget["amount"]), "$500.00")

    def test_no_budget(self):
        budget = extract_budget("Hi, I need a logo designed.")
        self.assertFalse(budget["stated"])
        self.assertFalse(budget["asks_price"])

    def test_year_is_not_a_budget(self):
        budget = extract_budget("We launched in 2026 and need help.")
        self.assertFalse(budget["stated"])


class TestTimeline(unittest.TestCase):
    REF = date(2026, 11, 28)  # a Saturday

    def test_named_date(self):
        timeline = extract_timeline("We need it by 20 December 2026.", ref=self.REF)
        self.assertTrue(timeline["stated"])
        self.assertEqual(timeline["kind"], "date")
        self.assertEqual(str(timeline["due"]), "2026-12-20")
        self.assertEqual(timeline["days"], 22)

    def test_by_weekday(self):
        timeline = extract_timeline("Please finish by Friday.", ref=self.REF)
        self.assertEqual(timeline["kind"], "relative")
        self.assertEqual(str(timeline["due"]), "2026-12-04")  # next Friday

    def test_in_weeks(self):
        timeline = extract_timeline("We need it in 2 weeks.", ref=self.REF)
        self.assertEqual(timeline["days"], 14)

    def test_asap(self):
        timeline = extract_timeline("This is urgent, I need it ASAP!", ref=self.REF)
        self.assertEqual(timeline["kind"], "asap")

    def test_flexible(self):
        timeline = extract_timeline("No rush, take your time.", ref=self.REF)
        self.assertEqual(timeline["kind"], "flexible")

    def test_none(self):
        timeline = extract_timeline("Hi, I need a website.", ref=self.REF)
        self.assertFalse(timeline["stated"])


class TestContact(unittest.TestCase):
    def test_name_intro(self):
        contact = extract_contact("Hello, my name is Sarah Mitchell. I need a website.")
        self.assertEqual(contact["name"], "Sarah Mitchell")

    def test_name_im(self):
        contact = extract_contact("Hi, I'm David Chen and I run a store.")
        self.assertEqual(contact["name"], "David Chen")

    def test_name_not_a_verb(self):
        # "I am looking for..." must not be read as a name.
        contact = extract_contact("Hi, I am looking for a web developer.")
        self.assertIsNone(contact["name"])

    def test_email_and_phone(self):
        contact = extract_contact("Reach me at sarah@example.com or +92 300 1234567.")
        self.assertEqual(contact["email"], "sarah@example.com")
        self.assertIn("300", contact["phone"])

    def test_website(self):
        contact = extract_contact("Our site is sweetcrust.pk, please take a look.")
        self.assertEqual(contact["website"], "sweetcrust.pk")

    def test_signoff_name(self):
        contact = extract_contact("I need a logo.\n\nThanks,\nAhmed")
        self.assertEqual(contact["name"], "Ahmed")


class TestService(unittest.TestCase):
    def test_seo_beats_generic_website(self):
        # "my website" is generic; the real ask is SEO.
        self.assertEqual(
            extract_service("I need help with SEO for my website."),
            "SEO")

    def test_logo(self):
        self.assertEqual(extract_service("I need a logo and branding."),
                         "Logo & Branding")

    def test_landing_page(self):
        self.assertEqual(extract_service("Please build a landing page for my course."),
                         "Website Development")

    def test_social_media(self):
        self.assertEqual(extract_service("Can you manage our Instagram?"),
                         "Social Media Marketing")

    def test_none(self):
        self.assertIsNone(extract_service("Hello, I have a question."))


class TestSource(unittest.TestCase):
    def test_referred_by(self):
        source = extract_source("Bilal Hussain referred me to you.")
        self.assertEqual(source, {"kind": "referral", "detail": "Bilal Hussain"})

    def test_recommended(self):
        source = extract_source("A friend, Ayesha Khan, recommended you.")
        self.assertEqual(source["kind"], "referral")
        self.assertEqual(source["detail"], "Ayesha Khan")

    def test_platform(self):
        source = extract_source("I found you on Fiverr.")
        self.assertEqual(source["kind"], "platform")
        self.assertEqual(source["detail"], "fiverr")

    def test_none(self):
        self.assertIsNone(extract_source("Hello, I need help."))


class TestExtractFacts(unittest.TestCase):
    def test_full_facts(self):
        facts = extract_facts(
            "Hi, I'm Sarah. I need a website redesign. Budget $1,200, "
            "deadline 20 December 2026. Reach me at sarah@example.com.",
            ref=date(2026, 11, 28))
        self.assertEqual(facts["contact"]["name"], "Sarah")
        self.assertEqual(facts["service"], "Website Development")
        self.assertTrue(facts["budget"]["stated"])
        self.assertTrue(facts["timeline"]["stated"])
        self.assertGreater(facts["words"], 10)
        self.assertEqual(facts["questions"], 0)


if __name__ == "__main__":
    unittest.main()
