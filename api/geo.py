"""Approximate location for a visit or a lead (R33, R36): country / region /
town only, never the IP (it is used for the lookup and dropped). Sources, in
order:
  1. hosting/CDN headers (Cloudflare, Vercel, Fastly, Netlify, CloudFront);
  2. an IP-to-city database at GEOIP_DB_PATH (default `<BASE_DIR>/geoip/city.mmdb`)
     read with `maxminddb`: DB-IP's free "IP to City Lite" (CC BY 4.0, no key;
     `manage.py geoip_update` downloads and refreshes it) or MaxMind GeoLite2-City
     (MAXMIND_LICENSE_KEY);
  3. nothing.
IP location is town-level at best (mobile networks often show a nearby city);
the exact place is what a visitor types into a form.
A visitor can only misstate their own location, so headers are trusted as-is
(disable with TRUST_GEO_HEADERS=False).
"""

import os
import time
from pathlib import Path
from urllib.parse import unquote

from django.conf import settings

HEADER_SETS = (
    ("HTTP_CF_IPCOUNTRY", "HTTP_CF_REGION", "HTTP_CF_IPCITY"),
    ("HTTP_X_VERCEL_IP_COUNTRY", "HTTP_X_VERCEL_IP_COUNTRY_REGION", "HTTP_X_VERCEL_IP_CITY"),
    ("HTTP_FASTLY_GEO_COUNTRY_CODE", "HTTP_FASTLY_GEO_REGION", "HTTP_FASTLY_GEO_CITY"),
    ("HTTP_X_COUNTRY", "HTTP_X_NF_GEO_SUBDIVISION", "HTTP_X_NF_GEO_CITY"),
    ("HTTP_CLOUDFRONT_VIEWER_COUNTRY", "HTTP_CLOUDFRONT_VIEWER_COUNTRY_REGION_NAME", "HTTP_CLOUDFRONT_VIEWER_CITY"),
)

_reader = None
_opened = (None, 0.0, 0.0)  # (path, mtime, checked at)


def _clean(value, n):
    text = unquote(str(value or "")).strip()
    return "" if text.upper() in ("XX", "T1", "UNKNOWN") else text[:n]


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded and getattr(settings, "TRUST_FORWARDED_FOR", True):
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def locate(request):
    if getattr(settings, "TRUST_GEO_HEADERS", True):
        for country_h, region_h, city_h in HEADER_SETS:
            country = _clean(request.META.get(country_h), 2).upper()
            if len(country) == 2:
                return {"country": country, "region": _clean(request.META.get(region_h), 100), "city": _clean(request.META.get(city_h), 100)}
    reader = _db()
    if reader is not None:
        try:
            r = reader.get(client_ip(request)) or {}
        except Exception:
            r = {}
        names = lambda d: ((d or {}).get("names") or {}).get("en") or ""  # noqa: E731
        subs = r.get("subdivisions") or []
        return {"country": str((r.get("country") or {}).get("iso_code") or "")[:2],
                "region": names(subs[0] if subs else {})[:100], "city": names(r.get("city"))[:100]}
    return {"country": "", "region": "", "city": ""}


def db_path():
    """Where the IP-to-city database lives (GEOIP_DB_PATH, or <BASE_DIR>/geoip/city.mmdb)."""
    path = getattr(settings, "GEOIP_DB_PATH", "") or ""
    return Path(path) if path else Path(settings.BASE_DIR) / "geoip" / "city.mmdb"


def _db():
    """The open database, reopened when the file appears or is refreshed (checked once a minute)."""
    global _reader, _opened
    path = db_path()
    now = time.time()
    if _reader is not None and now - _opened[2] < 60:
        return _reader
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        _reader, _opened = None, (None, 0.0, now)
        return None
    if _reader is None or _opened[0] != str(path) or _opened[1] != mtime:
        try:
            import maxminddb
            _reader = maxminddb.open_database(str(path))
        except Exception:
            _reader = None
    _opened = (str(path), mtime, now)
    return _reader
