"""Correct words inside content blocks, prepared beforehand, checked first and reversible:

    manage.py cms_replace change.json                    shows what would change; changes nothing
    manage.py cms_replace change.json --by boss --apply  publishes it, as a normal change with a revision
    manage.py cms_replace change.json --by boss --undo   puts the words back

change.json: [{"block": "faq", "path": ["items", 7, "answer"], "from": "old words", "to": "new words"}]
Each "from" must be exactly what stands there now, or nothing at all is changed. A draft somebody has on the block stays theirs: it is refused then."""
import copy
import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from api.models import ComponentData
from api.views import ComponentDataView


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('file')
        parser.add_argument('--by', default='')
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--undo', action='store_true')

    def handle(self, *args, file, by, apply, undo, **options):
        if apply and undo:
            raise CommandError('Either --apply or --undo.')
        User = get_user_model()
        user = User.objects.filter(**{User.USERNAME_FIELD: by}, is_staff=True, is_active=True).first() if by else None
        if (apply or undo) and user is None:
            raise CommandError('--by must be an active staff account: the change is recorded in its name.')
        steps, blocks = json.loads(Path(file).read_text()), {}
        with transaction.atomic():
            for s in steps:
                old, new = (s['to'], s['from']) if undo else (s['from'], s['to'])
                if s['block'] not in blocks:
                    row = ComponentData.objects.select_for_update().filter(name=s['block']).first()
                    if row is None:
                        raise CommandError(f'{s["block"]}: there is no saved block of this name. Nothing was changed.')
                    if row.draft_data:
                        raise CommandError(f'{s["block"]}: somebody has an unpublished draft. Nothing was changed.')
                    blocks[s['block']] = (row, copy.deepcopy(row.data))
                *way, last = s['path']
                try:
                    place = blocks[s['block']][1]
                    for key in way:
                        place = place[key]
                    now = place[last]
                except (KeyError, IndexError, TypeError):
                    raise CommandError(f'{s["block"]} {s["path"]}: this field does not exist. Nothing was changed.') from None
                if now != old:
                    raise CommandError(f'{s["block"]} {s["path"]}: other words stand there now: {str(now)[:200]!r}. Nothing was changed.')
                place[last] = new
                self.stdout.write(f'{s["block"]} {s["path"]}\n  - {old}\n  + {new}')
            if not (apply or undo):
                return self.stdout.write('Only shown. Nothing was changed.')
            for row, data in blocks.values():
                ComponentDataView.keep_original(row)
                row.data, row.updated_by = data, user
                row.save()
                ComponentDataView._snapshot(row, user, 'undo of a prepared correction' if undo else 'prepared correction')
        self.stdout.write(f'{"Put back" if undo else "Published"}: {len(steps)} texts in {len(blocks)} blocks.')
