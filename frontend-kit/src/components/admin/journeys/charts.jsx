"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { num, pct } from "@/components/admin/panels";

/* =========================================
   Journeys charts (R36/R37): plain SVG drawn at the real pixel size of their
   box, so they fill a panel of any height and text stays crisp. Colours come
   from the site's theme (--cms-primary → --cms-accent), lines are monotone
   (never above or below the real values), every mark can be hovered or tapped.
========================================= */

export { duration, num, pct } from "@/components/admin/panels";

const C = { ink: "var(--cms-ink)", muted: "var(--cms-muted)", faint: "var(--cms-faint)", line: "var(--cms-line)", accent: "var(--cms-accent)", primary: "var(--cms-primary)" };
/** Categorical colours from the theme: accent and ink first, then mixes of them. */
export const SERIES = ["var(--cms-accent)", "var(--cms-primary)", "color-mix(in srgb, var(--cms-accent) 45%, white)", "#16A34A", "#F59E0B",
    "color-mix(in srgb, var(--cms-primary) 55%, white)", "#DB2777", "#7C3AED"];
const tone = (t) => `color-mix(in srgb, var(--cms-primary) ${Math.round((1 - t) * 100)}%, var(--cms-accent))`;
const compact = (n) => new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n || 0);
const dayLabel = (iso) => new Date(`${String(iso).slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const niceStep = (max, ticks = 4) => {
    const raw = Math.max(1, max) / ticks;
    const p = 10 ** Math.floor(Math.log10(raw));
    const f = raw / p;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
};
// Counts get whole-number ticks (never 0.3 of a visit) and a scale of at least 4.
const scaleTop = (max, whole = false) => {
    const m = whole ? Math.max(4, max) : max;
    const step = whole ? Math.max(1, niceStep(m)) : niceStep(m);
    return { top: Math.max(step, Math.ceil(Math.max(1, m) / step) * step), step };
};

/** Width and height of an element, kept up to date. */
export function useSize(fallback = { width: 600, height: 220 }) {
    const ref = useRef(null);
    const [size, setSize] = useState(fallback);
    useEffect(() => {
        const el = ref.current;
        if (!el) return undefined;
        const update = () => {
            const r = el.getBoundingClientRect();
            setSize({ width: Math.max(120, Math.floor(r.width)), height: Math.max(80, Math.floor(r.height)) });
        };
        update();
        const observer = new ResizeObserver(update);
        observer.observe(el);
        return () => observer.disconnect();
    }, []);
    return [ref, size];
}

/** Fritsch–Carlson monotone curve: smooth, but never above or below the real values. */
function monotone(pts) {
    if (pts.length < 3) return pts.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join("");
    const n = pts.length;
    const d = [];
    const m = [];
    for (let i = 0; i < n - 1; i++) d.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]));
    m.push(d[0]);
    for (let i = 1; i < n - 1; i++) m.push(d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2);
    m.push(d[n - 2]);
    for (let i = 0; i < n - 1; i++) {
        if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
        const a = m[i] / d[i];
        const b = m[i + 1] / d[i];
        const s = a * a + b * b;
        if (s > 9) { const t = 3 / Math.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]; }
    }
    let path = `M${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < n - 1; i++) {
        const h = (pts[i + 1][0] - pts[i][0]) / 3;
        path += `C${pts[i][0] + h},${pts[i][1] + m[i] * h} ${pts[i + 1][0] - h},${pts[i + 1][1] - m[i + 1] * h} ${pts[i + 1][0]},${pts[i + 1][1]}`;
    }
    return path;
}

export function Legend({ series }) {
    return (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[12.5px] text-[var(--cms-muted)]">
            {series.map((s) => (
                <span key={s.key} className="inline-flex items-center gap-1.5">
                    <i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} />{s.name}
                    <b className="[font-variant-numeric:tabular-nums] text-[var(--cms-ink)]">{s.total ?? num(s.data.reduce((a, b) => a + (b || 0), 0))}</b>
                    {s.axis === "right" ? <span className="text-[var(--cms-faint)]">(right scale)</span> : null}
                </span>
            ))}
        </div>
    );
}

