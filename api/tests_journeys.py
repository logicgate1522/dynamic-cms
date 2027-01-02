"""Journeys (R36): first-party visits, stages, funnels, flows and privacy."""

import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase

from . import journeys as j
from .models import (ComponentData, Contact, JourneyEvent, JourneyFunnel, JourneySalt, JourneySession, JourneyVisitor,
                     SiteSettings, TrackingScan)

User = get_user_model()
ORIGIN = "https://acme.test"
PHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
DESK_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


class JourneyBase(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.admin = User.objects.create_user(username="admin", password="pass1234", is_staff=True)
        self.staff = self.client_class()
        self.staff.force_authenticate(user=self.admin)
        SiteSettings.objects.update_or_create(pk=1, defaults={"data": {
            "organization": {"name": "Acme Ltd"}, "seoDefaults": {"siteUrl": ORIGIN, "locale": "en_GB"},
            "collections": {"services": {"label": "Service", "plural": "Services", "indexPath": "/services",
                                         "pathPrefix": "/services", "pageType": "service"}}}})
        ComponentData.objects.create(name="form-enquiry", data={"fields": [{"name": "name", "type": "text"}, {"name": "email", "type": "email"}]})
        ComponentData.objects.create(name="form-coverage", data={"fields": [{"name": "postcode", "type": "text"}]})  # not an enquiry
        TrackingScan.objects.update_or_create(pk=1, defaults={"data": {"pages": [
            {"path": "/", "title": "Home"}, {"path": "/services/payroll", "title": "Payroll"},
            {"path": "/blog/tips", "title": "Tips"}, {"path": "/contact", "title": "Contact", "forms": [{"name": "enquiry"}]}]}})

    def send(self, events, k=None, consent=False, ua=DESK_UA, origin=ORIGIN, ctx=None, **extra):
        now = timezone.now().timestamp() * 1000
        headers = {k: extra.pop(k) for k in list(extra) if k.startswith("HTTP_")}
        body = {"k": k, "s": "tab12345", "consent": {"analytics": consent}, "c": ctx or {"ref": "https://www.google.com/", "lang": "en-GB"},
                "e": [{"n": n, "p": p, "t": now + i, "d": d} for i, (n, p, d) in enumerate(events)], **extra}
        return self.client.generic("POST", "/api/journeys/collect/", json.dumps(body), content_type="text/plain",
                                   HTTP_ORIGIN=origin, HTTP_USER_AGENT=ua, REMOTE_ADDR="203.0.113.9", **headers)


class CollectTests(JourneyBase):
    def test_a_visit_is_stored_step_by_step_without_personal_data(self):
        r = self.send([("page_view", "/", {"page_title": "Home"}),
                       ("cta_click", "/", {"cta_label": "Email jane@x.com or call 07700 900123", "block": "home-hero"}),
                       ("page_view", "/contact?utm_source=x", {})])
        self.assertEqual(r.status_code, 204)
        s = JourneySession.objects.get()
        self.assertEqual((s.pages, s.events, s.landing_path, s.exit_path), (2, 3, "/", "/contact"))
        self.assertEqual((s.channel, s.source, s.device), ("organic_search", "google", "desktop"))
        steps = list(s.steps.values_list("name", "label", "block"))
        self.assertEqual(steps[1][0], "cta_click")
        self.assertNotIn("jane@x.com", steps[1][1])
        self.assertNotIn("07700", steps[1][1])
        self.assertEqual(steps[1][2], "home-hero")
        # Nothing that identifies the browser is kept: no IP, no user agent.
        dump = json.dumps(list(JourneySession.objects.values()), default=str) + json.dumps(list(JourneyVisitor.objects.values()), default=str)
        self.assertNotIn("203.0.113.9", dump)
        self.assertNotIn("Chrome/131", dump)

    def test_without_consent_the_key_changes_every_day_and_is_not_remembered(self):
        self.send([("page_view", "/", {})])
        self.send([("page_view", "/services/payroll", {})])
        self.assertEqual(JourneyVisitor.objects.count(), 1)
        self.assertEqual(JourneySession.objects.count(), 1)  # one visit, joined up without a cookie
        v = JourneyVisitor.objects.get()
        self.assertFalse(v.remembered)
        JourneySalt.objects.all().delete()
        cache.clear()  # a new day: a new salt
        self.send([("page_view", "/", {})])
        self.assertEqual(JourneyVisitor.objects.count(), 2)

    def test_with_consent_a_returning_visitor_is_recognised(self):
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        JourneySession.objects.update(last_at=timezone.now() - timedelta(hours=2))
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        v = JourneyVisitor.objects.get()
        self.assertTrue(v.remembered)
        self.assertEqual(v.sessions, 2)
        self.assertNotEqual(v.key, "vid0123456789abcdef")  # only a hash is kept

    def test_a_consented_id_without_consent_is_ignored(self):
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=False)
        self.assertFalse(JourneyVisitor.objects.get().remembered)

    def test_bots_webdriver_foreign_origins_and_staff_are_not_counted(self):
        self.send([("page_view", "/", {})], ua="Googlebot/2.1 (+http://www.google.com/bot.html)")
        self.send([("page_view", "/", {})], w=True)
        self.assertEqual(self.send([("page_view", "/", {})], origin="https://evil.test").status_code, 403)
        self.client.force_login(self.admin)
        self.send([("page_view", "/", {})])
        self.assertEqual(JourneySession.objects.count(), 0)

    def test_oversized_and_malformed_bodies_are_refused(self):
        r = self.client.generic("POST", "/api/journeys/collect/", "x" * (j.MAX_BODY + 10), content_type="text/plain",
                                HTTP_ORIGIN=ORIGIN, HTTP_USER_AGENT=DESK_UA)
        self.assertEqual(r.status_code, 413)
        r = self.client.generic("POST", "/api/journeys/collect/", "{", content_type="text/plain", HTTP_ORIGIN=ORIGIN, HTTP_USER_AGENT=DESK_UA)
        self.assertEqual(r.status_code, 400)
        self.send([("drop_table", "/", {}), ("page_view", "/admin/pages", {})])
        self.assertEqual(JourneySession.objects.count(), 0)  # unknown names and excluded paths open no visit

    def test_switched_off_or_cookieless_off_stores_nothing_without_consent(self):
        site = SiteSettings.objects.get(pk=1)
        site.data["journeys"] = {"cookieless": False}
        site.save()
        self.send([("page_view", "/", {})])
        self.assertEqual(JourneySession.objects.count(), 0)
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        self.assertEqual(JourneySession.objects.count(), 1)
        site.data["journeys"] = {"enabled": False}
        site.save()
        JourneySession.objects.all().delete()
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        self.assertEqual(JourneySession.objects.count(), 0)

    def test_reading_time_and_scroll_come_from_the_page_leave(self):
        self.send([("page_view", "/blog/tips", {})])
        self.send([("page_leave", "/blog/tips", {"ms": 42000, "scroll": 80})])
        self.send([("page_leave", "/blog/tips", {"ms": 45000, "scroll": 60})])
        s = JourneySession.objects.get()
        ev = s.steps.get(name="page_view")
        self.assertEqual((ev.ms, ev.scroll), (45000, 80))
        self.assertEqual((s.engaged_ms, s.max_scroll, s.stage), (45000, 80, 1))

    def test_a_page_leave_alone_never_opens_a_visit(self):
        self.send([("page_leave", "/", {"ms": 5000})])
        self.assertEqual(JourneySession.objects.count(), 0)

    def test_the_stage_ladder(self):
        self.send([("page_view", "/", {})])
        self.assertEqual(JourneySession.objects.get().stage, 0)
        self.send([("page_view", "/services/payroll", {})])
        self.assertEqual(JourneySession.objects.get().stage, 2)  # an offering page
        self.send([("page_view", "/contact", {})])
        self.assertEqual(JourneySession.objects.get().stage, 3)  # the booking page
        self.send([("form_start", "/contact", {"form_name": "enquiry"})])
        self.assertEqual(JourneySession.objects.get().stage, 4)
        self.send([("generate_lead", "/contact", {"form_name": "enquiry", "value": 120})])
        s = JourneySession.objects.get()
        self.assertEqual((s.stage, s.converted, s.value), (5, True, 120))
        self.assertEqual(set(s.stage_at), set(j.STAGES[1:]))

    def test_a_new_campaign_click_starts_a_new_visit(self):
        self.send([("page_view", "/", {})])
        self.send([("page_view", "/", {})], ctx={"landing": True, "utm": {"source": "google", "medium": "cpc", "campaign": "spring"}, "click": ["gclid"]})
        self.assertEqual(JourneySession.objects.count(), 2)
        paid = JourneySession.objects.get(campaign="spring")
        self.assertEqual((paid.channel, paid.click), ("paid_search", "gclid"))


