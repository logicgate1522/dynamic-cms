"""Validation for the SiteSettings.data blob.

The blob stays free-form and deep-merged, but a handful of shapes are
load-bearing (raw script injection, geo coordinates, opening hours) and a
malformed value there silently breaks the frontend or the schema builder.
This checks only the *canonical* keys that are present in the incoming
PATCH; unknown keys pass through untouched. Returns {dotted.path: message}.
"""

import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TRACKING_IDS = (
    ("gtmId", r"^GTM-[A-Z0-9]{4,12}$", "GTM-ABC1234"),
    ("ga4Id", r"^G-[A-Z0-9]{4,16}$", "G-ABC123XYZ"),
    ("googleAdsId", r"^AW-\d{6,14}$", "AW-123456789"),
    ("googleAdsLeadLabel", r"^[A-Za-z0-9_-]{4,40}$", "AbC-D_efG-h12_34-567"),
    ("metaPixelId", r"^\d{10,20}$", "123456789012345"),
    ("tiktokPixelId", r"^[A-Z0-9]{15,30}$", "C4ABCDEFGH1234567890"),
    ("linkedinPartnerId", r"^\d{4,12}$", "1234567"),
    ("linkedinLeadConversionId", r"^\d{4,12}$", "12345678"),
    ("clarityId", r"^[a-z0-9]{8,16}$", "abcd1234ef"),
    ("hotjarId", r"^\d{5,12}$", "1234567"),
)

# Search engine verification codes (rendered as <meta> tags by the frontend).
VERIFICATION_KEYS = ("google", "bing", "yandex", "pinterest", "facebookDomain")
VERIFICATION_RE = re.compile(r"^[A-Za-z0-9_\-+=/.:]{4,200}$")
_META_CONTENT_RE = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.I)


def verification_code(value):
    """Owners paste the whole tag Google/Bing give them; keep only the code."""
    text = str(value or "").strip()
    match = _META_CONTENT_RE.search(text)
    return (match.group(1) if match else text).strip()


# Where each tool's ID sits in the snippet the tool gives you (same table as
# src/lib/trackingSnippet.js). Owners paste the whole snippet into the ID box
# or into "Other tags (custom code)"; either way the site only loads a tool,
# and the admin only shows it as connected, once its ID field is set.
SNIPPET_IDS = (
    ("gtmId", (r"\bGTM-[A-Z0-9]{4,12}\b",)),
    ("ga4Id", (r"\bG-[A-Z0-9]{6,16}\b",)),
    ("googleAdsId", (r"\bAW-\d{6,14}\b",)),
    ("googleAdsLeadLabel", (r"\bAW-\d{6,14}/([A-Za-z0-9_-]{4,40})",)),
    ("metaPixelId", (r"""fbq\(\s*['"]init['"]\s*,\s*['"](\d{10,20})['"]""", r"facebook\.com/tr\?id=(\d{10,20})")),
    ("tiktokPixelId", (r"""ttq\.load\(\s*['"]([A-Z0-9]{15,30})['"]""",)),
    ("linkedinPartnerId", (r"""_linkedin_partner_id\s*=\s*['"]?(\d{4,12})""", r"px\.ads\.linkedin\.com/collect/?\?pid=(\d{4,12})")),
    ("clarityId", (r"""["']clarity["']\s*,\s*["']script["']\s*,\s*["']([a-z0-9]{8,16})["']""", r"clarity\.ms/tag/([a-z0-9]{8,16})")),
    ("hotjarId", (r"hjid\s*:\s*(\d{5,12})", r"static\.hotjar\.com/c/hotjar-(\d{5,12})\.js")),
)
CUSTOM_CODE_KEYS = ("customHead", "customBodyStart", "customBodyEnd")
ADS_CONVERSION_RE = re.compile(r"""gtag\(\s*['"]event['"]\s*,\s*['"]conversion['"][^)]*AW-\d{6,14}/""")
GOOGLE_ID_KEYS = ("gtmId", "ga4Id", "googleAdsId")
# Verification <meta> names, by field (same as VERIFICATION_FIELDS in the settings page).
VERIFICATION_META = {"google": "google-site-verification", "bing": "msvalidate.01", "yandex": "yandex-verification",
                     "pinterest": "p:domain_verify", "facebookDomain": "facebook-domain-verification"}