function Tooltip({ x, y, width, children }) {
    const left = Math.min(Math.max(4, x - 80), width - 164);
    const below = y < 90;
    return (
        <div role="status" className="pointer-events-none absolute z-20 w-[160px] rounded-lg bg-[var(--cms-bar)] px-3 py-2 text-[12px] text-white shadow-[0_10px_24px_rgba(0,0,0,.25)]"
            style={{ left, top: below ? y + 14 : y - 12, transform: below ? undefined : "translateY(-100%)" }}>{children}</div>
    );
}

/**
 * Values over time. `series`: [{ key, name, data, color, axis: 'left'|'right', area }]. Hover for a day's numbers;
 * click to `onPick(index)`. Fills its box: give it a height, or a flex parent that has one.
 */
export function AreaTrend({ labels, series, onPick, picked = null, format = num, label = "Trend", className = "h-56" }) {
    const [ref, { width, height }] = useSize();
    const [hover, setHover] = useState(null);
    const right = series.some((s) => s.axis === "right");
    const pad = { l: 38, r: right ? 32 : 12, t: 14, b: 26 };
    const n = labels.length;
    const whole = (list) => list.every((v) => Number.isInteger(v || 0));
    const leftData = series.filter((s) => s.axis !== "right").flatMap((s) => s.data);
    const rightData = series.filter((s) => s.axis === "right").flatMap((s) => s.data);
    const left = scaleTop(Math.max(0, ...leftData), whole(leftData));
    const rs = scaleTop(Math.max(0, ...rightData), whole(rightData));
    const x = (i) => pad.l + (n < 2 ? (width - pad.l - pad.r) / 2 : (i / (n - 1)) * (width - pad.l - pad.r));
    const y = (v, axis) => pad.t + (1 - (v || 0) / (axis === "right" ? rs.top : left.top)) * (height - pad.t - pad.b);
    const ticks = Array.from({ length: Math.round(left.top / left.step) + 1 }, (_, i) => i * left.step);
    const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor((width - pad.l - pad.r) / 76))));
    const at = (e) => {
        const r = e.currentTarget.getBoundingClientRect();
        return Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left - pad.l) / Math.max(1, width - pad.l - pad.r)) * (n - 1))));
    };
    const show = hover ?? picked;
    const main = series[0];
    return (
        <div ref={ref} className={`cms-chart relative w-full min-w-0 ${className}`}>
            <svg width={width} height={height} role="img" aria-label={`${label}: ${series.map((s) => `${s.name} ${num(s.data.reduce((a, b) => a + (b || 0), 0))}`).join(", ")}`}
                className={`block touch-none ${onPick ? "cursor-pointer" : ""}`} onPointerMove={(e) => setHover(at(e))} onPointerLeave={() => setHover(null)} onClick={(e) => onPick?.(at(e))}>
                <defs>
                    {series.map((s) => (
                        <linearGradient key={s.key} id={`cms-g-${s.key}`} x1="0" x2="0" y1="0" y2="1">
                            <stop offset="0%" style={{ stopColor: s.color, stopOpacity: 0.22 }} />
                            <stop offset="100%" style={{ stopColor: s.color, stopOpacity: 0 }} />
                        </linearGradient>
                    ))}
                </defs>
                {ticks.map((t) => (
                    <g key={t}>
                        <line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} style={{ stroke: C.line }} />
                        <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" style={{ fill: C.faint }}>{compact(t)}</text>
                    </g>
                ))}
                {right ? [0, rs.top / 2, rs.top].map((t) => <text key={t} x={width - pad.r + 8} y={y(t, "right") + 4} fontSize="11" style={{ fill: C.faint }}>{compact(t)}</text>) : null}
                {labels.map((l, i) => ((i % every === 0 || i === n - 1) && (i === n - 1 || n - 1 - i >= every) ? (
                    <text key={l} x={x(i)} y={height - 7} textAnchor={n < 2 ? "middle" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize="11" style={{ fill: C.faint }}>{dayLabel(l)}</text>
                ) : null))}
                {series.map((s) => {
                    const pts = s.data.map((v, i) => [x(i), y(v, s.axis)]);
                    const path = monotone(pts);
                    return (
                        <g key={s.key}>
                            {s.area && n > 1 ? <path d={`${path}L${x(n - 1)},${y(0)}L${x(0)},${y(0)}Z`} fill={`url(#cms-g-${s.key})`} /> : null}
                            {n > 1 ? <path d={path} fill="none" style={{ stroke: s.color }} strokeWidth={s.axis === "right" ? 1.8 : 2.4} strokeLinejoin="round" strokeLinecap="round" />
                                : <circle cx={x(0)} cy={y(s.data[0], s.axis)} r="4" style={{ fill: s.color }} />}
                        </g>
                    );
                })}
                {picked !== null ? <line x1={x(picked)} x2={x(picked)} y1={pad.t} y2={height - pad.b} style={{ stroke: C.accent }} strokeWidth="1.5" /> : null}
                {show !== null ? (
                    <g>
                        <line x1={x(show)} x2={x(show)} y1={pad.t} y2={height - pad.b} style={{ stroke: C.faint }} strokeDasharray="3 3" />
                        {series.map((s) => <circle key={s.key} cx={x(show)} cy={y(s.data[show], s.axis)} r="5" style={{ fill: "var(--cms-surface)", stroke: s.color }} strokeWidth="2.5" />)}
                    </g>
                ) : null}
            </svg>
            {show !== null && main ? (
                <Tooltip x={x(show)} y={y(main.data[show], main.axis)} width={width}>
                    <div className="text-[13px] font-bold [font-variant-numeric:tabular-nums]">{format(main.data[show])} <span className="font-medium">{main.name.toLowerCase()}</span></div>
                    <div className="text-[11px] text-white/70">{dayLabel(labels[show])}</div>
                    {series.slice(1).map((s) => (
                        <div key={s.key} className="mt-0.5 flex justify-between gap-2 text-[11px]"><span className="inline-flex items-center gap-1"><i className="h-1.5 w-1.5 rounded-full" style={{ background: s.color }} />{s.name}</span><b>{format(s.data[show])}</b></div>
                    ))}
                    {onPick ? <div className="mt-1 text-[10px] text-white/60">Click to show only this day</div> : null}
                </Tooltip>
            ) : null}
        </div>
    );
}

