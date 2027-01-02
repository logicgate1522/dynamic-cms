"""Journeys (R36): the whole customer journey, measured first-party.

Every visit — where it came from, each page and click, how long the person
really read, how far they got — is stored by the site itself, so staff see in
Site tools → Journeys who trickles through, who engages and where people stop.

    browser: lib/journey.js  ── POST journeys/collect/ ──▶  ingest()
                                                            visitor → session → steps
    Site tools → Journeys    ◀── journeys/* (admin) ─────  overview · funnels · flow ·
                                                            pages · visits · live

Identity (R32, no device storage without consent):
  - with analytics consent the kit sends the profile's random visitor id; the
    server keeps only its hash, so returning visitors and multi-visit funnels work;
  - without it nothing is sent that identifies the browser. The server builds a
    key from a salt that changes every day (and is deleted the next day), the
    connection and the browser name. It keeps the hash only: the visit is
    counted and its steps are joined up, and the same person is a new visitor
    tomorrow. No IP, no user agent and no personal data is ever stored.

Stages (the ladder every site shares; labels editable in Settings):
  0 arrived · 1 engaged (2+ pages, 10 s of real reading or an interaction) ·
  2 interested (an offering page, service_engaged, view_item) · 3 ready to act
  (a CTA, a contact click, a form or booking page, add_to_cart) · 4 started
  (form_start, begin_checkout) · 5 converted (a lead, a purchase, a primary
  conversion of the approved plan).

Funnels are data (JourneyFunnel): ordered steps, each "any of" a few matchers
(event, path, path prefix, page type, intent page, form, block, conversion).
`suggest_funnels()` builds them from the business — its forms, offering pages,
articles, booking pages and shop — so every project gets its own without code.
"""

import hashlib
import re
import secrets
import statistics
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from django.conf import settings as dj
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Max, Q, Sum
from django.utils import timezone

from .tracking_vocab import EMAIL_RE, PHONE_RE, clean_value

# ------------------------------------------------------------------ settings

STAGES = ("arrived", "engaged", "interested", "ready", "started", "converted")
STAGE_LABELS = {"arrived": "Arrived", "engaged": "Engaged", "interested": "Interested",
                "ready": "Ready to act", "started": "Started", "converted": "Converted"}
DEFAULTS = {
    "enabled": True,
    # Count visits without consent, with no cookie and a key that changes daily.
    "cookieless": True,
    "retentionDays": 395,       # visits and visitors
    "stepRetentionDays": 190,   # the single steps of a visit
    "sessionMinutes": 30,
    "excludePaths": ["/admin"],
    "stageLabels": {},
    "timezone": "",
}
OFFERING_TYPES = {"service", "product", "entry"}
# Events that are an interaction (they make a visit "engaged").
INTERACTIONS = {"cta_click", "faq_open", "form_start", "contact_click", "outbound_click", "file_download", "search",
                "view_item", "add_to_cart", "nav_click", "ui_click", "rage_click", "form_field"}
READY = {"cta_click", "contact_click", "add_to_cart"}
STARTED = {"form_start", "begin_checkout"}
CONVERTED = {"generate_lead", "purchase"}
# What a step may be (the tracking vocabulary plus shop events).
EVENT_NAMES = {"page_view", "cta_click", "nav_click", "section_view", "scroll_depth", "service_engaged", "faq_open",
               "form_start", "form_error", "form_abandon", "generate_lead", "contact_click", "outbound_click",
               "file_download", "search", "view_item", "add_to_cart", "begin_checkout", "purchase",
               # Journeys only (never sent to marketing tools): any other click, repeated clicks, each form field filled.
               "ui_click", "rage_click", "form_field"}
# Step details kept as props (everything else is a column or dropped).
PROPS = ("cta_target", "nav_area", "link_domain", "method", "faq_topic", "last_field", "field", "file_ext",
         "search_term", "percent", "item_id", "quantity", "currency", "transaction_id", "item",
         # Plain words for the step (journey_words): what was clicked, the section, the question, the form's progress.
         "block_title", "click_text", "click_kind", "faq_question", "field_label", "last_label", "next_field", "next_label",
         "filled", "fields", "count", "last_block", "last_block_title")
PRIVATE_KEY = re.compile(r"email|phone|^name$|first_name|last_name|address|password|token|card|message", re.I)

MAX_BODY = 32 * 1024
MAX_EVENTS = 40
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
BOT_RE = re.compile(r"bot|crawl|spider|slurp|preview|headless|lighthouse|pingdom|uptime|monitor|facebookexternalhit|"
                    r"whatsapp|telegram|curl|wget|python|httpclient|java/|go-http|okhttp|axios|node-fetch|phantom", re.I)


def settings_data():
    from .models import SiteSettings
    site = (SiteSettings.objects.filter(pk=1).first() or SiteSettings()).data or {}
    raw = site.get("journeys") if isinstance(site.get("journeys"), dict) else {}
    out = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
    out["stageLabels"] = {**STAGE_LABELS, **{k: str(v)[:40] for k, v in (raw.get("stageLabels") or {}).items() if k in STAGE_LABELS and v}}
    return out


def validate_settings(data):
    """Errors for a PUT of journeys/settings/ ({field: message})."""
    errors = {}
    if not isinstance(data, dict):
        return {"": "Expected an object."}
    for key in ("enabled", "cookieless"):
        if key in data and not isinstance(data[key], bool):
            errors[key] = "On or off."
    for key, lo, hi in (("retentionDays", 30, 1825), ("stepRetentionDays", 7, 1825), ("sessionMinutes", 5, 240)):
        if key in data:
            v = data[key]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                errors[key] = f"A whole number from {lo} to {hi}."
    if "stepRetentionDays" in data and "retentionDays" in data and not errors:
        if data["stepRetentionDays"] > data["retentionDays"]:
            errors["stepRetentionDays"] = "Steps can't be kept longer than the visits they belong to."
    if "excludePaths" in data:
        v = data["excludePaths"]
        if not isinstance(v, list) or len(v) > 30 or any(not isinstance(p, str) or not p.startswith("/") or len(p) > 200 for p in v):
            errors["excludePaths"] = "Up to 30 paths, each starting with /."
    if "stageLabels" in data:
        v = data["stageLabels"]
        if not isinstance(v, dict) or any(k not in STAGE_LABELS or not isinstance(t, str) or len(t) > 40 for k, t in v.items()):
            errors["stageLabels"] = "Labels for the six stages, up to 40 characters each."
    if "timezone" in data and data["timezone"]:
        try:
            ZoneInfo(str(data["timezone"]))
        except Exception:
            errors["timezone"] = "A time zone such as Europe/London."
    return errors


def site_tz(cfg=None):
    name = (cfg or settings_data()).get("timezone") or getattr(dj, "TIME_ZONE", "UTC") or "UTC"
    try:
        return ZoneInfo(name)
    except Exception:
        return ZoneInfo("UTC")


# ---------------------------------------------------------------- who / where

def _h(text):
    return hashlib.sha256(f"{dj.SECRET_KEY}:journeys:{text}".encode()).hexdigest()[:40]


def daily_salt(day=None):
    from .models import JourneySalt
    day = day or timezone.now().date()
    key = f"cms-journey-salt:{day.isoformat()}"
    salt = cache.get(key)
    if salt:
        return salt
    row, _ = JourneySalt.objects.get_or_create(day=day, defaults={"salt": secrets.token_hex(32)})
    cache.set(key, row.salt, 3600)
    return row.salt


def visitor_key(request, vid, consented):
    """(key hash, remembered). The consented id is hashed; without consent
    the key lives for one day and can't be traced back to anyone."""
    if consented and isinstance(vid, str) and ID_RE.match(vid):
        return _h(f"v:{vid}"), True
    from .geo import client_ip
    ua = request.META.get("HTTP_USER_AGENT", "")[:300]
    host = request.META.get("HTTP_ORIGIN", "")
    return _h(f"d:{daily_salt()}:{client_ip(request)}:{ua}:{host}"), False


