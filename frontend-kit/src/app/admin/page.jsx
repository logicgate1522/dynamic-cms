"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card, PageTitle } from "@/components/admin/AdminShell";
import Icon from "@/components/admin/icons";
import { AreaTrend, FunnelCone, Legend, SERIES } from "@/components/admin/journeys/charts";
import { Delta, KpiStrip, num, Panel, pct, TextLink } from "@/components/admin/panels";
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
    return (
        <div className="space-y-5" data-cms-overview>
            <PageTitle eyebrow={new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })} title={`${greeting} — ${SITE_NAME}`}
                description="Your site at a glance: visitors, enquiries and what needs doing before the next change goes live."
                actions={<><a href="/" className={buttonStyles.secondary}>Open the site</a><Link href="/admin/journeys" className={buttonStyles.primary}>Journeys</Link></>} />

            <KpiStrip items={[
                { icon: "users", label: "Visitors · 7 days", value: w ? num(w.kpis.visitors) : "…", delta: w ? <Delta now={w.kpis.visitors} before={w.previous.visitors} /> : null, hint: w ? `${num(w.kpis.visits)} visits` : "", onClick: () => { window.location.href = "/admin/journeys"; } },
                { icon: "send", label: "Conversions · 7 days", value: w ? num(w.kpis.conversions) : "…", delta: w ? <Delta now={w.kpis.conversions} before={w.previous.conversions} unit="count" /> : null, hint: w ? `${pct(w.kpis.conversionRate)} of visits` : "" },
                { icon: "inbox", label: "Unread messages", value: stats ? num(stats.unread) : "…", tone: stats?.unread ? "var(--cms-accent-strong)" : undefined, hint: stats ? `Across ${stats.forms} form${stats.forms === 1 ? "" : "s"}` : "", onClick: () => { window.location.href = "/admin/submissions"; } },
                { icon: "seo", label: "Average SEO score", value: stats?.seoScore ?? "…", hint: "Site tools → SEO", onClick: () => { window.location.href = "/admin/seo"; } },
                { icon: "radio", label: "On the site now", value: w ? num(w.live) : "…", tone: w?.live ? "#16A34A" : undefined, hint: "Last 5 minutes" },
            ]} />

            <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
                <Panel title="Visits in the last 30 days" action={<TextLink href="/admin/journeys">Journeys</TextLink>}>
                    {j ? (
                        <>
                            <Legend series={[{ key: "v", name: "Visits", color: SERIES[0], data: j.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: j.daily.map((x) => x.conversions) }]} />
                            <AreaTrend className="mt-1 h-56" label="Visits per day" labels={j.daily.map((x) => x.date)}
                                series={[{ key: "v", name: "Visits", color: SERIES[0], area: true, data: j.daily.map((x) => x.visits) }, { key: "c", name: "Conversions", color: SERIES[1], axis: "right", data: j.daily.map((x) => x.conversions) }]} />
                        </>
                    ) : <div className="h-56 animate-pulse rounded-xl bg-[var(--cms-subtle)]" />}
                </Panel>
                <Panel title="How far visitors get" note="Every visit in the last 30 days at the furthest step it reached." action={<TextLink href="/admin/journeys">Funnels</TextLink>}>
                    {j ? <FunnelCone className="h-56" steps={j.ladder.map((s) => ({ key: s.key, label: s.label, value: s.reached }))} /> : <div className="h-56 animate-pulse rounded-xl bg-[var(--cms-subtle)]" />}
                </Panel>
            </div>

            <LaunchReadiness />

            <div className="grid gap-4 lg:grid-cols-3">
                <Panel title="Latest enquiries" action={<TextLink href="/admin/submissions">Inbox</TextLink>}>
                    {stats?.latest?.length ? (
                        <ul className="m-0 list-none space-y-1 p-0">
                            {stats.latest.map((m, i) => (
                                <li key={i}>
                                    <Link href="/admin/submissions" className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-[var(--cms-subtle)]">
                                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--cms-accent-soft)] text-[13px] font-bold text-[var(--cms-accent-strong)]">{String(m.data?.name || m.data?.full_name || "?").trim().charAt(0).toUpperCase()}</span>
                                        <span className="min-w-0 flex-1"><b className="block truncate text-[13px] text-[var(--cms-ink)]">{m.data?.name || m.data?.full_name || "Enquiry"}</b><span className="block truncate text-[11.5px] text-[var(--cms-muted)]">{m.form} · {formatDate(m.created_at)}</span></span>
                                        {!m.is_read ? <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--cms-accent)]" aria-label="Unread" /> : null}
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    ) : <p className="py-6 text-center text-[13px] text-[var(--cms-muted)]">{stats ? "No enquiries yet." : "Loading…"}</p>}
                </Panel>
                <Panel title="Content">
                    <div className="grid grid-cols-2 gap-2">
                        {[["Articles", stats?.posts, "/admin/blog", "blog"], ["Drafts", stats?.drafts, "/admin/blog", "pages"], ["CMS pages", stats?.pages, "/admin/pages", "layout"], ["Forms", stats?.forms, "/admin/submissions", "form"]].map(([label, value, href, icon]) => (
                            <Link key={label} href={href} className="rounded-xl border border-[var(--cms-line)] p-3 transition hover:border-[var(--cms-accent)]">
                                <Icon name={icon} size={18} className="text-[var(--cms-accent-strong)]" />
                                <span className="mt-2 block text-[22px] font-bold leading-none text-[var(--cms-ink)]">{value ?? "…"}</span>
                                <span className="mt-1 block text-[12px] text-[var(--cms-muted)]">{label}</span>
                            </Link>
                        ))}
                    </div>
                </Panel>
                <Panel title="Editing the site">
                    <ul className="m-0 list-none space-y-2.5 p-0 text-[13px] leading-relaxed text-[var(--cms-text-2)]">
                        {[["cursor", "Open any page while signed in and click outlined text or a picture to change it."], ["pages", "Edits are drafts: visitors see them after Publish in the bar at the bottom."],
                            ["ai", "AI assist writes for a block or the whole page; SEO opens on Ask AI."], ["spark", "On the articles and online coaching pages, ＋ New adds an entry."]].map(([icon, text]) => (
                            <li key={icon} className="flex gap-2.5"><span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[var(--cms-accent-soft)] text-[var(--cms-accent-strong)]"><Icon name={icon} size={15} /></span>{text}</li>
                        ))}
                    </ul>
                    <a href="/" className={`${buttonStyles.primary} mt-4 inline-flex w-fit items-center gap-1.5`}>Open the site <Icon name="arrowRight" size={15} /></a>
                </Panel>
            </div>
        </div>
    );
}

