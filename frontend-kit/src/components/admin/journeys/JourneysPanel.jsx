"use client";

import { useEffect, useMemo, useState } from "react";

import FunnelEditor from "@/components/admin/journeys/FunnelEditor";
import { AreaTrend, Donut, FunnelCone, HeatTable, Legend, Sankey, SERIES, StageTrack } from "@/components/admin/journeys/charts";
import Icon from "@/components/admin/icons";
import {
    AnalyticsHeader, DataTable, Delta, duration, EmptyState, FilterSelect, FitPage, FitRows, FOCUS, KpiStrip, LoadingPanels, num, Panel, pct,
    Problem, RankList, Segmented, SmallButton, Takeaways, TextLink,
} from "@/components/admin/panels";
import { formatDate, useApi } from "@/components/admin/useApi";
import { buttonStyles } from "@/components/cms/Drawer";
import NumberInput from "@/components/cms/NumberInput";
import { apiRequest } from "@/lib/api";

/* =========================================
   Site tools → Journeys (R36, R37): the whole customer journey from the site's
   own first-party record (api/journeys.py), in the site's theme.
   Overview · Funnels · Flow · Pages · Visits · Live · Settings. Filters are
   global and show as chips; clicking a chart or row filters by it. On a laptop
   the page is exactly the window's height (FitPage); on a phone it flows.
========================================= */

const TABS = [["overview", "Overview", "overview"], ["funnels", "Funnels", "filter"], ["flow", "Flow", "flow"], ["pages", "Pages", "pages"],
    ["visits", "Visits", "users"], ["live", "Live", "radio"], ["settings", "Settings", "settings"]];
