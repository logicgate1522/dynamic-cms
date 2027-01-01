"use client";

import { useEffect, useMemo, useState } from "react";

import { Bars, Delta, duration, fmt, FunnelChart, HeatTable, pct, Sankey, SERIES, Split, StageTrack, Trend } from "@/components/admin/journeys/charts";
import FunnelEditor from "@/components/admin/journeys/FunnelEditor";
import { Empty, input, Section } from "@/components/admin/tracking/ui";
import { formatDate, useApi } from "@/components/admin/useApi";
import { buttonStyles } from "@/components/cms/Drawer";
import NumberInput from "@/components/cms/NumberInput";
import { apiRequest } from "@/lib/api";

/* =========================================
   Site tools → Journeys (R36): the whole customer journey, from the site's
   own first-party record (api/journeys.py).
   - Overview: visits vs the period before, sources, landing/exit pages,
     devices, countries, the stage ladder and plain-language insights
   - Funnels: built from the business, editable; drop-off, time between
     steps, where people went instead, split by channel/device/…
   - Flow: page-to-page Sankey from the landing page, from any page, or the
     pages before converting; the most common whole paths
   - Pages: reading time, scroll, exits, conversion lift
   - Visits: every visit step by step · Live: who is here now
   Filters apply to every tab; clicking a row filters by it.
========================================= */

const TABS = [["overview", "Overview"], ["funnels", "Funnels"], ["flow", "Flow"], ["pages", "Pages"], ["visits", "Visits"], ["live", "Live"], ["settings", "Settings"]];
const PERIODS = [[1, "Today"], [7, "7 days"], [30, "30 days"], [90, "90 days"], [365, "12 months"]];
const CHANNELS = [["paid_search", "Paid search"], ["paid_social", "Paid social"], ["display", "Display ads"], ["organic_search", "Search"],
    ["organic_social", "Social"], ["ai", "AI assistants"], ["email", "Email"], ["referral", "Other websites"], ["affiliate", "Partners"], ["direct", "Direct"]];
const FILTER_LABELS = { channel: "Channel", source: "Source", campaign: "Campaign", device: "Device", country: "Country", landing: "Landed on",
    browser: "Browser", os: "System", in_app: "App", converted: "Converted", day: "Day", page: "Saw page" };

function query(filters, extra = {}) {
    const q = new URLSearchParams();
    const all = { ...filters, ...extra };
    if (all.day) {
        q.set("from", all.day);
        q.set("to", all.day);
    } else q.set("days", String(all.days || 30));
    for (const [k, v] of Object.entries(all)) {
        if (["days", "day"].includes(k) || v == null || v === "") continue;
        q.set(k, String(v));
    }
    return q.toString();
}

