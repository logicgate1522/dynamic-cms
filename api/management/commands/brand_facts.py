"""Put the owner's own decisions about the brand into the database: manage.py brand_facts facts.json --by <superuser>

The file is a list of {"kind", "text", "topic", "source"}. Run by a person who has the owner's yes: every sentence is approved in the name of --by.
Running it again adds nothing, and what a person has refused or retired since stays that way."""
import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from api import brand
from api.models import BrandFact


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('file')
        parser.add_argument('--by', required=True, help='Username of the superuser who decided')

    def handle(self, *args, file, by, **options):
        User = get_user_model()
        user = User.objects.filter(**{User.USERNAME_FIELD: by}, is_superuser=True, is_active=True).first()
        if user is None:
            raise CommandError('--by must be an active superuser.')
        rows = json.loads(Path(file).read_text())
        if bad := [r for r in rows if r.get('kind') not in BrandFact.Kind.values or not r.get('text') or not r.get('source')]:
            raise CommandError(f'Each needs a kind, a text and a source: {bad[0]}')
        new = 0
        for r in rows:
            if BrandFact.objects.filter(kind=r['kind'], text=' '.join(r['text'].split()), status='retired').exists():
                continue
            fact, _ = brand.propose(user, r['kind'], r['text'], r.get('topic', ''), r['source'])
            if fact.status == 'proposed':
                brand.decide(user, fact.pk, 'approved')
                new += 1
        self.stdout.write(f'{new} approved now, {len(rows) - new} were there or decided otherwise.')
