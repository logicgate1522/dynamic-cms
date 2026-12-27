"""Works on long jobs (mcp_access/jobs.py):

    manage.py mcp_worker          until it is told to stop (a container of its own)
    manage.py mcp_worker --once   everything that is due now, then ends (cron, tests)

SIGTERM lets the call that is under way finish first: give the container at least 60 seconds (stop_grace_period).
Killed anyway, the next worker finds out from the activity log what became of that call. Several workers may run.
"""
import logging
import signal
import threading
import time
import uuid

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from mcp_access import jobs

log = logging.getLogger('mcp')
IDLE, SEEN, CLEAN = 2, 30, 24 * 3600


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, once, **options):
        worker, stop = uuid.uuid4(), threading.Event()
        if once:
            jobs.seen()
            while jobs.work_once(worker):
                pass
            jobs.cleanup()
            return
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
        seen = cleaned = -CLEAN
        while not stop.is_set():
            worked, now = False, time.monotonic()
            close_old_connections()
            try:
                if now - seen > SEEN:
                    jobs.seen()
                    seen = now
                if now - cleaned > CLEAN:
                    jobs.cleanup()
                    cleaned = now
                worked = jobs.work_once(worker)
            except Exception:  # the database restarts, a release is under way: try again
                log.exception('mcp worker')
                stop.wait(10)
            if not worked:
                stop.wait(IDLE)