export default function JourneysPanel({ initialTab = "overview" }) {
    const [tab, setTab] = useState(initialTab);
    const [filters, setFilters] = useState({ days: 30 });
    const [visitSid, setVisitSid] = useState("");
    const [visitFilter, setVisitFilter] = useState({});
    const set = (key, value) => setFilters((f) => ({ ...f, [key]: value }));
    const drop = (key) => setFilters((f) => {
        const next = { ...f };
        delete next[key];
        return next;
    });
    const chips = Object.entries(filters).filter(([k, v]) => k !== "days" && v !== "" && v != null);
    const openVisits = (extra) => {
        setVisitFilter(extra || {});
        setTab("visits");
    };
    return (
        <div data-cms-journeys-panel>
            <div className="mb-3 flex flex-wrap items-center gap-2">
                <select aria-label="Period" className={`${input} !w-auto`} value={filters.day ? "" : filters.days} onChange={(e) => { drop("day"); set("days", Number(e.target.value)); }}>
                    {filters.day ? <option value="">{filters.day}</option> : null}
                    {PERIODS.map(([d, label]) => <option key={d} value={d}>{label}</option>)}
                </select>
                <select aria-label="Channel" className={`${input} !w-auto`} value={filters.channel || ""} onChange={(e) => (e.target.value ? set("channel", e.target.value) : drop("channel"))}>
                    <option value="">All channels</option>
                    {CHANNELS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
                <select aria-label="Device" className={`${input} !w-auto`} value={filters.device || ""} onChange={(e) => (e.target.value ? set("device", e.target.value) : drop("device"))}>
                    <option value="">All devices</option>
                    <option value="mobile">Phones</option>
                    <option value="tablet">Tablets</option>
                    <option value="desktop">Computers</option>
                </select>
                {chips.filter(([k]) => !["channel", "device"].includes(k)).map(([k, v]) => (
                    <button key={k} type="button" onClick={() => drop(k)} className="rounded-full bg-[#EFF6FF] px-2.5 py-1 text-[12px] font-semibold text-[#1D4ED8] hover:bg-[#DBEAFE]" title="Remove this filter">
                        {FILTER_LABELS[k] || k}: {k === "converted" ? (v === "1" ? "yes" : "no") : String(v)} ✕
                    </button>
                ))}
                {chips.length ? <button type="button" className={buttonStyles.link} onClick={() => setFilters({ days: filters.days || 30 })}>Clear filters</button> : null}
            </div>
            <div className="mb-4 flex flex-wrap gap-1 border-b border-[#E2E8F0]" role="tablist">
                {TABS.map(([key, label]) => (
                    <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
                        className={`-mb-px border-b-2 px-3 py-2 text-[13px] font-semibold ${tab === key ? "border-[var(--cms-accent)] text-[#0F172A]" : "border-transparent text-[#64748B] hover:text-[#0F172A]"}`}>
                        {label}
                    </button>
                ))}
            </div>
            {tab === "overview" ? <Overview filters={filters} set={set} openVisits={openVisits} /> : null}
            {tab === "funnels" ? <Funnels filters={filters} /> : null}
            {tab === "flow" ? <Flow filters={filters} /> : null}
            {tab === "pages" ? <Pages filters={filters} set={set} /> : null}
            {tab === "visits" ? <Visits filters={filters} extra={visitFilter} setExtra={setVisitFilter} open={setVisitSid} /> : null}
            {tab === "live" ? <Live open={setVisitSid} /> : null}
            {tab === "settings" ? <Settings /> : null}
            {visitSid ? <VisitSheet sid={visitSid} onClose={() => setVisitSid("")} onOpen={setVisitSid} /> : null}
        </div>
    );
}

function Loading({ state }) {
    if (state.error) return <p className="rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{state.error}</p>;
    return <p className="py-6 text-center text-[13px] text-[#64748B]">Loading…</p>;
}

function Card({ title, description, children, actions }) {
    return (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
            <div className="mb-2 flex items-start justify-between gap-2">
                <div>
                    <h4 className="text-[13px] font-bold text-[#0F172A]">{title}</h4>
                    {description ? <p className="mt-0.5 text-[11px] text-[#64748B]">{description}</p> : null}
                </div>
                {actions}
            </div>
            {children}
        </div>
    );
}

/* ----------------------------------------------------------------- overview */

function Overview({ filters, set, openVisits }) {
    const state = useApi(`journeys/overview/?${query(filters)}`);
    const [detail, setDetail] = useState("sources");
    const d = state.data;
    if (!d) return <Loading state={state} />;
    const k = d.kpis;
    const p = d.previous;
    const tiles = [
        ["Visits", fmt(k.visits), <Delta key="d" now={k.visits} before={p.visits} />],
        ["Visitors", fmt(k.visitors), <Delta key="d" now={k.visitors} before={p.visitors} />],
        ["Engaged visits", pct(k.engagedRate), <Delta key="d" now={k.engagedRate} before={p.engagedRate} points />],
        ["Real reading time", duration(k.avgEngagedSeconds), <Delta key="d" now={k.avgEngagedSeconds} before={p.avgEngagedSeconds} />],
        ["Conversions", fmt(k.conversions), <Delta key="d" now={k.conversions} before={p.conversions} />],
        ["Conversion rate", pct(k.conversionRate), <Delta key="d" now={k.conversionRate} before={p.conversionRate} points />],
        ["On the site now", fmt(d.live), null],
    ];
    const details = { sources: d.sources, campaigns: d.campaigns, landing: d.landing, exits: d.exits, browsers: d.browsers, os: d.os, inApp: d.inApp };
    const detailFilter = { sources: "source", campaigns: "campaign", landing: "landing", browsers: "browser", os: "os", inApp: "in_app" };
    return (
        <div className="space-y-4" data-cms-journeys-overview>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
                {tiles.map(([label, value, delta]) => (
                    <div key={label} className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-2">
                        <p className="text-[11px] font-semibold text-[#64748B]">{label}</p>
                        <p className="text-[20px] font-bold leading-tight text-[#0F172A]">{value}</p>
                        {delta}
                    </div>
                ))}
            </div>
            {d.insights?.length ? (
                <ul className="space-y-1 rounded-xl bg-[#EFF6FF] px-4 py-3 text-[12px] text-[#1E3A8A]" data-cms-journeys-insights>
                    {d.insights.map((t, i) => <li key={i}>• {t}</li>)}
                </ul>
            ) : null}
            <Card title="Visits per day" description="Click a day to look at it alone.">
                <Trend data={d.daily} onPick={(day) => set("day", day.date)} series={[
                    { key: "visits", label: "Visits", color: SERIES[0] }, { key: "engaged", label: "Engaged", color: SERIES[5] },
                    { key: "conversions", label: "Conversions", color: SERIES[1] }]} />
            </Card>
            <div className="grid gap-4 lg:grid-cols-2">
                <Card title="How far visits get" description="Every visit's furthest step. Click a step to see the visits that stopped there.">
                    <FunnelChart steps={d.ladder} onPick={(s) => openVisits({ stopped: s.index })} />
                </Card>
                <Card title="Where visits come from" description="Click a channel to filter everything by it.">
                    <Bars rows={d.channels} onPick={(r) => set("channel", r.key)} extra={(r) => `${pct(r.engagedRate)} engaged · ${pct(r.conversionRate)} convert`} />
                </Card>
            </div>
            <Card title="In detail" actions={(
                <select aria-label="Detail" className={`${input} !w-auto`} value={detail} onChange={(e) => setDetail(e.target.value)}>
                    <option value="sources">Sources</option><option value="campaigns">Campaigns</option><option value="landing">Landing pages</option>
                    <option value="exits">Exit pages</option><option value="browsers">Browsers</option><option value="os">Systems</option><option value="inApp">In-app browsers</option>
                </select>
            )}>
                <Bars rows={details[detail] || []} onPick={detailFilter[detail] ? (r) => set(detailFilter[detail], r.key || "(none)") : undefined}
                    extra={(r) => `${pct(r.engagedRate)} engaged · ${fmt(r.conversions)} conv.`} empty={detail === "campaigns" ? "No campaign links (utm_campaign) in this period." : "Nothing yet."} />
            </Card>
            <div className="grid gap-4 lg:grid-cols-2">
                <Card title="Devices">
                    <Split parts={d.devices.map((r) => ({ label: { mobile: "Phones", tablet: "Tablets", desktop: "Computers" }[r.key] || r.label, value: r.visits }))} />
                    <div className="mt-3"><Bars rows={d.devices.map((r) => ({ ...r, label: { mobile: "Phones", tablet: "Tablets", desktop: "Computers" }[r.key] || r.label }))}
                        value="conversionRate" format={pct} extra={(r) => `${fmt(r.visits)} visits`} onPick={(r) => set("device", r.key)} /></div>
                </Card>
                <Card title="Countries" description={d.countries.length ? "" : "Shown when the server knows the country (hosting/CDN headers or a GeoIP file)."}>
                    <Bars rows={d.countries} onPick={(r) => set("country", r.key)} extra={(r) => `${pct(r.conversionRate)} convert`} empty="No country information." />
                </Card>
            </div>
            <p className="text-[11px] text-[#64748B]">
                {d.identity.cookieless ? "Visits without analytics consent are counted with no cookie and a key that changes every day. " : "Only visits with analytics consent are counted. "}
                {pct(d.identity.rememberedShare)} of visits accepted analytics cookies; {fmt(d.returning.returning)} of {fmt(d.returning.remembered)} recognised visitors came back.
                {" "}Times in {d.range.timezone}.
            </p>
        </div>
    );
}

/* ------------------------------------------------------------------ funnels */

function Funnels({ filters }) {
    const list = useApi("journeys/funnels/");
    const [selected, setSelected] = useState(null);
    const [breakdown, setBreakdown] = useState("channel");
    const [editing, setEditing] = useState(null);
    const [busy, setBusy] = useState("");
    const [message, setMessage] = useState("");
    const funnels = list.data?.funnels || [];
    const current = funnels.find((f) => f.id === selected) || funnels[0];
    const report = useApi(current && !editing ? `journeys/funnels/${current.id}/?${query(filters, { breakdown })}` : "");
    const rebuild = async () => {
        setBusy("rebuild");
        try {
            const r = await apiRequest("journeys/funnels/suggest/", { method: "POST" });
            setMessage(`Built from the site: ${r.created} new, ${r.updated} updated. Funnels you changed stay as they are.`);
            list.reload();
        } catch (err) {
            setMessage(err.message);
        } finally {
            setBusy("");
        }
    };
    const remove = async (f) => {
        if (!window.confirm(`Delete the funnel “${f.label}”? The visits stay; only this report goes.`)) return;
        await apiRequest(`journeys/funnels/${f.id}/`, { method: "DELETE" });
        setSelected(null);
        list.reload();
    };
    if (!list.data) return <Loading state={list} />;
    if (editing) {
        return <FunnelEditor funnel={editing === "new" ? null : editing} events={list.data.events} onCancel={() => setEditing(null)}
            onSaved={(f) => { setEditing(null); setSelected(f.id); list.reload(); }} />;
    }
    const r = report.data;
    return (
        <div className="space-y-4" data-cms-journeys-funnels>
            <div className="flex flex-wrap items-center gap-2">
                {funnels.map((f) => (
                    <button key={f.id} type="button" onClick={() => setSelected(f.id)}
                        className={`rounded-full px-3 py-1 text-[12px] font-semibold ${current?.id === f.id ? "bg-[var(--cms-primary)] text-white" : "bg-[#F1F5F9] text-[#334155] hover:bg-[#E2E8F0]"}`}>
                        {f.label}{f.auto ? "" : " ✎"}
                    </button>
                ))}
                <span className="ml-auto flex flex-wrap gap-2">
                    <button type="button" className={buttonStyles.secondary} disabled={Boolean(busy)} onClick={rebuild} title="From your forms, offering pages, articles and shop">{busy ? "Building…" : "Build from the site"}</button>
                    <button type="button" className={buttonStyles.primary} onClick={() => setEditing("new")}>New funnel</button>
                </span>
            </div>
            {message ? <p className="rounded-lg bg-[#ECFDF3] px-3 py-2 text-[12px] text-[#067647]">{message}</p> : null}
            {!current ? <Empty>No funnels yet. “Build from the site” makes them from your forms and pages.</Empty> : null}
            {current && !r ? <Loading state={report} /> : null}
            {current && r ? (
                <>
                    <Card title={current.label} description={`${current.scope === "visitor" ? `Across a visitor's visits within ${current.windowDays} days (only visitors who accepted analytics cookies can be followed across visits)` : "Within one visit"} · steps in this order · ${current.auto ? "built from the site" : "changed by hand"}`}
                        actions={(
                            <span className="flex gap-1">
                                <button type="button" className={buttonStyles.link} onClick={() => setEditing(current)}>Edit</button>
                                <button type="button" className="text-[12px] font-semibold text-[#B42318] hover:underline" onClick={() => remove(current)}>Delete</button>
                            </span>
                        )}>
                        <div className="mb-3 flex flex-wrap gap-4 text-[12px] text-[#334155]">
                            <span><strong className="text-[18px] text-[#0F172A]">{fmt(r.entered)}</strong> started</span>
                            <span><strong className="text-[18px] text-[#0F172A]">{fmt(r.completed)}</strong> completed</span>
                            <span><strong className="text-[18px] text-[#0F172A]">{pct(r.rate)}</strong> completion</span>
                            {r.biggestDrop ? <span className="rounded-lg bg-[#FEF3F2] px-2 py-1 text-[#B42318]">Biggest drop: before “{r.biggestDrop.label}” ({pct(r.biggestDrop.lost)} lost)</span> : null}
                        </div>
                        <FunnelChart steps={r.steps} unit={current.scope === "visitor" ? "visitors" : "visits"} />
                    </Card>
                    <Card title="Completion per day">
                        <Trend data={r.daily} series={[{ key: "entered", label: "Started", color: SERIES[0] }, { key: "completed", label: "Completed", color: SERIES[1] }]} height={150} />
                    </Card>
                    <Card title="Split by" actions={(
                        <select aria-label="Split by" className={`${input} !w-auto`} value={breakdown} onChange={(e) => setBreakdown(e.target.value)}>
                            <option value="channel">Channel</option><option value="source">Source</option><option value="campaign">Campaign</option>
                            <option value="device">Device</option><option value="country">Country</option><option value="landing">Landing page</option>
                        </select>
                    )}>
                        <HeatTable steps={r.steps} rows={r.breakdown?.rows || []} />
                    </Card>
                </>
            ) : null}
        </div>
    );
}

/* --------------------------------------------------------------------- flow */

function Flow({ filters }) {
    const [mode, setMode] = useState("landing");
    const [page, setPage] = useState("/");
    const [typed, setTyped] = useState("/");
    const [depth, setDepth] = useState(4);
    const extra = { mode, depth, ...(mode === "from" ? { page } : {}) };
    const state = useApi(`journeys/flow/?${query(filters, extra)}`);
    const d = state.data;
    return (
        <div className="space-y-4" data-cms-journeys-flow>
            <div className="flex flex-wrap items-center gap-2">
                {[["landing", "From the landing page"], ["from", "From one page"], ["converting", "Before converting"]].map(([k, label]) => (
                    <button key={k} type="button" onClick={() => setMode(k)}
                        className={`rounded-full px-3 py-1 text-[12px] font-semibold ${mode === k ? "bg-[var(--cms-primary)] text-white" : "bg-[#F1F5F9] text-[#334155] hover:bg-[#E2E8F0]"}`}>{label}</button>
                ))}
                {mode === "from" ? (
                    <form className="flex gap-1" onSubmit={(e) => { e.preventDefault(); setPage(typed.startsWith("/") ? typed : `/${typed}`); }}>
                        <input aria-label="Page" className={`${input} !w-48`} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="/pricing" />
                        <button type="submit" className={buttonStyles.secondary}>Show</button>
                    </form>
                ) : null}
                <label className="ml-auto flex items-center gap-1 text-[12px] text-[#475569]">Steps
                    <select className={`${input} !w-auto`} value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
                        {[2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
                    </select>
                </label>
            </div>
            {!d ? <Loading state={state} /> : (
                <>
                    <Card title={mode === "converting" ? "The pages people read before they converted" : "How visits move through the site"}
                        description={`${fmt(d.journeys)} visits. Band thickness = visits. Green ends in a conversion, grey leaves the site. Click a page to start the flow there.`}>
                        <Sankey nodes={d.nodes} links={d.links} onPickNode={(n) => { if (!n.label.startsWith("(")) { setMode("from"); setPage(n.label); setTyped(n.label); } }} />
                    </Card>
                    <Card title="Most common paths" description="The first pages of each visit, in order, and how often that path ended in a conversion.">
                        {d.paths.length ? (
                            <ol className="space-y-1">
                                {d.paths.map((p, i) => (
                                    <li key={i} className="flex flex-wrap items-center gap-1 rounded-lg px-2 py-1 text-[12px] hover:bg-[#F8FAFC]">
                                        {p.pages.map((pg, k) => (
                                            <span key={k} className="inline-flex items-center gap-1">
                                                {k ? <span className="text-[#94A3B8]">→</span> : null}
                                                <span className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[#0F172A]">{pg}</span>
                                            </span>
                                        ))}
                                        <span className="ml-auto text-[#475569]">{fmt(p.visits)} visits · <strong className={p.converted ? "text-[#067647]" : ""}>{pct(p.rate)} convert</strong></span>
                                    </li>
                                ))}
                            </ol>
                        ) : <Empty>No visits in this period yet.</Empty>}
                    </Card>
                </>
            )}
        </div>
    );
}

/* -------------------------------------------------------------------- pages */

function Pages({ filters, set }) {
    const state = useApi(`journeys/pages/?${query(filters)}`);
    const [sort, setSort] = useState("views");
    const d = state.data;
    const rows = useMemo(() => [...(d?.pages || [])].sort((a, b) => (Number(b[sort]) || 0) - (Number(a[sort]) || 0)), [d, sort]);
    if (!d) return <Loading state={state} />;
    const cols = [["views", "Views"], ["visits", "Visits"], ["avgSeconds", "Reading time"], ["avgScroll", "Scrolled"], ["entries", "Entries"],
        ["exitRate", "Exit rate"], ["conversionRate", "Converted"], ["lift", "Lift"]];
    const show = { avgSeconds: duration, avgScroll: (v) => (v ? `${v}%` : "—"), exitRate: pct, conversionRate: pct, lift: (v) => (v == null ? "—" : `${v}×`) };
    return (
        <div data-cms-journeys-pages>
        <Card title="Every page" description={`Reading time counts only while the page is visible and the visitor is active. Lift: how much more often visits that saw the page converted than all visits (${pct(d.conversionRate)}). Click a page to filter by it.`}>
            {rows.length ? (
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-[12px]">
                        <thead className="text-[#64748B]">
                            <tr>
                                <th className="p-2">Page</th>
                                {cols.map(([k, label]) => (
                                    <th key={k} className="p-2 text-right">
                                        <button type="button" onClick={() => setSort(k)} className={`font-semibold ${sort === k ? "text-[#0F172A] underline" : ""}`}>{label}</button>
                                    </th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {rows.map((r, i) => (
                                <tr key={i} className="border-t border-[#E2E8F0] hover:bg-[#F8FAFC]">
                                    <td className="max-w-[240px] p-2">
                                        <button type="button" className="block max-w-full truncate text-left font-semibold text-[#0F172A] hover:underline" title={r.path} onClick={() => set("page", r.path)}>{r.path}</button>
                                        {r.pageType ? <span className="text-[10px] text-[#94A3B8]">{r.pageType}</span> : null}
                                    </td>
                                    {cols.map(([k]) => (
                                        <td key={k} className={`p-2 text-right ${k === "lift" && r.lift >= 1.5 ? "font-bold text-[#067647]" : ""} ${k === "exitRate" && r.exitRate >= 70 ? "text-[#B42318]" : ""}`}>
                                            {(show[k] || fmt)(r[k])}
                                        </td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            ) : <Empty>No page views in this period yet.</Empty>}
        </Card>
        </div>
    );
}

/* ------------------------------------------------------------------- visits */

function Visits({ filters, extra, setExtra, open }) {
    const [offset, setOffset] = useState(0);
    const state = useApi(`journeys/visits/?${query(filters, { ...extra, offset })}`);
    useEffect(() => setOffset(0), [filters, extra]);
    const d = state.data;
    const stages = d?.stages || [];
    return (
        <div className="space-y-3" data-cms-journeys-visits>
            <div className="flex flex-wrap items-center gap-2 text-[12px]">
                <select aria-label="How far" className={`${input} !w-auto`} value={extra.stopped != null ? `s${extra.stopped}` : extra.stage != null ? `r${extra.stage}` : ""}
                    onChange={(e) => {
                        const v = e.target.value;
                        setExtra(v ? (v[0] === "s" ? { stopped: Number(v.slice(1)) } : { stage: Number(v.slice(1)) }) : {});
                    }}>
                    <option value="">Every visit</option>
                    {stages.map((s, i) => <option key={`r${i}`} value={`r${i}`}>Got at least to: {s}</option>)}
                    {stages.map((s, i) => <option key={`s${i}`} value={`s${i}`}>Stopped at: {s}</option>)}
                </select>
                <select aria-label="Converted" className={`${input} !w-auto`} value={extra.converted ?? ""} onChange={(e) => setExtra({ ...extra, converted: e.target.value || undefined })}>
                    <option value="">Converted or not</option><option value="1">Converted</option><option value="0">Did not convert</option>
                </select>
                {d ? <span className="ml-auto text-[#64748B]">{fmt(d.total)} visits</span> : null}
            </div>
            {!d ? <Loading state={state} /> : d.visits.length ? (
                <div className="overflow-x-auto rounded-xl border border-[#E2E8F0]">
                    <table className="w-full text-left text-[12px]">
                        <thead className="bg-[#F8FAFC] text-[#64748B]">
                            <tr><th className="p-2">When</th><th className="p-2">From</th><th className="p-2">Landed → left</th><th className="p-2 text-right">Pages</th><th className="p-2 text-right">Reading</th><th className="p-2">How far</th><th className="p-2">Device</th></tr>
                        </thead>
                        <tbody>
                            {d.visits.map((v, i) => (
                                <tr key={i} className="cursor-pointer border-t border-[#E2E8F0] hover:bg-[#F8FAFC]" onClick={() => open(v.sid)}>
                                    <td className="whitespace-nowrap p-2">{formatDate(v.startedAt)}{v.visitorVisits > 1 ? <span className="ml-1 rounded bg-[#F1F5F9] px-1 text-[10px]">visit {v.visitorVisits}</span> : null}</td>
                                    <td className="p-2">{v.channelLabel}<span className="block text-[10px] text-[#94A3B8]">{v.source}{v.campaign ? ` · ${v.campaign}` : ""}</span></td>
                                    <td className="max-w-[220px] truncate p-2" title={`${v.landing} → ${v.exit}`}>{v.landing}{v.exit && v.exit !== v.landing ? ` → ${v.exit}` : ""}</td>
                                    <td className="p-2 text-right">{v.pages}</td>
                                    <td className="p-2 text-right">{duration(v.engagedSeconds)}</td>
                                    <td className="p-2"><StageTrack stage={v.stage} converted={v.converted} labels={stages} /> <span className="text-[10px] text-[#64748B]">{v.stageLabel}</span></td>
                                    <td className="p-2 text-[#475569]">{v.device}{v.country ? ` · ${v.country}` : ""}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            ) : <Empty>No visits match.</Empty>}
            {d && d.total > 50 ? (
                <div className="flex justify-between">
                    <button type="button" className={buttonStyles.secondary} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Newer</button>
                    <span className="text-[12px] text-[#64748B]">{offset + 1}–{Math.min(d.total, offset + 50)} of {fmt(d.total)}</span>
                    <button type="button" className={buttonStyles.secondary} disabled={offset + 50 >= d.total} onClick={() => setOffset(offset + 50)}>Older</button>
                </div>
            ) : null}
        </div>
    );
}

const STEP_TEXT = {
    page_view: "Viewed", cta_click: "Clicked", nav_click: "Menu", section_view: "Saw section", scroll_depth: "Scrolled", service_engaged: "Read closely",
    faq_open: "Opened question", form_start: "Started form", form_error: "Form error", form_abandon: "Left form", generate_lead: "Sent enquiry",
    contact_click: "Contact", outbound_click: "Left for", file_download: "Downloaded", search: "Searched", view_item: "Viewed product",
    add_to_cart: "Added to basket", begin_checkout: "Checkout", purchase: "Bought",
};

/** One visit, step by step (also used on a contact's card). */
export function VisitTimeline({ sid, onOpen }) {
    const state = useApi(`journeys/visits/${sid}/`);
    const d = state.data;
    if (!d) return <Loading state={state} />;
    const v = d.visit;
    return (
        <div data-cms-visit-timeline>
            <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-[#334155]">
                <span><strong>{v.channelLabel}</strong> · {v.source}{v.campaign ? ` · ${v.campaign}` : ""}</span>
                <span>{v.device} · {v.browser} · {v.os}{v.inApp ? ` (in ${v.inApp})` : ""}</span>
                {v.country ? <span>{v.country}{v.region ? `, ${v.region}` : ""}</span> : null}
                <span>{duration(v.seconds)} on the site · {duration(v.engagedSeconds)} reading</span>
                <span className="inline-flex items-center gap-1"><StageTrack stage={v.stage} converted={v.converted} /> {v.stageLabel}</span>
            </div>
            <ol className="relative ml-2 border-l-2 border-[#E2E8F0]">
                {d.steps.map((s, i) => {
                    const big = s.name === "page_view";
                    const win = ["generate_lead", "purchase"].includes(s.name) || s.conversions.length;
                    return (
                        <li key={i} className="relative mb-1 pl-4">
                            <span className={`absolute -left-[7px] top-1.5 h-3 w-3 rounded-full border-2 border-white ${win ? "bg-[#16A34A]" : big ? "bg-[#2563EB]" : "bg-[#94A3B8]"}`} />
                            <div className={`flex flex-wrap items-baseline gap-x-2 text-[12px] ${big ? "font-semibold text-[#0F172A]" : "text-[#475569]"}`}>
                                <span className="w-12 shrink-0 text-[10px] font-normal text-[#94A3B8]">+{duration(s.after)}</span>
                                <span>{STEP_TEXT[s.name] || s.name.replace(/_/g, " ")}</span>
                                <span className="truncate">{big ? s.path : s.label || s.form || s.props?.link_domain || s.props?.method || s.block}</span>
                                {big && s.seconds != null ? <span className="font-normal text-[#64748B]">· read {duration(s.seconds)}{s.scroll ? `, scrolled ${s.scroll}%` : ""}</span> : null}
                                {!big && s.block ? <span className="text-[10px] text-[#94A3B8]">in {s.block}</span> : null}
                                {s.conversions.length ? <span className="rounded bg-[#ECFDF3] px-1 text-[10px] font-semibold text-[#067647]">{s.conversions.join(", ")}</span> : null}
                            </div>
                        </li>
                    );
                })}
            </ol>
            {d.otherVisits.length ? (
                <div className="mt-4">
                    <p className="mb-1 text-[12px] font-bold text-[#0F172A]">Other visits of this visitor</p>
                    {d.otherVisits.map((o, i) => (
                        <button key={i} type="button" onClick={() => onOpen?.(o.sid)} className="flex w-full items-center gap-2 rounded-lg px-2 py-1 text-left text-[12px] hover:bg-[#F8FAFC]">
                            <span className="w-36 shrink-0 text-[#475569]">{formatDate(o.startedAt)}</span>
                            <span className="flex-1 truncate">{o.channelLabel} · {o.landing}</span>
                            <StageTrack stage={o.stage} converted={o.converted} />
                        </button>
                    ))}
                </div>
            ) : null}
        </div>
    );
}

function VisitSheet({ sid, onClose, onOpen }) {
    useEffect(() => {
        const esc = (e) => e.key === "Escape" && onClose();
        window.addEventListener("keydown", esc);
        return () => window.removeEventListener("keydown", esc);
    }, [onClose]);
    return (
        <div className="fixed inset-0 z-[2147483000] flex justify-end bg-black/30" onClick={onClose} role="dialog" aria-modal="true" aria-label="One visit">
            <div className="h-full w-full max-w-[560px] overflow-y-auto bg-white p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
                <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-[15px] font-bold text-[#0F172A]">One visit, step by step</h3>
                    <button type="button" className={buttonStyles.secondary} onClick={onClose}>Close</button>
                </div>
                <VisitTimeline key={sid} sid={sid} onOpen={onOpen} />
            </div>
        </div>
    );
}

/* --------------------------------------------------------------------- live */

function Live({ open }) {
    const state = useApi("journeys/live/");
    const { reload } = state;
    useEffect(() => {
        const t = setInterval(reload, 15000);
        return () => clearInterval(t);
    }, [reload]);
    const d = state.data;
    if (!d) return <Loading state={state} />;
    return (
        <div className="space-y-4" data-cms-journeys-live>
            <div className="flex flex-wrap gap-3">
                <div className="rounded-xl border border-[#E2E8F0] px-4 py-3"><p className="text-[11px] font-semibold text-[#64748B]">On the site now</p><p className="text-[28px] font-bold text-[#0F172A]">{fmt(d.now)}</p></div>
                <div className="rounded-xl border border-[#E2E8F0] px-4 py-3"><p className="text-[11px] font-semibold text-[#64748B]">Last 30 minutes</p><p className="text-[28px] font-bold text-[#0F172A]">{fmt(d.last30)}</p></div>
                <p className="self-end text-[11px] text-[#94A3B8]">Refreshes every 15 seconds.</p>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
                <Card title="Pages open now"><Bars rows={d.pagesOpen.map((p) => ({ label: p.path, visits: p.visits }))} empty="Nobody on the site right now." /></Card>
                <Card title="From"><Bars rows={d.channels} empty="—" /></Card>
            </div>
            <Card title="Latest steps">
                {d.feed.length ? (
                    <ul className="space-y-0.5">
                        {d.feed.map((e, i) => (
                            <li key={i}>
                                <button type="button" className="flex w-full gap-2 rounded px-2 py-0.5 text-left text-[12px] hover:bg-[#F8FAFC]" onClick={() => open(e.sid)}>
                                    <span className="w-16 shrink-0 text-[#94A3B8]">{new Date(e.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>
                                    <span className="w-28 shrink-0 font-semibold">{STEP_TEXT[e.name] || e.name}</span>
                                    <span className="flex-1 truncate">{e.name === "page_view" ? e.path : e.label || e.path}</span>
                                    <span className="shrink-0 text-[#64748B]">{e.channel} · {e.device}{e.country ? ` · ${e.country}` : ""}</span>
                                </button>
                            </li>
                        ))}
                    </ul>
                ) : <Empty>Nothing in the last 30 minutes.</Empty>}
            </Card>
        </div>
    );
}

/* ----------------------------------------------------------------- settings */

const STAGE_KEYS = ["arrived", "engaged", "interested", "ready", "started", "converted"];

function Settings() {
    const state = useApi("journeys/settings/");
    const [form, setForm] = useState(null);
    const [saving, setSaving] = useState(false);
    const [msg, setMsg] = useState({ ok: "", error: "" });
    useEffect(() => {
        if (state.data && !form) setForm({ ...state.data, excludeText: (state.data.excludePaths || []).join("\n") });
    }, [state.data, form]);
    if (!form) return <Loading state={state} />;
    const save = async () => {
        setSaving(true);
        setMsg({ ok: "", error: "" });
        try {
            const body = { enabled: form.enabled, cookieless: form.cookieless, retentionDays: Number(form.retentionDays), stepRetentionDays: Number(form.stepRetentionDays),
                sessionMinutes: Number(form.sessionMinutes), stageLabels: form.stageLabels, timezone: form.timezone || "",
                excludePaths: form.excludeText.split("\n").map((p) => p.trim()).filter(Boolean) };
            const saved = await apiRequest("journeys/settings/", { method: "PUT", body });
            setForm({ ...saved, excludeText: (saved.excludePaths || []).join("\n") });
            setMsg({ ok: "Saved.", error: "" });
        } catch (err) {
            setMsg({ ok: "", error: [err.message, ...Object.values(err.body?.errors || {})].join(" · ") });
        } finally {
            setSaving(false);
        }
    };
    const h = form.health || {};
    return (
        <div className="max-w-[640px] space-y-4" data-cms-journeys-settings>
            <Section title="Recording" description={`${fmt(h.visits7d)} visits in the last 7 days${h.lastVisit ? ` · last ${formatDate(h.lastVisit)}` : " · none yet"} · ${fmt(h.funnels)} funnels.`}>
                <label className="flex items-start gap-2 text-[13px]"><input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />
                    <span><strong>Record visits</strong><span className="block text-[12px] text-[#64748B]">The site's own record of visits, pages and steps. Switched off, nothing new is stored.</span></span></label>
                <label className="mt-3 flex items-start gap-2 text-[13px]"><input type="checkbox" checked={form.cookieless} onChange={(e) => setForm({ ...form, cookieless: e.target.checked })} />
                    <span><strong>Count visits without cookies</strong><span className="block text-[12px] text-[#64748B]">Visitors who did not accept analytics cookies are still counted, with nothing stored on their device and a key that changes every day (no IP address or device id is kept). Off: only visitors who accepted are counted.</span></span></label>
            </Section>
            <Section title="How long visits are kept">
                <div className="grid grid-cols-3 gap-3 text-[12px]">
                    <label>Visits (days)<NumberInput integer min={30} max={1825} className={input} value={form.retentionDays} onChange={(v) => setForm({ ...form, retentionDays: v })} /></label>
                    <label>Single steps (days)<NumberInput integer min={7} max={1825} className={input} value={form.stepRetentionDays} onChange={(v) => setForm({ ...form, stepRetentionDays: v })} /></label>
                    <label>A visit ends after (minutes quiet)<NumberInput integer min={5} max={240} className={input} value={form.sessionMinutes} onChange={(v) => setForm({ ...form, sessionMinutes: v })} /></label>
                </div>
            </Section>
            <Section title="Names of the stages" description="How far a visit got, in your words (for example “Asked for a quote”).">
                <div className="grid grid-cols-2 gap-2 text-[12px]">
                    {STAGE_KEYS.map((k, i) => (
                        <label key={k}>{i + 1}.
                            <input className={input} maxLength={40} value={form.stageLabels?.[k] || ""} onChange={(e) => setForm({ ...form, stageLabels: { ...form.stageLabels, [k]: e.target.value } })} />
                        </label>
                    ))}
                </div>
            </Section>
            <Section title="Pages not recorded" description="One path per line; everything under it is left out. Staff pages are never recorded.">
                <textarea className={`${input} h-24 font-mono`} value={form.excludeText} onChange={(e) => setForm({ ...form, excludeText: e.target.value })} />
            </Section>
            <Section title="Time zone for days" description="Empty: the server's time zone.">
                <input className={input} placeholder="Europe/London" value={form.timezone || ""} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />
            </Section>
            {msg.error ? <p className="rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{msg.error}</p> : null}
            {msg.ok ? <p className="rounded-lg bg-[#ECFDF3] px-3 py-2 text-[13px] text-[#067647]">{msg.ok}</p> : null}
            <button type="button" className={buttonStyles.primary} disabled={saving} onClick={save}>{saving ? "Saving…" : "Save"}</button>
        </div>
    );
}
