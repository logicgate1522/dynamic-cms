import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.test import SimpleTestCase

from . import resource_profiles as rp
from .test_runner import ResourceAwareRunner


class ResourceProfileTests(SimpleTestCase):
    def test_default_is_the_small_machine_and_ci_is_detected(self):
        self.assertEqual(rp.profile_name({}), 'local')
        self.assertEqual(rp.profile_name({'CI': 'true'}), 'ci')
        self.assertEqual(rp.profile_name({'CI': 'true', 'RESOURCE_PROFILE': 'local'}), 'local')
        self.assertEqual(rp.PROFILES['local']['test_workers'], 1)
        with self.assertRaises(ValueError):
            rp.profile_name({'RESOURCE_PROFILE': 'huge'})

    def test_an_explicit_parallel_wins(self):
        self.assertEqual(ResourceAwareRunner(parallel=3).parallel, 3)

    def test_the_fast_hasher_is_for_test_runs_only(self):
        real = ['django.contrib.auth.hashers.PBKDF2PasswordHasher']
        for argv in (['manage.py', 'runserver'], ['manage.py', 'shell', 'test'], ['/usr/bin/gunicorn', 'test'], ['manage.py']):
            self.assertEqual(rp.password_hashers(argv, real), real, argv)
        self.assertEqual(rp.password_hashers(['manage.py', 'test'], real), [rp.FAST_TEST_HASHER, *real])

    def test_a_running_server_hashes_with_a_strong_hasher(self):
        """Loads the project's real settings the way a server does, in a separate process."""
        code = ("import os, sys; sys.argv = ['gunicorn']; import django; django.setup();"
                "from django.contrib.auth.hashers import get_hasher; print(get_hasher().algorithm)")
        env = {**os.environ, 'DJANGO_SETTINGS_MODULE': os.environ['DJANGO_SETTINGS_MODULE']}
        out = subprocess.run([sys.executable, '-c', code], cwd=Path(settings.BASE_DIR), env=env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn(out.stdout.strip().splitlines()[-1], ('md5', 'unsalted_md5'))

    def test_real_hashes_still_verify_during_tests(self):
        encoded = make_password('correct-horse', hasher='pbkdf2_sha256')
        self.assertEqual(identify_hasher(encoded).algorithm, 'pbkdf2_sha256')
        self.assertTrue(check_password('correct-horse', encoded))
