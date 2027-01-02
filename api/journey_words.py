"""A visit in plain words (R36): every step as the action the person took —
the words of what they clicked and the section it was in, the question they
opened, the form fields they filled and the one they stopped at, where they
left — and what each stage of the ladder means and what got this visit there.

One source for Site tools → Journeys, a contact's journey and the AI tools
(`get_visit`), so staff and assistants read the same sentences. Built from
the step itself, then the site facts (form field labels, section headings,
FAQ questions, offering names), so steps recorded before a label existed
still read well. Never a field's value: only its label.
"""

import re

from django.core.cache import cache

STAGE_MEANS = {
    "arrived": "Opened a page of the site.",
    "engaged": "Stayed: read for 10 seconds or more, opened a second page, or clicked, scrolled or opened a question.",
    "interested": "Looked at something you offer: opened or read an offering's page or section closely.",
    "ready": "Showed they want to act: clicked a booking or contact button, opened the booking/contact page or tapped to call or email.",
    "started": "Started filling in a form (or a checkout).",
    "converted": "Sent a form (an enquiry or booking) or bought.",
}

CONTACT = {"phone": "Tapped to call", "email": "Tapped to email", "whatsapp": "Opened WhatsApp", "sms": "Tapped to text"}
AREAS = {"header": "the top menu", "footer": "the footer", "menu": "the menu"}
# How a click reads, by what was clicked: "Opened the “Prices” tab", "Picked “Honiton”", "Ticked “Send me news”".
VERBS = {"tab": ("Opened the", " tab"), "toggle": ("Picked", ""), "option": ("Picked", ""), "checkbox": ("Ticked", ""),
         "link": ("Clicked the link", ""), "image": ("Clicked the picture", ""), "button": ("Clicked", "")}


def _quote(text, n=70):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return f"“{text[:n - 1]}…”" if len(text) > n else f"“{text}”" if text else ""


def _human(key):
    """'home-hero' → 'hero', 'pricing_table' → 'pricing table'."""
    text = re.sub(r"[-_]+", " ", str(key or "")).strip()
    words = text.split()
    if len(words) > 1 and words[0] in ("home", "page", "site"):
        words = words[1:]
    return " ".join(words)


def context():
    """Labels from the site: forms and their fields, section headings, FAQ questions, offerings, page titles."""
    from .seo_resolve import cache_version
    key = f"cms-journey-words:{cache_version('seo')}:{cache_version('tracking')}"
    data = cache.get(key)
    if data is not None:
        return data
    data = {"forms": {}, "fields": {}, "blocks": {}, "faqs": {}, "intents": {}, "titles": {}, "brand": ""}
    try:
        from .models import ComponentData
        for row in ComponentData.objects.filter(name__startswith="form-"):
            name = row.name[len("form-"):]
            d = row.data or {}
            data["forms"][name] = str(d.get("label") or "")[:80]
            for f in d.get("fields") or []:
                if isinstance(f, dict) and f.get("name"):
                    data["fields"][f"{name}.{f['name']}"] = str(f.get("label") or "")[:80]
    except Exception:
        pass
    try:
        from .site_facts import get_facts
        facts = get_facts()
        data["brand"] = str((facts.get("org") or {}).get("name") or "")
        for f in facts.get("forms") or []:
            for field in f.get("fields") or []:
                data["fields"].setdefault(f"{f['name']}.{field.get('name')}", str(field.get("label") or "")[:80])
        for name, b in (facts.get("blocks") or {}).items():
            if b.get("heading"):
                data["blocks"][name] = str(b["heading"])[:90]
        for q in facts.get("faqs") or []:
            if q.get("block") and q.get("item"):
                data["faqs"][f"{q['block']}#{q['item']}"] = str(q.get("question") or "")[:160]
        for p in facts.get("pages") or []:
            if p.get("path") and p.get("title"):
                data["titles"][p["path"]] = str(p["title"])[:120]
    except Exception:
        pass
    try:
        from .tracking_plan import get_plan
        data["intents"] = {i["id"]: i.get("label") or i["id"] for i in get_plan().get("intents") or []}
    except Exception:
        pass
    cache.set(key, data, 300)
    return data


