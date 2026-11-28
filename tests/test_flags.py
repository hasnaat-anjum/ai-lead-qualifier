"""Tests for red-flag and green-flag detection."""

import unittest
from datetime import date

from lead_qualifier.extract import extract_facts
from lead_qualifier.flags import detect_flags


def flags_for(text: str, ref=date(2026, 11, 28)):
    return detect_flags(extract_facts(text, ref=ref))


def red_ids(result):
    return {f["id"] for f in result["red"]}


def green_ids(result):
    return {f["id"] for f in result["green"]}


class TestRedFlags(unittest.TestCase):
    def test_free_work_exposure(self):
        result = flags_for("We cannot pay but this is great exposure for you.")
        self.assertIn("free_work", red_ids(result))
        flag = next(f for f in result["red"] if f["id"] == "free_work")
        self.assertEqual(flag["severity"], "high")
        self.assertIn("exposure", flag["evidence"].lower())

    def test_spec_work(self):
        result = flags_for("Please do a free sample first so we can test your quality.")
        self.assertIn("spec_work", red_ids(result))

    def test_pay_when_paid(self):
        result = flags_for("You will be paid when our client pays us.")
        self.assertIn("pay_when_paid", red_ids(result))

    def test_unlimited_revisions(self):
        result = flags_for("We expect unlimited revisions until we are satisfied.")
        self.assertIn("unlimited_revisions", red_ids(result))

    def test_asks_price(self):
        result = flags_for("What is your price for a website?")
        self.assertIn("no_budget_yet", red_ids(result))

    def test_haggle(self):
        result = flags_for("Your rate is too high, can you do it cheaper?")
        self.assertIn("price_haggle", red_ids(result))

    def test_vague_oneliner(self):
        result = flags_for("Hi, need website, price?")
        self.assertIn("vague_oneliner", red_ids(result))

    def test_no_contact(self):
        result = flags_for("I need a website built quickly, please reply.")
        self.assertIn("no_contact", red_ids(result))

    def test_shouting(self):
        result = flags_for("I NEED THIS WEBSITE DONE NOW PLEASE REPLY FAST THANK YOU VERY MUCH")
        self.assertIn("shouting", red_ids(result))

    def test_word_boundaries(self):
        # "replied" must not trip any flag; "satisfied" alone is not a flag.
        result = flags_for(
            "Hi, I'm Sarah. I replied to your email and I am satisfied with your work. "
            "I need a website redesign for my bakery, budget $1,200, deadline 20 December 2026. "
            "My email is sarah@example.com.")
        self.assertNotIn("free_work", red_ids(result))
        self.assertNotIn("unlimited_revisions", red_ids(result))

    def test_rush_flag_removed_when_budget_stated(self):
        result = flags_for("Urgent! I need this ASAP. Budget $800, please start today.")
        self.assertNotIn("rush_no_budget", red_ids(result))

    def test_rush_flag_kept_without_budget(self):
        result = flags_for("Urgent! I need this ASAP, please start today.")
        self.assertIn("rush_no_budget", red_ids(result))

    def test_clean_lead_has_no_red_flags(self):
        result = flags_for(
            "Hello, my name is Sarah Mitchell. I run a bakery and need a website redesign "
            "with online ordering. Our budget is $1,200 and we need it by 20 December 2026. "
            "You can reach me at sarah@example.com. Thank you!")
        self.assertEqual(result["red"], [])


class TestGreenFlags(unittest.TestCase):
    def test_budget_and_deadline(self):
        result = flags_for("Budget $1,200, deadline 20 December 2026. I need a website.")
        self.assertIn("budget_stated", green_ids(result))
        self.assertIn("deadline_stated", green_ids(result))

    def test_referral(self):
        result = flags_for("My friend Bilal recommended you. I need a website, budget $900.")
        self.assertIn("referral", green_ids(result))

    def test_long_term(self):
        result = flags_for("We need ongoing monthly work managing our social media accounts.")
        self.assertIn("long_term", green_ids(result))

    def test_decision_maker(self):
        result = flags_for("I'm the founder of a small startup and I need a landing page.")
        self.assertIn("decision_maker", green_ids(result))


if __name__ == "__main__":
    unittest.main()
