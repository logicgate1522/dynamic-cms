"use client";

import { useMemo, useRef, useState } from "react";

/* =========================================
   Journeys charts (R36): plain SVG, no chart library (the kit depends on
   next, react and tailwind only). Every chart scales to its container and
   shows the exact numbers on hover or as text beside it.
========================================= */

export const SERIES = ["#2563EB", "#16A34A", "#F59E0B", "#DB2777", "#7C3AED", "#0891B2", "#64748B"];

export const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("en-GB"));
export const pct = (n) => (n == null ? "—" : `${Number(n).toLocaleString("en-GB", { maximumFractionDigits: 1 })}%`);
export function duration(s) {
    if (s == null) return "—";
    const v = Math.round(Number(s));
    if (v < 60) return `${v}s`;
    if (v < 3600) return `${Math.floor(v / 60)}m ${String(v % 60).padStart(2, "0")}s`;
    const h = Math.floor(v / 3600);
    return `${h}h ${Math.round((v % 3600) / 60)}m`;
}

/** Change against the previous period: green up, red down (or reversed with `lowerIsBetter`). */
export function Delta({ now, before, lowerIsBetter = false, points = false }) {
    if (before == null || now == null) return null;
    if (!before && !now) return <span className="text-[11px] text-[#94A3B8]">no change</span>;
    const diff = points ? now - before : before ? ((now - before) / before) * 100 : 100;
    if (Math.abs(diff) < 0.05) return <span className="text-[11px] text-[#94A3B8]">no change</span>;
    const good = lowerIsBetter ? diff < 0 : diff > 0;
    const text = `${diff > 0 ? "▲" : "▼"} ${Math.abs(diff).toLocaleString("en-GB", { maximumFractionDigits: 1 })}${points ? " pts" : "%"}`;
    return <span className={`text-[11px] font-semibold ${good ? "text-[#067647]" : "text-[#B42318]"}`} title="Against the period before">{text}</span>;
}

