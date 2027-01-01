"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { PageTitle } from "@/components/admin/AdminShell";
import Icon from "@/components/admin/icons";
import { AreaTrend, FunnelCone, Legend, SERIES } from "@/components/admin/journeys/charts";
import { Delta, EmptyState, FitPage, FitRows, KpiStrip, num, Panel, pct, TextLink } from "@/components/admin/panels";
import { fetchAll, formatDate, useApi } from "@/components/admin/useApi";
import { buttonStyles } from "@/components/cms/Drawer";
import { apiRequest } from "@/lib/api";
import { SITE_NAME } from "@/lib/brand";

export default function AdminOverview() {
    const [stats, setStats] = useState(null);
    const journeys = useApi("journeys/overview/?days=30");
    const week = useApi("journeys/overview/?days=7");

    useEffect(() => {
        Promise.allSettled([fetchAll("blog/"), apiRequest("content/pages/"), apiRequest("forms/"), apiRequest("seo/analyze/")]).then(async ([posts, pages, forms, seo]) => {
            const value = (r) => (r.status === "fulfilled" ? r.value : null);
            const list = (r) => (Array.isArray(value(r)) ? value(r) : value(r)?.results || []);
            const formRows = list(forms);
            // The newest messages across every form (personal details stay in Form submissions).
            const latest = (await Promise.allSettled(formRows.slice(0, 4).map((f) => apiRequest(`forms/${f.name}/submissions/?is_spam=0&page_size=4`))))
                .flatMap((r, i) => (r.status === "fulfilled" ? (r.value.results || r.value || []).map((m) => ({ ...m, form: formRows[i].label || formRows[i].name })) : []))
                .sort((x, y) => String(y.created_at).localeCompare(String(x.created_at))).slice(0, 5);
            const seoData = value(seo);
            setStats({
                posts: list(posts).length,
                drafts: list(posts).filter((p) => p.status !== "published").length,
                pages: list(pages).length,
                unread: formRows.reduce((a, f) => a + (f.unread || 0), 0),
                forms: formRows.length,
                latest,
                seoScore: seoData?.average_score ?? seoData?.average ?? null,
            });
        });
    }, []);

    const hour = new Date().getHours();
    const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
    const w = week.data;
    const j = journeys.data;
    const scroll = "min-h-0 flex-1 overflow-y-auto";
    return (
        <FitPage className="pb-1" header={
            <PageTitle className="mb-0" eyebrow={new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })} title={`${greeting} — ${SITE_NAME}`}
                description="Visitors, enquiries and what needs doing before the next change goes live."
                actions={<><a href="/" className={buttonStyles.secondary}>Open the site</a><Link href="/admin/journeys" className={buttonStyles.primary}>Journeys</Link></>} />
        }>
            <FitRows rows="max-content minmax(240px,1.25fr) minmax(200px,1fr)" data-cms-overview>
                <KpiStrip items={[
                    { icon: "users", label: "Visitors · 7 days", value: w ? num(w.kpis.visitors) : "…", delta: w ? <Delta now={w.kpis.visitors} before={w.previous.visitors} /> : null, hint: w ? `${num(w.kpis.visits)} visit${w.kpis.visits === 1 ? "" : "s"}` : "", onClick: () => { window.location.href = "/admin/journeys"; } },
                    { icon: "send", label: "Conversions · 7 days", value: w ? num(w.kpis.conversions) : "…", delta: w ? <Delta now={w.kpis.conversions} before={w.previous.conversions} unit="count" /> : null, hint: w ? `${pct(w.kpis.conversionRate)} of visits` : "" },
                    { icon: "inbox", label: "Unread messages", value: stats ? num(stats.unread) : "…", tone: stats?.unread ? "var(--cms-accent-strong)" : undefined, hint: stats ? `Across ${stats.forms} form${stats.forms === 1 ? "" : "s"}` : "", onClick: () => { window.location.href = "/admin/submissions"; } },
                    { icon: "seo", label: "Average SEO score", value: stats?.seoScore ?? "…", hint: "Site tools → SEO", onClick: () => { window.location.href = "/admin/seo"; } },
                    { icon: "radio", label: "On the site now", value: w ? num(w.live) : "…", tone: w?.live ? "#16A34A" : undefined, hint: "Last 5 minutes" },
                ]} />

                <div className="grid gap-3 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
                    <Panel title="Visits in the last 30 days" action={<TextLink href="/admin/journeys">Journeys</TextLink>}>
                        {j ? (
                            <>
                                <Legend series={[{ key: "v", name: "Visits", color: SERIES[0], data: j.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: j.daily.map((x) => x.conversions) }]} />
                                <AreaTrend className="mt-1 h-52" label="Visits per day" labels={j.daily.map((x) => x.date)}
                                    series={[{ key: "v", name: "Visits", color: SERIES[0], area: true, data: j.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: j.daily.map((x) => x.conversions) }]} />
                            </>
                        ) : <div className="cms-chart h-52 animate-pulse rounded-xl bg-[var(--cms-subtle)]" />}
                    </Panel>
                    <Panel title="How far visitors get" note="Every visit in the last 30 days at the furthest step it reached." action={<TextLink href="/admin/journeys">Funnels</TextLink>}>
                        {j ? <FunnelCone className="h-52" steps={j.ladder.map((s) => ({ key: s.key, label: s.label, value: s.reached }))} /> : <div className="cms-chart h-52 animate-pulse rounded-xl bg-[var(--cms-subtle)]" />}
                    </Panel>
                </div>

                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)_minmax(0,0.9fr)_minmax(0,1fr)]">
                    <LaunchReadiness />
                    <Panel title="Latest enquiries" action={<TextLink href="/admin/submissions">Inbox</TextLink>}>
                        {stats?.latest?.length ? (
                            <ul className={`m-0 list-none space-y-0.5 p-0 ${scroll}`}>
                                {stats.latest.map((m, i) => (
                                    <li key={i}>
                                        <Link href="/admin/submissions" className="flex items-center gap-2.5 rounded-lg px-1.5 py-1.5 hover:bg-[var(--cms-subtle)]">
                                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--cms-accent-soft)] text-[12px] font-bold text-[var(--cms-accent-strong)]">{String(m.data?.name || m.data?.full_name || "?").trim().charAt(0).toUpperCase()}</span>
                                            <span className="min-w-0 flex-1"><b className="block truncate text-[13px] text-[var(--cms-ink)]">{m.data?.name || m.data?.full_name || "Enquiry"}</b><span className="block truncate text-[11.5px] text-[var(--cms-muted)]">{m.form} · {formatDate(m.created_at)}</span></span>
                                            {!m.is_read ? <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--cms-accent)]" aria-label="Unread" /> : null}
                                        </Link>
                                    </li>
                                ))}
                            </ul>
                        ) : <EmptyState compact icon="inbox" title={stats ? "No enquiries yet" : "Loading…"}>{stats ? "New messages from the site's forms appear here." : null}</EmptyState>}
                    </Panel>
                    <Panel title="Content">
                        <div className="grid min-h-0 flex-1 grid-cols-2 gap-2 [grid-auto-rows:minmax(0,1fr)]">
                            {[["Articles", stats?.posts, "/admin/blog", "blog"], ["Drafts", stats?.drafts, "/admin/blog", "pages"], ["CMS pages", stats?.pages, "/admin/pages", "layout"], ["Forms", stats?.forms, "/admin/submissions", "form"]].map(([label, value, href, icon]) => (
                                <Link key={label} href={href} className="flex min-h-0 min-w-0 flex-col justify-center rounded-xl border border-[var(--cms-line)] px-3 py-2 transition hover:border-[var(--cms-accent)]">
                                    <span className="flex items-center justify-between gap-2"><span className="text-[20px] font-bold leading-none text-[var(--cms-ink)]">{value ?? "…"}</span><Icon name={icon} size={16} className="text-[var(--cms-accent-strong)]" /></span>
                                    <span className="mt-1 block text-[11.5px] leading-tight text-[var(--cms-muted)]">{label}</span>
                                </Link>
                            ))}
                        </div>
                    </Panel>
                    <Panel title="Editing the site">
                        <ul className={`m-0 list-none space-y-2 p-0 text-[12.5px] leading-snug text-[var(--cms-text-2)] ${scroll}`}>
                            {[["cursor", "Open any page while signed in and click outlined text or a picture to change it."], ["pages", "Edits are drafts: visitors see them after Publish in the bar at the bottom."],
                                ["ai", "AI assist writes for a block or the whole page; SEO opens on Ask AI."], ["spark", "On collection pages (articles and the like), ＋ New adds an entry."]].map(([icon, text]) => (
                                <li key={icon} className="flex gap-2"><span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-[var(--cms-accent-soft)] text-[var(--cms-accent-strong)]"><Icon name={icon} size={14} /></span>{text}</li>
                            ))}
                        </ul>
                    </Panel>
                </div>
            </FitRows>
        </FitPage>
    );
}