class ClassifyTests(APITestCase):
    def test_channels(self):
        c = lambda ref="", utm=None, clicks=(), app="": j.classify(ref, utm or {}, list(clicks), app, ("acme.test",))[0]
        self.assertEqual(c(clicks=["gclid"]), "paid_search")
        self.assertEqual(c(utm={"source": "facebook", "medium": "paid_social"}), "paid_social")
        self.assertEqual(c(ref="https://l.facebook.com/", clicks=["fbclid"]), "organic_social")
        self.assertEqual(c(ref="https://chatgpt.com/"), "ai")
        self.assertEqual(c(ref="https://www.bing.com/search"), "organic_search")
        self.assertEqual(c(utm={"medium": "email", "source": "newsletter"}), "email")
        self.assertEqual(c(ref="https://acme.test/other"), "direct")  # our own pages are not a referrer
        self.assertEqual(c(ref="https://blog.example.org/post"), "referral")
        self.assertEqual(c(app="Instagram"), "organic_social")
        self.assertEqual(c(), "direct")

    def test_devices(self):
        self.assertEqual(j.device_of(PHONE_UA)["device"], "mobile")
        self.assertEqual(j.device_of(PHONE_UA)["os"], "iOS")
        self.assertEqual(j.device_of(DESK_UA)["browser"], "Chrome")
        self.assertEqual(j.device_of("Mozilla/5.0 (iPhone) Instagram 300.0")["in_app"], "Instagram")