const PERIODS = [[1, "Today"], [7, "Last 7 days"], [14, "Last 14 days"], [30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 12 months"]];
const CHANNELS = [["", "All channels"], ["organic_search", "Search"], ["paid_search", "Paid search"], ["paid_social", "Paid social"], ["organic_social", "Social"],
    ["ai", "AI assistants"], ["email", "Email"], ["referral", "Other websites"], ["affiliate", "Partners"], ["display", "Display ads"], ["direct", "Direct"]];
const CHANNEL_LABEL = Object.fromEntries(CHANNELS.slice(1));
const CHANNEL_ICON = { organic_search: "search", paid_search: "target", paid_social: "target", organic_social: "share", ai: "ai", email: "mail", referral: "link", affiliate: "link", display: "eye", direct: "cursor" };
const DEVICES = [["", "All devices"], ["mobile", "Phones"], ["tablet", "Tablets"], ["desktop", "Computers"]];
const DEVICE_LABEL = { mobile: "Phones", tablet: "Tablets", desktop: "Computers" };
const FILTER_LABELS = { source: "Source", campaign: "Campaign", country: "Country", region: "Region", city: "Town", landing: "Landed on", browser: "Browser", os: "System", in_app: "App",
    converted: "Converted", day: "Day", page: "Saw page", medium: "Medium" };
const STAGE_ICON = ["eye", "layout", "target", "cursor", "form", "badge"];

const regions = typeof Intl !== "undefined" && Intl.DisplayNames ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
const countryName = (c) => { if (!c) return "Unknown"; try { return regions?.of(c) || c; } catch { return c; } };
const flag = (c) => (c && /^[A-Z]{2}$/.test(c) ? String.fromCodePoint(...[...c].map((ch) => 0x1f1e6 + ch.charCodeAt(0) - 65)) : "🌐");
const dayName = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

function query(filters, extra = {}) {
    const q = new URLSearchParams();
    const all = { ...filters, ...extra };
    if (all.day) { q.set("from", all.day); q.set("to", all.day); } else q.set("days", String(all.days || 30));
    for (const [k, v] of Object.entries(all)) if (!["days", "day"].includes(k) && v != null && v !== "") q.set(k, String(v));
    return q.toString();
}

export default function JourneysPanel({ initialTab = "overview" }) {
    const [tab, setTab] = useState(initialTab);
    const [filters, setFilters] = useState({ days: 30 });
    const [visitSid, setVisitSid] = useState("");
    const [visitFilter, setVisitFilter] = useState({});
    const set = (patch) => setFilters((f) => Object.fromEntries(Object.entries({ ...f, ...patch }).filter(([, v]) => v !== "" && v != null)));
    const drop = (key) => setFilters((f) => { const n = { ...f }; delete n[key]; return n; });
    const chips = Object.entries(filters).filter(([k]) => !["days", "channel", "device"].includes(k))
        .map(([k, v]) => ({ key: k, label: `${FILTER_LABELS[k] || k}: ${k === "converted" ? (v === "1" ? "yes" : "no") : k === "country" ? countryName(v) : k === "day" ? dayName(v) : v}`, onRemove: () => drop(k) }));
    const openVisits = (extra = {}) => { setVisitFilter(extra); setTab("visits"); };
    const filtered = Object.keys(filters).length > 1;
    const header = (
        <AnalyticsHeader title="Journeys" subtitle="Every visit from arriving to enquiring: where people come from, how far they get and where they stop."
            tabs={TABS} tab={tab} onTab={setTab} chips={chips} onReset={filtered ? () => setFilters({ days: filters.days || 30 }) : null}
            filters={tab === "settings" || tab === "live" ? null : (
                <>
                    <FilterSelect label="Period" icon="calendar" width="w-[168px]" value={filters.day ? "" : filters.days} defaultValue={30}
                        options={[...(filters.day ? [["", dayName(filters.day)]] : []), ...PERIODS]} onChange={(v) => { drop("day"); set({ days: Number(v) || 30 }); }} />
                    <FilterSelect label="Channel" icon="share" width="w-[172px]" value={filters.channel || ""} options={CHANNELS} onChange={(v) => set({ channel: v })} />
                    <FilterSelect label="Device" icon="desktop" width="w-[158px]" value={filters.device || ""} options={DEVICES} onChange={(v) => set({ device: v })} />
                </>
            )} />
    );
    return (
        <div data-cms-journeys-panel>
            <FitPage header={header}>
                {tab === "overview" ? <Overview filters={filters} set={set} openVisits={openVisits} go={setTab} /> : null}
                {tab === "funnels" ? <Funnels filters={filters} openVisits={openVisits} /> : null}
                {tab === "flow" ? <Flow filters={filters} /> : null}
                {tab === "pages" ? <Pages filters={filters} set={set} /> : null}
                {tab === "visits" ? <Visits filters={filters} extra={visitFilter} setExtra={setVisitFilter} open={setVisitSid} /> : null}
                {tab === "live" ? <Live open={setVisitSid} /> : null}
                {tab === "settings" ? <Settings /> : null}
            </FitPage>
            {visitSid ? <VisitSheet sid={visitSid} onClose={() => setVisitSid("")} onOpen={setVisitSid} /> : null}
        </div>
    );
}

function Loading({ state, rows = 3 }) {
    return state.error ? <Problem>{state.error}</Problem> : <LoadingPanels rows={rows} />;
}

/* ---------------------------------------------------------------- stages */

const toSteps = (list, key = "reached") => list.map((s, i) => ({
    key: s.key ?? String(i), index: s.index ?? i, label: s.label, means: s.means, value: s[key] ?? s.reached ?? 0,
    ofAll: s.ofAll, fromPrevious: i ? s.fromPrevious : 100, stopped: s.stoppedHere ?? s.dropped ?? null, medianSeconds: s.medianSeconds, insteadWent: s.insteadWent,
}));

function StageTable({ steps, selected, onSelect, wide = false }) {
    const first = steps[0]?.value || 0;
    const cols = [
        { key: "label", label: "Step", render: (s) => (
            <span className="flex min-w-0 items-center gap-2 font-medium text-[var(--cms-ink)]" title={s.means || undefined}>
                {wide ? <Icon name={STAGE_ICON[s.index] || "check"} size={15} className="text-[var(--cms-muted)]" /> : null}
                <span className="min-w-0"><span className="block truncate">{s.label}</span>{wide && s.means ? <span className="block truncate text-[11px] font-normal text-[var(--cms-muted)]">{s.means}</span> : null}</span>
            </span>
        ) },
        { key: "value", label: "Visits", align: "right", render: (s) => <b>{num(s.value)}</b> },
        ...(wide ? [{ key: "of", label: "Of all", align: "right", render: (s) => pct(first ? Math.round((s.value / first) * 1000) / 10 : 0) }] : []),
        { key: "from", label: wide ? "Went on" : "Conv.", align: "right", render: (s) => <span className={s.fromPrevious < 30 && s.index ? "font-semibold text-[#B42318]" : ""}>{pct(s.fromPrevious)}</span> },
        ...(wide ? [
            { key: "stopped", label: "Stopped", align: "right", render: (s) => num(s.stopped) },
            { key: "time", label: "Typical time", align: "right", render: (s) => (s.medianSeconds != null ? duration(s.medianSeconds) : "–") },
        ] : []),
    ];
    return <DataTable columns={cols} rows={steps} rowKey={(s) => s.key} selected={selected} onRow={(s) => onSelect(selected === s.key ? null : s.key)} minWidth={wide ? 520 : 0} />;
}

function StageDetail({ steps, stage, onClose, openVisits }) {
    const i = steps.findIndex((s) => s.key === stage);
    if (i < 0) return null;
    const s = steps[i];
    const first = steps[0].value || 1;
    return (
        <div role="region" aria-label={`${s.label} in detail`} className="absolute inset-x-3 bottom-3 z-10 rounded-xl border border-[color-mix(in_srgb,var(--cms-accent)_30%,transparent)] bg-[var(--cms-accent-soft)] px-3 py-2 text-[13px] shadow-[0_10px_24px_rgba(0,0,0,.12)]">
            <div className="flex items-start justify-between gap-2">
                <span><b className="text-[var(--cms-ink)]">{s.label}</b> · {num(s.value)} got here ({pct(Math.round((s.value / first) * 1000) / 10)} of all)
                    {s.stopped != null && i < steps.length - 1 ? <> · <b className="text-[#B42318]">{num(s.stopped)} stopped here</b></> : null}</span>
                <button type="button" onClick={onClose} aria-label="Close" className={`${FOCUS} -mr-1 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-[var(--cms-muted)] hover:bg-[var(--cms-surface)]`}><Icon name="x" size={15} /></button>
            </div>
            {openVisits && s.index != null ? (
                <div className="mt-1.5 flex flex-wrap gap-2">
                    <SmallButton primary onClick={() => openVisits({ stage: s.index })}>Visits that got here</SmallButton>
                    {i < steps.length - 1 ? <SmallButton onClick={() => openVisits({ stopped: s.index })}>Visits that stopped here</SmallButton> : null}
                </div>
            ) : null}
            {s.insteadWent?.length ? (
                <p className="mt-1.5 text-[12px] text-[var(--cms-text-2)]">Where the others went instead: {s.insteadWent.slice(0, 4).map((w) => `${w.path} (${num(w.count)})`).join(" · ")}</p>
            ) : null}
        </div>
    );
}

/* -------------------------------------------------------------- overview */

function Overview({ filters, set, openVisits, go }) {
    const state = useApi(`journeys/overview/?${query(filters)}`);
    const [stage, setStage] = useState(null);
    const [detail, setDetail] = useState("landing");
    const [kind, setKind] = useState("device");
    const [geo, setGeo] = useState("city");
    const d = state.data;
    if (!d) return <Loading state={state} />;
    if (!d.kpis.visits) return <div data-cms-journeys-overview><EmptyState title="No visits in this period">Visits are recorded from the moment the site runs this version. Signed-in staff are never counted.</EmptyState></div>;
    const k = d.kpis;
    const p = d.previous;
    const labels = d.daily.map((x) => x.date);
    const picked = filters.day ? labels.indexOf(filters.day) : -1;
    const ladder = toSteps(d.ladder.map((s) => ({ ...s, key: s.key })));
    const act = (t) => () => { if (t.filter) { const { stopped, stage: st, ...f } = t.filter; if (stopped != null || st != null) openVisits({ stopped, stage: st }); else set(f); } if (t.tab && !t.filter) go(t.tab); };
    const details = { landing: d.landing, exits: d.exits, campaigns: d.campaigns, sources: d.sources };
    const detailFilter = { landing: "landing", campaigns: "campaign", sources: "source" };
    const devices = { device: d.devices, browser: d.browsers, os: d.os, app: d.inApp };
    const deviceFilter = { device: "device", browser: "browser", os: "os", app: "in_app" };
    return (
        <FitRows rows="max-content minmax(185px,1.3fr) minmax(142px,1fr) minmax(142px,1fr)" className="pb-1">
            <div data-cms-journeys-overview>
                <KpiStrip items={[
                    { icon: "users", label: "Visitors", value: num(k.visitors), delta: <Delta now={k.visitors} before={p.visitors} />, hint: `${num(k.visits)} visits · ${num(d.returning.returning)} came back`, onClick: () => openVisits({}) },
                    { icon: "eye", label: "Engaged visits", value: pct(k.engagedRate), delta: <Delta now={k.engagedRate} before={p.engagedRate} unit="points" />, hint: `${pct(k.bounceRate)} left after one page` },
                    { icon: "clock", label: "Real reading time", value: duration(k.avgEngagedSeconds), delta: <Delta now={k.avgEngagedSeconds} before={p.avgEngagedSeconds} />, hint: `${k.pagesPerVisit} pages a visit` },
                    { icon: "send", label: "Conversions", value: num(k.conversions), delta: <Delta now={k.conversions} before={p.conversions} unit="count" />, hint: `${pct(k.conversionRate)} of visits converted`, onClick: () => openVisits({ converted: "1" }) },
                    { icon: "radio", label: "On the site now", value: num(d.live), tone: d.live ? "#16A34A" : undefined, hint: "Last 5 minutes · see live", onClick: () => go("live") },
                ]} />
            </div>

            <div className="grid gap-3 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
                <Panel title="Visits per day" note="Hover a day for its numbers. Click a day to show only that day everywhere on this page.">
                    <Legend series={[{ key: "v", name: "Visits", color: SERIES[0], data: d.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: d.daily.map((x) => x.conversions) }]} />
                    <AreaTrend className="mt-1 h-60" label="Visits per day" labels={labels} picked={picked >= 0 ? picked : null} onPick={(i) => set({ day: labels[i] === filters.day ? "" : labels[i] })}
                        series={[{ key: "v", name: "Visits", color: SERIES[0], area: true, data: d.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: d.daily.map((x) => x.conversions) }]} />
                </Panel>
                <Panel title="From arriving to converting" note="Each visit counts once, at the furthest step it reached. Click a step to see its visits and where people stopped."
                    action={<TextLink onClick={() => go("funnels")}>All funnels</TextLink>}>
                    <div className="grid min-h-0 flex-1 gap-3 sm:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
                        <FunnelCone className="h-56 sm:h-full" steps={ladder} selected={stage} onSelect={setStage} />
                        <StageTable steps={ladder} selected={stage} onSelect={setStage} />
                    </div>
                    <StageDetail steps={ladder} stage={stage} onClose={() => setStage(null)} openVisits={openVisits} />
                </Panel>
            </div>

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <Panel title="How people found the site" note="The channel of each visit: search, ads, social, AI assistants, e-mail, other sites or direct. Click one to filter the page.">
                    <Donut className="h-36" center={num(k.visits)} sub="visits" selected={filters.channel || null} onPick={(c) => set({ channel: c || "" })}
                        parts={d.channels.map((c, i) => ({ key: c.key, label: c.label, value: c.visits, color: SERIES[i % SERIES.length] }))} />
                </Panel>
                <Panel title="Top sources" note="Where each visit came from: the search engine, social network, AI assistant, campaign source or website. Click one to filter the page.">
                    <RankList className="flex-1" compact selected={filters.source || null} onPick={(s) => set({ source: s || "" })}
                        rows={d.sources.slice(0, 8).map((r) => ({ key: r.key, label: r.label, value: r.visits }))} />
                </Panel>
                <Panel title="Where people are" note="The town (or nearest city) of each visit's internet connection — never the address; the exact place is what people type into a form. IP location by DB-IP (db-ip.com), or the hosting network. Click one to filter the page."
                    action={<Segmented label="Place" value={geo} onChange={setGeo} options={[["city", "Towns"], ["region", "Regions"], ["country", "Countries"]]} />}>
                    <RankList className="flex-1" compact selected={filters[geo] || null} onPick={(c) => set({ [geo]: c || "" })} color="var(--cms-primary)"
                        empty={geo === "country" ? "No location information yet." : "No towns yet: the server needs its IP-location file (manage.py geoip_update) or a host that sends location headers."}
                        rows={geo === "country"
                            ? d.countries.slice(0, 8).map((c) => ({ key: c.key, label: countryName(c.key), icon: <span aria-hidden="true">{flag(c.key)}</span>, value: c.visits }))
                            : (geo === "city" ? d.towns || [] : d.regions || []).slice(0, 8).map((c) => ({ key: c.key, label: c.label, value: c.visits }))} />
                </Panel>
                <Takeaways items={(d.takeaways || []).map((t) => ({ ...t, onClick: t.filter || t.tab ? act(t) : undefined }))} />
            </div>

            <div className="grid gap-3 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
                <Panel title="In detail" fold action={<Segmented label="Detail" value={detail} onChange={setDetail} options={[["landing", "Landing pages"], ["exits", "Exit pages"], ["campaigns", "Campaigns"], ["sources", "Sources"]]} />}>
                    <DataTable minWidth={520} rows={details[detail] || []} rowKey={(r) => r.key || "(none)"} empty={detail === "campaigns" ? "No campaign links (utm_campaign) in this period." : "Nothing in this period."}
                        onRow={detailFilter[detail] ? (r) => set({ [detailFilter[detail]]: r.key || "(none)" }) : undefined}
                        columns={[
                            { key: "label", label: detail === "campaigns" ? "Campaign" : detail === "sources" ? "Source" : "Page", render: (r) => <span className="block max-w-[320px] truncate font-medium text-[var(--cms-ink)]" title={r.label}>{r.label}</span> },
                            { key: "visits", label: "Visits", align: "right", render: (r) => <b>{num(r.visits)}</b> },
                            { key: "engagedRate", label: "Engaged", align: "right", render: (r) => pct(r.engagedRate) },
                            { key: "time", label: "Reading", align: "right", render: (r) => duration(r.avgEngagedSeconds) },
                            { key: "conversionRate", label: "Converted", align: "right", render: (r) => <span className={r.conversionRate ? "font-semibold text-[#067647]" : ""}>{pct(r.conversionRate)}</span> },
                        ]} />
                </Panel>
                <Panel title="Devices" fold action={<Segmented label="Devices" value={kind} onChange={setKind} options={[["device", "Type"], ["browser", "Browser"], ["os", "System"], ["app", "In-app"]]} />}>
                    <Donut className="h-36" center={num(k.visits)} sub="visits" selected={filters[deviceFilter[kind]] || null} onPick={(v) => set({ [deviceFilter[kind]]: v || "" })}
                        parts={(devices[kind] || []).map((r, i) => ({ key: r.key, label: kind === "device" ? DEVICE_LABEL[r.key] || r.label : r.label, value: r.visits, color: SERIES[i % SERIES.length] }))} />
                </Panel>
            </div>
        </FitRows>
    );
}

/* --------------------------------------------------------------- funnels */

function Funnels({ filters, openVisits }) {
    const list = useApi("journeys/funnels/");
    const [selected, setSelected] = useState(null);
    const [breakdown, setBreakdown] = useState("channel");
    const [editing, setEditing] = useState(null);
    const [stage, setStage] = useState(null);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");
    const funnels = list.data?.funnels || [];
    const current = funnels.find((f) => f.id === selected) || funnels[0];
    const report = useApi(current && !editing ? `journeys/funnels/${current.id}/?${query(filters, { breakdown })}` : "");
    useEffect(() => setStage(null), [selected, filters]);
    const rebuild = async () => {
        setBusy(true);
        try {
            const r = await apiRequest("journeys/funnels/suggest/", { method: "POST" });
            setMessage(`Built from the site: ${r.created} new, ${r.updated} updated. Funnels you changed stay as they are.`);
            list.reload();
        } catch (err) { setMessage(err.message); } finally { setBusy(false); }
    };
    const remove = async (f) => {
        await apiRequest(`journeys/funnels/${f.id}/`, { method: "DELETE" });
        setSelected(null);
        list.reload();
    };
    if (!list.data) return <div data-cms-journeys-funnels><Loading state={list} rows={2} /></div>;
    if (editing) {
        return (
            <div className="cms-scroll h-full overflow-auto" data-cms-journeys-funnels>
                <Panel title={editing === "new" ? "New funnel" : `Edit “${editing.label}”`}>
                    <FunnelEditor funnel={editing === "new" ? null : editing} events={list.data.events} onCancel={() => setEditing(null)} onSaved={(f) => { setEditing(null); setSelected(f.id); list.reload(); }} />
                </Panel>
            </div>
        );
    }
    const r = report.data;
    // "Stopped" and "where they went instead" belong to the visits that reached this step and not the next.
    const steps = r ? toSteps(r.steps.map((s, i) => ({ ...s, key: String(i), index: null, dropped: i < r.steps.length - 1 ? r.steps[i].reached - r.steps[i + 1].reached : null,
        insteadWent: r.steps[i + 1]?.insteadWent || [] }))) : [];
    return (
        <FitRows rows="max-content minmax(272px,1.25fr) minmax(210px,1fr)" data-cms-journeys-funnels>
            <div className="flex flex-wrap items-center gap-2" data-cms-journeys-funnels>
                {funnels.map((f) => (
                    <button key={f.id} type="button" onClick={() => setSelected(f.id)}
                        className={`${FOCUS} inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-semibold transition ${current?.id === f.id ? "border-[var(--cms-accent)] bg-[var(--cms-accent)] text-white" : "border-[var(--cms-line-strong)] bg-[var(--cms-surface)] text-[var(--cms-text)] hover:border-[var(--cms-accent)]"}`}>
                        {f.label}{f.auto ? null : <Icon name="settings" size={13} />}
                    </button>
                ))}
                <span className="ml-auto flex flex-wrap gap-2">
                    <SmallButton onClick={rebuild} disabled={busy}><Icon name="spark" size={14} />{busy ? "Building…" : "Build from the site"}</SmallButton>
                    <SmallButton primary onClick={() => setEditing("new")}>New funnel</SmallButton>
                </span>
                {message ? <p className="w-full rounded-lg bg-[#ECFDF3] px-3 py-2 text-[12px] text-[#067647]">{message}</p> : null}
            </div>
            {!current ? <EmptyState title="No funnels yet" icon="filter" action={<SmallButton primary onClick={rebuild}>Build from the site</SmallButton>}>Funnels are built from your forms, offering pages, articles and shop.</EmptyState> : null}
            {current && !r ? <Loading state={report} rows={2} /> : null}
            {current && r ? (
                <>
                    <Panel title={current.label} note={current.scope === "visitor" ? `Across a visitor's visits within ${current.windowDays} days (only visitors who accepted analytics cookies can be followed across visits). Steps count in order.` : "Within one visit; steps count in order."}
                        action={(
                            <span className="flex flex-wrap items-center gap-1.5 text-[12px] font-semibold">
                                <span className="rounded-full bg-[#ECFDF3] px-2.5 py-1 text-[#067647]">{pct(r.rate)} completed · {num(r.completed)} of {num(r.entered)}</span>
                                {r.biggestDrop ? <span className="rounded-full bg-[#FEF3F2] px-2.5 py-1 text-[#B42318]">Biggest drop before “{r.biggestDrop.label}” ({pct(r.biggestDrop.lost)})</span> : null}
                                <button type="button" className={buttonStyles.link} onClick={() => setEditing(current)}>Edit</button>
                                <button type="button" className="text-[12px] font-semibold text-[#B42318] hover:underline" onClick={() => remove(current)}>Delete</button>
                            </span>
                        )}>
                        <div className="grid min-h-0 flex-1 gap-4 md:grid-cols-[minmax(0,0.85fr)_minmax(0,1.4fr)]">
                            <FunnelCone className="h-64 md:h-full" steps={steps} selected={stage} onSelect={setStage} />
                            <StageTable wide steps={steps} selected={stage} onSelect={setStage} />
                        </div>
                        <StageDetail steps={steps} stage={stage} onClose={() => setStage(null)} openVisits={null} />
                    </Panel>
                    <div className="grid gap-3 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
                        <Panel title="Split by" note="How far each group got. Darker cells are a bigger share of that group's entries."
                            action={<Segmented label="Split by" value={breakdown} onChange={setBreakdown} options={[["channel", "Channel"], ["source", "Source"], ["device", "Device"], ["city", "Town"], ["country", "Country"], ["landing", "Landing page"]]} />}>
                            <HeatTable steps={r.steps} rows={(r.breakdown?.rows || []).map((g) => ({ ...g, label: breakdown === "country" ? `${flag(g.key)} ${countryName(g.key)}` : breakdown === "device" ? DEVICE_LABEL[g.key] || g.label : g.label }))} label={breakdown[0].toUpperCase() + breakdown.slice(1)} />
                        </Panel>
                        <Panel title="Completion per day">
                            <Legend series={[{ key: "e", name: "Started", color: SERIES[0], data: r.daily.map((x) => x.entered) }, { key: "c", name: "Completed", color: SERIES[1], data: r.daily.map((x) => x.completed) }]} />
                            <AreaTrend className="mt-1 h-48" label="Funnel per day" labels={r.daily.map((x) => x.date)}
                                series={[{ key: "e", name: "Started", color: SERIES[0], area: true, data: r.daily.map((x) => x.entered) }, { key: "c", name: "Completed", color: SERIES[1], data: r.daily.map((x) => x.completed) }]} />
                        </Panel>
                    </div>
                </>
            ) : null}
        </FitRows>
    );
}

/* ------------------------------------------------------------------ flow */

function Flow({ filters }) {
    const [mode, setMode] = useState("landing");
    const [page, setPage] = useState("/");
    const [typed, setTyped] = useState("/");
    const [depth, setDepth] = useState(4);
    const state = useApi(`journeys/flow/?${query(filters, { mode, depth, ...(mode === "from" ? { page } : {}) })}`);
    const d = state.data;
    return (
        <FitRows rows="minmax(360px,1fr)" data-cms-journeys-flow>
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)]" data-cms-journeys-flow>
                <Panel title={mode === "converting" ? "The pages people read before converting" : "How visits move through the site"}
                    note="Band thickness is the number of visits. Green ends in a conversion, grey leaves the site. Click a page to start the flow there."
                    action={(
                        <>
                            <Segmented label="Flow" value={mode} onChange={setMode} options={[["landing", "From landing"], ["from", "From a page"], ["converting", "Before converting"]]} />
                            {mode === "from" ? (
                                <form className="flex gap-1" onSubmit={(e) => { e.preventDefault(); setPage(typed.startsWith("/") ? typed : `/${typed}`); }}>
                                    <input aria-label="Page" className="h-8 w-40 rounded-lg border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-2.5 text-[12px]" value={typed} onChange={(e) => setTyped(e.target.value)} />
                                    <SmallButton onClick={() => setPage(typed.startsWith("/") ? typed : `/${typed}`)}>Show</SmallButton>
                                </form>
                            ) : null}
                            <Segmented label="Steps" value={String(depth)} onChange={(v) => setDepth(Number(v))} options={[["3", "3 steps"], ["4", "4"], ["5", "5"], ["6", "6"]]} />
                        </>
                    )}>
                    {!d ? <Loading state={state} rows={1} /> : (
                        <>
                            <p className="mb-1 text-[12px] text-[var(--cms-muted)]">{num(d.journeys)} visits</p>
                            <Sankey className="h-[460px]" nodes={d.nodes} links={d.links} onPickNode={(n) => { if (!n.label.startsWith("(")) { setMode("from"); setPage(n.label); setTyped(n.label); } }} />
                        </>
                    )}
                </Panel>
                <Panel title="Most common paths" note="The first pages of each visit, in order, and how often that path ended in a conversion.">
                    {!d ? null : d.paths.length ? (
                        <ol className="cms-scroll m-0 min-h-0 flex-1 list-none space-y-1 overflow-y-auto p-0">
                            {d.paths.map((p, i) => (
                                <li key={i} className="rounded-xl border border-[var(--cms-line)] px-3 py-2">
                                    <div className="flex flex-wrap items-center gap-1 text-[12px]">
                                        {p.pages.map((pg, k) => (
                                            <span key={k} className="inline-flex items-center gap-1">{k ? <Icon name="arrowRight" size={12} className="text-[var(--cms-faint)]" /> : null}<span className="rounded-md bg-[var(--cms-subtle)] px-1.5 py-0.5 text-[var(--cms-ink)]">{pg}</span></span>
                                        ))}
                                    </div>
                                    <div className="mt-1.5 flex items-center justify-between text-[12px] text-[var(--cms-muted)]"><span>{num(p.visits)} visits</span><b className={p.converted ? "text-[#067647]" : ""}>{pct(p.rate)} convert</b></div>
                                </li>
                            ))}
                        </ol>
                    ) : <EmptyState compact title="No visits in this period yet" icon="flow" />}
                </Panel>
            </div>
        </FitRows>
    );
}