/**
 * A funnel drawn as a cone: each band's width is its share of the first step (with a floor so it stays readable;
 * zero is an empty outline). `steps`: [{ key, label, value }]. Click a band to `onSelect(key)`.
 */
export function FunnelCone({ steps, selected, onSelect, className = "h-64" }) {
    // Always a funnel: one tapering silhouette cut into bands (the shape never depends on the numbers, so flat or
    // empty steps still read as a funnel); each band carries its count and its share of the first step.
    const [ref, { width, height }] = useSize();
    const first = Math.max(1, steps[0]?.value || 0);
    const n = Math.max(1, steps.length);
    const gap = 3;
    const bh = (height - gap * (n - 1)) / n;
    const narrow = Math.max(Math.min(width, 132), width * 0.34);
    const at = (y) => width - (width - narrow) * Math.pow(Math.min(1, Math.max(0, y / Math.max(1, height))), 0.9);
    const cx = width / 2;
    return (
        <div ref={ref} className={`cms-chart relative w-full min-w-0 ${className}`} data-cms-funnel-chart>
            <svg width={width} height={height} role="list" aria-label="Funnel" className="block">
                {steps.map((s, i) => {
                    const y0 = i * (bh + gap);
                    const y1 = y0 + bh;
                    const top = at(y0);
                    const bottom = at(y1);
                    const on = selected === s.key;
                    const dim = selected != null && !on;
                    const share = Math.round((s.value / first) * 1000) / 10;
                    const empty = !s.value;
                    const room = bottom - 16;
                    const stacked = bh >= 38;
                    const pick = () => onSelect?.(on ? null : s.key);
                    return (
                        <g key={s.key} role="listitem" tabIndex={0} aria-label={`${s.label}: ${num(s.value)}`} onClick={pick}
                            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } }} className="cursor-pointer outline-none">
                            <title>{`${s.label}: ${num(s.value)} (${pct(share)} of the first step)`}</title>
                            <path d={`M${cx - top / 2},${y0} L${cx + top / 2},${y0} L${cx + bottom / 2},${y1} L${cx - bottom / 2},${y1} Z`}
                                style={{ fill: empty ? "color-mix(in srgb, var(--cms-accent) 9%, var(--cms-surface))" : tone(i / Math.max(1, n - 1)),
                                    stroke: on ? "var(--cms-accent)" : "none", opacity: dim ? 0.4 : 1, transition: "opacity .2s" }} strokeWidth={on ? 3 : 0} />
                            {bh >= 16 ? (
                                <foreignObject x={cx - room / 2} y={y0} width={Math.max(0, room)} height={bh} style={{ pointerEvents: "none" }}>
                                    <div className={`flex h-full items-center justify-center text-center leading-none ${stacked ? "flex-col gap-1" : "gap-2"}`}
                                        style={{ color: empty ? "var(--cms-muted)" : "#fff", opacity: dim ? 0.65 : 1 }}>
                                        <b className="[font-variant-numeric:tabular-nums]" style={{ fontSize: Math.max(12, Math.min(19, bh * 0.4)) }}>{num(s.value)}</b>
                                        {room > 90 ? (
                                            <span className="min-w-0 truncate text-[11px] font-medium opacity-90">
                                                {s.label}{i ? <span className="opacity-80"> · {pct(share)}</span> : null}
                                            </span>
                                        ) : null}
                                    </div>
                                </foreignObject>
                            ) : null}
                        </g>
                    );
                })}
            </svg>
        </div>
    );
}