def device_of(ua):
    u = ua or ""
    low = u.lower()
    if re.search(r"ipad|tablet|kindle|silk|playbook|(android(?!.*mobile))", low):
        device = "tablet"
    elif re.search(r"mobi|iphone|ipod|android|blackberry|opera mini|windows phone", low):
        device = "mobile"
    else:
        device = "desktop"
    os_name = ("iOS" if re.search(r"iphone|ipad|ipod", low) else "Android" if "android" in low else
               "Windows" if "windows" in low else "ChromeOS" if "cros" in low else "macOS" if "mac os" in low or "macintosh" in low else
               "Linux" if "linux" in low else "Other")
    browser = ("Samsung" if "samsungbrowser" in low else "Edge" if "edg/" in low else "Opera" if "opr/" in low or "opera" in low else
               "Firefox" if "firefox" in low or "fxios" in low else "Chrome" if "chrome" in low or "crios" in low else
               "Safari" if "safari" in low else "Other")
    in_app = ""
    for pattern, label in ((r"fban|fbav|fb_iab|messenger", "Facebook"), (r"instagram", "Instagram"), (r"musical_ly|bytedance|tiktok", "TikTok"),
                           (r"snapchat", "Snapchat"), (r"linkedinapp", "LinkedIn"), (r"twitter", "X"), (r"line/", "LINE"),
                           (r"pinterest", "Pinterest")):
        if re.search(pattern, low):
            in_app = label
            break
    return {"device": device, "os": os_name, "browser": browser, "in_app": in_app}


SEARCH_HOSTS = ("google.", "bing.", "duckduckgo.", "yahoo.", "ecosia.", "baidu.", "yandex.", "brave.", "startpage.", "qwant.")
SOCIAL_HOSTS = {"facebook.com": "facebook", "m.facebook.com": "facebook", "l.facebook.com": "facebook", "lm.facebook.com": "facebook",
                "instagram.com": "instagram", "l.instagram.com": "instagram", "t.co": "x", "x.com": "x", "twitter.com": "x",
                "linkedin.com": "linkedin", "lnkd.in": "linkedin", "pinterest.com": "pinterest", "reddit.com": "reddit",
                "youtube.com": "youtube", "tiktok.com": "tiktok", "threads.net": "threads", "nextdoor.com": "nextdoor",
                "nextdoor.co.uk": "nextdoor", "whatsapp.com": "whatsapp", "wa.me": "whatsapp", "snapchat.com": "snapchat"}
AI_HOSTS = {"chatgpt.com": "chatgpt", "chat.openai.com": "chatgpt", "perplexity.ai": "perplexity", "claude.ai": "claude",
            "gemini.google.com": "gemini", "copilot.microsoft.com": "copilot", "you.com": "you", "phind.com": "phind"}
MAIL_HOSTS = ("mail.google.", "outlook.", "mail.yahoo.", "webmail", "mail.")
PAID = {"cpc", "ppc", "paid", "paidsearch", "paid_search", "cpm", "paid_social", "paidsocial", "display", "cpv", "ads", "ad"}


def _host(url):
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def classify(ref, utm, clicks, in_app="", own_hosts=()):
    """(channel, source, medium, referrer_host). Channels: paid_search,
    paid_social, display, organic_search, organic_social, ai, email,
    referral, affiliate, direct."""
    host = _host(ref)
    if host and any(host == h or host.endswith("." + h) for h in own_hosts):
        host = ""
    src = (utm.get("source") or "").lower()[:100]
    med = (utm.get("medium") or "").lower()[:60]
    social_name = SOCIAL_HOSTS.get(host) or next((v for k, v in SOCIAL_HOSTS.items() if host.endswith("." + k)), "")
    if "gclid" in clicks or "gbraid" in clicks or "wbraid" in clicks:
        return "paid_search", src or "google", med or "cpc", host
    if "msclkid" in clicks:
        return "paid_search", src or "bing", med or "cpc", host
    if "fbclid" in clicks and (med in PAID or src in ("facebook", "instagram", "meta", "fb", "ig")):
        return "paid_social", src or "facebook", med or "paid_social", host
    if "ttclid" in clicks:
        return "paid_social", src or "tiktok", med or "paid_social", host
    if "li_fat_id" in clicks:
        return "paid_social", src or "linkedin", med or "paid_social", host
    if med in PAID:
        social = src in ("facebook", "instagram", "meta", "fb", "ig", "tiktok", "linkedin", "x", "twitter", "pinterest", "snapchat", "reddit")
        channel = "display" if med in ("display", "cpm", "cpv") else "paid_social" if social or "social" in med else "paid_search"
        return channel, src or host or "ads", med, host
    if med in ("email", "e-mail", "newsletter") or src in ("newsletter", "mailchimp", "klaviyo", "email"):
        return "email", src or "email", med or "email", host
    if med in ("affiliate", "partner", "referral_partner"):
        return "affiliate", src or host or "affiliate", med, host
    if med in ("social", "organic_social", "social-network", "social_network") or social_name:
        return "organic_social", src or social_name or host, med or "social", host
    if host in AI_HOSTS or src in AI_HOSTS.values():
        return "ai", src or AI_HOSTS.get(host, host), med or "referral", host
    if "fbclid" in clicks:
        return "organic_social", src or "facebook", med or "social", host
    if in_app and not host:
        return "organic_social", src or in_app.lower(), med or "social", host
    if host and any(host.startswith(s) or ("." + s) in host for s in SEARCH_HOSTS):
        return "organic_search", src or host.split(".")[0], med or "organic", host
    if host and any(m in host for m in MAIL_HOSTS):
        return "email", src or host, med or "email", host
    if src:
        return "referral", src, med or "referral", host
    if host:
        return "referral", host, "referral", host
    return "direct", "direct", "none", ""


CHANNEL_LABELS = {"paid_search": "Paid search", "paid_social": "Paid social", "display": "Display ads",
                  "organic_search": "Search", "organic_social": "Social", "ai": "AI assistants", "email": "Email",
                  "referral": "Other websites", "affiliate": "Partners", "direct": "Direct"}


def _own_hosts():
    from .models import SiteSettings
    site = ((SiteSettings.objects.filter(pk=1).first() or SiteSettings()).data or {}).get("seoDefaults") or {}
    hosts = set()
    if site.get("siteUrl"):
        h = _host(site["siteUrl"])
        if h:
            hosts.add(h)
    for origin in getattr(dj, "CORS_ALLOWED_ORIGINS", []) or []:
        h = _host(origin)
        if h:
            hosts.add(h)
    return tuple(hosts)


# -------------------------------------------------------------- page facts

def page_maps():
    """path → page type, path → intent, and the booking/contact pages (from
    the tracking plan and the site facts), cached for five minutes."""
    from .seo_resolve import cache_version
    key = f"cms-journey-pages:{cache_version('seo')}:{cache_version('tracking')}"
    data = cache.get(key)
    if data is None:
        from .site_facts import get_facts
        from .tracking_plan import get_plan
        from .tracking_plan import page_maps as plan_maps
        try:
            facts = get_facts()
            types, intents = plan_maps(get_plan(), facts)
            cta = list(facts.get("ctaPages") or [])
            data = {"types": types, "intents": intents, "formPages": cta + list(facts.get("formPages") or []),
                    # "Ready to act" on a page view: the booking/contact pages calls to action lead to. Pages that only
                    # carry a form too (a form at the foot of every page) are not a sign someone wants to act.
                    "readyPages": cta or list(facts.get("formPages") or []),
                    "conversions": {c["id"]: c.get("tier") for c in (get_plan().get("conversions") or [])}}
        except Exception:
            data = {"types": {}, "intents": {}, "formPages": [], "readyPages": [], "conversions": {}}
        cache.set(key, data, 300)
    return data


def norm_path(path):
    p = str(path or "").split("?")[0].split("#")[0][:300] or "/"
    if not p.startswith("/"):
        try:
            p = urlparse(p).path or "/"
        except ValueError:
            p = "/"
    p = re.sub(r"/{2,}", "/", p)
    return p.rstrip("/") or "/"


# ------------------------------------------------------------------ ingest

