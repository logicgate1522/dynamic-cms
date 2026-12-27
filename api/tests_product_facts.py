import io
import json
import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from api import product_facts
from api.launch_check import run_launch_check
from api.models import BuiltInContent, ComponentData, PageSEO

FACTS = {"money": {"S$": {179, 299, "1669.50"}, "RM": {949, 1669}, "Rp": {2519000}}, "dates": {date(2027, 2, 5)}, "percents": {40}}


def facts():
    return FACTS


class Contradictions(TestCase):
    def wrong(self, text):
        return [w.split(" (")[0] for w in product_facts.contradictions(text, FACTS)]

    def test_what_is_true_passes(self):
        for text in ("S$179 instead of S$299.", "S$ 1,669.50 or S$1.669,50", "RM 1,669.00, RM\xa01,669 and Rp 2.519.000.", "Pre-order now: 40% off, delivery from 5 February 2027.", "It ships on February 5th.",
                     "Founded on 2 February 2019.", "Made of 60% cotton.", "Prayer at 5.30, 24% of the page", "FARM 12", "US$20", "Deliveries may take 3 to 5 days."):
            self.assertEqual(self.wrong(text), [], text)

    def test_what_the_shop_does_not_have_is_named(self):
        self.assertEqual(self.wrong("Pre-order prices are 45% below the regular price: S$179.40 and RM 1,001.40. Delivery from 2 February 2027."), ["S$179.40", "RM 1,001.40", "45%", "2 February 2027"])
        self.assertEqual(self.wrong("It ships on 5 February 2028"), ["5 February 2028"])
        self.assertEqual(self.wrong("Arrives Mar 3"), ["Mar 3"])

    @override_settings(PRODUCT_FACTS="api.tests_product_facts.facts")
    def test_every_stored_text_is_compared_and_hidden_ones_are_not(self):
        ComponentData.objects.create(name="faq", data={"items": [{"answer": "Only S$1."}, {"_hidden": True, "answer": "Only S$2."}]})
        BuiltInContent.objects.create(name="faq", label="FAQ", paths=["/faq"], data={"title": "From S$3", "items": []})
        PageSEO.objects.create(path="shop", data={"metaDescription": "Now RM 5"})
        self.assertEqual({w for r in product_facts.report() for w in r["wrong"]}, {f"{x} (no price of the shop)" for x in ("S$1", "S$3", "RM 5")})
        item = next(i for i in run_launch_check()["items"] if i["id"] == "stale-facts")
        self.assertEqual((item["level"], len(item["where"])), ("warning", 3))

    @override_settings(PRODUCT_FACTS="")
    def test_without_a_shop_nothing_is_checked(self):
        ComponentData.objects.create(name="faq", data={"answer": "Only S$1."})
        self.assertFalse([i for i in run_launch_check()["items"] if i["id"] == "stale-facts"])


class PreparedCorrection(TestCase):
    def setUp(self):
        self.row = ComponentData.objects.create(name="faq", data={"items": [{"answer": "Only S$1."}, {"answer": "Same"}]})
        User = get_user_model()
        self.boss = User(**{User.USERNAME_FIELD: "boss", "is_staff": True})
        self.boss.save()
        self.file = tempfile.NamedTemporaryFile("w", suffix=".json")
        self.addCleanup(self.file.close)
        json.dump([{"block": "faq", "path": ["items", 0, "answer"], "from": "Only S$1.", "to": "See the shop."}], self.file)
        self.file.flush()

    def run_it(self, **how):
        call_command("cms_replace", self.file.name, stdout=io.StringIO(), **how)
        self.row.refresh_from_db()
        return self.row.data["items"][0]["answer"]

    def test_show_publish_and_undo(self):
        self.assertEqual(self.run_it(), "Only S$1.")
        with self.assertRaises(CommandError):
            self.run_it(apply=True)
        self.assertEqual(self.run_it(apply=True, by="boss"), "See the shop.")
        self.assertEqual([r.note for r in self.row.revisions.order_by("pk")], ["original", "prepared correction"])
        with self.assertRaises(CommandError):       # a second time: other words stand there now
            self.run_it(apply=True, by="boss")
        self.assertEqual(self.run_it(undo=True, by="boss"), "Only S$1.")
        self.assertEqual(self.row.data["items"][1], {"answer": "Same"})

    def test_a_draft_of_somebody_is_not_touched(self):
        ComponentData.objects.update(draft_data={"items": []})
        with self.assertRaises(CommandError):
            self.run_it(apply=True, by="boss")


def a_check_of_the_project(add):
    add("no-receipts", "blocker", "Customers can pay, but no receipt can be sent", "The mail key is missing.", "Set it.")


class ProjectChecks(TestCase):
    def test_a_project_adds_its_own_blockers(self):
        from api.launch_check import run_launch_check
        before = run_launch_check()["blockers"]
        with override_settings(LAUNCH_CHECKS=["api.tests_product_facts.a_check_of_the_project"]):
            result = run_launch_check()
        self.assertEqual((result["blockers"], result["ready"]), (before + 1, False))
        self.assertIn("no-receipts", [i["id"] for i in result["items"]])