/** Daily series as lines over a soft area. series: [{ key, label, color }]. */
export function Trend({ data = [], series, height = 180, onPick }) {
    const ref = useRef(null);
    const [hover, setHover] = useState(null);
    const W = 800;
    const H = height;
    const pad = { l: 34, r: 8, t: 10, b: 22 };
    const max = Math.max(1, ...data.flatMap((d) => series.map((s) => Number(d[s.key]) || 0)));
    const nice = max <= 5 ? 5 : Math.ceil(max / Math.pow(10, Math.floor(Math.log10(max)))) * Math.pow(10, Math.floor(Math.log10(max)));
    const x = (i) => pad.l + (data.length <= 1 ? 0 : (i / (data.length - 1)) * (W - pad.l - pad.r));
    const y = (v) => pad.t + (1 - v / nice) * (H - pad.t - pad.b);
    const line = (key) => data.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(Number(d[key]) || 0).toFixed(1)}`).join("");
    const move = (e) => {
        const box = ref.current?.getBoundingClientRect();
        if (!box || !data.length) return;
        const px = ((e.clientX - box.left) / box.width) * W;
        const i = Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (data.length - 1));
        setHover(Math.max(0, Math.min(data.length - 1, i)));
    };
    const ticks = data.length > 1 ? [0, Math.floor((data.length - 1) / 2), data.length - 1] : [0];
    const h = hover != null ? data[hover] : null;
    return (
        <div className="relative">
            <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="img" aria-label={`Daily ${series.map((s) => s.label).join(", ")}`}
                onMouseMove={move} onMouseLeave={() => setHover(null)} onClick={() => h && onPick?.(h)} style={{ cursor: onPick ? "pointer" : "default" }}>
                {[0, 0.5, 1].map((f) => (
                    <g key={f}>
                        <line x1={pad.l} x2={W - pad.r} y1={y(nice * f)} y2={y(nice * f)} stroke="#E2E8F0" strokeDasharray={f ? "3 3" : ""} />
                        <text x={pad.l - 6} y={y(nice * f) + 4} textAnchor="end" fontSize="11" fill="#94A3B8">{fmt(Math.round(nice * f))}</text>
                    </g>
                ))}
                {series.map((s, si) => (
                    <g key={s.key}>
                        {si === 0 ? <path d={`${line(s.key)}L${x(data.length - 1)},${y(0)}L${x(0)},${y(0)}Z`} fill={s.color} opacity="0.08" /> : null}
                        <path d={line(s.key)} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" />
                    </g>
                ))}
                {ticks.map((i) => data[i] ? (
                    <text key={i} x={x(i)} y={H - 6} textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"} fontSize="11" fill="#94A3B8">{shortDate(data[i].date)}</text>
                ) : null)}
                {h ? <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={H - pad.b} stroke="#94A3B8" /> : null}
                {h ? series.map((s) => <circle key={s.key} cx={x(hover)} cy={y(Number(h[s.key]) || 0)} r="3.5" fill={s.color} />) : null}
            </svg>
            <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-[#475569]">
                {series.map((s) => (
                    <span key={s.key} className="inline-flex items-center gap-1.5"><span className="inline-block h-2 w-3 rounded-sm" style={{ background: s.color }} />{s.label}</span>
                ))}
                {h ? <span className="ml-auto font-semibold text-[#0F172A]">{longDate(h.date)}: {series.map((s) => `${s.label} ${fmt(h[s.key])}`).join(" · ")}</span> : null}
            </div>
        </div>
    );
}

function shortDate(iso) {
    try {
        return new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    } catch {
        return iso;
    }
}
function longDate(iso) {
    try {
        return new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
    } catch {
        return iso;
    }
}

/**
 * Steps of a funnel (or the stage ladder) as bars that shrink, with what was
 * lost between each pair. steps: [{ label, reached, ofAll, fromPrevious, dropped?, medianSeconds?, insteadWent? }]
 */
export function FunnelChart({ steps = [], onPick, unit = "visits" }) {
    const [open, setOpen] = useState(null);
    const top = Math.max(1, steps[0]?.reached || 0);
    return (
        <ol className="space-y-1" data-cms-funnel-chart>
            {steps.map((s, i) => {
                const w = Math.max(2, (s.reached / top) * 100);
                const lost = i ? (steps[i - 1].reached - s.reached) : 0;
                return (
                    <li key={i}>
                        {i ? (
                            <div className="flex items-center gap-2 py-0.5 pl-3 text-[11px] text-[#64748B]">
                                <span aria-hidden="true">↓</span>
                                <span><strong className="text-[#0F172A]">{pct(s.fromPrevious)}</strong> went on</span>
                                {lost > 0 ? <span className="text-[#B42318]">· {fmt(lost)} stopped</span> : null}
                                {s.medianSeconds != null ? <span>· typically {duration(s.medianSeconds)} later</span> : null}
                                {s.insteadWent?.length ? (
                                    <button type="button" className="font-semibold text-[var(--cms-accent)] hover:underline" onClick={() => setOpen(open === i ? null : i)}>
                                        {open === i ? "hide" : "where did they go?"}
                                    </button>
                                ) : null}
                            </div>
                        ) : null}
                        {open === i && s.insteadWent?.length ? (
                            <ul className="mb-1 ml-6 rounded-lg bg-[#F8FAFC] px-3 py-2 text-[11px] text-[#334155]">
                                {s.insteadWent.map((w2, k) => <li key={k} className="flex justify-between gap-3"><span className="truncate">{w2.path}</span><span>{fmt(w2.count)}</span></li>)}
                            </ul>
                        ) : null}
                        <button type="button" disabled={!onPick} onClick={() => onPick?.(s, i)}
                            className="group flex w-full items-center gap-3 rounded-lg px-1 py-1 text-left enabled:hover:bg-[#F8FAFC]">
                            <span className="w-[34%] min-w-[110px] shrink-0 truncate text-[12px] font-semibold text-[#0F172A]" title={s.label}>{i + 1}. {s.label}</span>
                            <span className="relative h-7 flex-1 overflow-hidden rounded-md bg-[#F1F5F9]">
                                <span className="absolute inset-y-0 left-0 rounded-md transition-[width]" style={{ width: `${w}%`, background: SERIES[0], opacity: 1 - i * (0.5 / Math.max(1, steps.length - 1)) }} />
                                <span className="absolute inset-y-0 left-2 flex items-center text-[12px] font-bold text-white mix-blend-normal" style={{ textShadow: "0 0 2px rgba(0,0,0,.35)" }}>{fmt(s.reached)}</span>
                            </span>
                            <span className="w-14 shrink-0 text-right text-[12px] text-[#475569]" title={`Share of all ${unit} that started`}>{pct(s.ofAll)}</span>
                        </button>
                    </li>
                );
            })}
        </ol>
    );
}

/** Ranked rows with a bar for the main value. rows: [{ key, label, ... }] */
export function Bars({ rows = [], value = "visits", extra, onPick, empty = "Nothing yet.", max: fixedMax, format = fmt }) {
    if (!rows.length) return <p className="py-3 text-[12px] text-[#94A3B8]">{empty}</p>;
    const max = fixedMax || Math.max(1, ...rows.map((r) => Number(r[value]) || 0));
    return (
        <ul className="space-y-1">
            {rows.map((r, i) => (
                <li key={i}>
                    <button type="button" disabled={!onPick} onClick={() => onPick?.(r)} className="relative flex w-full items-center gap-2 overflow-hidden rounded-md px-2 py-1 text-left text-[12px] enabled:hover:bg-[#F8FAFC]">
                        <span className="absolute inset-y-0 left-0 rounded-md bg-[#DBEAFE]" style={{ width: `${Math.max(1, ((Number(r[value]) || 0) / max) * 100)}%` }} />
                        <span className="relative min-w-0 flex-1 truncate text-[#0F172A]" title={r.label}>{r.label}</span>
                        {extra ? <span className="relative shrink-0 text-[11px] text-[#475569]">{extra(r)}</span> : null}
                        <span className="relative w-14 shrink-0 text-right font-semibold text-[#0F172A]">{format(r[value])}</span>
                    </button>
                </li>
            ))}
        </ul>
    );
}

/** One bar split into parts (devices, new vs returning). parts: [{ label, value }] */
export function Split({ parts = [] }) {
    const total = parts.reduce((a, p) => a + (Number(p.value) || 0), 0);
    if (!total) return <p className="py-2 text-[12px] text-[#94A3B8]">Nothing yet.</p>;
    return (
        <div>
            <div className="flex h-3 w-full overflow-hidden rounded-full bg-[#F1F5F9]" role="img" aria-label={parts.map((p) => `${p.label} ${Math.round((p.value / total) * 100)}%`).join(", ")}>
                {parts.map((p, i) => <span key={i} style={{ width: `${(p.value / total) * 100}%`, background: SERIES[i % SERIES.length] }} />)}
            </div>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-[#334155]">
                {parts.map((p, i) => (
                    <span key={i} className="inline-flex items-center gap-1.5">
                        <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: SERIES[i % SERIES.length] }} />
                        {p.label} <strong>{Math.round((p.value / total) * 100)}%</strong> <span className="text-[#94A3B8]">({fmt(p.value)})</span>
                    </span>
                ))}
            </div>
        </div>
    );
}

/** Six stages as dots (a visit's progress). */
export function StageTrack({ stage = 0, converted = false, labels = [] }) {
    return (
        <span className="inline-flex items-center gap-0.5" title={labels[stage] || ""} aria-label={`Got to: ${labels[stage] || stage}`}>
            {[0, 1, 2, 3, 4, 5].map((i) => (
                <span key={i} className={`inline-block h-2 w-3 rounded-sm ${i <= stage ? (converted ? "bg-[#16A34A]" : "bg-[#2563EB]") : "bg-[#E2E8F0]"}`} />
            ))}
        </span>
    );
}

/**
 * Page-to-page flow. nodes: [{ id, step, label, visits, end? }], links: [{ source, target, visits }].
 * Columns are steps; band thickness is the number of visits.
 */
export function Sankey({ nodes = [], links = [], onPickNode, height: minHeight = 360 }) {
    const [hover, setHover] = useState(null);
    const layout = useMemo(() => {
        const steps = Math.max(1, ...nodes.map((n) => n.step + 1));
        const W = 860;
        const colW = 14;
        const gap = 10;
        const cols = Array.from({ length: steps }, () => []);
        for (const n of nodes) cols[n.step].push(n);
        for (const c of cols) c.sort((a, b) => (a.end ? 1 : 0) - (b.end ? 1 : 0) || b.visits - a.visits);
        const biggest = Math.max(1, ...cols.map((c) => c.reduce((a, n) => a + n.visits, 0)));
        const maxNodes = Math.max(1, ...cols.map((c) => c.length));
        const H = Math.max(minHeight, maxNodes * 34);
        const scale = (H - gap * (maxNodes + 1)) / biggest;
        const pos = {};
        const xFor = (i) => (steps === 1 ? 0 : (i / (steps - 1)) * (W - colW - 150));
        cols.forEach((c, i) => {
            let yy = gap;
            for (const n of c) {
                const h = Math.max(3, n.visits * scale);
                pos[n.id] = { x: xFor(i), y: yy, h, out: 0, in: 0, node: n };
                yy += h + gap;
            }
        });
        const bands = [...links].sort((a, b) => b.visits - a.visits).map((l) => {
            const s = pos[l.source];
            const t = pos[l.target];
            if (!s || !t) return null;
            const th = Math.max(1, l.visits * scale);
            const y0 = s.y + s.out + th / 2;
            const y1 = t.y + t.in + th / 2;
            s.out += th;
            t.in += th;
            const x0 = s.x + colW;
            const x1 = t.x;
            const mx = (x0 + x1) / 2;
            return { ...l, th, d: `M${x0},${y0}C${mx},${y0} ${mx},${y1} ${x1},${y1}`, end: t.node.end };
        }).filter(Boolean);
        return { W, H, colW, pos, bands };
    }, [nodes, links, minHeight]);
    if (!nodes.length) return <p className="py-6 text-center text-[12px] text-[#94A3B8]">No journeys in this period yet.</p>;
    const { W, H, colW, pos, bands } = layout;
    const lit = (b) => hover == null || b.source === hover || b.target === hover;
    return (
        <div className="overflow-x-auto" data-cms-sankey>
            <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full min-w-[620px]" role="img" aria-label="How visits move from page to page">
                {bands.map((b, i) => (
                    <path key={i} d={b.d} fill="none" strokeWidth={b.th} strokeOpacity={lit(b) ? 0.35 : 0.08}
                        stroke={b.end === "converted" ? "#16A34A" : b.end === "left" ? "#94A3B8" : SERIES[0]}>
                        <title>{`${pos[b.source].node.label} → ${pos[b.target].node.label}: ${fmt(b.visits)} visits`}</title>
                    </path>
                ))}
                {Object.values(pos).map(({ x, y, h, node }) => (
                    <g key={node.id} onMouseEnter={() => setHover(node.id)} onMouseLeave={() => setHover(null)}
                        onClick={() => !node.end && onPickNode?.(node)} style={{ cursor: !node.end && onPickNode ? "pointer" : "default" }}>
                        <rect x={x} y={y} width={colW} height={h} rx="2" fill={node.end === "converted" ? "#16A34A" : node.end === "left" ? "#94A3B8" : "#1E3A8A"} />
                        <text x={x + colW + 5} y={y + Math.min(h / 2, 14) + 4} fontSize="11" fill="#0F172A">
                            {truncate(node.label, 26)} <tspan fill="#64748B">{fmt(node.visits)}</tspan>
                        </text>
                        <title>{`${node.label}: ${fmt(node.visits)} visits`}</title>
                    </g>
                ))}
            </svg>
        </div>
    );
}

function truncate(s, n) {
    const t = String(s || "");
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
}

/** A small table shaded by share (funnel split by channel/device/…). */
export function HeatTable({ steps = [], rows = [] }) {
    if (!rows.length) return <p className="py-3 text-[12px] text-[#94A3B8]">Not enough visits to split yet.</p>;
    return (
        <div className="overflow-x-auto rounded-xl border border-[#E2E8F0]">
            <table className="w-full text-left text-[12px]">
                <thead className="bg-[#F8FAFC] text-[#64748B]">
                    <tr>
                        <th className="p-2">Group</th>
                        {steps.map((s, i) => <th key={i} className="p-2 text-right">{i + 1}. {truncate(s.label, 18)}</th>)}
                        <th className="p-2 text-right">Completed</th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map((r, i) => (
                        <tr key={i} className="border-t border-[#E2E8F0]">
                            <td className="p-2 font-semibold text-[#0F172A]">{r.label}</td>
                            {r.steps.map((n, k) => {
                                const share = r.steps[0] ? n / r.steps[0] : 0;
                                return <td key={k} className="p-2 text-right" style={{ background: `rgba(37,99,235,${(share * 0.28).toFixed(2)})` }}>{fmt(n)}</td>;
                            })}
                            <td className="p-2 text-right font-semibold">{pct(r.rate)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
