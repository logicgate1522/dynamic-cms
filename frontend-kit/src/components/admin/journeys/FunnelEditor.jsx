"use client";

import { useState } from "react";

import { input } from "@/components/admin/tracking/ui";
import { buttonStyles } from "@/components/cms/Drawer";
import NumberInput from "@/components/cms/NumberInput";
import { apiRequest } from "@/lib/api";

/* =========================================
   A funnel (R36): ordered steps, each reached when ANY of its conditions
   happens (an event, optionally on a page, a page type, a form, a block or a
   plan conversion). Saved through journeys/funnels/; an edited automatic
   funnel is no longer rebuilt from the site.
========================================= */

const EVENT_LABELS = {
    page_view: "Viewed a page", cta_click: "Clicked a call to action", nav_click: "Used the menu", section_view: "Saw a section",
    scroll_depth: "Scrolled an article", service_engaged: "Read an offering closely", faq_open: "Opened a question", form_start: "Started a form",
    form_error: "Had a form error", form_abandon: "Left a form unfinished", generate_lead: "Sent an enquiry", contact_click: "Clicked phone/email/WhatsApp",
    outbound_click: "Left for another site", file_download: "Downloaded a file", search: "Searched", view_item: "Viewed a product",
    add_to_cart: "Added to basket", begin_checkout: "Started checkout", purchase: "Bought",
};
const FIELDS = [["path", "Exact page", "/contact"], ["pathPrefix", "Pages under", "/services"], ["pageType", "Page type", "service"],
    ["form", "Form", "enquiry"], ["block", "Block", "home-hero"], ["conversion", "Plan conversion", "booking_request"]];

const blank = () => ({ label: "", any: [{ event: "page_view" }] });

