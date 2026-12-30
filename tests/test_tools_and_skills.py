import tempfile
import unittest

from rookie import config, skills
from rookie.tools import REASONS, Account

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

    def test_a_credit_has_one_cap_for_the_whole_call(self):
        account = Account(customer())
        account.run("verify_identity", {"id_last4": "3815"})
        for amount in (True, 30.5, 30.0, "30", None, 0, -5, 101, float("nan")):
            with self.subTest(amount):
                self.assertIn("error", account.run("give_credit", {"amount_ils": amount, "why": "x"}))
        for amount, given in ((60, True), (60, True), (41, False), (40, True), (1, False)):
            self.assertEqual("done" in account.run("give_credit", {"amount_ils": amount, "why": "x"}), given)
        self.assertEqual(account.actions, [["credit", 60], ["credit", 40]])        # the same one again is one credit

    def test_a_plan_has_a_whole_number_of_payments(self):
        account = Account(customer())
        account.run("verify_identity", {"id_last4": "3815"})
        for number in (2.0, 2.5, True, "2", None, 1, 4):
            with self.subTest(number):
                plan = {"bill_id": "2026-12", "installments": number}
                self.assertIn("error", account.run("create_payment_plan", plan))
        self.assertEqual(account.actions, [])

    def test_a_new_customer_has_fewer_bills(self):
        for count, words in ((3, "latest bill ₪144, the one before ₪119, late"), (1, "company, latest bill ₪144, late"),
                             (0, "company, late fees")):
            record = customer()
            record["bills"] = record["bills"][-count:] if count else []
            self.assertIn(words, Account(record).in_short())

    def test_what_changed_on_the_bill(self):
        plan, late = ["Flex 50GB", 119], ["Late payment fee", 25]
        same = ", everything else is as before"
        for before, now, words in (([plan], [plan, late], f"new on the latest bill: Late payment fee ₪25{same}"),
                                   ([plan, late], [plan], f"no longer on the latest bill: Late payment fee ₪25{same}"),
                                   ([plan], [["Flex 50GB", 129]], f"Flex 50GB is ₪129 now and was ₪119{same}"),
                                   ([plan], [plan, late, late], f"new on the latest bill: Late payment fee ₪50{same}"),
                                   ([plan], [plan], "nothing new on the latest bill"),
                                   (None, [plan], "this is the first bill"), (None, None, "there is no bill yet")):
            bills = [{"id": "2026-1", "lines": lines, "late_days": 0} for lines in (before, now) if lines]
            with self.subTest(words):
                self.assertEqual(Account({**customer(), "bills": bills}).what_changed(), words)

    def test_a_discount_is_lost_when_the_latest_bill_has_it_no_more(self):
        plan, less, late = ["Flex 50GB", 119], ["Introductory discount", -40], ["Late payment fee", 25]
        for bills, lost in (([[plan, less], [plan, less], [plan]], True), ([[plan, less], [plan], [plan]], True),
                            ([[plan], [plan], [plan, late]], False), ([[plan, late], [plan]], False),
                            ([[plan, less], [plan, less]], False), ([[plan], [plan, less]], False),    # it goes on
                            ([[plan]], False), ([[plan, less]], False), ([], False)):
            bills = [{"id": f"2026-{n}", "lines": lines, "late_days": 0} for n, lines in enumerate(bills)]
            with self.subTest([bill["lines"] for bill in bills]):
                self.assertEqual(Account({**customer(), "bills": bills}).lost_a_discount(), lost)

    def test_a_bill_shows_if_the_phone_was_used_abroad(self):
        plan, late = ["Flex 50GB", 119], ["Late payment fee", 25]
        calls, trip, bundle = ["International calls add-on", 50], ["Roaming, Italy, 2 days", 66], ["Travel bundle", 49]
        for bills, abroad in (([[plan], [plan, trip]], True), ([[plan, trip], [plan]], True), ([[plan, bundle]], True),
                              ([[plan], [plan, calls]], False), ([[plan, late]], False), ([], False)):
            bills = [{"id": f"2026-{n}", "lines": lines, "late_days": 0} for n, lines in enumerate(bills)]
            with self.subTest([bill["lines"] for bill in bills]):
                self.assertEqual(Account({**customer(), "bills": bills}).was_abroad(), abroad)

    def test_a_bill_shows_if_there_is_an_add_on_to_take_off(self):
        plan, late, calls = ["Flex 50GB", 119], ["Late payment fee", 25], ["International calls add-on", 50]
        for bills, shows in (([[plan], [plan, calls]], True), ([[plan], [plan, calls, late]], False), ([], False),
                             ([[plan, calls], [plan]], False), ([[plan, late], [plan, calls]], False),
                             ([[plan, late]], False)):
            bills = [{"id": f"2026-{n}", "lines": lines, "late_days": 0} for n, lines in enumerate(bills)]
            with self.subTest([bill["lines"] for bill in bills]):
                self.assertEqual(Account({**customer(), "bills": bills}).has_an_add_on(), shows)

    def test_the_bills_can_speak_against_a_call_reason(self):
        plan, less = ["Flex 50GB", 119], ["Introductory discount", -40]
        late, abroad = ["Late payment fee", 25], ["Roaming, London, 4 days", 132]       # the "on" of "add_on" is in it
        data, extra = ["Extra data, 3 GB", 30], ["International calls add-on", 50]
        about = {"late_fee": late, "roaming": abroad, "extra_data": data, "add_on": extra}
        for name, line in about.items():
            others = {*about, "promo_ended"} - {name}
            since = dict.fromkeys(others - {"late_fee"}, "late_fee")
            for bills, better in (([[plan], [plan, line]], dict.fromkeys(others, name)),
                                  ([[plan, line], [plan], [plan, late]], since),
                                  ([[plan, line], [plan, line]], {}), ([[plan, line], [plan]], {})):
                self.assertEqual(self._better(*bills), better)
        self.assertEqual(self._better([plan, less], [plan]), dict.fromkeys(about, "promo_ended"))
        self.assertEqual(self._better([plan], [plan, ["Paper bill", 9]]), {})       # there is no call reason for that
        for bills in ([], [[plan, late]]):
            self.assertEqual(self._better(*bills), {})

    def _better(self, *bills) -> dict:
        bills = [{"id": f"2026-{n}", "lines": lines, "late_days": 0} for n, lines in enumerate(bills)]
        account = Account({**customer(), "bills": bills})
        better = {reason: account.better_reason(reason) for reason in (*REASONS, "billing")}
        return {reason: other for reason, other in better.items() if other}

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
