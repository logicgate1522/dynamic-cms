"""Test runner that respects RESOURCE_PROFILE (see resource_profiles.py). `--parallel N` still wins."""
import hashlib
import os
import tempfile

from django.test.runner import DiscoverRunner

from .resource_profiles import PROFILES, profile_name


class ResourceAwareRunner(DiscoverRunner):
    def __init__(self, *args, parallel=0, **kwargs):
        self.profile = PROFILES[profile_name()]
        super().__init__(*args, parallel=parallel or self.profile['test_workers'], **kwargs)

    def run_tests(self, *args, **kwargs):
        with _one_at_a_time(self.profile['one_at_a_time'], self.log):
            return super().run_tests(*args, **kwargs)


class _one_at_a_time:
    """On a small machine a second suite waits for the first, across every project of this user."""

    def __init__(self, enabled, log):
        self.enabled, self.log, self.file = enabled, log, None

    def __enter__(self):
        if not self.enabled:
            return self
        try:
            import fcntl
        except ImportError:  # Windows
            return self
        user = hashlib.sha256(os.path.expanduser('~').encode()).hexdigest()[:12]
        self.file = open(os.path.join(tempfile.gettempdir(), f'dynamic-cms-tests-{user}.lock'), 'w')
        try:
            fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.log('Another test run is using this machine; waiting for it to finish.')
            fcntl.flock(self.file, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if self.file:
            self.file.close()  # releases the lock