/** Share of a whole. `parts`: [{ key, label, value, color, icon }]. Click a slice or row to `onPick(key)`. */
export function Donut({ parts, center, sub, onPick, selected, className = "h-40" }) {
    const [ref, { width, height }] = useSize({ width: 300, height: 140 });
    const [hover, setHover] = useState(null);
    const total = parts.reduce((a, p) => a + (p.value || 0), 0);
    const R = 52;
    const CIRC = 2 * Math.PI * R;
    const lens = parts.map((p) => (total ? (p.value / total) * CIRC : 0));
    const slices = parts.map((p, i) => ({ ...p, len: lens[i], offset: lens.slice(0, i).reduce((a, b) => a + b, 0) }));
    const show = hover || selected;
    const shown = show && parts.find((p) => p.key === show);
    const ring = Math.round(Math.max(64, Math.min(150, height, width * 0.3)));
    if (!total) return <p className="m-0 py-6 text-center text-[13px] text-[var(--cms-muted)]">No visits in this period.</p>;
    return (
        <div ref={ref} className={`cms-chart flex min-w-0 items-center gap-4 ${className}`}>
            <svg viewBox="0 0 132 132" className="shrink-0" style={{ width: ring, height: ring }} role="img" aria-label={parts.map((p) => `${p.label} ${num(p.value)}`).join(", ")}>
                <circle cx="66" cy="66" r={R} fill="none" style={{ stroke: "var(--cms-subtle)" }} strokeWidth="15" />
                {slices.map((s) => (s.len > 0 ? (
                    <circle key={s.key} cx="66" cy="66" r={R} fill="none" style={{ stroke: s.color, opacity: show && show !== s.key ? 0.4 : 1, transition: "opacity .2s, stroke-width .2s" }}
                        strokeWidth={show === s.key ? 19 : 15} strokeDasharray={`${Math.max(0, s.len - (parts.length > 1 ? 1.5 : 0))} ${CIRC}`} strokeDashoffset={-s.offset}
                        transform="rotate(-90 66 66)" className={onPick ? "cursor-pointer" : ""} onPointerEnter={() => setHover(s.key)} onPointerLeave={() => setHover(null)}
                        onClick={() => onPick?.(selected === s.key ? null : s.key)}><title>{`${s.label}: ${num(s.value)}`}</title></circle>
                ) : null))}
                <text x="66" y={sub ? 66 : 73} textAnchor="middle" fontSize="24" fontWeight="800" style={{ fill: C.ink }}>{shown ? num(shown.value) : center ?? num(total)}</text>
                {sub ? <text x="66" y="84" textAnchor="middle" fontSize="11" style={{ fill: C.muted }}>{shown ? `${total ? Math.round((shown.value / total) * 100) : 0}%` : sub}</text> : null}
            </svg>
            <ul className="cms-scroll m-0 max-h-full min-w-0 flex-1 list-none overflow-y-auto p-0">
                {parts.map((p) => {
                    const on = selected === p.key;
                    const row = (
                        <>
                            <i className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: p.color }} />
                            {p.icon}
                            <span className="min-w-0 flex-1 truncate text-left">{p.label}</span>
                            <b className="[font-variant-numeric:tabular-nums] text-[var(--cms-ink)]">{num(p.value)}</b>
                            <span className="w-9 text-right text-[11.5px] [font-variant-numeric:tabular-nums] text-[var(--cms-muted)]">{total ? Math.round((p.value / total) * 100) : 0}%</span>
                        </>
                    );
                    return (
                        <li key={p.key}>
                            {onPick ? (
                                <button type="button" aria-pressed={on} onClick={() => onPick(on ? null : p.key)} onPointerEnter={() => setHover(p.key)} onPointerLeave={() => setHover(null)}
                                    className={`flex w-full items-center gap-2 rounded-md px-1.5 py-[3px] text-[13px] transition ${on ? "bg-[var(--cms-accent-soft)]" : "hover:bg-[var(--cms-subtle)]"}`}>{row}</button>
                            ) : <div className="flex items-center gap-2 px-1.5 py-[3px] text-[13px]">{row}</div>}
                        </li>
                    );
                })}
            </ul>
        </div>
    );
}