_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_META_NAME_RE = re.compile(r"""name\s*=\s*["']([^"']+)["']""", re.I)
# A tool's own loader (not, say, a gtag('event') conversion snippet that only mentions an ID).
LOADER_RE = re.compile(r"googletagmanager\.com|connect\.facebook\.net|facebook\.com/tr\?|analytics\.tiktok\.com"
                       r"|snap\.licdn\.com|px\.ads\.linkedin\.com|clarity\.ms|static\.hotjar\.com", re.I)


def snippet_ids(text):
    """{field: id} for every tool recognised in a pasted snippet."""
    found = {}
    for key, patterns in SNIPPET_IDS:
        for pattern in patterns:
            match = re.search(pattern, str(text or ""))
            if match:
                found[key] = match.group(1) if match.groups() else match.group(0)
                break
    return found


def lift_tracking_ids(analytics):
    """Read tool IDs out of pasted snippets: an ID box holding the whole
    snippet keeps only its ID, and a recognised tool's snippet in the custom
    code boxes becomes its ID (filling an empty field) and leaves the box, so
    the site loads it once, consent-aware. Unrecognised snippets stay."""
    if not isinstance(analytics, dict):
        return analytics
    out = dict(analytics)
    for key, _ in SNIPPET_IDS:
        value = out.get(key)
        if isinstance(value, str) and re.search(r"[<>(/]", value):
            out[key] = snippet_ids(value).get(key, value)
        elif key in GOOGLE_ID_KEYS and isinstance(value, str) and re.match(r"^\s*(GTM|G|AW)-", value, re.I):
            out[key] = value.strip().upper()
    for box in CUSTOM_CODE_KEYS:
        snippets = out.get(box)
        if not isinstance(snippets, list):
            continue
        kept = []
        for snippet in snippets:
            # A Google Ads conversion that fires as the snippet loads counts every page view in
            # site-wide code: it becomes the lead conversion (sent when a form is submitted).
            on_load = isinstance(snippet, str) and ADS_CONVERSION_RE.search(snippet) and not re.search(r"\bfunction\b", snippet)
            found = snippet_ids(snippet) if isinstance(snippet, str) and (LOADER_RE.search(snippet) or on_load) else {}
            for key, value in found.items():
                if not str(out.get(key) or "").strip():
                    out[key] = value
            if not found:
                kept.append(snippet)
        out[box] = kept
    return out


def lift_verification(data):
    """A search-engine verification <meta> pasted into the custom <head> code
    is only added in the browser, so Google and Bing never see it: it becomes
    the verification field instead (rendered in the page HTML)."""
    analytics = data.get("analytics") if isinstance(data, dict) else None
    if not isinstance(analytics, dict) or not isinstance(analytics.get("customHead"), list):
        return data
    verification = dict(data.get("verification") or {}) if isinstance(data.get("verification") or {}, dict) else {}
    by_name = {name.lower(): key for key, name in VERIFICATION_META.items()}
    kept, changed = [], False
    for snippet in analytics["customHead"]:
        tags = _META_TAG_RE.findall(snippet) if isinstance(snippet, str) else []
        found = {}
        for tag in tags:
            name, content = _META_NAME_RE.search(tag), _META_CONTENT_RE.search(tag)
            if name and content and name.group(1).lower() in by_name:
                found[by_name[name.group(1).lower()]] = content.group(1).strip()
        rest = re.sub(r"<!--.*?-->", "", _META_TAG_RE.sub("", snippet), flags=re.S).strip() if found else snippet
        if found and not rest:
            for key, code in found.items():
                if not str(verification.get(key) or "").strip():
                    verification[key] = code
            changed = True
        else:
            kept.append(snippet)
    if not changed:
        return data
    return {**data, "verification": verification, "analytics": {**analytics, "customHead": kept}}


def lift_site_settings(data):
    """IDs and verification codes read out of whatever the owner pasted (see
    lift_tracking_ids, lift_verification). Used on save and on read, so code
    saved before this existed counts too."""
    if not isinstance(data, dict):
        return data
    if isinstance(data.get("analytics"), dict):
        data = {**data, "analytics": lift_tracking_ids(data["analytics"])}
    return lift_verification(data)


def normalize_site_settings(payload):
    """Clean values owners commonly paste wrong, before validation."""
    payload = lift_site_settings(payload)
    if isinstance(payload, dict) and isinstance(payload.get("verification"), dict):
        payload = {**payload, "verification": {
            k: verification_code(v) if k in VERIFICATION_KEYS else v for k, v in payload["verification"].items()}}
    return payload


