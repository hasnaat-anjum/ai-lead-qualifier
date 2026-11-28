"""Tests for the scoring rubric, verdicts and the high-flag cap."""

import unittest
from datetime import date

from lead_qualifier.cli import qualify_text
from lead_qualifier.extract import extract_facts
from lead_qualifier.flags import detect_flags
from lead_qualifier.profile import DEFAULT_PROFILE
from lead_qualifier.scoring import grade_for, score_lead, verdict_for

REF = date(2026, 11, 28)
PROFILE = dict(DEFAULT_PROFILE)


def score(text: str, profile=None):
    facts = extract_facts(text, ref=REF)
    flags = detect_flags(facts)
    return score_lead(facts, flags, profile or PROFILE)


HOT = (
    "Hello, my name is Sarah Mitchell. I run a bakery in Lahore called Sweet Crust, "
    "and our website is sweetcrust.pk. We need a full redesign of our website with online "
    "ordering, five pages, and a menu that we can update ourselves. Our budget is $1,200 "
    "and we need it finished by 20 December 2026. A friend, Ayesha Khan, recommended you "
    "and said your work is excellent. Could we have a quick call this week to discuss the "
    "details? You can reach me at sarah@sweetcrust.pk. Thank you!"
)

REJECT = (
    "Hey! I have an amazing opportunity for you. We are launching a new app and need it built. "
    "We cannot pay right now but this is great exposure, our app will be huge and you will get "
    "lots of future clients from it. Let me know if you are interested!"
)


class TestVerdicts(unittest.TestCase):
    def test_hot_lead(self):
        result = score(HOT)
        self.assertEqual(result["verdict"], "Hot")
        self.assertGreaterEqual(result["score"], 75)
        self.assertEqual(result["grade"], "A")

    def test_reject_lead(self):
        result = score(REJECT)
        self.assertEqual(result["verdict"], "Reject")
        self.assertLess(result["score"], 35)

    def test_dimensions_add_up(self):
        result = score(HOT)
        total = sum(d["points"] for d in result["dimensions"].values())
        self.assertEqual(total, result["score"])

    def test_every_dimension_within_max(self):
        for text in (HOT, REJECT):
            result = score(text)
            for dim in result["dimensions"].values():
                self.assertGreaterEqual(dim["points"], 0)
                self.assertLessEqual(dim["points"], dim["max"])


class TestBudgetScoring(unittest.TestCase):
    def test_meets_minimum(self):
        result = score("Hi, I need a website. Budget $1,000. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 25)

    def test_below_minimum_but_close(self):
        result = score("Hi, I need SEO help. Budget $300. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 18)

    def test_far_below_minimum(self):
        result = score("Hi, I need SEO help. Budget $50. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 10)

    def test_hourly_meets_minimum(self):
        result = score("Hi, I need a developer. We pay $25 per hour. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 25)

    def test_hourly_below_minimum(self):
        result = score("Hi, I need a developer. We pay $5 per hour. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 10)

    def test_range_scores_twenty(self):
        result = score("Hi, I need a website. Budget $400-$900. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 20)

    def test_pkr_budget_compared_in_usd(self):
        # Rs. 150,000 is roughly $540 — above the $500 minimum.
        result = score("Hi, I need a website. Budget Rs. 150,000. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 25)

    def test_pkr_budget_below_minimum(self):
        # Rs. 100,000 is roughly $360 — below the $500 minimum but within half.
        result = score("Hi, I need a website. Budget Rs. 100,000. " + "detail " * 30)
        self.assertEqual(result["dimensions"]["Budget"]["points"], 18)


class TestHighFlagCap(unittest.TestCase):
    def test_pay_when_paid_never_hot(self):
        text = (
            "Hello, my name is Laura Bennett. I manage a real estate company and we need "
            "a new website with property listings, search filters, and a contact form. "
            "Our budget is $800 and we need it by 15 December 2026. One condition: you will "
            "be paid when our client pays us, after the project is delivered and approved by "
            "them. Please let me know if you accept these terms. laura@example.com. Thank you."
        )
        result = score(text)
        self.assertLessEqual(result["score"], 54)
        self.assertIn(result["verdict"], ("Cold", "Reject"))

    def test_no_high_flag_no_cap(self):
        result = score(HOT)
        self.assertGreater(result["score"], 75)


class TestGradesAndVerdicts(unittest.TestCase):
    def test_grade_boundaries(self):
        self.assertEqual(grade_for(95), "A")
        self.assertEqual(grade_for(80), "B")
        self.assertEqual(grade_for(65), "C")
        self.assertEqual(grade_for(50), "D")
        self.assertEqual(grade_for(20), "F")

    def test_verdict_boundaries(self):
        self.assertEqual(verdict_for(90)[0], "Hot")
        self.assertEqual(verdict_for(60)[0], "Warm")
        self.assertEqual(verdict_for(40)[0], "Cold")
        self.assertEqual(verdict_for(10)[0], "Reject")


class TestQualifyText(unittest.TestCase):
    def test_qualify_text_returns_all_parts(self):
        facts, result, reply, questions = qualify_text(HOT, PROFILE, ref=REF)
        self.assertEqual(result["verdict"], "Hot")
        self.assertIn("Sarah", reply)
        self.assertIn("$1,200.00", reply)
        self.assertIsInstance(questions, list)


if __name__ == "__main__":
    unittest.main()