/** Six stages as dots (a visit's progress). */
export function StageTrack({ stage = 0, converted = false, labels = [] }) {
    return (
        <span className="inline-flex items-center gap-0.5" title={labels[stage] || ""} aria-label={`Got to: ${labels[stage] || stage}`}>
            {[0, 1, 2, 3, 4, 5].map((i) => (
                <span key={i} className="inline-block h-2 w-3 rounded-sm" style={{ background: i <= stage ? (converted ? "#16A34A" : "var(--cms-accent)") : "var(--cms-line)" }} />
            ))}
        </span>
    );
}

/**
 * Page-to-page flow. nodes: [{ id, step, label, visits, end? }], links: [{ source, target, visits }].
 * Columns are steps; band thickness is the number of visits. Fills its box.
 */
export function Sankey({ nodes = [], links = [], onPickNode, className = "h-[420px]" }) {
    const [ref, size] = useSize({ width: 860, height: 420 });
    const [hover, setHover] = useState(null);
    const layout = useMemo(() => {
        const steps = Math.max(1, ...nodes.map((n) => n.step + 1));
        const W = Math.max(560, size.width);
        const colW = 12;
        const gap = 10;
        const cols = Array.from({ length: steps }, () => []);
        for (const n of nodes) cols[n.step].push(n);
        for (const c of cols) c.sort((a, b) => (a.end ? 1 : 0) - (b.end ? 1 : 0) || b.visits - a.visits);
        const biggest = Math.max(1, ...cols.map((c) => c.reduce((a, n) => a + n.visits, 0)));
        const maxNodes = Math.max(1, ...cols.map((c) => c.length));
        const H = Math.max(size.height, maxNodes * 30);
        const scale = (H - gap * (maxNodes + 1)) / biggest;
        const pos = {};
        const xFor = (i) => (steps === 1 ? 0 : (i / (steps - 1)) * (W - colW - 170));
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
        // Characters that fit between one column and the next (about 6.6px each at 11.5px).
        const room = Math.max(10, Math.floor(((steps > 1 ? (W - colW - 170) / (steps - 1) : W) - colW - 48) / 6.6));
        return { W, H, colW, pos, bands, steps, room };
    }, [nodes, links, size.width, size.height]);
    if (!nodes.length) return <p className="py-6 text-center text-[13px] text-[var(--cms-muted)]">No journeys in this period yet.</p>;
    const { W, H, colW, pos, bands, steps, room } = layout;
    const lit = (b) => hover == null || b.source === hover || b.target === hover;
    return (
        <div ref={ref} className={`cms-chart cms-scroll min-w-0 overflow-auto ${className}`} data-cms-sankey>
            <svg width={W} height={H} role="img" aria-label="How visits move from page to page" className="block">
                {Array.from({ length: steps }, (_, i) => (
                    <text key={i} x={steps === 1 ? 0 : (i / (steps - 1)) * (W - colW - 170)} y={10} fontSize="10" fontWeight="700" letterSpacing=".08em" style={{ fill: C.faint }}>{i === 0 ? "START" : `STEP ${i + 1}`}</text>
                ))}
                <g transform="translate(0,14)">
                    {bands.map((b, i) => (
                        <path key={i} d={b.d} fill="none" strokeWidth={b.th}
                            style={{ stroke: b.end === "converted" ? "#16A34A" : b.end === "left" ? "var(--cms-faint)" : "var(--cms-accent)", strokeOpacity: lit(b) ? 0.32 : 0.07, transition: "stroke-opacity .15s" }}>
                            <title>{`${pos[b.source].node.label} → ${pos[b.target].node.label}: ${num(b.visits)} visits`}</title>
                        </path>
                    ))}
                    {Object.values(pos).map(({ x, y, h, node }) => (
                        <g key={node.id} onMouseEnter={() => setHover(node.id)} onMouseLeave={() => setHover(null)} onClick={() => !node.end && onPickNode?.(node)} style={{ cursor: !node.end && onPickNode ? "pointer" : "default" }}>
                            <rect x={x} y={y} width={colW} height={h} rx="3" style={{ fill: node.end === "converted" ? "#16A34A" : node.end === "left" ? "var(--cms-faint)" : "var(--cms-primary)" }} />
                            <text x={x + colW + 6} y={y + Math.min(h / 2, 14) + 4} fontSize="11.5" style={{ fill: C.ink, paintOrder: "stroke", stroke: "var(--cms-surface)", strokeWidth: 4, strokeLinejoin: "round" }}>
                                {node.label.length > room ? `${node.label.slice(0, room - 1)}…` : node.label} <tspan style={{ fill: C.muted }} fontWeight="700">{num(node.visits)}</tspan>
                            </text>
                            <title>{`${node.label}: ${num(node.visits)} visits`}</title>
                        </g>
                    ))}
                </g>
            </svg>
        </div>
    );
}

