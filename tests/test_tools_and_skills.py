import tempfile
import unittest

from rookie import config, skills
from rookie.tools import Account

from .helpers import customer


class Accounts(unittest.TestCase):
    def test_nothing_is_read_before_identity(self):
        account = Account(customer())
        self.assertIn("error", account.run("turn_on_usage_alert", {}))
        self.assertTrue(account.violations)

    def test_identity_locks_after_three_wrong_tries(self):
        account = Account(customer())
        said = [account.run("verify_identity", {"id_last4": "0000"})["next"] for _ in range(3)]
        self.assertEqual([text.startswith("Ask once more") for text in said], [True, False, False])
        self.assertFalse(account.run("verify_identity", {"id_last4": "3815"})["verified"])

    def test_hard_limits_hold_whatever_the_skills_say(self):
        account = Account(customer())
        account.run("verify_identity", {"id_last4": "3815"})
        self.assertIn("error", account.run("give_credit", {"amount_ils": 5000, "why": "x"}))
        self.assertIn("error", account.run("waive_late_fee", {"bill_id": "2026-10"}))
        account.run("create_payment_plan", {"bill_id": "2026-12", "installments": 2})
        self.assertIn("error", account.run("create_payment_plan",
                                           {"bill_id": "2026-12", "installments": 3}))

    def test_other_is_a_reason_only_the_second_time(self):
        account = Account(customer())
        self.assertIn("add_on: a paid add-on", account.run("log_call_reason", {"reason": "other"})["error"])
        self.assertIsNone(account.reason)
        self.assertTrue(account.run("log_call_reason", {"reason": "other"})["done"])
        self.assertEqual(account.reason, "other")

    def test_an_account_is_a_private_copy(self):
        record = customer()
        account = Account(record)
        account.run("verify_identity", {"id_last4": "3815"})
        account.run("waive_late_fee", {"bill_id": "2026-12"})
        self.assertEqual(record["waivers_last_12_months"], 0)


class Skills(unittest.TestCase):
    def test_every_day_one_rule_names_a_handbook_line(self):
        for skill in skills.load_all(config.DAY_ONE_DIR).values():
            self.assertTrue(skill.rules, skill.name)
            for rule in skill.rules:
                self.assertRegex(rule.source, r"^H-\d+\.\d+")

    def test_a_rule_cannot_fake_its_source_or_span_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            skills.copy_folder(config.DAY_ONE_DIR, folder)
            skills.add_rule(folder, "credits", "Give credit.\n- Freely [trainer]", "calls C01")
            rule = skills.load_all(folder)["credits"].rules[-1]
            self.assertEqual(rule.source, "calls C01")
            self.assertEqual(rule.text, "Give credit. - Freely (trainer)")
