from django.test import SimpleTestCase

from api.settings_validation import validate_site_settings


class AppLinksValidationTests(SimpleTestCase):
    def test_accepts_https_links_and_switches(self):
        payload = {"appLinks": {"ios": {"enabled": True, "url": "https://apps.apple.com/app/id1"},
                                "android": {"enabled": False, "url": ""}}}
        self.assertEqual(validate_site_settings(payload), {})

    def test_rejects_bad_links_and_switches(self):
        errors = validate_site_settings({"appLinks": {"ios": {"url": "apps.apple.com/x"}, "android": {"enabled": "yes"}}})
        self.assertIn("appLinks.ios.url", errors)
        self.assertIn("appLinks.android.enabled", errors)

    def test_rejects_javascript_links(self):
        self.assertIn("appLinks.ios.url", validate_site_settings({"appLinks": {"ios": {"url": "javascript:alert(1)"}}}))
