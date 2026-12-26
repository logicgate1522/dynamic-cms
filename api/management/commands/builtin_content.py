"""Carry the website's built-in text to another copy of the site, so AI access knows every block there from the first minute.

    python manage.py builtin_content save path.json      python manage.py builtin_content load path.json   (- reads stdin)
"""
import json
import sys

from django.core.management.base import BaseCommand

from api.builtin_content import MAX_BLOCKS, save_blocks
from api.models import BuiltInContent


class Command(BaseCommand):
    help = "Save or load the text built into the website's design."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["save", "load"])
        parser.add_argument("path")

    def handle(self, *args, action, path, **options):
        if action == "save":
            rows = [{"name": r.name, "label": r.label, "paths": r.paths, "data": r.data} for r in BuiltInContent.objects.order_by("name")]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=1)
            return self.stdout.write(f"Saved {len(rows)} blocks")
        rows = json.load(sys.stdin if path == "-" else open(path, encoding="utf-8"))
        changed = sum(save_blocks(rows[i:i + MAX_BLOCKS]) for i in range(0, len(rows), MAX_BLOCKS))
        self.stdout.write(f"{len(rows)} blocks, {changed} new or changed")
