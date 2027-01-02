"""Download or refresh the IP-to-town database Journeys and leads use (api/geo.py).

    manage.py geoip_update                 # refresh when older than 32 days
    manage.py geoip_update --if-missing    # only when there is none (server start)
    manage.py geoip_update --force

Source: MaxMind GeoLite2-City when MAXMIND_LICENSE_KEY is set, otherwise DB-IP's
free "IP to City Lite" (CC BY 4.0, no account; attribution shown in Journeys).
Never fails a deploy: a download problem is reported and the old file kept.
"""

import gzip
import os
import shutil
import tarfile
import tempfile
import time
import urllib.request
from datetime import date

from django.core.management.base import BaseCommand

from api.geo import db_path

DBIP = "https://download.db-ip.com/free/dbip-city-lite-{month}.mmdb.gz"
MAXMIND = "https://download.maxmind.com/app/geoip_download?edition_id=GeoLite2-City&license_key={key}&suffix=tar.gz"
MAX_AGE_DAYS = 32


def _months():
    today = date.today()
    prev = date(today.year - (today.month == 1), (today.month - 2) % 12 + 1, 1)
    return [today.strftime("%Y-%m"), prev.strftime("%Y-%m")]


def _open(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "dynamic-cms geoip_update"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (fixed https hosts)


def _valid(path):
    import maxminddb
    with maxminddb.open_database(str(path)) as reader:
        r = reader.get("8.8.8.8") or {}
        return bool((r.get("country") or {}).get("iso_code"))


class Command(BaseCommand):
    help = "Download or refresh the IP-to-town database (DB-IP City Lite, or MaxMind GeoLite2 with MAXMIND_LICENSE_KEY)."

    def add_arguments(self, parser):
        parser.add_argument("--if-missing", action="store_true", help="Only download when there is no database yet.")
        parser.add_argument("--force", action="store_true", help="Download even when the file is recent.")

    def handle(self, *args, **opts):
        target = db_path()
        if target.exists() and not opts["force"]:
            age = (time.time() - target.stat().st_mtime) / 86400
            if opts["if_missing"] or age < MAX_AGE_DAYS:
                self.stdout.write(f"geoip: {target} is {age:.0f} days old — kept.")
                return
        target.parent.mkdir(parents=True, exist_ok=True)
        key = os.environ.get("MAXMIND_LICENSE_KEY", "").strip()
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".mmdb")
        os.close(fd)
        try:
            source = self._maxmind(key, tmp) if key else self._dbip(tmp)
            if not _valid(tmp):
                raise ValueError("the file does not locate a known address")
        except Exception as exc:  # network, 404, bad archive: keep what is there
            os.unlink(tmp)
            self.stderr.write(f"geoip: download failed ({exc}); {'kept the old file' if target.exists() else 'visits keep no town until it works'}.")
            return
        os.chmod(tmp, 0o644)
        size = os.path.getsize(tmp)
        os.replace(tmp, target)
        self.stdout.write(self.style.SUCCESS(f"geoip: {source} saved to {target} ({size // (1024 * 1024)} MB)."))

    def _dbip(self, tmp):
        """Streamed to disk: the file is ~120 MB and a small server should not hold it in memory."""
        last = None
        for month in _months():
            try:
                with _open(DBIP.format(month=month)) as resp, gzip.GzipFile(fileobj=resp) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
                return f"DB-IP City Lite {month}"
            except Exception as exc:
                last = exc
        raise last

    def _maxmind(self, key, tmp):
        with _open(MAXMIND.format(key=key)) as resp, tarfile.open(fileobj=resp, mode="r|gz") as tar:
            for member in tar:
                if member.name.endswith(".mmdb"):
                    with tar.extractfile(member) as src, open(tmp, "wb") as out:
                        shutil.copyfileobj(src, out, 1024 * 1024)
                    return "MaxMind GeoLite2-City"
        raise ValueError("no .mmdb in the archive")