def _title(path, label, ctx):
    title = str(label or ctx["titles"].get(path) or "").strip()
    brand = ctx.get("brand") or ""
    for sep in (" | ", " – ", " — ", " - "):
        if sep in title:
            head, tail = title.rsplit(sep, 1)
            if not brand or brand.lower() in tail.lower():
                title = head
    return title


def _section(block, props, ctx, lead="in the"):
    heading = props.get("block_title") or ctx["blocks"].get(block) or ""
    if heading:
        return f"{lead} {_quote(heading, 60)} section"
    if block and block not in ("header", "footer"):
        return f"{lead} {_human(block)} section"
    return {"header": "in the top menu", "footer": "in the footer"}.get(block, "")


def _form(name, ctx):
    label = ctx["forms"].get(name) or _human(name)
    return f"the {_quote(label, 50)} form" if label else "a form"


def _field(form, field, props, key, ctx):
    label = props.get(key) or ctx["fields"].get(f"{form}.{field}") or _human(field)
    return _quote(label, 40) if label else ""


CHROME = re.compile(r"^(header|footer|nav|menu|site-?header|site-?footer|consent|cookie|banner)", re.I)


def quiet(step):
    """Steps that say nothing about the person: seeing the site's own header, footer or cookie banner."""
    return step["name"] == "section_view" and bool(CHROME.match(step.get("block") or ""))