def _clean_text(value, n=100):
    if value is None or isinstance(value, (dict, list)):
        return ""
    text = str(clean_value(value) if not isinstance(value, (int, float)) else value)
    return EMAIL_RE.sub("[email]", PHONE_RE.sub("[number]", text))[:n]


def _props(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for key in PROPS:
        if key in raw and not PRIVATE_KEY.search(key):
            v = raw[key]
            if isinstance(v, bool) or isinstance(v, (int, float)):
                out[key] = v
            else:
                t = _clean_text(v)
                if t:
                    out[key] = t
    return out


def _int(v, lo, hi):
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):
        return lo
    return max(lo, min(n, hi))


def _when(t, now):
    try:
        at = datetime.fromtimestamp(float(t) / 1000, tz=dt_timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return now
    return at if now - timedelta(hours=1) <= at <= now + timedelta(minutes=1) else now


def _excluded(path, cfg):
    return any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in cfg["excludePaths"] if p and p != "/")


def _session_for(visitor, hint, ctx, request, now, cfg, is_test, remembered, opens=True):
    from .models import JourneySession
    gap = timedelta(minutes=cfg["sessionMinutes"])
    utm = ctx.get("utm") if isinstance(ctx.get("utm"), dict) else {}
    clicks = [c for c in (ctx.get("click") or []) if isinstance(c, str)][:6]
    campaign = _clean_text(utm.get("campaign"))
    qs = JourneySession.objects.select_for_update().filter(visitor=visitor, last_at__gte=now - gap).order_by("-last_at")
    session = qs.first()
    # A new campaign click starts a new visit (as in GA4).
    if session and campaign and ctx.get("landing") and campaign != session.campaign:
        session = None
    if session:
        return session, False
    if not opens:  # only the time of a page of a visit that has ended
        return None, False
    dev = device_of(request.META.get("HTTP_USER_AGENT", ""))
    channel, source, medium, ref_host = classify(str(ctx.get("ref") or "")[:500], {k: _clean_text(v) for k, v in utm.items()},
                                                 clicks, dev["in_app"], _own_hosts())
    from .geo import locate
    geo = locate(request)
    lang = str(ctx.get("lang") or "")[:10]
    session = JourneySession.objects.create(
        sid=uuid.uuid4().hex, visitor=visitor, hint=str(hint or "")[:40], started_at=now, last_at=now,
        channel=channel, source=source[:100], medium=medium[:60], campaign=campaign, term=_clean_text(utm.get("term")),
        content=_clean_text(utm.get("content")), referrer_host=ref_host[:100], click=(clicks[0] if clicks else "")[:20],
        country=geo.get("country", "")[:2], region=geo.get("region", "")[:100], city=geo.get("city", "")[:100], language=lang if re.match(r"^[A-Za-z-]{2,10}$", lang) else "",
        remembered=remembered, is_test=is_test, **dev)
    return session, True


def _stage_of(name, path, page_type, intent, conv, session, maps):
    """The stage this step proves (0–5)."""
    tiers = maps.get("conversions") or {}
    if name in CONVERTED or any(tiers.get(c) == "primary" for c in conv):
        return 5
    if name in STARTED:
        return 4
    if name in READY or (name == "page_view" and path in (maps.get("readyPages", maps.get("formPages")) or [])):
        return 3
    if name in ("service_engaged", "view_item") or (name == "page_view" and (page_type in OFFERING_TYPES or intent)):
        return 2
    if name in INTERACTIONS or (name == "page_view" and session.pages >= 2) or session.engaged_ms >= 10000:
        return 1
    return 0


@transaction.atomic
def ingest(request, body):
    """Store one beacon. Returns the number of steps kept."""
    from .models import JourneyEvent, JourneyVisitor
    cfg = settings_data()
    if not cfg["enabled"]:
        return 0
    consent = body.get("consent") if isinstance(body.get("consent"), dict) else {}
    consented = consent.get("analytics") is True
    if not consented and not cfg["cookieless"]:
        return 0
    events = []
    for ev in (body.get("e") or [])[:MAX_EVENTS]:
        if isinstance(ev, dict) and isinstance(ev.get("n"), str) and ev["n"] in EVENT_NAMES | {"page_leave"}:
            path = norm_path(ev.get("p"))
            if not _excluded(path, cfg):
                events.append((ev["n"], path, ev.get("d") if isinstance(ev.get("d"), dict) else {}, ev.get("t")))
    if not events:
        return 0
    is_test = False
    if body.get("verify"):
        from .tracking_verify import run_from_token
        is_test = bool(run_from_token(body.get("verify")))
    now = timezone.now()
    key, remembered = visitor_key(request, body.get("k"), consented)
    try:
        with transaction.atomic():
            visitor, created = JourneyVisitor.objects.select_for_update().get_or_create(key=key, defaults={"remembered": remembered})
    except IntegrityError:  # two first beacons at once
        visitor, created = JourneyVisitor.objects.select_for_update().get(key=key), False
    ctx = body.get("c") if isinstance(body.get("c"), dict) else {}
    opens = any(name != "page_leave" for name, *_ in events)
    session, new_session = _session_for(visitor, body.get("s"), ctx, request, now, cfg, is_test, remembered, opens)
    if session is None:
        return 0
    maps = page_maps()
    seq = session.events
    kept = 0
    for name, path, d, t in events:
        at = _when(t, now)
        if name == "page_leave":
            ms = _int(d.get("ms"), 0, 6 * 3600 * 1000)
            scroll = _int(d.get("scroll"), 0, 100)
            last = JourneyEvent.objects.filter(session=session, name="page_view", path=path).order_by("-seq").first()
            before = last.ms if last else 0
            if last:
                last.ms, last.scroll = max(last.ms, ms), max(last.scroll, scroll)
                where = _props({k: d.get(k) for k in ("last_block", "last_block_title")})
                if where:
                    last.props = {**(last.props or {}), **where}
                last.save(update_fields=["ms", "scroll", "props"])
            session.engaged_ms = min(session.engaged_ms + max(0, ms - before), 24 * 3600 * 1000)
            session.max_scroll = max(session.max_scroll, scroll)
            if session.engaged_ms >= 10000 and session.stage < 1:
                session.stage = 1
                session.stage_at.setdefault("engaged", at.isoformat())
            continue
        page_type = _clean_text(d.get("page_type") or maps["types"].get(path) or "", 20)
        intent = _clean_text(d.get("intent") or maps["intents"].get(path) or "", 60)
        conv = [c for c in str(d.get("conversions") or "").strip("|").split("|") if c and re.match(r"^[a-z0-9_-]{1,60}$", c)][:5]
        value = d.get("value")
        value = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e9 else None
        form = _clean_text(d.get("form_name"), 60)
        if name == "generate_lead" and _lead_recorded(session, form, at):
            continue  # the server already recorded it from the submission (record_lead)
        seq += 1
        JourneyEvent.objects.create(
            session=session, seq=seq, at=at, name=name, path=path, page_type=page_type, intent=intent,
            block=_clean_text(d.get("block"), 80), form=form,
            label=_clean_text(d.get("cta_label") or d.get("nav_label") or d.get("faq_question") or d.get("click_text")
                              or d.get("faq_topic") or d.get("page_title") or "", 100),
            conv=f"|{'|'.join(conv)}|" if conv else "", value=value, props=_props(d))
        kept += 1
        if name == "page_view":
            session.pages += 1
            if not session.landing_path:
                session.landing_path = path
            session.exit_path = path
        _apply_step(session, name, path, page_type, intent, conv, value, at, maps)
    session.events = seq
    session.last_at = max(session.last_at, now)
    session.save()
    visitor.last_seen = now
    if new_session:
        visitor.sessions = F("sessions") + 1
        if created or not visitor.first_channel:
            visitor.first_channel, visitor.first_source = session.channel, session.source
    visitor.best_stage = max(visitor.best_stage, session.stage)
    visitor.remembered = visitor.remembered or remembered
    visitor.save()
    return kept


LEAD_WINDOW = timedelta(minutes=10)


