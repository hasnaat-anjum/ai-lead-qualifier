"""End-to-end CLI tests (qualify, batch, leads, stats, profile, demo)."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from lead_qualifier.cli import main


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = os.path.join(self.tmp.name, "leads.json")
        self.profile = os.path.join(self.tmp.name, "profile.json")
        self.base = ["--store", self.store, "--profile", self.profile]

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(self.base + argv)
        return code, buffer.getvalue()


class TestQualifyCli(CliTestCase):
    def test_qualify_text(self):
        code, out = self.run_cli(["qualify", "Hello, my name is Sarah. I need a website. "
                              "Budget $1,200, deadline 20 December 2026. sarah@example.com."])
        self.assertEqual(code, 0)
        self.assertIn("Verdict: Hot", out)
        self.assertIn("Suggested reply", out)

    def test_qualify_json(self):
        code, out = self.run_cli(["qualify", "--format", "json",
                              "Hi, I need a logo. What is your price?"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("score", data)
        self.assertIn("reply", data)
        self.assertIn("questions", data)

    def test_qualify_markdown(self):
        code, out = self.run_cli(["qualify", "--format", "md",
                              "Hi, I need a logo. Budget $500."])
        self.assertEqual(code, 0)
        self.assertIn("# Lead Qualification Report", out)

    def test_qualify_empty_rejected(self):
        code, out = self.run_cli(["qualify", "   "])
        self.assertEqual(code, 2)

    def test_qualify_saves_lead(self):
        code, out = self.run_cli(["qualify", "--save", "Hello, I need a website. Budget $900."])
        self.assertEqual(code, 0)
        self.assertIn("Saved as lead #1", out)
        with open(self.store, encoding="utf-8") as handle:
            store = json.load(handle)
        self.assertEqual(len(store["leads"]), 1)


class TestBatchCli(CliTestCase):
    def test_batch_csv(self):
        csv_path = os.path.join(self.tmp.name, "in.csv")
        with open(csv_path, "w", encoding="utf-8") as handle:
            handle.write("name,source,inquiry\n")
            handle.write('Sarah,referral,"Hello, I need a website. Budget $1,200."\n')
            handle.write('Mark,email,"Hi, need a logo. What is your price?"\n')
        out_path = os.path.join(self.tmp.name, "report.md")
        code, out = self.run_cli(["batch", "--input", csv_path, "--output", out_path])
        self.assertEqual(code, 0)
        self.assertIn("Qualified 2 leads", out)
        with open(out_path, encoding="utf-8") as handle:
            report = handle.read()
        self.assertIn("Batch Report", report)
        self.assertIn("Hot", report)

    def test_batch_missing_file(self):
        code, out = self.run_cli(["batch", "--input", os.path.join(self.tmp.name, "nope.csv")])
        self.assertEqual(code, 2)

    def test_batch_missing_column(self):
        csv_path = os.path.join(self.tmp.name, "bad.csv")
        with open(csv_path, "w", encoding="utf-8") as handle:
            handle.write("name,email\nSarah,sarah@example.com\n")
        code, out = self.run_cli(["batch", "--input", csv_path])
        self.assertEqual(code, 2)

    def test_batch_saves_leads(self):
        csv_path = os.path.join(self.tmp.name, "in.csv")
        with open(csv_path, "w", encoding="utf-8") as handle:
            handle.write("inquiry\n\"Hello, I need a website. Budget $1,200.\"\n")
        code, out = self.run_cli(["batch", "--input", csv_path, "--save"])
        self.assertEqual(code, 0)
        with open(self.store, encoding="utf-8") as handle:
            store = json.load(handle)
        self.assertEqual(len(store["leads"]), 1)


class TestLeadsCli(CliTestCase):
    def _seed(self):
        self.run_cli(["qualify", "--save", "Hello, I need a website. Budget $1,200."])

    def test_list_empty(self):
        code, out = self.run_cli(["leads", "list"])
        self.assertEqual(code, 0)
        self.assertIn("No leads yet", out)

    def test_list_and_show(self):
        self._seed()
        code, out = self.run_cli(["leads", "list"])
        self.assertIn("Website Development", out)
        code, out = self.run_cli(["leads", "show", "1"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["id"], 1)

    def test_update_and_note(self):
        self._seed()
        code, out = self.run_cli(["leads", "update", "1", "--to", "replied", "--note", "Sent quote"])
        self.assertEqual(code, 0)
        self.assertIn("now replied", out)
        code, out = self.run_cli(["leads", "note", "1", "--note", "Called back"])
        self.assertEqual(code, 0)
        code, out = self.run_cli(["leads", "show", "1"])
        data = json.loads(out)
        self.assertEqual(data["status"], "replied")
        self.assertEqual(len(data["notes"]), 1)

    def test_update_invalid(self):
        self._seed()
        code, out = self.run_cli(["leads", "update", "1", "--to", "won"])
        self.assertEqual(code, 2)

    def test_stats(self):
        self._seed()
        code, out = self.run_cli(["stats"])
        self.assertEqual(code, 0)
        self.assertIn("Pipeline: 1 leads", out)


class TestProfileCli(CliTestCase):
    def test_show_default(self):
        code, out = self.run_cli(["profile", "show"])
        self.assertEqual(code, 0)
        self.assertIn("Hasnaat Anjum", out)
        self.assertIn("Website Development", out)

    def test_set_min_budget(self):
        code, out = self.run_cli(["profile", "set", "--min-budget", "$750"])
        self.assertEqual(code, 0)
        code, out = self.run_cli(["profile", "show"])
        self.assertIn("$750.00", out)

    def test_set_bad_budget(self):
        code, out = self.run_cli(["profile", "set", "--min-budget", "banana"])
        self.assertEqual(code, 2)

    def test_set_services(self):
        code, out = self.run_cli(["profile", "set", "--services", "SEO, Copywriting"])
        self.assertEqual(code, 0)
        code, out = self.run_cli(["profile", "show"])
        self.assertIn("SEO, Copywriting", out)


class TestDemoCli(CliTestCase):
    def test_demo(self):
        code, out = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Hot", out)
        self.assertIn("Reject", out)


if __name__ == "__main__":
    unittest.main()
