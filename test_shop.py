import subprocess
import sys
import unittest
from shop import Shop


class Tests(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.n, _, self.price = self.shop.reserve(2)

    def test_purchase(self):
        self.assertEqual(self.price, 25)
        self.shop.simulate_payment(self.n)
        self.assertEqual(self.shop.deliver(self.n), "DEMO-A1")
        self.assertEqual(self.shop.catalog()[1][-1], 0)

    def test_early(self):
        with self.assertRaises(ValueError):
            self.shop.deliver(self.n)

    def test_duplicate(self):
        self.shop.simulate_payment(self.n)
        self.shop.deliver(self.n)
        for action in (self.shop.deliver, self.shop.simulate_payment, self.shop.cancel):
            with self.assertRaises(ValueError):
                action(self.n)

    def test_reservation(self):
        with self.assertRaises(ValueError):
            self.shop.reserve(2)
        self.shop.cancel(self.n)
        with self.assertRaises(ValueError):
            self.shop.simulate_payment(self.n)
        self.assertEqual(self.shop.catalog()[1][-1], 1)

    def test_cli(self):
        output = subprocess.check_output(
            [sys.executable, "-X", "utf8", "bot.py"],
            input="۲\nخیر\n۲\nبله\n۲\n۰\n", encoding="utf8", timeout=5)
        self.assertIn("لغو شد", output)
        self.assertIn("موجودی تمام", output)
        self.assertEqual(output.count("DEMO-"), 1)
        self.assertLess(output.index("تأیید شد"), output.index("DEMO-"))