def _lead_recorded(session, form, at):
    from .models import JourneyEvent
    return JourneyEvent.objects.filter(session=session, name="generate_lead", form=form,
                                       at__gte=at - LEAD_WINDOW, at__lte=at + LEAD_WINDOW).exists()


def _apply_step(session, name, path, page_type, intent, conv, value, at, maps):
    stage = _stage_of(name, path, page_type, intent, conv, session, maps)
    if stage > session.stage:
        for s in range(session.stage + 1, stage + 1):
            session.stage_at.setdefault(STAGES[s], at.isoformat())
        session.stage = stage
    if stage == 5:
        session.converted = True
        tag = conv[0] if conv else name
        if tag not in session.conversions:
            session.conversions = (session.conversions + [tag])[:10]
        if value:
            session.value = max(session.value, value)


@transaction.atomic
def record_lead(request, submission, envelope, conversions):
    """A stored enquiry is a step of the visit that sent it, recorded by the server from the submission itself,
    so a page that navigates away at once, or a blocked beacon, never loses the lead. The browser's own copy is
    then dropped as a duplicate. Only an open visit of the same browser is extended; none is created."""
    from .models import JourneyEvent, JourneySession, JourneyVisitor
    cfg = settings_data()
    consent = envelope.get("consent") or {}
    consented = bool(consent.get("analytics"))
    if request is None or not cfg["enabled"] or (not consented and not cfg["cookieless"]):
        return None
    key, _ = visitor_key(request, (envelope.get("profile") or {}).get("vid"), consented)
    visitor = JourneyVisitor.objects.filter(key=key).first()
    if visitor is None:
        return None
    now = timezone.now()
    session = (JourneySession.objects.select_for_update().filter(visitor=visitor, last_at__gte=now - timedelta(minutes=cfg["sessionMinutes"]))
               .order_by("-last_at").first())
    form = _clean_text(submission.form_name, 60)
    if session is None or _lead_recorded(session, form, now):
        return None
    path = norm_path(envelope.get("page") or session.exit_path)
    maps = page_maps()
    conv = [c["id"] for c in conversions or [] if re.match(r"^[a-z0-9_-]{1,60}$", str(c.get("id") or ""))][:5]
    value = max([c.get("value") or 0 for c in conversions or []] + [0]) or None
    session.events += 1
    JourneyEvent.objects.create(session=session, seq=session.events, at=now, name="generate_lead", path=path,
                                page_type=maps["types"].get(path, ""), intent=maps["intents"].get(path, ""), form=form,
                                conv=f"|{'|'.join(conv)}|" if conv else "", value=value, props={"recorded": "server"})
    _apply_step(session, "generate_lead", path, "", "", conv, value, now, maps)
    session.last_at = now
    session.save()
    visitor.best_stage = max(visitor.best_stage, session.stage)
    visitor.last_seen = now
    visitor.save(update_fields=["best_stage", "last_seen"])
    return session.sid


def link_contact(vid, contact):
    """A contact who gave analytics consent: their journeys are shown on
    their contact card (and erased with them)."""
    from .models import JourneyVisitor
    if vid and ID_RE.match(str(vid)):
        JourneyVisitor.objects.filter(key=_h(f"v:{vid}")).update(contact=contact)


def forget(vid):
    """Consent withdrawn: the visitor can no longer be recognised. Their past
    visits stay as anonymous counts."""
    from .models import JourneySession, JourneyVisitor
    if vid and ID_RE.match(str(vid)):
        rows = JourneyVisitor.objects.filter(key=_h(f"v:{vid}"))
        JourneySession.objects.filter(visitor__in=rows).update(remembered=False)
        rows.update(key=_h(f"forgotten:{uuid.uuid4().hex}"), remembered=False, contact=None)


def erase_contact(contact):
    """Contact erased (R33): their visits go too."""
    from .models import JourneyVisitor
    JourneyVisitor.objects.filter(contact=contact).delete()


def purge(now=None):
    from .models import JourneyEvent, JourneySalt, JourneySession, JourneyVisitor
    now = now or timezone.now()
    cfg = settings_data()
    JourneySalt.objects.filter(day__lt=now.date()).delete()
    JourneyEvent.objects.filter(at__lt=now - timedelta(days=cfg["stepRetentionDays"])).delete()
    JourneySession.objects.filter(last_at__lt=now - timedelta(days=cfg["retentionDays"])).delete()
    JourneySession.objects.filter(is_test=True, last_at__lt=now - timedelta(days=1)).delete()
    JourneyVisitor.objects.filter(last_seen__lt=now - timedelta(days=cfg["retentionDays"])).delete()
    JourneyVisitor.objects.filter(visits__isnull=True, last_seen__lt=now - timedelta(days=2)).delete()


# ------------------------------------------------------------------ filters

DIMENSIONS = {"channel": "channel", "source": "source", "campaign": "campaign", "device": "device", "country": "country",
              "region": "region", "city": "city",
              "landing": "landing_path", "browser": "browser", "os": "os", "medium": "medium", "in_app": "in_app"}


def window(params, tz):
    """(start, end, days) from ?from=YYYY-MM-DD&to=… or ?days=N (max 400)."""
    today = timezone.now().astimezone(tz).date()
    try:
        days = max(1, min(int(params.get("days") or 30), 400))
    except ValueError:
        days = 30
    start_d, end_d = today - timedelta(days=days - 1), today
    try:
        if params.get("from"):
            start_d = datetime.strptime(params["from"], "%Y-%m-%d").date()
        if params.get("to"):
            end_d = datetime.strptime(params["to"], "%Y-%m-%d").date()
    except ValueError:
        pass
    if end_d < start_d:
        start_d, end_d = end_d, start_d
    if (end_d - start_d).days > 400:
        start_d = end_d - timedelta(days=400)
    start = datetime.combine(start_d, datetime.min.time(), tz)
    end = datetime.combine(end_d + timedelta(days=1), datetime.min.time(), tz)
    return start, end, (end_d - start_d).days + 1


def sessions(params, start, end):
    from .models import JourneySession
    qs = JourneySession.objects.filter(started_at__gte=start, started_at__lt=end, is_test=params.get("test") == "1")
    for key, field in DIMENSIONS.items():
        v = params.get(key)
        if v:
            qs = qs.filter(**{field: "" if v == "(none)" else v})
    if params.get("converted") in ("1", "0"):
        qs = qs.filter(converted=params["converted"] == "1")
    if params.get("stage") not in (None, ""):
        try:
            qs = qs.filter(stage__gte=int(params["stage"]))
        except ValueError:
            pass
    if params.get("stopped") not in (None, ""):
        try:
            qs = qs.filter(stage=int(params["stopped"]))
        except ValueError:
            pass
    if params.get("page"):
        qs = qs.filter(steps__name="page_view", steps__path=norm_path(params["page"])).distinct()
    if params.get("returning") in ("1", "0"):
        qs = qs.filter(visitor__sessions__gt=1) if params["returning"] == "1" else qs.filter(visitor__sessions__lte=1)
    return qs


def _pct(a, b):
    return round(100.0 * a / b, 1) if b else 0.0


# ----------------------------------------------------------------- overview

def _kpis(qs):
    agg = qs.aggregate(visits=Count("id"), visitors=Count("visitor", distinct=True), pv=Sum("pages"),
                       engaged=Count("id", filter=Q(stage__gte=1)), converted=Count("id", filter=Q(converted=True)),
                       bounced=Count("id", filter=Q(stage=0, pages__lte=1)), time=Avg("engaged_ms"), value=Sum("value"))
    visits = agg["visits"] or 0
    return {"visits": visits, "visitors": agg["visitors"] or 0, "pageViews": agg["pv"] or 0,
            "pagesPerVisit": round((agg["pv"] or 0) / visits, 2) if visits else 0,
            "engagedRate": _pct(agg["engaged"] or 0, visits), "bounceRate": _pct(agg["bounced"] or 0, visits),
            "avgEngagedSeconds": round((agg["time"] or 0) / 1000), "conversions": agg["converted"] or 0,
            "conversionRate": _pct(agg["converted"] or 0, visits), "value": round(agg["value"] or 0, 2)}