/* ----------------------------------------------------------------- pages */

function Pages({ filters, set }) {
    const state = useApi(`journeys/pages/?${query(filters)}`);
    const [sort, setSort] = useState("views");
    const d = state.data;
    const rows = useMemo(() => [...(d?.pages || [])].sort((a, b) => (Number(b[sort]) || 0) - (Number(a[sort]) || 0)), [d, sort]);
    return (
        <FitRows rows="minmax(320px,1fr)" data-cms-journeys-pages>
            <div data-cms-journeys-pages className="min-h-0">
                <Panel className="h-full" title="Every page" note={d ? `Reading time counts only while the page is visible and the visitor is active. Lift: how much more often visits that saw the page converted than all visits (${pct(d.conversionRate)}). Click a page to filter by it.` : ""}
                    action={<Segmented label="Sort" value={sort} onChange={setSort} options={[["views", "Views"], ["avgSeconds", "Reading time"], ["exitRate", "Exit rate"], ["conversionRate", "Converted"], ["lift", "Lift"]]} />}>
                    {!d ? <Loading state={state} rows={1} /> : (
                        <DataTable minWidth={860} rows={rows} rowKey={(r) => r.path} onRow={(r) => set({ page: r.path })} empty="No page views in this period yet."
                            columns={[
                                { key: "path", label: "Page", render: (r) => <span className="block max-w-[300px]"><b className="block truncate text-[var(--cms-ink)]" title={r.path}>{r.path}</b>{r.pageType ? <span className="text-[11px] text-[var(--cms-faint)]">{r.pageType}</span> : null}</span> },
                                { key: "views", label: "Views", align: "right", render: (r) => <b>{num(r.views)}</b> },
                                { key: "visits", label: "Visits", align: "right", render: (r) => num(r.visits) },
                                { key: "avgSeconds", label: "Reading", align: "right", render: (r) => duration(r.avgSeconds) },
                                { key: "avgScroll", label: "Scrolled", align: "right", render: (r) => (r.avgScroll ? `${r.avgScroll}%` : "–") },
                                { key: "entries", label: "Entries", align: "right", render: (r) => num(r.entries) },
                                { key: "exitRate", label: "Exit rate", align: "right", render: (r) => <span className={r.exitRate >= 70 ? "font-semibold text-[#B42318]" : ""}>{pct(r.exitRate)}</span> },
                                { key: "conversionRate", label: "Converted", align: "right", render: (r) => pct(r.conversionRate) },
                                { key: "lift", label: "Lift", align: "right", render: (r) => (r.lift == null ? "–" : <span className={`rounded-full px-2 py-0.5 text-[12px] font-bold ${r.lift >= 1.5 ? "bg-[#ECFDF3] text-[#067647]" : r.lift < 0.7 ? "bg-[#FEF3F2] text-[#B42318]" : "bg-[var(--cms-subtle)] text-[var(--cms-text-2)]"}`}>{r.lift}×</span>) },
                            ]} />
                    )}
                </Panel>
            </div>
        </FitRows>
    );
}

