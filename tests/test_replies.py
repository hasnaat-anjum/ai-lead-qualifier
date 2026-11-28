"""Tests for reply drafts and qualifying questions."""

import unittest
from datetime import date

from lead_qualifier.cli import qualify_text
from lead_qualifier.profile import DEFAULT_PROFILE
from lead_qualifier.replies import draft_reply, questions_to_ask

REF = date(2026, 11, 28)
PROFILE = dict(DEFAULT_PROFILE)


def qualify(text: str):
    return qualify_text(text, PROFILE, ref=REF)


class TestQuestions(unittest.TestCase):
    def test_missing_budget_and_timeline(self):
        facts, _r, _reply, questions = qualify(
            "Hi, I'm David. I run a clothing brand and need someone to manage Instagram.")
        self.assertIn("What budget have you set aside for this project?", questions)
        self.assertIn("When do you need this finished?", questions)

    def test_complete_lead_has_few_questions(self):
        facts, _r, _reply, questions = qualify(
            "Hello, my name is Sarah Mitchell. I run a bakery and need a website redesign "
            "with online ordering. Our budget is $1,200 and we need it by 20 December 2026. "
            "My friend Ayesha Khan recommended you. Reach me at sarah@example.com.")
        self.assertEqual(questions, [])

    def test_low_budget_prompts_scope_question(self):
        facts, _r, _reply, questions = qualify(
            "Hi, I'm David. I need SEO help for my store. Budget $100. My email is d@example.com.")
        self.assertTrue(any("below my usual minimum" in q for q in questions))


class TestDrafts(unittest.TestCase):
    def test_professional_draft_uses_facts(self):
        facts, result, _reply, _q = qualify(
            "Hello, my name is Sarah Mitchell. I need a website redesign. "
            "Budget $1,200, deadline 20 December 2026. sarah@example.com.")
        draft = draft_reply(facts, result, PROFILE, "professional")
        self.assertIn("Hi Sarah,", draft)
        self.assertIn("$1,200.00", draft)
        self.assertIn("20 December 2026", draft)
        self.assertIn("Hasnaat Anjum", draft)

    def test_short_draft_is_short(self):
        facts, result, _r, _q = qualify(
            "Hello, my name is Sarah. I need a website. Budget $1,200. sarah@example.com.")
        draft = draft_reply(facts, result, PROFILE, "short")
        self.assertLess(len(draft), 600)
        self.assertIn("Hi Sarah,", draft)

    def test_friendly_tone(self):
        facts, result, _r, _q = qualify(
            "Hello, my name is Sarah. I need a website. Budget $1,200. sarah@example.com.")
        draft = draft_reply(facts, result, PROFILE, "friendly")
        self.assertIn("Thanks so much", draft)

    def test_reject_gets_decline(self):
        facts, result, _r, _q = qualify(
            "Hey! Great exposure opportunity, we cannot pay right now but our app will be huge.")
        self.assertEqual(result["verdict"], "Reject")
        draft = draft_reply(facts, result, PROFILE, "professional")
        self.assertIn("not the right fit", draft)
        self.assertNotIn("quote", draft.lower())

    def test_no_invented_facts(self):
        # A lead with no name, budget or timeline must not get invented details.
        facts, result, _r, _q = qualify("Hi, need a logo. What is your price?")
        draft = draft_reply(facts, result, PROFILE, "professional")
        self.assertIn("Hi there,", draft)
        self.assertNotIn("$", draft)


if __name__ == "__main__":
    unittest.main()