def _breakdown(qs, field, limit=10):
    rows = (qs.values(field).annotate(visits=Count("id"), engaged=Count("id", filter=Q(stage__gte=1)),
                                      converted=Count("id", filter=Q(converted=True)), time=Avg("engaged_ms"))
            .order_by("-visits")[:limit])
    out = []
    for r in rows:
        key = r[field] or ""
        out.append({"key": key, "label": CHANNEL_LABELS.get(key, key) if field == "channel" else (key or "(none)"),
                    "visits": r["visits"], "engagedRate": _pct(r["engaged"], r["visits"]),
                    "conversions": r["converted"], "conversionRate": _pct(r["converted"], r["visits"]),
                    "avgEngagedSeconds": round((r["time"] or 0) / 1000)})
    return out


def ladder(qs, labels):
    counts = Counter(dict(qs.values_list("stage").annotate(n=Count("id")).values_list("stage", "n")))
    total = sum(counts.values())
    out, prev = [], total
    for i, key in enumerate(STAGES):
        reached = sum(n for s, n in counts.items() if s >= i)
        from .journey_words import STAGE_MEANS
        out.append({"key": key, "index": i, "label": labels.get(key, STAGE_LABELS[key]), "means": STAGE_MEANS[key], "reached": reached,
                    "stoppedHere": counts.get(i, 0), "ofAll": _pct(reached, total), "fromPrevious": _pct(reached, prev)})
        prev = reached
    return out


def overview(params):
    from django.db.models.functions import TruncDate
    cfg = settings_data()
    tz = site_tz(cfg)
    start, end, days = window(params, tz)
    qs = sessions(params, start, end)
    prev = sessions(params, start - (end - start), start)
    series = {r["d"].isoformat(): r for r in qs.annotate(d=TruncDate("started_at", tzinfo=tz)).values("d").annotate(
        visits=Count("id"), visitors=Count("visitor", distinct=True), engaged=Count("id", filter=Q(stage__gte=1)),
        converted=Count("id", filter=Q(converted=True)))}
    daily = []
    for i in range(days):
        d = (start.astimezone(tz).date() + timedelta(days=i)).isoformat()
        r = series.get(d) or {}
        daily.append({"date": d, "visits": r.get("visits", 0), "visitors": r.get("visitors", 0),
                      "engaged": r.get("engaged", 0), "conversions": r.get("converted", 0)})
    kpis, before = _kpis(qs), _kpis(prev)
    remembered = qs.filter(remembered=True)
    returning = remembered.filter(visitor__sessions__gt=1).values("visitor").distinct().count()
    out = {
        "range": {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(), "days": days, "timezone": str(tz)},
        "kpis": kpis, "previous": before, "daily": daily,
        "channels": _breakdown(qs, "channel"), "sources": _breakdown(qs, "source"), "campaigns": _breakdown(qs.exclude(campaign=""), "campaign"),
        "landing": _breakdown(qs, "landing_path"), "exits": _breakdown(qs, "exit_path"),
        "devices": _breakdown(qs, "device", 3), "browsers": _breakdown(qs, "browser", 8), "os": _breakdown(qs, "os", 8),
        "inApp": _breakdown(qs.exclude(in_app=""), "in_app", 8), "countries": _breakdown(qs.exclude(country=""), "country", 15),
        "regions": _breakdown(qs.exclude(region=""), "region", 15), "towns": _breakdown(qs.exclude(city=""), "city", 20),
        "ladder": ladder(qs, cfg["stageLabels"]),
        "returning": {"remembered": remembered.values("visitor").distinct().count(), "returning": returning},
        "live": live_count(),
        "identity": {"cookieless": cfg["cookieless"], "rememberedShare": _pct(remembered.count(), kpis["visits"])},
    }
    out["takeaways"] = takeaways(out)
    out["insights"] = insights(out)
    return out


def live_count():
    from .models import JourneySession
    return JourneySession.objects.filter(last_at__gte=timezone.now() - timedelta(minutes=5), is_test=False).count()


def takeaways(data):
    """The few things worth acting on, for the dashboard's Key takeaways panel: [{icon, title, text, filter|tab}].
    Each one leads to the data behind it (a filter for the page, or a tab)."""
    out = []
    k = data["kpis"]
    if not k["visits"]:
        return [{"icon": "journeys", "title": "No visits in this period yet", "text": "Visits appear here a few seconds after someone opens the site."}]
    out.append({"icon": "users", "title": f"{k['visits']:,} visits from {k['visitors']:,} visitors",
                "text": f"{k['engagedRate']}% engaged; {k['conversions']:,} converted ({k['conversionRate']}%).", "tab": "visits"})
    steps = data["ladder"]
    worst = None
    for a, b in zip(steps, steps[1:]):
        if a["reached"] >= 10:
            lost = a["reached"] - b["reached"]
            if worst is None or lost / a["reached"] > worst[0]:
                worst = (lost / a["reached"], a, b)
    if worst:
        out.append({"icon": "filter", "title": f"Biggest drop before “{worst[2]['label'].lower()}”",
                    "text": f"{round(worst[0] * 100)}% of the visits that got to {worst[1]['label'].lower()} went no further.",
                    "filter": {"stopped": worst[1]["index"]}, "tab": "visits"})
    channels = [c for c in data["channels"] if c["visits"] >= 20]
    if channels:
        top = channels[0]
        out.append({"icon": "trend", "title": f"{top['label']} brings {round(100 * top['visits'] / k['visits'])}% of visits",
                    "text": f"{top['visits']:,} visits, {top['conversionRate']}% of them converted.", "filter": {"channel": top["key"]}})
    if len(channels) >= 2:
        best = max(channels, key=lambda c: c["conversionRate"])
        if best["conversionRate"] > 0 and best is not channels[0]:
            out.append({"icon": "target", "title": f"{best['label']} converts best",
                        "text": f"{best['conversionRate']}% of its visits convert ({best['conversions']} of {best['visits']}).", "filter": {"channel": best["key"]}})
        low = min(channels, key=lambda c: c["engagedRate"])
        if low["engagedRate"] < k["engagedRate"] - 15:
            out.append({"icon": "eye", "title": f"Visits from {low['label']} engage least",
                        "text": f"{low['engagedRate']}% against {k['engagedRate']}% overall: check what they land on.", "filter": {"channel": low["key"]}})
    devices = {d["key"]: d for d in data["devices"] if d["visits"] >= 20}
    if "mobile" in devices and "desktop" in devices:
        m, d = devices["mobile"], devices["desktop"]
        if d["conversionRate"] > 0 and m["conversionRate"] < d["conversionRate"] * 0.6:
            out.append({"icon": "phone", "title": "Phones convert less than computers",
                        "text": f"{m['conversionRate']}% against {d['conversionRate']}%: the path to the form on a phone is worth a look.", "filter": {"device": "mobile"}})
    exits = [e for e in data["exits"] if e["visits"] >= 20]
    if exits:
        out.append({"icon": "leave", "title": f"Most visits end on {exits[0]['label']}", "text": f"{exits[0]['visits']:,} visits left from that page.", "tab": "pages"})
    if data["returning"]["remembered"] and data["identity"]["rememberedShare"] < 30:
        out.append({"icon": "info", "title": "Most visitors are counted without cookies",
                    "text": "A returning visitor usually counts as new; visits, pages and funnels within a visit are complete."})
    return out[:6]


def insights(data, qs=None):
    """The same takeaways as plain sentences (AI tools, e-mails)."""
    return [f"{t['title']}. {t['text']}" if t.get("text") else t["title"] for t in takeaways(data)]


# ------------------------------------------------------------------ funnels

MATCH_KEYS = ("event", "path", "pathPrefix", "pageType", "intentPage", "form", "block", "conversion", "label")