export default function FunnelEditor({ funnel, events = [], onSaved, onCancel }) {
    const [label, setLabel] = useState(funnel?.label || "");
    const [scope, setScope] = useState(funnel?.scope || "session");
    const [windowDays, setWindowDays] = useState(funnel?.windowDays || 7);
    const [steps, setSteps] = useState(() => (funnel?.steps?.length ? funnel.steps.map((s) => ({ label: s.label, any: s.any.map((m) => ({ ...m })) })) : [blank(), blank()]));
    const [error, setError] = useState("");
    const [saving, setSaving] = useState(false);
    const names = events.length ? events : Object.keys(EVENT_LABELS);

    const setStep = (i, next) => setSteps(steps.map((s, k) => (k === i ? next : s)));
    const setMatcher = (i, m, next) => setStep(i, { ...steps[i], any: steps[i].any.map((x, k) => (k === m ? next : x)) });
    const move = (i, d) => {
        const j = i + d;
        if (j < 0 || j >= steps.length) return;
        const next = [...steps];
        [next[i], next[j]] = [next[j], next[i]];
        setSteps(next);
    };
    const save = async () => {
        setSaving(true);
        setError("");
        const body = {
            label, scope, windowDays,
            steps: steps.map((s, i) => ({ label: s.label || `Step ${i + 1}`,
                any: s.any.map((m) => Object.fromEntries(Object.entries(m).filter(([, v]) => v !== "" && v != null && v !== false))) })),
        };
        try {
            const saved = funnel ? await apiRequest(`journeys/funnels/${funnel.id}/`, { method: "PUT", body }) : await apiRequest("journeys/funnels/", { method: "POST", body });
            onSaved(saved);
        } catch (err) {
            setError([err.message, ...Object.entries(err.body?.errors || {}).map(([k, v]) => `${k}: ${v}`)].join(" · "));
        } finally {
            setSaving(false);
        }
    };
    return (
        <div className="space-y-4" data-cms-funnel-editor>
            <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto]">
                <label className="text-[12px] font-semibold text-[var(--cms-text)]">Name
                    <input className={input} value={label} maxLength={100} onChange={(e) => setLabel(e.target.value)} placeholder="Visit to booking" />
                </label>
                <label className="text-[12px] font-semibold text-[var(--cms-text)]">Follow
                    <select className={input} value={scope} onChange={(e) => setScope(e.target.value)}>
                        <option value="session">Within one visit</option>
                        <option value="visitor">Across visits</option>
                    </select>
                </label>
                {scope === "visitor" ? (
                    <label className="text-[12px] font-semibold text-[var(--cms-text)]">Within (days)
                        <NumberInput integer min={1} max={90} className={input} value={windowDays} onChange={setWindowDays} />
                    </label>
                ) : null}
            </div>
            <ol className="space-y-3">
                {steps.map((s, i) => (
                    <li key={i} className="rounded-xl border border-[var(--cms-line)] p-3">
                        <div className="mb-2 flex items-center gap-2">
                            <span className="text-[12px] font-bold text-[var(--cms-muted)]">{i + 1}.</span>
                            <input aria-label={`Step ${i + 1} name`} className={input} value={s.label} maxLength={60} placeholder="What this step means, e.g. Opened the booking page"
                                onChange={(e) => setStep(i, { ...s, label: e.target.value })} />
                            <button type="button" className={buttonStyles.link} disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">↑</button>
                            <button type="button" className={buttonStyles.link} disabled={i === steps.length - 1} onClick={() => move(i, 1)} aria-label="Move down">↓</button>
                            <button type="button" className="text-[12px] font-semibold text-[#B42318] disabled:opacity-40" disabled={steps.length <= 2} onClick={() => setSteps(steps.filter((_, k) => k !== i))}>Remove</button>
                        </div>
                        {s.any.map((m, k) => (
                            <div key={k} className="mb-2 rounded-lg bg-[var(--cms-subtle)] p-2">
                                <div className="flex flex-wrap items-center gap-2 text-[12px]">
                                    {k ? <span className="font-semibold text-[var(--cms-muted)]">or</span> : null}
                                    <select aria-label="Event" className={`${input} !w-auto`} value={m.event || ""} onChange={(e) => setMatcher(i, k, { ...m, event: e.target.value })}>
                                        <option value="">Any step</option>
                                        {names.map((n) => <option key={n} value={n}>{EVENT_LABELS[n] || n}</option>)}
                                    </select>
                                    <label className="inline-flex items-center gap-1"><input type="checkbox" checked={Boolean(m.intentPage)} onChange={(e) => setMatcher(i, k, { ...m, intentPage: e.target.checked })} /> on an offering page</label>
                                    {s.any.length > 1 ? <button type="button" className="ml-auto text-[11px] text-[#B42318]" onClick={() => setStep(i, { ...s, any: s.any.filter((_, x) => x !== k) })}>remove</button> : null}
                                </div>
                                <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
                                    {FIELDS.map(([key, name, hint]) => (
                                        <label key={key} className="text-[11px] text-[var(--cms-text-2)]">{name}
                                            <input className={input} value={Array.isArray(m[key]) ? m[key].join(",") : m[key] || ""} placeholder={hint}
                                                onChange={(e) => setMatcher(i, k, { ...m, [key]: key === "pageType" && e.target.value.includes(",") ? e.target.value.split(",").map((x) => x.trim()) : e.target.value })} />
                                        </label>
                                    ))}
                                </div>
                            </div>
                        ))}
                        {s.any.length < 6 ? <button type="button" className={buttonStyles.link} onClick={() => setStep(i, { ...s, any: [...s.any, { event: "page_view" }] })}>+ Or another way to reach this step</button> : null}
                    </li>
                ))}
            </ol>
            {steps.length < 10 ? <button type="button" className={buttonStyles.secondary} onClick={() => setSteps([...steps, blank()])}>Add a step</button> : null}
            {error ? <p className="rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{error}</p> : null}
            <div className="flex gap-2">
                <button type="button" className={buttonStyles.primary} disabled={saving || !label.trim()} onClick={save}>{saving ? "Saving…" : "Save funnel"}</button>
                <button type="button" className={buttonStyles.secondary} onClick={onCancel}>Cancel</button>
            </div>
        </div>
    );
}