// Blockers and warnings before going live (GET launch-check/).
function LaunchReadiness() {
    const [data, setData] = useState(null);
    const [open, setOpen] = useState(false);
    useEffect(() => {
        apiRequest("launch-check/").then(setData).catch(() => setData(null));
    }, []);
    if (!data) return null;
    const blockers = data.items.filter((i) => i.level === "blocker");
    const warnings = data.items.filter((i) => i.level === "warning");
    return (
        <Card className={`border-l-4 ${data.ready ? "border-l-[#16A34A]" : "border-l-[#DC2626]"}`} data-cms-launch={data.ready ? "ready" : "blocked"}>
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h2 className="text-[15px] font-bold">{data.ready ? "Ready to launch" : `Not ready to launch — ${blockers.length} blocker${blockers.length === 1 ? "" : "s"}`}</h2>
                    <p className="text-[13px] text-[var(--cms-text-2)]">
                        {data.ready ? "Nothing would embarrass the live site." : "Fix these before the site goes live."}
                        {warnings.length ? ` ${warnings.length} warning${warnings.length === 1 ? "" : "s"}.` : ""}
                    </p>
                </div>
                {data.items.length ? (
                    <button type="button" onClick={() => setOpen((v) => !v)} className="rounded-lg border border-[var(--cms-line-strong)] px-3 py-1.5 text-[13px] font-semibold">
                        {open ? "Hide details" : "Show details"}
                    </button>
                ) : null}
            </div>
            {open || !data.ready ? (
                <ul className="mt-4 space-y-2">
                    {[...blockers, ...(open ? warnings : [])].map((item) => (
                        <li key={item.id} className={`rounded-lg px-3 py-2 text-[13px] ${item.level === "blocker" ? "bg-[#FEF2F2]" : "bg-[#FFFBEB]"}`}>
                            <p className={`font-semibold ${item.level === "blocker" ? "text-[#991B1B]" : "text-[#92400E]"}`}>{item.level === "blocker" ? "✕" : "!"} {item.label}</p>
                            {item.detail ? <p className="mt-0.5 text-[var(--cms-text-2)]">{item.detail}</p> : null}
                            {item.fix ? <p className="mt-0.5 text-[var(--cms-ink)]">→ {item.fix}</p> : null}
                        </li>
                    ))}
                </ul>
            ) : null}
        </Card>
    );
}