def _matches(step, ev):
    for m in step.get("any") or []:
        if m.get("event") and m["event"] != ev["name"]:
            continue
        if m.get("path") and norm_path(m["path"]) != ev["path"]:
            continue
        if m.get("pathPrefix"):
            prefix = norm_path(m["pathPrefix"])
            if not (ev["path"] == prefix or ev["path"].startswith(prefix.rstrip("/") + "/")):
                continue
        if m.get("pageType"):
            types = m["pageType"] if isinstance(m["pageType"], list) else [m["pageType"]]
            if ev["page_type"] not in types:
                continue
        if m.get("intentPage") and not ev["intent"]:
            continue
        if m.get("form") and m["form"] != ev["form"]:
            continue
        if m.get("block") and m["block"] != ev["block"]:
            continue
        if m.get("conversion") and f"|{m['conversion']}|" not in (ev["conv"] or ""):
            continue
        return True
    return False


def validate_funnel(data):
    errors = {}
    if not isinstance(data, dict):
        return {"": "Expected an object."}, None
    label = str(data.get("label") or "").strip()[:100]
    if not label:
        errors["label"] = "Give the funnel a name."
    steps = data.get("steps")
    clean = []
    if not isinstance(steps, list) or not 2 <= len(steps) <= 10:
        errors["steps"] = "A funnel has 2 to 10 steps."
    else:
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                errors[f"steps.{i}"] = "Expected a step."
                continue
            matchers = step.get("any") if isinstance(step.get("any"), list) else [step]
            ok = []
            for m in matchers[:6]:
                if not isinstance(m, dict):
                    continue
                m = {k: v for k, v in m.items() if k in MATCH_KEYS and v not in (None, "", [])}
                if m.get("event") and m["event"] not in EVENT_NAMES:
                    errors[f"steps.{i}"] = f"Unknown event “{m['event']}”."
                    continue
                for k in ("path", "pathPrefix"):
                    if k in m and (not isinstance(m[k], str) or not m[k].startswith("/")):
                        errors[f"steps.{i}"] = "Paths start with /."
                m.pop("label", None)
                if m:
                    ok.append({k: (str(v)[:200] if not isinstance(v, (bool, list)) else v) for k, v in m.items()})
            if not ok:
                errors.setdefault(f"steps.{i}", "Say what counts as this step (an event, a page or a form).")
            clean.append({"label": str(step.get("label") or f"Step {i + 1}").strip()[:60], "any": ok})
    scope = data.get("scope", "session")
    if scope not in ("session", "visitor"):
        errors["scope"] = "Within one visit, or across a visitor's visits."
    try:
        window_days = int(data.get("windowDays", data.get("window_days", 7)))
    except (TypeError, ValueError):
        window_days = 7
    if not 1 <= window_days <= 90:
        errors["windowDays"] = "From 1 to 90 days."
    if errors:
        return errors, None
    return {}, {"label": label, "steps": clean, "scope": scope, "window_days": window_days}


def suggest_funnels(facts=None):
    """Funnels built from what the business has: its enquiry forms, offering
    pages, booking pages, articles and shop. [{key, label, steps, scope}]"""
    from .site_facts import get_facts
    facts = facts or get_facts()
    pages = facts.get("pages") or []
    types = {p["path"]: p.get("type") for p in pages}
    offering_types = sorted({t for t in types.values() if t in OFFERING_TYPES})
    # Only forms that ask how to reach the person end in a lead (the tracking plan's rule); a coverage check or
    # a newsletter box without a phone/email is not an enquiry.
    from .tracking_library import lead_forms
    forms = [f for f in lead_forms(facts) if f.get("name")]
    booking = [p for p in facts.get("ctaPages") or [] if p != "/"]
    shop = any(t == "product" for t in types.values())
    out = []
    arrive = {"label": "Arrived", "any": [{"event": "page_view"}]}
    offering = {"label": "Viewed an offering",
                "any": ([{"event": "page_view", "pageType": offering_types}] if offering_types else []) +
                       [{"event": "page_view", "intentPage": True}, {"event": "service_engaged"}]}
    ready = {"label": "Showed intent", "any": [{"event": "cta_click"}, {"event": "contact_click"}] +
             [{"event": "page_view", "path": p} for p in booking[:4]]}
    if forms:
        out.append({"key": "visit-to-enquiry", "label": "Visit to enquiry", "scope": "session", "steps": [
            arrive, offering, ready, {"label": "Started a form", "any": [{"event": "form_start"}]},
            {"label": "Sent an enquiry", "any": [{"event": "generate_lead"}]}]})
        out.append({"key": "returning-to-enquiry", "label": "First visit to enquiry (over several visits)", "scope": "visitor",
                    "window_days": 30, "steps": [arrive, offering, {"label": "Sent an enquiry", "any": [{"event": "generate_lead"}]}]})
        for f in forms[:6]:
            where = [p for p in f.get("pages") or [] if p != "/"][:4] or booking[:4]
            start = ({"label": "Opened the form page", "any": [{"event": "page_view", "path": p} for p in where]}
                     if where else {"label": "Saw the form", "any": [{"event": "page_view"}]})
            out.append({"key": f"form-{f['name']}"[:60], "label": f"Form “{f['name']}”", "scope": "session", "steps": [
                start, {"label": "Started it", "any": [{"event": "form_start", "form": f["name"]}]},
                {"label": "Sent it", "any": [{"event": "generate_lead", "form": f["name"]}]}]})
    if facts.get("has", {}).get("articles") and forms:
        out.append({"key": "reading-to-enquiry", "label": "Reading to enquiry", "scope": "visitor", "window_days": 30, "steps": [
            {"label": "Read an article", "any": [{"event": "page_view", "pageType": "article"}]},
            offering, {"label": "Sent an enquiry", "any": [{"event": "generate_lead"}]}]})
    if shop:
        out.append({"key": "shop", "label": "Shop", "scope": "session", "steps": [
            {"label": "Viewed a product", "any": [{"event": "view_item"}, {"event": "page_view", "pageType": "product"}]},
            {"label": "Added to basket", "any": [{"event": "add_to_cart"}]},
            {"label": "Started checkout", "any": [{"event": "begin_checkout"}]},
            {"label": "Bought", "any": [{"event": "purchase"}]}]})
    if not out:
        out.append({"key": "visit-to-action", "label": "Visit to action", "scope": "session", "steps": [
            arrive, {"label": "Engaged", "any": [{"event": "page_view"}, {"event": "cta_click"}]}, ready]})
    for f in out:
        f.setdefault("window_days", 7)
        for step in f["steps"]:
            step["any"] = [m for m in step["any"] if m]
    return out


def install_suggested(replace_auto=True):
    """Create the suggested funnels; rebuild the automatic ones (never those a
    person has edited). Returns (created, updated)."""
    from .models import JourneyFunnel
    created = updated = 0
    suggested = suggest_funnels()
    keys = {f["key"] for f in suggested}
    for pos, f in enumerate(suggested):
        row = JourneyFunnel.objects.filter(key=f["key"]).first()
        if row is None:
            JourneyFunnel.objects.create(key=f["key"], label=f["label"], steps=f["steps"], scope=f["scope"],
                                         window_days=f["window_days"], auto=True, position=pos)
            created += 1
        elif row.auto and replace_auto and (row.steps != f["steps"] or row.label != f["label"]):
            row.steps, row.label, row.scope, row.window_days, row.position = f["steps"], f["label"], f["scope"], f["window_days"], pos
            row.save()
            updated += 1
    if replace_auto:
        JourneyFunnel.objects.filter(auto=True).exclude(key__in=keys).delete()
    return created, updated


def funnel_dict(row):
    return {"id": row.pk, "key": row.key, "label": row.label, "steps": row.steps, "scope": row.scope,
            "windowDays": row.window_days, "auto": row.auto, "position": row.position,
            "updatedAt": row.updated_at.isoformat() if row.updated_at else None}


