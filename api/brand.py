"""Facts about the brand with their approval. The one place that decides; the staff page and the AI tools both call it."""
from django.db import transaction
from django.utils import timezone

from .models import BrandFact

S = BrandFact.Status
STEPS = {S.PROPOSED: (S.APPROVED, S.REJECTED), S.APPROVED: (S.RETIRED,), S.REJECTED: (S.APPROVED,), S.RETIRED: ()}


def same(text):
    return " ".join(text.lower().split()).rstrip(".")


def propose(user, kind, text, topic="", source="", replaces=None):
    """(the fact, True when it is new). The same text is not proposed twice, also not when it was refused before."""
    text = " ".join(text.split())
    for row in BrandFact.objects.filter(kind=kind).exclude(status=S.RETIRED):
        if same(row.text) == same(text):
            return row, False
    return BrandFact.objects.create(kind=kind, text=text, topic=topic.strip(), source=source.strip(), replaces=replaces, proposed_by=user), True


def why_not(row, status):
    """Why this decision is not possible now, or ''."""
    return "" if status in STEPS[S(row.status)] else f'This is "{row.get_status_display()}" and cannot become "{S(status).label}".'


def decide(user, pk, status):
    """Only for a person: a staff page, or an action a person approved."""
    with transaction.atomic():
        row = BrandFact.objects.select_for_update().get(pk=pk)
        if reason := why_not(row, status):
            raise ValueError(reason)
        row.status, row.decided_by, row.decided_at = status, user, timezone.now()
        row.save(update_fields=["status", "decided_by", "decided_at"])
        if status == S.APPROVED and row.replaces_id:
            BrandFact.objects.filter(pk=row.replaces_id, status=S.APPROVED).update(status=S.RETIRED, decided_by=user, decided_at=row.decided_at)
    return row
