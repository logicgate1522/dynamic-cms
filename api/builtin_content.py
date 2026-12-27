"""The text built into the website's design. It lives in the frontend, so the server learns it from the editor: a signed-in staff
member's browser sends it once per page (BuiltInContentView). Visitors never get it from here; it lets AI access read and edit a
block nobody has saved yet, and gives the first publish an original to go back to."""
import json
import re

from django.db import transaction
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import look
from .models import BuiltInContent
from .utils import deep_merge

NAME = re.compile(r"[-\w]{1,255}")
MAX_BLOCKS, MAX_BYTES, MAX_PATHS = 100, 100_000, 60


def save_blocks(blocks, path=""):
    """Remember each block; returns how many were new or changed. Anything malformed is skipped."""
    saved = 0
    path = str(path or "").split("?")[0].split("#")[0][:255]
    with transaction.atomic():
        for block in blocks[:MAX_BLOCKS] if isinstance(blocks, list) else []:
            if not isinstance(block, dict) or not isinstance(block.get("data"), dict) or not block["data"]:
                continue
            name, data = block.get("name"), block["data"]
            if not isinstance(name, str) or not NAME.fullmatch(name) or len(json.dumps(data)) > MAX_BYTES:
                continue
            row, created = BuiltInContent.objects.select_for_update().get_or_create(name=name, defaults={"data": data})
            label = str(block.get("label") or name)[:255]
            new_paths = [str(p)[:255] for p in (block.get("paths") if isinstance(block.get("paths"), list) else [path]) if str(p).startswith("/")]
            paths = [*row.paths, *(p for p in dict.fromkeys(new_paths) if p not in row.paths)][:MAX_PATHS]
            if created or (row.data, row.label, row.paths) != (data, label, paths):
                row.data, row.label, row.paths = data, label, paths
                row.save()
                saved += 1
    return saved


def original(name):
    if name == look.NAME:
        return look.defaults()
    row = BuiltInContent.objects.filter(name=name).first()
    return row.data if row else {}


def shown(name, data):
    """What the page shows for this stored content: the built-in text with the stored fields over it."""
    return deep_merge(original(name), data or {})


class BuiltInContentView(APIView):
    """POST content/built-in/ {path, blocks: [{name, label, data}]} (admin)."""
    permission_classes = [IsAdminUser]

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        return Response({"saved": save_blocks(body.get("blocks"), body.get("path"))})