def describe(step, ctx=None):
    """{text, detail, kind} for one step (the dict visit_detail builds)."""
    ctx = ctx or context()
    name, p, props = step["name"], step.get("path") or "/", step.get("props") or {}
    block, label, form = step.get("block") or "", step.get("label") or "", step.get("form") or ""
    where = "" if block.startswith("form") else _section(block, props, ctx)
    target = props.get("cta_target")
    if name == "page_view":
        title = _title(p, label, ctx)
        bits = []
        if step.get("seconds") is not None:
            bits.append(f"read for {_secs(step['seconds'])}")
        if step.get("scroll"):
            bits.append(f"scrolled {step['scroll']}% down")
        if props.get("last_block_title") or props.get("last_block"):
            bits.append(f"last saw {_section(props.get('last_block'), {'block_title': props.get('last_block_title')}, ctx, 'the')}")
        return {"kind": "page", "text": f"Opened {_quote(title, 70) if title else p}" + (f" ({p})" if title else ""), "detail": ", ".join(bits)}
    if name == "section_view":
        return {"kind": "section", "text": f"Looked at {_section(block, props, ctx, 'the') or 'a section'}", "detail": ""}
    if name == "scroll_depth":
        return {"kind": "read", "text": f"Scrolled {props.get('percent') or '?'}% down the page", "detail": ""}
    if name == "service_engaged":
        what = ctx["intents"].get(step.get("intent")) or _human(step.get("intent")) or "an offering"
        return {"kind": "read", "text": f"Read about {_quote(what, 60)} closely", "detail": "30 seconds or half the page"}
    if name == "cta_click":
        return {"kind": "click", "text": f"Clicked {_quote(label) or 'a button'}" + (f" {where}" if where else ""),
                "detail": f"went to {target}" if target else ""}
    if name == "nav_click":
        return {"kind": "click", "text": f"Used {AREAS.get(props.get('nav_area'), 'the menu')}: {_quote(label) or 'a link'}", "detail": ""}
    if name in ("ui_click", "rage_click"):
        what = _quote(props.get("click_text") or label)
        if name == "rage_click":
            return {"kind": "warn", "text": f"Clicked {what or 'something'} again and again" + (f" {where}" if where else ""),
                    "detail": f"{props.get('count') or 3} quick clicks — it may not have responded"}
        verb, tail = VERBS.get(props.get("click_kind"), VERBS["button"])
        text = f"{verb} {what}{tail}" if what else "Clicked something"
        return {"kind": "click", "text": text + (f" {where}" if where else ""), "detail": f"went to {target}" if target else ""}
    if name == "faq_open":
        q = props.get("faq_question") or label or ctx["faqs"].get(f"{block}#{props.get('item')}") or ""
        glued = re.split(r"(?<=[a-z?.!])(?=[A-Z][a-z])", q, maxsplit=1) if q else [q]
        if len(glued) > 1 and " " in glued[0] and len(glued[0]) >= 8:  # a question run into its answer (older steps)
            q = glued[0]
        if not q:
            return {"kind": "question", "text": "Opened a question" + (f" {where}" if where else ""), "detail": ""}
        text = f"Opened the question {_quote(q, 90)}" if q.rstrip().endswith("?") else f"Opened {_quote(q, 90)}" + (f" {where}" if where else "")
        return {"kind": "question", "text": text, "detail": ""}
    if name == "form_start":
        first = _field(form, props.get("field"), props, "field_label", ctx) if props.get("field") else ""
        return {"kind": "form", "text": f"Started filling in {_form(form, ctx)}" + (f" {where}" if where else ""), "detail": f"began with {first}" if first else ""}
    if name == "form_field":
        return {"kind": "form", "text": f"Filled in {_field(form, props.get('field'), props, 'field_label', ctx) or 'a field'}", "detail": ""}
    if name == "form_error":
        return {"kind": "warn", "text": f"Got an error on {_field(form, props.get('field'), props, 'field_label', ctx) or 'a field'}", "detail": f"in {_form(form, ctx)}"}
    if name == "form_abandon":
        nxt = _field(form, props.get("next_field"), props, "next_label", ctx) if props.get("next_field") else ""
        last = _field(form, props.get("last_field"), props, "last_label", ctx) if props.get("last_field") else ""
        stop = f"stopped at {nxt}" if nxt else f"last filled {last}" if last else "stopped"
        count = f" ({props['filled']} of {props['fields']} fields filled)" if props.get("fields") else ""
        return {"kind": "leave", "text": f"Left {_form(form, ctx)} unfinished — {stop}{count}", "detail": ""}
    if name == "generate_lead":
        return {"kind": "lead", "text": f"Sent {_form(form, ctx)}", "detail": "recorded by the server" if props.get("recorded") == "server" else ""}
    if name == "contact_click":
        return {"kind": "contact", "text": CONTACT.get(props.get("method"), "Tapped a contact link") + (f" {where}" if where else ""), "detail": ""}
    if name == "outbound_click":
        return {"kind": "leave", "text": f"Went to another website: {props.get('link_domain') or 'a link'}", "detail": ""}
    if name == "file_download":
        return {"kind": "click", "text": f"Downloaded a {(props.get('file_ext') or 'file').upper()} file", "detail": ""}
    if name == "search":
        return {"kind": "click", "text": f"Searched for {_quote(props.get('search_term'), 50) or 'something'}", "detail": ""}
    if name == "view_item":
        return {"kind": "read", "text": f"Looked at {_quote(props.get('item') or label) or 'a product'}", "detail": ""}
    if name == "add_to_cart":
        return {"kind": "click", "text": f"Added {_quote(props.get('item') or label) or 'a product'} to the basket", "detail": ""}
    if name == "begin_checkout":
        return {"kind": "form", "text": "Started the checkout", "detail": ""}
    if name == "purchase":
        return {"kind": "lead", "text": "Bought" + (f" for {step['value']:g}" if step.get("value") else ""), "detail": ""}
    return {"kind": "click", "text": _human(name).capitalize(), "detail": label}