// Blockers and warnings before going live (GET launch-check/).
function LaunchReadiness() {
    const [data, setData] = useState(null);
    const [open, setOpen] = useState(false);
    useEffect(() => {
        apiRequest("launch-check/").then(setData).catch(() => setData(null));
    }, []);
    if (!data) return <Panel title="Launch readiness"><p className="m-0 text-[13px] text-[var(--cms-muted)]">Checking…</p></Panel>;
    const blockers = data.items.filter((i) => i.level === "blocker");
    const warnings = data.items.filter((i) => i.level === "warning");
    const shown = [...blockers, ...(open ? warnings : [])];
    return (
        <Panel title="Launch readiness" data-cms-launch={data.ready ? "ready" : "blocked"}
            action={warnings.length ? <button type="button" onClick={() => setOpen((v) => !v)} className="text-[12.5px] font-semibold text-[var(--cms-accent-strong)] hover:underline">{open ? "Hide warnings" : `${warnings.length} warning${warnings.length === 1 ? "" : "s"}`}</button> : null}>
            <div className={`flex items-center gap-2.5 rounded-xl px-3 py-2 ${data.ready ? "bg-[#ECFDF3]" : "bg-[#FEF2F2]"}`}>
                <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-white ${data.ready ? "bg-[#16A34A]" : "bg-[#DC2626]"}`}><Icon name={data.ready ? "check" : "x"} size={15} stroke={2.4} /></span>
                <span className="min-w-0">
                    <b className={`block text-[13.5px] ${data.ready ? "text-[#067647]" : "text-[#991B1B]"}`}>{data.ready ? "Ready to launch" : `${blockers.length} blocker${blockers.length === 1 ? "" : "s"} before launch`}</b>
                    <span className="block text-[12px] text-[var(--cms-text-2)]">{data.ready ? "Nothing would embarrass the live site." : "Fix these before the site goes live."}</span>
                </span>
            </div>
            {shown.length ? (
                <ul className="m-0 mt-2 min-h-0 flex-1 list-none space-y-1.5 overflow-y-auto p-0">
                    {shown.map((item) => (
                        <li key={item.id} className={`rounded-lg px-2.5 py-1.5 text-[12px] ${item.level === "blocker" ? "bg-[#FEF2F2]" : "bg-[#FFFBEB]"}`}>
                            <p className={`m-0 font-semibold ${item.level === "blocker" ? "text-[#991B1B]" : "text-[#92400E]"}`}>{item.label}</p>
                            {item.fix ? <p className="m-0 mt-0.5 text-[var(--cms-text-2)]">→ {item.fix}</p> : item.detail ? <p className="m-0 mt-0.5 text-[var(--cms-text-2)]">{item.detail}</p> : null}
                        </li>
                    ))}
                </ul>
            ) : null}
        </Panel>
    );
}