def _journeys(qs, steps, scope, window_days):
    """Yield (group key, journey meta, [events]) — one per visit or visitor."""
    from .models import JourneyEvent
    names = {m.get("event") for s in steps for m in s["any"] if m.get("event")}
    needs_all = any(not m.get("event") for s in steps for m in s["any"])
    ev_qs = JourneyEvent.objects.filter(session__in=qs)
    if names and not needs_all:
        ev_qs = ev_qs.filter(name__in=names | {"page_view"})
    fields = ("session_id", "seq", "at", "name", "path", "page_type", "intent", "form", "block", "conv")
    meta = {s["id"]: s for s in qs.values("id", "visitor_id", "channel", "device", "country", "landing_path", "source",
                                          "campaign", "exit_path", "started_at", "remembered")}
    current, buf = None, []
    rows = ev_qs.order_by("session_id", "seq").values_list(*fields)
    grouped = defaultdict(list)
    for r in rows.iterator(chunk_size=5000):
        ev = dict(zip(fields, r))
        if scope == "visitor":
            grouped[meta.get(ev["session_id"], {}).get("visitor_id")].append(ev)
        else:
            if current is not None and ev["session_id"] != current:
                yield current, meta.get(current, {}), buf
                buf = []
            current = ev["session_id"]
            buf.append(ev)
    if scope == "visitor":
        for vid, evs in grouped.items():
            evs.sort(key=lambda e: (e["at"], e["seq"]))
            first = meta.get(evs[0]["session_id"], {}) if evs else {}
            yield vid, first, evs
    elif current is not None:
        yield current, meta.get(current, {}), buf


def funnel_report(funnel, params, breakdown=""):
    cfg = settings_data()
    tz = site_tz(cfg)
    start, end, days = window(params, tz)
    qs = sessions(params, start, end)
    steps = funnel["steps"]
    scope = funnel.get("scope", "session")
    window_s = int(funnel.get("window_days") or funnel.get("windowDays") or 7) * 86400
    n = len(steps)
    reached = [0] * n
    durations = [[] for _ in range(n)]
    next_after = [Counter() for _ in range(n)]   # where people went instead of the next step
    groups = defaultdict(lambda: [0] * n)
    dim = DIMENSIONS.get(breakdown)
    daily = defaultdict(lambda: [0, 0])
    for key, meta, evs in _journeys(qs, steps, scope, window_s):
        k, t0, times, last_i = 0, None, [], -1
        for i, ev in enumerate(evs):
            if k >= n:
                break
            if t0 is not None and scope == "visitor" and (ev["at"] - t0).total_seconds() > window_s:
                break
            if _matches(steps[k], ev):
                if t0 is None:
                    t0 = ev["at"]
                times.append(ev["at"])
                k += 1
                last_i = i
        if not k:
            continue
        for s in range(k):
            reached[s] += 1
            if s:
                durations[s].append((times[s] - times[s - 1]).total_seconds())
        if k < n:
            later = [e for e in evs[last_i + 1:] if e["name"] == "page_view" and e["path"] != evs[last_i]["path"]]
            next_after[k].update([later[0]["path"] if later else "(left the site)"])
        if dim:
            g = meta.get(dim) or ""
            for s in range(k):
                groups[g][s] += 1
        day = t0.astimezone(tz).date().isoformat()
        daily[day][0] += 1
        daily[day][1] += 1 if k == n else 0
    out_steps = []
    for i, step in enumerate(steps):
        prev = reached[i - 1] if i else reached[0]
        d = durations[i]
        out_steps.append({"label": step["label"], "reached": reached[i], "ofAll": _pct(reached[i], reached[0]),
                          "fromPrevious": _pct(reached[i], prev) if i else 100.0,
                          "dropped": (prev - reached[i]) if i else 0,
                          "medianSeconds": round(statistics.median(d)) if d else None,
                          "insteadWent": [{"path": p, "count": c} for p, c in next_after[i].most_common(6)] if i else []})
    top = sorted(groups.items(), key=lambda kv: -kv[1][0])[:8]
    series = []
    for i in range(days):
        day = (start.astimezone(tz).date() + timedelta(days=i)).isoformat()
        a, b = daily.get(day, [0, 0])
        series.append({"date": day, "entered": a, "completed": b, "rate": _pct(b, a)})
    worst = None
    for i in range(1, n):
        if reached[i - 1] >= 5:
            lost = 1 - reached[i] / reached[i - 1]
            if worst is None or lost > worst[0]:
                worst = (lost, i)
    return {
        "funnel": funnel if isinstance(funnel, dict) else funnel_dict(funnel),
        "range": {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(), "days": days},
        "steps": out_steps, "entered": reached[0], "completed": reached[-1], "rate": _pct(reached[-1], reached[0]),
        "biggestDrop": {"step": worst[1], "label": steps[worst[1]]["label"], "lost": round(worst[0] * 100, 1)} if worst else None,
        "breakdown": {"by": breakdown, "rows": [{"key": g, "label": CHANNEL_LABELS.get(g, g) if breakdown == "channel" else (g or "(none)"),
                                                "steps": counts, "rate": _pct(counts[-1], counts[0])} for g, counts in top]} if dim else None,
        "daily": series,
    }


# --------------------------------------------------------------------- flow

def _page_sequences(qs, limit=20000):
    from .models import JourneyEvent
    seqs = defaultdict(list)
    rows = (JourneyEvent.objects.filter(session__in=qs, name="page_view").order_by("session_id", "seq")
            .values_list("session_id", "path"))
    for sid, path in rows[:limit * 8].iterator(chunk_size=5000):
        s = seqs[sid]
        if not s or s[-1] != path:
            s.append(path)
    return seqs


def flow(params):
    """Page-to-page flow for a Sankey: from the landing page (mode=landing),
    from one page (mode=from&page=/x), or the pages before converting
    (mode=converting)."""
    cfg = settings_data()
    tz = site_tz(cfg)
    start, end, days = window(params, tz)
    mode = params.get("mode") or "landing"
    depth = max(2, min(int(params.get("depth") or 4), 6)) if str(params.get("depth") or "4").isdigit() else 4
    width = 6
    qs = sessions({k: v for k, v in params.items() if k != "page"}, start, end)
    converted = set(qs.filter(converted=True).values_list("id", flat=True))
    seqs = _page_sequences(qs)
    paths = []
    for sid, seq in seqs.items():
        if mode == "from":
            target = norm_path(params.get("page") or "/")
            if target not in seq:
                continue
            seq = seq[seq.index(target):]
        elif mode == "converting":
            if sid not in converted:
                continue
            seq = seq[-depth:]
        paths.append((seq[:depth], sid in converted))
    top = [Counter() for _ in range(depth)]
    for seq, _ in paths:
        for i, p in enumerate(seq):
            top[i][p] += 1
    keep = [set(p for p, _ in c.most_common(width)) for c in top]
    nodes, index = [], {}

    def node(i, label):
        k = (i, label)
        if k not in index:
            index[k] = len(nodes)
            nodes.append({"id": len(nodes), "step": i, "label": label, "visits": 0})
        return index[k]

    links = Counter()
    ends = Counter()
    for seq, conv in paths:
        labels = [p if p in keep[i] else "(other pages)" for i, p in enumerate(seq)]
        for i, label in enumerate(labels):
            nodes[node(i, label)]["visits"] += 1
            if i + 1 < len(labels):
                links[(node(i, label), node(i + 1, labels[i + 1]))] += 1
        last = len(labels) - 1
        if mode != "converting":
            ends[(node(last, labels[last]), "converted" if conv else "left")] += 1
    for (src, kind), n in ends.items():
        step = nodes[src]["step"] + 1
        tgt = node(step, "✓ Converted" if kind == "converted" else "✕ Left")
        nodes[tgt]["visits"] += n
        nodes[tgt]["end"] = kind
        links[(src, tgt)] += n
    top_paths = Counter(tuple(seq) for seq, _ in paths)
    conv_paths = Counter(tuple(seq) for seq, c in paths if c)
    return {
        "mode": mode, "depth": depth, "range": {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(), "days": days},
        "journeys": len(paths), "nodes": nodes,
        "links": [{"source": s, "target": t, "visits": n} for (s, t), n in links.most_common(120)],
        "paths": [{"pages": list(p), "visits": n, "converted": conv_paths.get(p, 0), "rate": _pct(conv_paths.get(p, 0), n)}
                  for p, n in top_paths.most_common(15)],
    }


# -------------------------------------------------------------------- pages

