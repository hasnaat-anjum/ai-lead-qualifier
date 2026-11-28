"""Tests for the lead pipeline store (atomic JSON, workflow, stats)."""

import json
import os
import tempfile
import unittest
from datetime import date

from lead_qualifier.cli import qualify_text
from lead_qualifier.profile import DEFAULT_PROFILE
from lead_qualifier.store import (add_lead, add_note, compute_stats, get_lead,
                                  load_store, save_store, update_status)

PROFILE = dict(DEFAULT_PROFILE)
REF = date(2026, 11, 28)

HOT = ("Hello, my name is Sarah Mitchell. I run a bakery and need a website redesign "
       "with online ordering. Our budget is $1,200 and we need it by 20 December 2026. "
       "Reach me at sarah@example.com.")


def make_lead(text=HOT):
    facts, result, _reply, _q = qualify_text(text, PROFILE, ref=REF)
    return facts, result


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "leads.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_load_roundtrip(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        save_store(store, self.path)
        loaded = load_store(self.path)
        self.assertEqual(len(loaded["leads"]), 1)
        self.assertEqual(loaded["leads"][0]["id"], lead["id"])
        self.assertEqual(loaded["leads"][0]["verdict"], "Hot")
        self.assertEqual(loaded["leads"][0]["status"], "new")

    def test_ids_increment(self):
        store = load_store(self.path)
        facts, result = make_lead()
        first = add_lead(store, facts, result)
        second = add_lead(store, facts, result)
        self.assertEqual(second["id"], first["id"] + 1)

    def test_backup_created_on_second_save(self):
        store = load_store(self.path)
        facts, result = make_lead()
        add_lead(store, facts, result)
        save_store(store, self.path)
        save_store(store, self.path)
        self.assertTrue(os.path.exists(self.path + ".bak"))

    def test_valid_transition(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        updated = update_status(store, lead["id"], "replied", "Sent quote")
        self.assertEqual(updated["status"], "replied")
        self.assertEqual(len(updated["history"]), 2)

    def test_invalid_transition_rejected(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        with self.assertRaises(ValueError):
            update_status(store, lead["id"], "won")

    def test_unknown_status_rejected(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        with self.assertRaises(ValueError):
            update_status(store, lead["id"], "maybe")

    def test_unknown_lead_rejected(self):
        store = load_store(self.path)
        with self.assertRaises(ValueError):
            update_status(store, 99, "replied")

    def test_lost_lead_can_return(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        update_status(store, lead["id"], "replied")
        update_status(store, lead["id"], "lost")
        revived = update_status(store, lead["id"], "replied")
        self.assertEqual(revived["status"], "replied")

    def test_notes(self):
        store = load_store(self.path)
        facts, result = make_lead()
        lead = add_lead(store, facts, result)
        add_note(store, lead["id"], "Called, very keen.")
        self.assertEqual(get_lead(store, lead["id"])["notes"][0]["text"],
                         "Called, very keen.")

    def test_stats(self):
        store = load_store(self.path)
        facts, result = make_lead()
        hot = add_lead(store, facts, result)
        update_status(store, hot["id"], "replied")
        update_status(store, hot["id"], "quoted")
        update_status(store, hot["id"], "won")
        facts2, result2 = make_lead(
            "Hi, need a logo. What is your price? I need it fast.")
        cold = add_lead(store, facts2, result2)
        update_status(store, cold["id"], "replied")
        update_status(store, cold["id"], "lost")
        stats = compute_stats(store)
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["won"], 1)
        self.assertEqual(stats["lost"], 1)
        self.assertEqual(stats["win_rate"], 50.0)
        self.assertEqual(stats["by_verdict"]["Hot"], 1)
        self.assertIsNotNone(stats["avg_score_won"])

    def test_stats_empty_store(self):
        stats = compute_stats(load_store(self.path))
        self.assertEqual(stats["total"], 0)
        self.assertIsNone(stats["win_rate"])


if __name__ == "__main__":
    unittest.main()