/* ---------------------------------------------------------------- visits */

function Visits({ filters, extra, setExtra, open }) {
    const [offset, setOffset] = useState(0);
    const state = useApi(`journeys/visits/?${query(filters, { ...extra, offset })}`);
    useEffect(() => setOffset(0), [filters, extra]);
    const d = state.data;
    const stages = d?.stages || [];
    return (
        <FitRows rows="minmax(320px,1fr)" data-cms-journeys-visits>
            <div data-cms-journeys-visits className="min-h-0">
                <Panel className="h-full" title={d ? `${num(d.total)} visits` : "Visits"}
                    action={(
                        <>
                            <FilterSelect label="How far" width="w-56" value={extra.stopped != null ? `s${extra.stopped}` : extra.stage != null ? `r${extra.stage}` : ""}
                                options={[["", "Every visit"], ...stages.map((s, i) => [`r${i}`, `Got at least to: ${s}`]), ...stages.map((s, i) => [`s${i}`, `Stopped at: ${s}`])]}
                                onChange={(v) => setExtra(v ? (v[0] === "s" ? { stopped: Number(v.slice(1)) } : { stage: Number(v.slice(1)) }) : {})} />
                            <FilterSelect label="Converted" width="w-44" value={extra.converted ?? ""} options={[["", "Converted or not"], ["1", "Converted"], ["0", "Did not convert"]]} onChange={(v) => setExtra({ ...extra, converted: v || undefined })} />
                        </>
                    )}>
                    {!d ? <Loading state={state} rows={1} /> : (
                        <>
                            <DataTable minWidth={1080} rows={d.visits} rowKey={(v) => v.sid} onRow={(v) => open(v.sid)} empty="No visits match."
                                card={(v) => (
                                    <span className="block">
                                        <span className="flex items-center justify-between"><b className="text-[var(--cms-ink)]">{v.channelLabel}</b><StageTrack stage={v.stage} converted={v.converted} labels={stages} /></span>
                                        <span className="mt-1 block truncate text-[var(--cms-muted)]">{v.landing}{v.exit && v.exit !== v.landing ? ` → ${v.exit}` : ""}</span>
                                        {v.did ? <span className="mt-1 block text-[12px] text-[var(--cms-text-2)]">{v.did}</span> : null}
                                        <span className="mt-1 block text-[11px] text-[var(--cms-faint)]">{formatDate(v.startedAt)} · {v.pages} pages · {duration(v.engagedSeconds)}</span>
                                    </span>
                                )}
                                columns={[
                                    { key: "when", label: "When", render: (v) => <span className="whitespace-nowrap">{formatDate(v.startedAt)}{v.visitorVisits > 1 ? <span className="ml-1 rounded bg-[var(--cms-subtle)] px-1 text-[10px]">visit {v.visitorVisits}</span> : null}</span> },
                                    { key: "from", label: "From", render: (v) => <span className="flex items-center gap-2"><Icon name={CHANNEL_ICON[v.channel] || "link"} size={15} className="text-[var(--cms-muted)]" /><span><b className="block font-semibold text-[var(--cms-ink)]">{v.channelLabel}</b><span className="text-[11px] text-[var(--cms-muted)]">{v.source}{v.campaign ? ` · ${v.campaign}` : ""}</span></span></span> },
                                    { key: "path", label: "Landed → left", render: (v) => <span className="block max-w-[200px] truncate" title={`${v.landing} → ${v.exit}`}>{v.landing}{v.exit && v.exit !== v.landing ? ` → ${v.exit}` : ""}</span> },
                                    { key: "did", label: "What they did", render: (v) => <span className="block max-w-[340px] truncate text-[12px] text-[var(--cms-text-2)]" title={v.did || ""}>{v.did || <span className="text-[var(--cms-faint)]">Only read</span>}</span> },
                                    { key: "pages", label: "Pages", align: "right", render: (v) => v.pages },
                                    { key: "reading", label: "Reading", align: "right", render: (v) => duration(v.engagedSeconds) },
                                    { key: "stage", label: "How far", render: (v) => <span className="flex items-center gap-2 whitespace-nowrap"><StageTrack stage={v.stage} converted={v.converted} labels={stages} /><span className="text-[11px] text-[var(--cms-muted)]">{v.stageLabel}</span></span> },
                                    { key: "where", label: "Where", render: (v) => <span className="block max-w-[170px] truncate whitespace-nowrap text-[var(--cms-text-2)]" title={place(v)}>{DEVICE_LABEL[v.device] || v.device}{v.country ? ` · ${flag(v.country)}` : ""}{v.city ? ` ${v.city}` : ""}</span> },
                                ]} />
                            {d.total > 50 ? (
                                <div className="mt-2 flex shrink-0 items-center justify-between">
                                    <SmallButton disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Newer</SmallButton>
                                    <span className="text-[12px] text-[var(--cms-muted)]">{offset + 1}–{Math.min(d.total, offset + 50)} of {num(d.total)}</span>
                                    <SmallButton disabled={offset + 50 >= d.total} onClick={() => setOffset(offset + 50)}>Older</SmallButton>
                                </div>
                            ) : null}
                        </>
                    )}
                </Panel>
            </div>
        </FitRows>
    );
}

