"""Prices, discounts and delivery dates that stand in a text, compared with what the shop really has (CMS-041).

A text does not change when the price does, so it slowly becomes wrong, also in the answers search engines show. The project says what is true:

    PRODUCT_FACTS = 'shop.text_facts.current'      # settings; empty: nothing is checked

    def current():
        return {'money': {'S$': {179, 299}, 'RM': {569}},      # every sign a price is written with -> the prices that are true now
                'dates': {date(2027, 2, 5)},                   # delivery dates that are true now
                'percents': {40},                              # discounts that are true now
                'texts': [('product Lamp', 'its description')]}   # optional: texts outside the CMS

It reports only what contradicts; it does not say that the rest is right.
"""
import re
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.utils.module_loading import import_string

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_M = "|".join(f"{m}|{m[:3]}" for m in MONTHS)
DATE = re.compile(rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+({_M})\b\.?|({_M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\d))(?:,?\s+(20\d\d))?", re.I)
PERCENT = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?%")
# A sentence is about the offer only when it says so: "founded on 2 February" and "40% cotton" are no business of the shop.
DELIVERY = re.compile(r"deliver|dispatch|ship|arriv|pre-?order|in stock|available from", re.I)
OFFER = re.compile(r"pre-?order|discount|\boff\b|below the|cheaper|\bsale\b|\bsave\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])|\n+")


def current():
    path = getattr(settings, "PRODUCT_FACTS", "")
    return import_string(path)() if path else None


def _number(text):
    """1,001.40 and 1.001,40 and 2.519.400"""
    text = text.rstrip(".,")
    last = max(text.rfind("."), text.rfind(","))
    if last >= 0 and len(text) - last - 1 in (1, 2):
        text = re.sub(r"[.,]", "", text[:last]) + "." + text[last + 1:]
    else:
        text = re.sub(r"[.,]", "", text)
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def contradictions(text, facts):
    """What this text says that the shop does not: ['S$311.40 (no price of the shop)', …]"""
    if not facts or not text:
        return []
    found, text = [], text.replace("\xa0", " ")
    for sign, true in sorted((facts.get("money") or {}).items(), key=lambda x: -len(x[0])):
        true = {Decimal(str(v)) for v in true}
        for m in re.finditer(rf"(?<![A-Za-z$]){re.escape(sign)}\s?(\d[\d.,]*)", text):
            amount = _number(m[1])
            if amount is not None and amount not in true:
                found.append(f"{m[0].rstrip('.,')} (no price of the shop)")
    dates = facts.get("dates") or set()
    percents = {Decimal(str(p)) for p in facts.get("percents") or ()}
    for sentence in SENTENCE.split(text):
        if DELIVERY.search(sentence):
            for m in DATE.finditer(sentence):
                day, month, year = int(m[1] or m[4]), next(i for i, name in enumerate(MONTHS, 1) if name.startswith((m[2] or m[3]).lower()[:3])), m[5]
                if not any((d.day, d.month) == (day, month) and (not year or d.year == int(year)) for d in dates):
                    found.append(f"{m[0].strip()} (no delivery date of the shop)")
        if OFFER.search(sentence):
            for m in PERCENT.finditer(sentence):
                if Decimal(m[1]) not in percents:
                    found.append(f"{m[0]} (no discount of the shop)")
    return list(dict.fromkeys(found))


def stored():
    """[(where, text)] of everything visitors can read that comes from the CMS, the design's own words included."""
    from .launch_check import published_texts
    from .models import BuiltInContent, ComponentData
    yield from published_texts()
    saved = {c.name: c.data or {} for c in ComponentData.objects.all()}
    from .launch_check import _strings
    from .utils import deep_merge
    for row in BuiltInContent.objects.all():
        changed = {(p, t) for p, t in _strings(saved.get(row.name, {}))}
        for path, text in _strings(deep_merge(row.data or {}, saved.get(row.name, {}))):
            if (path, text) not in changed:
                yield f"block “{row.name}” → {path}", text


def report():
    """[{where, text, wrong}] for the launch check, the SEO audit and the page check."""
    facts = current()
    if not facts:
        return []
    rows, seen = [], set()
    for where, text in [*stored(), *(facts.get("texts") or [])]:
        wrong = contradictions(text, facts)
        if wrong and (where, text) not in seen:
            seen.add((where, text))
            rows.append({"where": where, "text": text if len(text) <= 160 else text[:157] + "…", "wrong": wrong})
    return rows
