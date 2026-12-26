"""How much of the machine development work may use.

RESOURCE_PROFILE picks one; unset means "local", or "ci" when the CI variable is set.

    local        small laptop: one test worker, one browser, one heavy run at a time (the default)
    workstation  8+ cores and 16+ GB: half the cores
    ci           a throwaway runner: every core

The kit reads the same variable (frontend-kit/acceptance/resources.mjs). Profiles change how fast checks run,
never which checks run.
"""
import os

PROFILES = {
    'local': {'test_workers': 1, 'one_at_a_time': True},
    'workstation': {'test_workers': max(1, (os.cpu_count() or 2) // 2), 'one_at_a_time': False},
    'ci': {'test_workers': max(1, os.cpu_count() or 1), 'one_at_a_time': False},
}

# Django's default hasher is slow on purpose (about a million rounds), and most tests create a user, so hashing
# was over 90% of the suite's time. The real hashers stay in the list, so existing hashes still verify.
FAST_TEST_HASHER = 'django.contrib.auth.hashers.MD5PasswordHasher'


def profile_name(environ=None):
    environ = os.environ if environ is None else environ
    name = environ.get('RESOURCE_PROFILE', '').strip().lower()
    if not name:
        return 'ci' if environ.get('CI', '').lower() in ('1', 'true') else 'local'
    if name not in PROFILES:
        raise ValueError(f'RESOURCE_PROFILE must be one of: {", ".join(PROFILES)} (got "{name}").')
    return name


def is_test_run(argv):
    """Only `manage.py test`. A server or shell can never match."""
    return len(argv) > 1 and os.path.basename(argv[0]) == 'manage.py' and argv[1] == 'test'


def password_hashers(argv, default):
    return [FAST_TEST_HASHER, *default] if is_test_run(argv) else list(default)