const STEP_ICON = { page: "pages", section: "layout", read: "eye", click: "cursor", question: "info", form: "form", lead: "check", contact: "mail", leave: "leave", warn: "x" };
const place = (v) => [v.city, v.region && v.region !== v.city ? v.region : "", v.country ? countryName(v.country) : ""].filter(Boolean).join(", ");

/** One visit, step by step, in plain words (also used on a contact's card). */
export function VisitTimeline({ sid, onOpen }) {
    const state = useApi(`journeys/visits/${sid}/`);
    const d = state.data;
    if (!d) return state.error ? <Problem>{state.error}</Problem> : <p className="py-4 text-[13px] text-[var(--cms-muted)]">Loading…</p>;
    const v = d.visit;
    const stop = d.stopped || {};
    return (
        <div data-cms-visit-timeline>
            <div className="mb-3 grid grid-cols-2 gap-2 text-[12px] sm:grid-cols-4">
                {[["From", `${v.channelLabel} · ${v.source}`], ["Device", `${DEVICE_LABEL[v.device] || v.device} · ${v.browser}`], ["Place", v.country ? `${flag(v.country)} ${place(v)}` : "Unknown"], ["Time", `${duration(v.seconds)} · ${duration(v.engagedSeconds)} reading`]].map(([k, val]) => (
                    <div key={k} className="rounded-lg bg-[var(--cms-subtle)] px-2.5 py-2"><span className="block text-[10.5px] font-semibold uppercase tracking-[0.06em] text-[var(--cms-faint)]">{k}</span><span className="block truncate font-medium text-[var(--cms-ink)]" title={val}>{val}</span></div>
                ))}
            </div>
            {stop.text ? (
                <div data-cms-visit-stopped className={`mb-3 rounded-xl border px-3 py-2.5 text-[13px] ${v.converted ? "border-[#ABEFC6] bg-[#ECFDF3]" : "border-[#FEDF89] bg-[#FFFAEB]"}`}>
                    <p className={`m-0 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.06em] ${v.converted ? "text-[#067647]" : "text-[#B54708]"}`}><Icon name={v.converted ? "check" : "leave"} size={13} />{v.converted ? "How it ended" : "Where they stopped"}</p>
                    <p className="m-0 mt-1 font-medium text-[var(--cms-ink)]">{stop.text}</p>
                    {stop.form ? <p className="m-0 mt-0.5 text-[var(--cms-text-2)]">{stop.form}</p> : null}
                </div>
            ) : null}
            {d.stages?.length ? (
                <div className="mb-3 rounded-xl border border-[var(--cms-line)] px-3 py-2">
                    <p className="m-0 mb-1.5 flex items-center gap-2 text-[12px] text-[var(--cms-text-2)]"><StageTrack stage={v.stage} converted={v.converted} /> Got to: <b className="text-[var(--cms-ink)]">{v.stageLabel}</b>{v.campaign ? ` · campaign ${v.campaign}` : ""}</p>
                    <ul className="m-0 list-none space-y-1 p-0 text-[12px]">
                        {d.stages.map((st) => (
                            <li key={st.key} className="flex gap-2" title={st.means}>
                                <b className="w-[92px] shrink-0 text-[var(--cms-ink)]">{st.label}</b>
                                <span className="min-w-0 text-[var(--cms-text-2)]">{st.why || st.means}</span>
                            </li>
                        ))}
                    </ul>
                </div>
            ) : null}
            <ol className="relative m-0 ml-3 list-none border-l-2 border-[var(--cms-line)] p-0">
                {d.steps.map((s, i) => {
                    const page = s.kind === "page";
                    const win = s.kind === "lead" || s.conversions.length;
                    const warn = s.kind === "warn" || s.kind === "leave";
                    return (
                        <li key={i} className="relative mb-2 pl-5" data-cms-step={s.name}>
                            <span className={`absolute -left-[11px] top-0 flex h-5 w-5 items-center justify-center rounded-full border-2 border-[var(--cms-surface)] ${win ? "bg-[#16A34A] text-white" : page ? "bg-[var(--cms-accent)] text-white" : warn ? "bg-[#FEF0C7] text-[#B54708]" : "bg-[var(--cms-subtle)] text-[var(--cms-muted)]"}`}>
                                <Icon name={STEP_ICON[s.kind] || "cursor"} size={11} stroke={2.2} />
                            </span>
                            <div className="flex items-baseline gap-2 text-[12.5px]">
                                <span className="w-11 shrink-0 text-[10.5px] text-[var(--cms-faint)]">+{duration(s.after)}</span>
                                <span className="min-w-0">
                                    <span className={page || win ? "font-semibold text-[var(--cms-ink)]" : "text-[var(--cms-text)]"}>{s.text}</span>
                                    {s.detail ? <span className="text-[var(--cms-muted)]"> · {s.detail}</span> : null}
                                    {s.conversions.length ? <span className="ml-1.5 rounded bg-[#ECFDF3] px-1 text-[10.5px] font-semibold text-[#067647]">counts as {s.conversions.join(", ")}</span> : null}
                                </span>
                            </div>
                        </li>
                    );
                })}
            </ol>
            {d.otherVisits.length ? (
                <div className="mt-4">
                    <p className="mb-1 text-[12px] font-bold text-[var(--cms-ink)]">Other visits of this visitor</p>
                    {d.otherVisits.map((o, i) => (
                        <button key={i} type="button" onClick={() => onOpen?.(o.sid)} className="flex w-full items-center gap-2 rounded-lg px-2 py-1 text-left text-[12px] hover:bg-[var(--cms-subtle)]">
                            <span className="w-36 shrink-0 text-[var(--cms-text-2)]">{formatDate(o.startedAt)}</span>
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
        <div className="cms-admin fixed inset-0 z-[2147483000] flex justify-end bg-black/35" onClick={onClose} role="dialog" aria-modal="true" aria-label="One visit">
            <div className="h-full w-full max-w-[580px] overflow-y-auto bg-[var(--cms-surface)] p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
                <div className="mb-4 flex items-center justify-between">
                    <h3 className="text-[17px] font-bold text-[var(--cms-ink)]">One visit, step by step</h3>
                    <SmallButton onClick={onClose}><Icon name="x" size={14} />Close</SmallButton>
                </div>
                <VisitTimeline key={sid} sid={sid} onOpen={onOpen} />
            </div>
        </div>
    );
}

/* ------------------------------------------------------------------ live */

function Live({ open }) {
    const state = useApi("journeys/live/");
    const { reload } = state;
    useEffect(() => {
        const t = setInterval(reload, 15000);
        return () => clearInterval(t);
    }, [reload]);
    const d = state.data;
    if (!d) return <div data-cms-journeys-live><Loading state={state} rows={1} /></div>;
    return (
        <FitRows rows="max-content minmax(260px,1fr)" data-cms-journeys-live>
            <div data-cms-journeys-live>
                <KpiStrip items={[
                    { icon: "radio", label: "On the site now", value: num(d.now), tone: d.now ? "#16A34A" : undefined, hint: "Active in the last 5 minutes" },
                    { icon: "clock", label: "Last 30 minutes", value: num(d.last30), hint: "Visits" },
                    { icon: "pages", label: "Most open page", value: d.pagesOpen[0]?.path || "–", hint: d.pagesOpen[0] ? `${num(d.pagesOpen[0].visits)} now` : "Nobody right now" },
                    { icon: "share", label: "Top channel now", value: d.channels[0]?.label || "–", hint: "Refreshes every 15 seconds" },
                ]} />
            </div>
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.4fr)]">
                <Panel title="Pages open now"><RankList className="flex-1" rows={d.pagesOpen.map((p) => ({ key: p.path, label: p.path, value: p.visits }))} empty="Nobody on the site right now." /></Panel>
                <Panel title="From"><Donut className="h-40" center={num(d.now)} sub="now" parts={d.channels.map((c, i) => ({ key: c.key, label: c.label, value: c.visits, color: SERIES[i % SERIES.length] }))} /></Panel>
                <Panel title="Latest steps">
                    {d.feed.length ? (
                        <ul className="cms-scroll m-0 min-h-0 flex-1 list-none space-y-0.5 overflow-y-auto p-0">
                            {d.feed.map((e, i) => (
                                <li key={i}>
                                    <button type="button" className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] hover:bg-[var(--cms-subtle)]" onClick={() => open(e.sid)}>
                                        <span className="w-16 shrink-0 text-[var(--cms-faint)] [font-variant-numeric:tabular-nums]">{new Date(e.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>
                                        <span className="min-w-0 flex-1 truncate text-[var(--cms-ink)]" title={e.text}>{e.text}</span>
                                        <span className="shrink-0 text-[var(--cms-muted)]">{e.channel} · {DEVICE_LABEL[e.device] || e.device}{e.country ? ` · ${flag(e.country)}` : ""}{e.city ? ` ${e.city}` : ""}</span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    ) : <EmptyState compact title="Nothing in the last 30 minutes" icon="radio" />}
                </Panel>
            </div>
        </FitRows>
    );
}

/* -------------------------------------------------------------- settings */

const STAGE_KEYS = ["arrived", "engaged", "interested", "ready", "started", "converted"];
const field = "w-full rounded-lg border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-3 py-2 text-[13px] outline-none focus:border-[var(--cms-accent)] focus:ring-2 focus:ring-[var(--cms-accent)]/20";

function Settings() {
    const state = useApi("journeys/settings/");
    const [form, setForm] = useState(null);
    const [saving, setSaving] = useState(false);
    const [msg, setMsg] = useState({ ok: "", error: "" });
    useEffect(() => {
        if (state.data && !form) setForm({ ...state.data, excludeText: (state.data.excludePaths || []).join("\n") });
    }, [state.data, form]);
    if (!form) return <div data-cms-journeys-settings><Loading state={state} rows={1} /></div>;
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
        } finally { setSaving(false); }
    };
    const h = form.health || {};
    return (
        <div className="cms-scroll h-full overflow-auto pb-2" data-cms-journeys-settings>
            <div className="grid max-w-[1100px] gap-3 lg:grid-cols-2">
                <Panel title="Recording" note={`${num(h.visits7d)} visits in the last 7 days${h.lastVisit ? `, the last ${formatDate(h.lastVisit)}` : ", none yet"}; ${num(h.funnels)} funnels.`}>
                    <label className="flex items-start gap-2.5 text-[13px]"><input type="checkbox" className="mt-0.5 accent-[var(--cms-accent)]" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />
                        <span><b className="text-[var(--cms-ink)]">Record visits</b><span className="block text-[12px] text-[var(--cms-muted)]">The site's own record of visits, pages and steps. Switched off, nothing new is stored.</span></span></label>
                    <label className="mt-3 flex items-start gap-2.5 text-[13px]"><input type="checkbox" className="mt-0.5 accent-[var(--cms-accent)]" checked={form.cookieless} onChange={(e) => setForm({ ...form, cookieless: e.target.checked })} />
                        <span><b className="text-[var(--cms-ink)]">Count visits without cookies</b><span className="block text-[12px] text-[var(--cms-muted)]">Visitors who did not accept analytics cookies are still counted, with nothing stored on their device and a key that changes every day (no IP address or device id is kept). Off: only visitors who accepted are counted.</span></span></label>
                </Panel>
                <Panel title="How long visits are kept">
                    <div className="grid grid-cols-1 gap-3 text-[12px] font-semibold text-[var(--cms-text-2)] sm:grid-cols-3">
                        <label>Visits (days)<NumberInput integer min={30} max={1825} className={`mt-1 ${field}`} value={form.retentionDays} onChange={(v) => setForm({ ...form, retentionDays: v })} /></label>
                        <label>Single steps (days)<NumberInput integer min={7} max={1825} className={`mt-1 ${field}`} value={form.stepRetentionDays} onChange={(v) => setForm({ ...form, stepRetentionDays: v })} /></label>
                        <label>A visit ends after (minutes)<NumberInput integer min={5} max={240} className={`mt-1 ${field}`} value={form.sessionMinutes} onChange={(v) => setForm({ ...form, sessionMinutes: v })} /></label>
                    </div>
                </Panel>
                <Panel title="Names of the stages" note="How far a visit got, in your own words (for example “Asked for a quote”).">
                    <div className="grid grid-cols-2 gap-2 text-[12px] font-semibold text-[var(--cms-text-2)]">
                        {STAGE_KEYS.map((k, i) => (
                            <label key={k}>{i + 1}.<input className={`mt-1 ${field}`} maxLength={40} value={form.stageLabels?.[k] || ""} onChange={(e) => setForm({ ...form, stageLabels: { ...form.stageLabels, [k]: e.target.value } })} /></label>
                        ))}
                    </div>
                </Panel>
                <Panel title="Pages not recorded" note="One path per line; everything under it is left out. Staff pages are never recorded.">
                    <textarea className={`${field} h-24 font-mono`} value={form.excludeText} onChange={(e) => setForm({ ...form, excludeText: e.target.value })} />
                    <label className="mt-3 block text-[12px] font-semibold text-[var(--cms-text-2)]">Time zone for days<input className={`mt-1 ${field}`} placeholder="Europe/London" value={form.timezone || ""} onChange={(e) => setForm({ ...form, timezone: e.target.value })} /></label>
                </Panel>
            </div>
            {msg.error ? <p className="mt-3 rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{msg.error}</p> : null}
            {msg.ok ? <p className="mt-3 rounded-lg bg-[#ECFDF3] px-3 py-2 text-[13px] text-[#067647]">{msg.ok}</p> : null}
            <button type="button" className={`${buttonStyles.primary} mt-3`} disabled={saving} onClick={save}>{saving ? "Saving…" : "Save"}</button>
        </div>
    );
}