def fold(steps):
    """Consecutive sections seen on one page become one line: "Looked at 5 sections: “A”, “B”, “C” and 2 more"."""
    out = []
    for s in steps:
        prev = out[-1] if out else None
        if s["name"] == "section_view":
            s["_heading"] = s["text"].removeprefix("Looked at the ").removesuffix(" section")
            if prev and prev["name"] == "section_view" and prev["path"] == s["path"]:
                prev.setdefault("sections", [prev["_heading"]]).append(s["_heading"])
                continue
        out.append(s)
    for s in out:
        names = s.pop("sections", None)
        s.pop("_heading", None)
        if names:
            shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
            s.update({"text": f"Looked at {len(names)} sections: {shown}", "detail": "; ".join(names) if len(names) > 3 else "", "count": len(names)})
    return out


def _secs(s):
    s = int(s or 0)
    return f"{s // 60}m {s % 60:02d}s" if s >= 60 else f"{s}s"


def stopped(steps, visit, ctx=None):
    """Where the visit ended: the last page (title, time, scroll, last section) and any form left unfinished."""
    ctx = ctx or context()
    pages = [s for s in steps if s["name"] == "page_view"]
    last = pages[-1] if pages else None
    out = {"converted": bool(visit.get("converted"))}
    if last:
        props = last.get("props") or {}
        section = props.get("last_block_title") or ctx["blocks"].get(props.get("last_block") or "") or ""
        if not section:
            seen = [s for s in steps if s["name"] == "section_view" and s["path"] == last["path"] and s["seq"] > last["seq"]]
            if seen:
                section = (seen[-1].get("props") or {}).get("block_title") or ctx["blocks"].get(seen[-1]["block"]) or _human(seen[-1]["block"])
        out.update({"path": last["path"], "title": _title(last["path"], last.get("label"), ctx), "seconds": last.get("seconds"),
                    "scroll": last.get("scroll"), "section": section})
    left = [s for s in steps if s["name"] == "form_abandon"]
    if left and not visit.get("converted"):
        out["form"] = describe(left[-1], ctx)["text"]
    parts = []
    if last:
        head = f"Left from {_quote(out['title'], 60) if out['title'] else last['path']}"
        if out.get("seconds") is not None:
            head += f" after {_secs(out['seconds'])} on that page"
        parts.append(head)
        if out.get("scroll"):
            parts.append(f"{out['scroll']}% down")
        if out.get("section"):
            parts.append(f"last section seen: {_quote(out['section'], 60)}")
    if out.get("converted"):
        parts.insert(0, "Converted")
    out["text"] = ", ".join(parts)
    return out


def stage_reasons(steps, stage_at, labels, ctx=None):
    """For each stage this visit reached: what it means and the step that got it there."""
    from .journeys import STAGES, STAGE_LABELS
    ctx = ctx or context()
    by_time = {}
    for s in steps:
        by_time.setdefault(s["at"], s)
    out = []
    for key in STAGES:
        when = (stage_at or {}).get(key) if key != "arrived" else (steps[0]["at"] if steps else None)
        if not when:
            continue
        step = by_time.get(str(when))
        why = describe(step, ctx)["text"] if step and key != "arrived" else ""
        if key == "engaged" and not why:
            why = "Read for 10 seconds or more"
        if key == "arrived" and steps:
            why = describe(steps[0], ctx)["text"]
        out.append({"key": key, "label": labels.get(key, STAGE_LABELS[key]), "means": STAGE_MEANS[key], "at": when, "why": why})
    return out


KEY_STEPS = ("cta_click", "faq_open", "form_start", "form_abandon", "generate_lead", "contact_click", "purchase", "add_to_cart", "rage_click", "service_engaged")


def summary(steps, ctx=None):
    """One line for the visits list: the actions that matter, in order (at most four)."""
    ctx = ctx or context()
    seen, out = set(), []
    for s in steps:
        if s["name"] not in KEY_STEPS:
            continue
        text = describe(s, ctx)["text"]
        text = re.sub(r" in the “[^”]*” section| in the [a-z ]+ section", "", text)
        if text in seen:
            continue
        seen.add(text)
        out.append(text)
    if len(out) > 4:
        out = out[:3] + [f"+{len(out) - 3} more"]
    return " · ".join(out)