class ReportTests(JourneyBase):
    def visit(self, pages, lead=False, ua=DESK_UA, k=None, consent=False, ctx=None):
        events = [("page_view", p, {}) for p in pages]
        if lead:
            events += [("form_start", pages[-1], {"form_name": "enquiry"}), ("generate_lead", pages[-1], {"form_name": "enquiry"})]
        self.send(events, ua=ua, k=k, consent=consent, ctx=ctx)
        JourneySession.objects.update(last_at=timezone.now() - timedelta(hours=1))  # the next call is a new visit
        JourneySalt.objects.all().delete()
        cache.clear()

    def test_admin_only(self):
        for url in ("overview", "funnels", "flow", "pages", "visits", "live", "settings"):
            self.assertIn(self.client.get(f"/api/journeys/{url}/").status_code, (401, 403), url)

    def test_overview_ladder_channels_and_insights(self):
        for _ in range(12):
            self.visit(["/"])
        for _ in range(6):
            self.visit(["/", "/services/payroll", "/contact"], lead=True)
        data = self.staff.get("/api/journeys/overview/").json()
        self.assertEqual(data["kpis"]["visits"], 18)
        self.assertEqual(data["kpis"]["conversions"], 6)
        self.assertEqual(data["kpis"]["conversionRate"], 33.3)
        ladder = {s["key"]: s["reached"] for s in data["ladder"]}
        self.assertEqual((ladder["arrived"], ladder["interested"], ladder["converted"]), (18, 6, 6))
        self.assertEqual(data["channels"][0]["key"], "organic_search")
        self.assertTrue(data["insights"])
        self.assertEqual(len(data["daily"]), 30)

    def test_suggested_funnels_come_from_the_business(self):
        data = self.staff.get("/api/journeys/funnels/").json()
        keys = [f["key"] for f in data["funnels"]]
        self.assertIn("visit-to-enquiry", keys)
        self.assertIn("form-enquiry", keys)
        self.assertIn("reading-to-enquiry", keys)
        self.assertNotIn("form-coverage", keys)  # a form that asks for no email or phone is no lead
        self.assertTrue(all(f["auto"] for f in data["funnels"]))

    def test_a_funnel_counts_steps_in_order(self):
        self.visit(["/", "/services/payroll", "/contact"], lead=True)
        self.visit(["/", "/services/payroll"])
        self.visit(["/"])
        # Lead before the offering page: the order is wrong, so step 2 onward doesn't count.
        self.send([("page_view", "/", {}), ("generate_lead", "/", {"form_name": "enquiry"}), ("page_view", "/services/payroll", {})])
        f = self.staff.post("/api/journeys/funnels/", {"label": "Offer to lead", "steps": [
            {"label": "Home", "any": [{"event": "page_view", "path": "/"}]},
            {"label": "Offering", "any": [{"event": "page_view", "pageType": "service"}]},
            {"label": "Lead", "any": [{"event": "generate_lead"}]}]}, format="json")
        self.assertEqual(f.status_code, 201)
        rep = self.staff.get(f"/api/journeys/funnels/{f.json()['id']}/?breakdown=device").json()
        self.assertEqual([s["reached"] for s in rep["steps"]], [4, 3, 1])
        self.assertEqual(rep["rate"], 25.0)
        self.assertEqual(rep["steps"][2]["insteadWent"][0], {"path": "(left the site)", "count": 2})
        self.assertEqual(rep["breakdown"]["rows"][0]["key"], "desktop")

    def test_a_visitor_funnel_spans_visits(self):
        self.visit(["/blog/tips"], k="vid0123456789abcdef", consent=True)
        self.visit(["/services/payroll", "/contact"], lead=True, k="vid0123456789abcdef", consent=True)
        j.install_suggested()
        f = JourneyFunnel.objects.get(key="reading-to-enquiry")
        rep = self.staff.get(f"/api/journeys/funnels/{f.pk}/").json()
        self.assertEqual([s["reached"] for s in rep["steps"]], [1, 1, 1])

    def test_editing_an_automatic_funnel_keeps_it(self):
        j.install_suggested()
        f = JourneyFunnel.objects.get(key="visit-to-enquiry")
        r = self.staff.put(f"/api/journeys/funnels/{f.pk}/", {"label": "Our main funnel"}, format="json")
        self.assertEqual(r.status_code, 200)
        j.install_suggested()
        f.refresh_from_db()
        self.assertEqual((f.label, f.auto), ("Our main funnel", False))

    def test_funnel_validation(self):
        r = self.staff.post("/api/journeys/funnels/", {"label": "x", "steps": [{"any": [{"event": "nope"}]}]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("steps", r.json()["errors"])

    def test_flow_and_paths(self):
        for _ in range(3):
            self.visit(["/", "/services/payroll", "/contact"], lead=True)
        self.visit(["/", "/blog/tips"])
        data = self.staff.get("/api/journeys/flow/").json()
        labels = {(n["step"], n["label"]) for n in data["nodes"]}
        self.assertIn((0, "/"), labels)
        self.assertIn((1, "/services/payroll"), labels)
        self.assertIn((3, "✓ Converted"), labels)
        self.assertEqual(data["paths"][0]["pages"], ["/", "/services/payroll", "/contact"])
        self.assertEqual(data["paths"][0]["rate"], 100.0)
        before = self.staff.get("/api/journeys/flow/?mode=converting").json()
        self.assertEqual(before["journeys"], 3)

    def test_pages_show_which_pages_convert(self):
        for _ in range(10):
            self.visit(["/", "/services/payroll"], lead=True)
        for _ in range(10):
            self.visit(["/", "/blog/tips"])
        rows = {p["path"]: p for p in self.staff.get("/api/journeys/pages/").json()["pages"]}
        self.assertEqual(rows["/services/payroll"]["conversionRate"], 100.0)
        self.assertEqual(rows["/services/payroll"]["lift"], 2.0)
        self.assertEqual(rows["/blog/tips"]["exits"], 10)

    def test_visits_and_one_visit_step_by_step(self):
        self.visit(["/", "/contact"], lead=True)
        self.visit(["/"])
        data = self.staff.get("/api/journeys/visits/?converted=1").json()
        self.assertEqual(data["total"], 1)
        sid = data["visits"][0]["sid"]
        detail = self.staff.get(f"/api/journeys/visits/{sid}/").json()
        self.assertEqual([s["name"] for s in detail["steps"]], ["page_view", "page_view", "form_start", "generate_lead"])
        self.assertEqual(self.staff.get("/api/journeys/visits/?stopped=0").json()["total"], 1)
        recent = self.staff.get("/api/journeys/visits/?order=recent").json()["visits"]
        self.assertEqual(recent[0]["lastAt"], max(v["lastAt"] for v in recent))

    def test_live(self):
        self.send([("page_view", "/contact", {})])
        data = self.staff.get("/api/journeys/live/").json()
        self.assertEqual(data["now"], 1)
        self.assertEqual(data["pagesOpen"][0]["path"], "/contact")
        self.assertEqual(data["feed"][0]["name"], "page_view")


class SettingsAndPrivacyTests(JourneyBase):
    def test_settings_are_private_and_validated(self):
        r = self.staff.put("/api/journeys/settings/", {"retentionDays": 5}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.staff.put("/api/journeys/settings/", {"retentionDays": 200, "stepRetentionDays": 90,
                                                       "stageLabels": {"ready": "Wants to book"}}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["stageLabels"]["ready"], "Wants to book")
        self.assertNotIn("journeys", self.client.get("/api/settings/site/").json())
        # A general settings save can't overwrite them.
        self.staff.patch("/api/settings/site/", {"journeys": {"enabled": False}}, format="json")
        self.assertTrue(j.settings_data()["enabled"])

    def test_retention_and_the_daily_salt_are_purged(self):
        self.send([("page_view", "/", {})])
        old = timezone.now() - timedelta(days=400)
        JourneySession.objects.update(last_at=old, started_at=old)
        JourneyEvent.objects.update(at=old)
        JourneyVisitor.objects.update(last_seen=old)
        JourneySalt.objects.update(day=(timezone.now() - timedelta(days=2)).date())
        j.purge()
        self.assertEqual((JourneySession.objects.count(), JourneyEvent.objects.count(), JourneyVisitor.objects.count(),
                          JourneySalt.objects.count()), (0, 0, 0, 0))

    def test_consent_withdrawn_forgets_the_visitor(self):
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        self.client.generic("POST", "/api/events/forget/", json.dumps({"vid": "vid0123456789abcdef"}), content_type="text/plain", HTTP_ORIGIN=ORIGIN)
        v = JourneyVisitor.objects.get()
        self.assertFalse(v.remembered)
        self.assertFalse(JourneySession.objects.get().remembered)
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        self.assertEqual(JourneyVisitor.objects.count(), 2)  # no longer recognised

    def test_a_contact_shows_and_erases_their_journeys(self):
        from .contacts import erase
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        contact = Contact.objects.create(email_norm="a@b.test")
        j.link_contact("vid0123456789abcdef", contact)
        self.assertEqual(len(j.contact_journeys(contact)), 1)
        erase(contact)
        self.assertEqual(JourneySession.objects.count(), 0)
        self.assertEqual(JourneyVisitor.objects.count(), 0)

    def test_the_nightly_job_purges(self):
        from .tracking_verify import nightly
        self.send([("page_view", "/", {})])
        JourneySession.objects.update(is_test=True, last_at=timezone.now() - timedelta(days=2))
        nightly()
        self.assertEqual(JourneySession.objects.count(), 0)


class LaunchCheckTests(JourneyBase):
    def ids(self):
        return {i["id"] for i in self.staff.get("/api/launch-check/").json()["items"]}

    def test_a_silent_journeys_and_no_funnels_are_named(self):
        self.assertTrue({"journeys-silent", "journeys-funnels"} <= self.ids())
        self.send([("page_view", "/", {})])
        j.install_suggested()
        self.assertFalse({"journeys-silent", "journeys-funnels"} & self.ids())
        self.staff.put("/api/journeys/settings/", {"enabled": False}, format="json")
        self.assertIn("journeys-off", self.ids())


from django.test import override_settings  # noqa: E402

from .tests_tracking import KEY, TrackingBase  # noqa: E402


@override_settings(TRACKING_INLINE_DELIVERY=False, TRACKING_SECRET_KEY=KEY)
class LeadJourneyTests(TrackingBase):
    def test_an_enquiry_with_consent_carries_the_visits_before_it(self):
        beacon = {"k": "vid-abcdef12", "consent": {"analytics": True}, "c": {"ref": "https://www.google.com/"},
                  "e": [{"n": "page_view", "p": "/services", "t": timezone.now().timestamp() * 1000, "d": {}}]}
        self.client.generic("POST", "/api/journeys/collect/", json.dumps(beacon), content_type="text/plain",
                            HTTP_ORIGIN="https://acme.test", HTTP_USER_AGENT=DESK_UA)
        r = self.client.post("/api/forms/quote/submit/", {
            "name": "Jo Smith", "email": "Jo@Acme.test", "business_type": "Limited company",
            "_cms": {"event_id": "evt-12345678", "consent": {"analytics": True}, "profile": {"vid": "vid-abcdef12"}, "page": "/contact"}},
            format="json")
        self.assertIn(r.status_code, (200, 201))
        contact = Contact.objects.get()
        self.assertEqual([v["landing"] for v in j.contact_journeys(contact)], ["/services"])


class ContactJourneyTests(JourneyBase):
    def test_detail_export_and_merge_carry_the_journeys(self):
        self.send([("page_view", "/", {})], k="vid0123456789abcdef", consent=True)
        keep, other = Contact.objects.create(email_norm="a@b.test"), Contact.objects.create(email_norm="c@d.test")
        j.link_contact("vid0123456789abcdef", other)
        self.assertEqual(len(self.staff.get(f"/api/contacts/{other.pk}/").json()["journeys"]), 1)
        exported = json.loads(self.staff.get(f"/api/contacts/{other.pk}/export/").content)
        self.assertEqual(exported["journeys"][0]["landing"], "/")
        self.staff.post(f"/api/contacts/{keep.pk}/merge/", {"other": other.pk}, format="json")
        self.assertEqual(len(j.contact_journeys(keep)), 1)


@override_settings(TRACKING_INLINE_DELIVERY=False, TRACKING_SECRET_KEY=KEY)
class ServerLeadTests(TrackingBase):
    """A stored enquiry is a step of its visit even when the browser's copy never arrives; a late copy is not counted twice."""

    def beacon(self, events, consent=False):
        body = {"k": "vid-abcdef12" if consent else None, "consent": {"analytics": consent}, "c": {"ref": ""},
                "e": [{"n": n, "p": p, "t": timezone.now().timestamp() * 1000, "d": d} for n, p, d in events]}
        return self.client.generic("POST", "/api/journeys/collect/", json.dumps(body), content_type="text/plain",
                                   HTTP_ORIGIN="https://acme.test", HTTP_USER_AGENT=DESK_UA)

    def submit(self, consent=False, eid="evt-87654321"):
        return self.client.post("/api/forms/quote/submit/", {
            "name": "Jo Smith", "email": "jo@acme.test", "business_type": "Limited company",
            "_cms": {"event_id": eid, "consent": {"analytics": consent}, "profile": {"vid": "vid-abcdef12"} if consent else {},
                     "page": "/contact"}}, format="json", HTTP_ORIGIN="https://acme.test", HTTP_USER_AGENT=DESK_UA)

    def test_the_lead_is_recorded_from_the_submission_without_consent(self):
        self.beacon([("page_view", "/contact", {})])
        self.assertIn(self.submit().status_code, (200, 201))
        s = JourneySession.objects.get()
        self.assertTrue(s.converted)
        lead = s.steps.get(name="generate_lead")
        self.assertEqual((lead.form, lead.path, lead.props.get("recorded")), ("quote", "/contact", "server"))
        self.beacon([("generate_lead", "/contact", {"form_name": "quote"})])  # the browser's copy, late
        self.assertEqual(s.steps.filter(name="generate_lead").count(), 1)

    def test_with_consent_too_and_never_a_new_visit(self):
        self.assertIn(self.submit(consent=True).status_code, (200, 201))
        self.assertEqual(JourneySession.objects.count(), 0)  # no open visit: nothing is invented
        from .models import FormSubmission
        FormSubmission.objects.all().delete()  # the form ignores the same email twice within a minute
        self.beacon([("page_view", "/contact", {})], consent=True)
        self.submit(consent=True, eid="evt-11112222")
        self.assertEqual(JourneySession.objects.get().steps.filter(name="generate_lead").count(), 1)


class PlainWordsTests(JourneyBase):
    """R36: each step reads as the action taken — the button's words and section, the question, the field they stopped at."""

    def setUp(self):
        super().setUp()
        ComponentData.objects.filter(name="form-enquiry").update(data={"label": "Free consultation", "fields": [
            {"name": "name", "type": "text", "label": "First name"}, {"name": "phone", "type": "tel", "label": "Mobile number"},
            {"name": "email", "type": "email", "label": "Email address"}]})

    def visit(self):
        self.send([
            ("page_view", "/", {"page_title": "Home | Acme Ltd"}),
            ("section_view", "/", {"block": "home-prices", "block_title": "Prices"}),
            ("cta_click", "/", {"block": "home-prices", "block_title": "Prices", "cta_label": "Book a call", "cta_target": "/contact"}),
            ("ui_click", "/", {"block": "home-prices", "block_title": "Prices", "click_text": "Monthly", "click_kind": "tab"}),
            ("rage_click", "/", {"click_text": "Next", "click_kind": "button", "count": 3}),
            ("faq_open", "/", {"block": "home-faq", "faq_question": "Do you travel to Honiton?"}),
            ("page_leave", "/", {"ms": 42000, "scroll": 64, "last_block": "home-faq", "last_block_title": "Questions"}),
            ("page_view", "/contact", {"page_title": "Contact"}),
            ("form_start", "/contact", {"form_name": "enquiry", "field": "name", "field_label": "First name"}),
            ("form_field", "/contact", {"form_name": "enquiry", "field": "name", "field_label": "First name"}),
            ("form_abandon", "/contact", {"form_name": "enquiry", "last_field": "name", "next_field": "phone", "filled": 1, "fields": 3}),
            ("page_leave", "/contact", {"ms": 20000, "scroll": 80}),
        ])
        return JourneySession.objects.get()

    def test_steps_read_as_actions(self):
        s = self.visit()
        d = self.staff.get(f"/api/journeys/visits/{s.sid}/").json()
        texts = [x["text"] for x in d["steps"]]
        self.assertIn("Opened “Home” (/)", texts)
        self.assertIn("Looked at the “Prices” section", texts)
        self.assertIn("Clicked “Book a call” in the “Prices” section", texts)
        self.assertIn("Opened the “Monthly” tab in the “Prices” section", texts)
        self.assertIn("Clicked “Next” again and again", texts)
        self.assertIn("Opened the question “Do you travel to Honiton?”", texts)
        self.assertIn("Started filling in the “Free consultation” form", texts)
        self.assertIn("Filled in “First name”", texts)
        self.assertIn("Left the “Free consultation” form unfinished — stopped at “Mobile number” (1 of 3 fields filled)", texts)
        home = d["steps"][0]
        self.assertEqual(home["detail"], "read for 42s, scrolled 64% down, last saw the “Questions” section")
        self.assertEqual(d["steps"][2]["detail"], "went to /contact")

    def test_where_they_stopped_and_why_each_stage(self):
        s = self.visit()
        d = self.staff.get(f"/api/journeys/visits/{s.sid}/").json()
        self.assertEqual(d["stopped"]["path"], "/contact")
        self.assertIn("Left from “Contact” after 20s on that page, 80% down", d["stopped"]["text"])
        self.assertIn("stopped at “Mobile number”", d["stopped"]["form"])
        stages = {x["key"]: x for x in d["stages"]}
        self.assertEqual(stages["ready"]["why"], "Clicked “Book a call” in the “Prices” section")
        self.assertEqual(stages["started"]["why"], "Started filling in the “Free consultation” form")
        self.assertTrue(all(x["means"] for x in d["stages"]))
        ladder = self.staff.get("/api/journeys/overview/").json()["ladder"]
        self.assertTrue(all(step["means"] for step in ladder))

    def test_visit_list_says_what_they_did(self):
        self.visit()
        row = self.staff.get("/api/journeys/visits/").json()["visits"][0]
        self.assertEqual(row["did"], "Clicked “Book a call” · Clicked “Next” again and again · Opened the question “Do you travel to Honiton?” · +2 more")

    def test_old_steps_use_the_site_facts(self):
        """A question recorded before its text was sent is named from the scan; a field from the form's definition."""
        TrackingScan.objects.update_or_create(pk=1, defaults={"data": {"pages": [
            {"path": "/", "title": "Home", "faqs": [{"question": "How much is it?", "block": "home-faq", "item": "questions.2"}]}]}})
        cache.clear()
        self.send([("page_view", "/", {}), ("faq_open", "/", {"block": "home-faq", "item": "questions.2"}),
                   ("form_abandon", "/", {"form_name": "enquiry", "last_field": "phone"})])
        d = self.staff.get(f"/api/journeys/visits/{JourneySession.objects.get().sid}/").json()
        texts = [x["text"] for x in d["steps"]]
        self.assertIn("Opened the question “How much is it?”", texts)
        self.assertIn("Left the “Free consultation” form unfinished — last filled “Mobile number”", texts)

    def test_field_values_never_kept(self):
        self.send([("page_view", "/", {}), ("form_field", "/", {"form_name": "enquiry", "field": "email", "field_label": "Email address", "value": "a@b.com"}),
                   ("ui_click", "/", {"click_text": "Call 07700 900123 now"})])
        steps = JourneySession.objects.get().steps.all()
        self.assertNotIn("a@b.com", json.dumps([s.props for s in steps]))
        self.assertNotIn("07700", json.dumps([s.props for s in steps]) + " ".join(s.label for s in steps))


class TownTests(JourneyBase):
    """R36: a visit records its town (from the host's headers or the IP-to-city file), never the IP."""

    def test_town_from_host_headers(self):
        self.send([("page_view", "/", {})], HTTP_CF_IPCOUNTRY="GB", HTTP_CF_REGION="England", HTTP_CF_IPCITY="Exeter")
        s = JourneySession.objects.get()
        self.assertEqual((s.country, s.region, s.city), ("GB", "England", "Exeter"))
        data = self.staff.get("/api/journeys/overview/").json()
        self.assertEqual(data["towns"][0]["key"], "Exeter")
        self.assertEqual(self.staff.get("/api/journeys/visits/?city=Exeter").json()["total"], 1)
        self.assertNotIn("203.0.113.9", json.dumps(self.staff.get(f"/api/journeys/visits/{s.sid}/").json()))

    def test_town_from_the_ip_file(self):
        from unittest import mock
        from . import geo

        class Reader:
            def get(self, ip):
                return {"country": {"iso_code": "GB"}, "subdivisions": [{"names": {"en": "England"}}], "city": {"names": {"en": "Axminster"}}} if ip == "203.0.113.9" else None

        with mock.patch.object(geo, "_db", return_value=Reader()):
            self.send([("page_view", "/", {})])
        self.assertEqual(JourneySession.objects.get().city, "Axminster")

    def test_update_command_never_breaks_a_start(self):
        import tempfile
        from io import StringIO
        from pathlib import Path
        from unittest import mock
        from django.core.management import call_command
        from django.test import override_settings
        with tempfile.TemporaryDirectory() as tmp, override_settings(GEOIP_DB_PATH=str(Path(tmp) / "city.mmdb")):
            err = StringIO()
            with mock.patch("api.management.commands.geoip_update._open", side_effect=OSError("offline")):
                call_command("geoip_update", stdout=StringIO(), stderr=err)
            self.assertIn("download failed", err.getvalue())
            self.assertFalse((Path(tmp) / "city.mmdb").exists())
            (Path(tmp) / "city.mmdb").write_bytes(b"old")
            out = StringIO()
            call_command("geoip_update", "--if-missing", stdout=out, stderr=StringIO())
            self.assertIn("kept", out.getvalue())


class ReadyStageTests(JourneyBase):
    """CMS-075: a page that only carries a form (a form at the foot of every page) is not "Ready to act"."""

    def test_only_booking_pages_mean_ready(self):
        class S:
            pages, engaged_ms = 1, 0
        maps = {"formPages": ["/contact", "/"], "readyPages": ["/contact"], "types": {}, "intents": {}}
        self.assertLess(j._stage_of("page_view", "/", "", "", [], S(), maps), 3)
        self.assertEqual(j._stage_of("page_view", "/contact", "", "", [], S(), maps), 3)

    def test_site_chrome_is_not_a_step(self):
        self.send([("page_view", "/", {}), ("section_view", "/", {"block": "header"}), ("section_view", "/", {"block": "consent-banner"}),
                   ("section_view", "/", {"block": "home-prices", "block_title": "Prices"})])
        d = self.staff.get(f"/api/journeys/visits/{JourneySession.objects.get().sid}/").json()
        self.assertEqual([x["text"] for x in d["steps"] if x["name"] == "section_view"], ["Looked at the “Prices” section"])

    def test_sections_in_a_row_are_one_line(self):
        self.send([("page_view", "/", {})] + [("section_view", "/", {"block": f"b{i}", "block_title": t}) for i, t in enumerate(["Hero", "Prices", "Reviews", "Questions", "Contact"])])
        d = self.staff.get(f"/api/journeys/visits/{JourneySession.objects.get().sid}/").json()
        self.assertEqual([x["text"] for x in d["steps"]][1], "Looked at 5 sections: “Hero”, “Prices”, “Reviews” and 2 more")