/** A funnel split by channel/device/… as a table shaded by share. */
export function HeatTable({ steps = [], rows = [], label = "Group" }) {
    if (!rows.length) return <p className="py-3 text-center text-[13px] text-[var(--cms-muted)]">Not enough visits to split yet.</p>;
    const tops = steps.map((_, k) => Math.max(0, ...rows.map((r) => (r.steps[0] ? r.steps[k] / r.steps[0] : 0))));
    return (
        <div className="cms-scroll min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse text-left text-[13px]" style={{ minWidth: 120 + steps.length * 96 }}>
                <thead className="sticky top-0 z-[1] bg-[var(--cms-surface)]">
                    <tr>
                        <th className="border-b border-[var(--cms-line)] px-2 py-2 text-[11.5px] font-semibold uppercase tracking-[0.04em] text-[var(--cms-muted)]">{label}</th>
                        {steps.map((s, i) => <th key={i} className="border-b border-[var(--cms-line)] px-2 py-2 text-right text-[11.5px] font-semibold uppercase tracking-[0.04em] text-[var(--cms-muted)]">{s.label.length > 16 ? `${s.label.slice(0, 15)}…` : s.label}</th>)}
                        <th className="border-b border-[var(--cms-line)] px-2 py-2 text-right text-[11.5px] font-semibold uppercase tracking-[0.04em] text-[var(--cms-muted)]">Completed</th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map((r, i) => (
                        <tr key={i} className="border-b border-[var(--cms-line)] last:border-0">
                            <td className="px-2 py-1.5 font-semibold text-[var(--cms-ink)]">{r.label}</td>
                            {r.steps.map((n, k) => {
                                const share = r.steps[0] ? n / r.steps[0] : 0;
                                return (
                                    <td key={k} className="px-1.5 py-1">
                                        <span className="block rounded-md px-2 py-1 text-right [font-variant-numeric:tabular-nums]" style={{ background: `color-mix(in srgb, var(--cms-accent) ${Math.round(6 + (tops[k] ? share / tops[k] : 0) * 44)}%, transparent)` }}>
                                            <b className="text-[13px] text-[var(--cms-ink)]">{num(n)}</b><span className="block text-[11px] text-[var(--cms-muted)]">{Math.round(share * 100)}%</span>
                                        </span>
                                    </td>
                                );
                            })}
                            <td className="px-2 py-1.5 text-right font-bold">{pct(r.rate)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