def pages(params):
    """Every page: views, visits, real reading time, scroll, entries, exits,
    and how often visits that saw it went on to convert."""
    from .models import JourneyEvent
    cfg = settings_data()
    tz = site_tz(cfg)
    start, end, days = window(params, tz)
    qs = sessions(params, start, end)
    total = qs.count()
    base_rate = _pct(qs.filter(converted=True).count(), total)
    views = (JourneyEvent.objects.filter(session__in=qs, name="page_view").values("path")
             .annotate(views=Count("id"), visits=Count("session", distinct=True), time=Avg("ms", filter=Q(ms__gt=0)),
                       scroll=Avg("scroll", filter=Q(scroll__gt=0)), conv=Count("session", distinct=True, filter=Q(session__converted=True)),
                       page_type=Max("page_type"))
             .order_by("-views")[:100])
    entries = dict(qs.values_list("landing_path").annotate(n=Count("id")).values_list("landing_path", "n"))
    exits = dict(qs.values_list("exit_path").annotate(n=Count("id")).values_list("exit_path", "n"))
    rows = []
    for r in views:
        rate = _pct(r["conv"], r["visits"])
        rows.append({"path": r["path"], "pageType": r["page_type"] or "", "views": r["views"], "visits": r["visits"],
                     "avgSeconds": round((r["time"] or 0) / 1000), "avgScroll": round(r["scroll"] or 0),
                     "entries": entries.get(r["path"], 0), "exits": exits.get(r["path"], 0),
                     "exitRate": _pct(exits.get(r["path"], 0), r["visits"]),
                     "conversions": r["conv"], "conversionRate": rate,
                     "lift": round(rate / base_rate, 2) if base_rate and r["visits"] >= 10 else None})
    return {"range": {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(), "days": days},
            "visits": total, "conversionRate": base_rate, "pages": rows}


# --------------------------------------------------------------- visits

def _session_row(s, labels):
    return {"sid": s.sid, "startedAt": s.started_at.isoformat(), "lastAt": s.last_at.isoformat(),
            "seconds": int((s.last_at - s.started_at).total_seconds()), "engagedSeconds": round(s.engaged_ms / 1000),
            "pages": s.pages, "events": s.events, "landing": s.landing_path, "exit": s.exit_path,
            "channel": s.channel, "channelLabel": CHANNEL_LABELS.get(s.channel, s.channel), "source": s.source,
            "medium": s.medium, "campaign": s.campaign, "device": s.device, "browser": s.browser, "os": s.os,
            "inApp": s.in_app, "country": s.country, "region": s.region, "city": s.city,
            "stage": s.stage, "stageLabel": labels.get(STAGES[s.stage], STAGE_LABELS[STAGES[s.stage]]),
            "converted": s.converted, "conversions": s.conversions, "value": s.value, "remembered": s.remembered,
            "visitorVisits": getattr(s.visitor, "sessions", 1) if s.remembered else None}


def visit_list(params):
    cfg = settings_data()
    tz = site_tz(cfg)
    start, end, days = window(params, tz)
    qs = sessions(params, start, end).select_related("visitor")
    try:
        offset = max(0, int(params.get("offset") or 0))
    except ValueError:
        offset = 0
    total = qs.count()
    order = "-last_at" if params.get("order") == "recent" else "-started_at"  # recent: the visits active most lately
    page = list(qs.order_by(order)[offset:offset + 50])
    rows = [_session_row(s, cfg["stageLabels"]) for s in page]
    from . import journey_words
    from .models import JourneyEvent
    ctx = journey_words.context()
    steps = {}
    for e in JourneyEvent.objects.filter(session__in=page, name__in=journey_words.KEY_STEPS).order_by("session_id", "seq"):
        steps.setdefault(e.session_id, []).append(_step(e, None))
    for s, row in zip(page, rows):
        row["did"] = journey_words.summary(steps.get(s.pk, []), ctx)
    return {"total": total, "offset": offset, "visits": rows, "stages": [cfg["stageLabels"][k] for k in STAGES]}


def visit_detail(sid):
    from .models import JourneySession
    cfg = settings_data()
    s = JourneySession.objects.select_related("visitor").filter(sid=sid).first()
    if not s:
        return None
    from . import journey_words
    ctx = journey_words.context()
    steps = []
    for e in s.steps.order_by("seq")[:500]:
        step = _step(e, s)
        if journey_words.quiet(step):
            continue
        step.update(journey_words.describe(step, ctx))
        steps.append(step)
    other = []
    if s.remembered:
        other = [_session_row(o, cfg["stageLabels"]) for o in
                 JourneySession.objects.filter(visitor=s.visitor).exclude(pk=s.pk).select_related("visitor").order_by("-started_at")[:20]]
    contact = s.visitor.contact_id if s.remembered else None
    row = _session_row(s, cfg["stageLabels"])
    stages = journey_words.stage_reasons(steps, s.stage_at, cfg["stageLabels"], ctx)
    stopped = journey_words.stopped(steps, row, ctx)
    steps = journey_words.fold(steps)
    return {"visit": row, "stageAt": s.stage_at, "steps": steps, "otherVisits": other, "contactId": contact,
            "stopped": stopped, "stages": stages}


def _step(e, session):
    return {"seq": e.seq, "at": e.at.isoformat(), "after": max(0, int((e.at - session.started_at).total_seconds())) if session else 0,
            "name": e.name, "path": e.path, "pageType": e.page_type, "intent": e.intent, "block": e.block,
            "form": e.form, "label": e.label, "conversions": [c for c in e.conv.strip("|").split("|") if c],
            "value": e.value, "seconds": round(e.ms / 1000) if e.ms else None, "scroll": e.scroll or None, "props": e.props}


def contact_journeys(contact):
    cfg = settings_data()
    from .models import JourneySession
    qs = JourneySession.objects.filter(visitor__contact=contact).select_related("visitor").order_by("-started_at")[:30]
    return [_session_row(s, cfg["stageLabels"]) for s in qs]


def live():
    from . import journey_words
    from .models import JourneyEvent, JourneySession
    words = journey_words.context()
    now = timezone.now()
    active = JourneySession.objects.filter(last_at__gte=now - timedelta(minutes=5), is_test=False)
    recent = JourneySession.objects.filter(last_at__gte=now - timedelta(minutes=30), is_test=False)
    feed = (JourneyEvent.objects.filter(at__gte=now - timedelta(minutes=30), session__is_test=False)
            .select_related("session").order_by("-at")[:60])
    return {
        "now": active.count(), "last30": recent.count(),
        "pagesOpen": [{"path": p, "visits": n} for p, n in active.values_list("exit_path").annotate(n=Count("id")).order_by("-n")[:10]],
        "channels": [{"key": c, "label": CHANNEL_LABELS.get(c, c), "visits": n} for c, n in
                     active.values_list("channel").annotate(n=Count("id")).order_by("-n")[:8]],
        "countries": [{"key": c, "visits": n} for c, n in active.exclude(country="").values_list("country").annotate(n=Count("id")).order_by("-n")[:10]],
        "devices": [{"key": c, "visits": n} for c, n in active.values_list("device").annotate(n=Count("id")).order_by("-n")],
        "feed": [{"at": e.at.isoformat(), "name": e.name, "path": e.path, "label": e.label, "sid": e.session.sid,
                  "text": journey_words.describe(_step(e, None), words)["text"],
                  "channel": CHANNEL_LABELS.get(e.session.channel, e.session.channel), "device": e.session.device,
                  "country": e.session.country, "city": e.session.city} for e in feed],
    }


def health():
    """For the launch check: is anything arriving, and are there funnels?"""
    from .models import JourneyFunnel, JourneySession
    cfg = settings_data()
    since = timezone.now() - timedelta(days=7)
    return {"enabled": cfg["enabled"], "funnels": JourneyFunnel.objects.count(),
            "visits7d": JourneySession.objects.filter(started_at__gte=since, is_test=False).count(),
            "lastVisit": (JourneySession.objects.filter(is_test=False).aggregate(m=Max("last_at"))["m"] or None)}