_STR_ARRAY_KEYS = [
    ("analytics", "customHead"),
    ("analytics", "customBodyStart"),
    ("analytics", "customBodyEnd"),
]


def validate_site_settings(payload):
    errors = {}
    if not isinstance(payload, dict):
        return {"_": "Body must be a JSON object."}

    for parent, key in _STR_ARRAY_KEYS:
        section = payload.get(parent)
        if isinstance(section, dict) and key in section:
            val = section[key]
            if not (isinstance(val, list) and all(isinstance(x, str) for x in val)):
                errors[f"{parent}.{key}"] = "Must be an array of strings."

    if "locations" in payload:
        locs = payload["locations"]
        if not isinstance(locs, list):
            errors["locations"] = "Must be a list of objects."
        else:
            for i, loc in enumerate(locs):
                if not isinstance(loc, dict):
                    errors[f"locations[{i}]"] = "Must be an object."
                    continue
                for coord in ("latitude", "longitude"):
                    if coord in loc and loc[coord] is not None and not _is_number(loc[coord]):
                        errors[f"locations[{i}].{coord}"] = "Must be a number or null."
                if "openingHours" in loc and not isinstance(loc["openingHours"], list):
                    errors[f"locations[{i}].openingHours"] = "Must be a list."

    org = payload.get("organization")
    if isinstance(org, dict) and "sameAs" in org:
        if not (isinstance(org["sameAs"], list) and all(isinstance(x, str) for x in org["sameAs"])):
            errors["organization.sameAs"] = "Must be an array of URL strings."

    ai = payload.get("ai")
    if ai is not None:
        if not isinstance(ai, dict):
            errors["ai"] = "Must be an object."
        else:
            for key in ("brandVoice", "audience", "location"):
                if key in ai and not isinstance(ai[key], str):
                    errors[f"ai.{key}"] = "Must be a string."
            if "extraRules" in ai and not (
                isinstance(ai["extraRules"], list) and all(isinstance(x, str) for x in ai["extraRules"])
            ):
                errors["ai.extraRules"] = "Must be an array of strings."
            if "pageKinds" in ai and not (
                isinstance(ai["pageKinds"], dict) and all(isinstance(v, str) for v in ai["pageKinds"].values())
            ):
                errors["ai.pageKinds"] = 'Must be an object of {"path-prefix": "Label"}.'

    sitemap = payload.get("sitemap")
    if sitemap is not None:
        if not isinstance(sitemap, dict):
            errors["sitemap"] = "Must be an object."
        else:
            extra = sitemap.get("extraPaths")
            if extra is not None and not (isinstance(extra, list) and all(isinstance(x, str) for x in extra)):
                errors["sitemap.extraPaths"] = "Must be an array of path strings."
            overrides = sitemap.get("overrides")
            if overrides is not None and not (
                isinstance(overrides, dict) and all(isinstance(v, dict) for v in overrides.values())
            ):
                errors["sitemap.overrides"] = 'Must be an object of {"path": {"include", "priority", "changefreq"}}.'

    # App download links shown across the site: each store is {enabled, url}, url an http(s) link.
    app_links = payload.get("appLinks")
    if app_links is not None:
        if not isinstance(app_links, dict):
            errors["appLinks"] = "Must be an object."
        else:
            for store in ("ios", "android"):
                entry = app_links.get(store)
                if entry is None:
                    continue
                if not isinstance(entry, dict):
                    errors[f"appLinks.{store}"] = "Must be an object."
                    continue
                if "enabled" in entry and not isinstance(entry["enabled"], bool):
                    errors[f"appLinks.{store}.enabled"] = "Must be true or false."
                url = entry.get("url", "")
                if not isinstance(url, str) or (url.strip() and not re.match(r"^https?://\S+$", url.strip())) or len(url) > 500:
                    errors[f"appLinks.{store}.url"] = "Must be a full link starting with https://."

    # Form notifications (FormSubmit.co): an email, or the FormSubmit alias
    # it issues after activation.
    forms = payload.get("forms")
    if forms is not None:
        if not isinstance(forms, dict):
            errors["forms"] = "Must be an object."
        else:
            email = str(forms.get("notifyEmail") or "").strip()
            if email and not (EMAIL_RE.match(email) or re.match(r"^[A-Za-z0-9]{16,64}$", email)):
                errors["forms.notifyEmail"] = "Must be an email address (or the FormSubmit alias from its activation email)."
            if "subjectPrefix" in forms and not isinstance(forms["subjectPrefix"], str):
                errors["forms.subjectPrefix"] = "Must be a string."

    verification = payload.get("verification")
    if verification is not None:
        if not isinstance(verification, dict):
            errors["verification"] = "Must be an object."
        else:
            for key in VERIFICATION_KEYS:
                value = str(verification.get(key) or "").strip()
                if value and not VERIFICATION_RE.match(value):
                    errors[f"verification.{key}"] = "Paste only the code (the content=\"…\" value of the tag you were given)."

    # Tracking IDs: a wrong ID silently tracks nothing, so check the shape.
    analytics = payload.get("analytics")
    if isinstance(analytics, dict):
        for key, pattern, example in TRACKING_IDS:
            value = str(analytics.get(key) or "").strip()
            if value and not re.match(pattern, value):
                errors[f"analytics.{key}"] = f"Doesn't look like a valid ID (expected e.g. {example})."
        if analytics.get("googleAdsLeadLabel") and not analytics.get("googleAdsId"):
            errors["analytics.googleAdsLeadLabel"] = "Set the Google Ads ID (AW-…) too."
        layer = analytics.get("dataLayer")
        if layer is not None:
            if not isinstance(layer, list):
                errors["analytics.dataLayer"] = 'Must be a list of {"key", "value"}.'
            else:
                for i, row in enumerate(layer):
                    if not isinstance(row, dict) or not re.match(r"^[A-Za-z_][A-Za-z0-9_.]{0,63}$", str(row.get("key") or "")):
                        errors[f"analytics.dataLayer[{i}].key"] = "Use letters, digits, _ or . (e.g. site_section)."
                    elif not isinstance(row.get("value"), (str, int, float, bool)):
                        errors[f"analytics.dataLayer[{i}].value"] = "Must be text, a number or true/false."
        if analytics.get("consentDefault") not in (None, "", "granted", "denied"):
            errors["analytics.consentDefault"] = 'Must be "granted" or "denied".'
        events = analytics.get("events")
        if events is not None and not (isinstance(events, dict) and all(isinstance(v, bool) for v in events.values())):
            errors["analytics.events"] = "Must be an object of true/false switches."

    collections = payload.get("collections")
    if collections is not None:
        from .dynamic_pages import SECTION_SCHEMA
        if not isinstance(collections, dict):
            errors["collections"] = 'Must be an object of {"key": {collection}}.'
        else:
            for key, cfg in collections.items():
                where = f"collections.{key}"
                if not re.match(r"^[a-z0-9][a-z0-9-]*$", str(key)):
                    errors[where] = "Key must be lowercase letters, digits and hyphens."
                    continue
                if not isinstance(cfg, dict):
                    errors[where] = "Must be an object."
                    continue
                if cfg.get("hostKind", "content") not in ("content", "blog"):
                    errors[f"{where}.hostKind"] = 'Must be "content" or "blog".'
                for field in ("sections", "allowAdd"):
                    value = cfg.get(field)
                    if value is None:
                        continue
                    bad = [t for t in value if t not in SECTION_SCHEMA] if isinstance(value, list) else None
                    if bad is None:
                        errors[f"{where}.{field}"] = "Must be an array of section types."
                    elif bad:
                        errors[f"{where}.{field}"] = f"Unknown section type(s): {', '.join(map(str, bad))}."
                if "sections" in cfg and isinstance(cfg["sections"], list) and not cfg["sections"]:
                    errors[f"{where}.sections"] = "A collection needs at least one section in its template."
                for field in ("label", "plural", "indexPath", "pathPrefix", "pageType", "listingNote"):
                    if field in cfg and not isinstance(cfg[field], str):
                        errors[f"{where}.{field}"] = "Must be a string."
                if "fields" in cfg and not isinstance(cfg["fields"], dict):
                    errors[f"{where}.fields"] = 'Must be an object of {"name": {"label", "type"?, "options"?}}.'

    seo = payload.get("seoDefaults")
    if isinstance(seo, dict) and "robots" in seo and not isinstance(seo["robots"], dict):
        errors["seoDefaults.robots"] = "Must be an object."

    return errors


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)
