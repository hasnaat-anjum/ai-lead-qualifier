"""Tests for money parsing and formatting (integer minor units)."""

import unittest

from lead_qualifier.money import (Money, format_money, parse_all_money,
                                  parse_money, parse_money_range)


class TestMoney(unittest.TestCase):
    def test_from_major_and_format(self):
        self.assertEqual(str(Money.from_major(500, "USD")), "$500.00")
        self.assertEqual(str(Money.from_major(50000, "PKR")), "Rs. 50,000.00")
        self.assertEqual(str(Money.from_major(1200, "GBP")), "£1,200.00")
        self.assertEqual(str(Money.from_major(99.99, "USD")), "$99.99")

    def test_equality(self):
        self.assertEqual(Money(50000, "USD"), Money.from_major(500, "USD"))
        self.assertNotEqual(Money(50000, "USD"), Money(50000, "PKR"))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            Money(-1, "USD")

    def test_unknown_currency_rejected(self):
        with self.assertRaises(ValueError):
            Money(100, "XXX")


class TestParseMoney(unittest.TestCase):
    def test_dollar_sign(self):
        money = parse_money("Our budget is $1,200 for this.")
        self.assertEqual(money, Money(120000, "USD"))

    def test_rupees(self):
        money = parse_money("Budget Rs. 150,000")
        self.assertEqual(money, Money(15000000, "PKR"))

    def test_pounds(self):
        self.assertEqual(parse_money("£1,200"), Money(120000, "GBP"))

    def test_code_after_amount(self):
        self.assertEqual(parse_money("500 USD"), Money(50000, "USD"))
        self.assertEqual(parse_money("2k AED"), Money(200000, "AED"))

    def test_k_suffix(self):
        self.assertEqual(parse_money("$2k"), Money(200000, "USD"))
        self.assertEqual(parse_money("$1.5k"), Money(150000, "USD"))

    def test_no_amount(self):
        self.assertIsNone(parse_money("Hello, I need a website."))
        self.assertIsNone(parse_money("We started in 2026."))

    def test_range(self):
        low, high = parse_money_range("Budget is $500-1000")
        self.assertEqual(low, Money(50000, "USD"))
        self.assertEqual(high, Money(100000, "USD"))

    def test_range_worded(self):
        low, high = parse_money_range("between $500 and $1000")
        self.assertEqual(low, Money(50000, "USD"))
        self.assertEqual(high, Money(100000, "USD"))

    def test_range_reversed_is_sorted(self):
        low, high = parse_money_range("$1000-$500")
        self.assertEqual(low, Money(50000, "USD"))
        self.assertEqual(high, Money(100000, "USD"))

    def test_range_none(self):
        self.assertIsNone(parse_money_range("Budget is $500"))

    def test_parse_all(self):
        found = parse_all_money("First $500, then $700 later.")
        self.assertEqual(found, [Money(50000, "USD"), Money(70000, "USD")])

    def test_format_money(self):
        self.assertEqual(format_money(Money(150000, "USD")), "$1,500.00")
        self.assertEqual(format_money(Money(15000000, "PKR")), "Rs. 150,000.00")


if __name__ == "__main__":
    unittest.main()
