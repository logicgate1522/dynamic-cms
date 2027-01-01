"use client";

import { useState } from "react";

import Icon from "@/components/admin/icons";

/* =========================================
   The admin's panel system (R37): one look for the dashboard, Journeys and every
   data page, in the site's own theme (cms.css tokens: --cms-ink, --cms-accent,
   --cms-surface, --cms-line, --cms-font …).
   - Panels: surface, hairline border, soft shadow; the body is a flex column so a
     chart inside can fill it.
   - Fit (laptop and larger, ≥1280×640): a page wrapped in <FitPage> is exactly the
     window's height; its rows share the space and long lists scroll inside their
     panel. Phones and short windows: the page flows (cms.css, .cms-fit…).
========================================= */

export const FOCUS = "outline-none focus-visible:ring-2 focus-visible:ring-[var(--cms-accent)] focus-visible:ring-offset-1";
export const num = (n) => (n == null || Number.isNaN(Number(n)) ? "–" : Number(n).toLocaleString("en-GB"));
export const pct = (n) => (n == null ? "–" : `${Number(n).toLocaleString("en-GB", { maximumFractionDigits: 1 })}%`);
export function duration(s) {
    if (s == null) return "–";
    const v = Math.round(Number(s));
    if (v < 60) return `${v}s`;
    if (v < 3600) return `${Math.floor(v / 60)}m ${String(v % 60).padStart(2, "0")}s`;
    return `${Math.floor(v / 3600)}h ${Math.round((v % 3600) / 60)}m`;
}

/** A page that fits the window on a laptop: header, optional bar, then rows that share the height. */
export function FitPage({ header, bar, children, className = "" }) {
    return (
        <div className={`cms-fit flex min-w-0 flex-col gap-3 ${className}`}>
            {header}
            {bar}
            <div className="cms-fit-body relative min-w-0">{children}</div>
        </div>
    );
}

/** Rows of a fitted page: `rows` is the grid-template-rows used when the page fits the window. Use `max-content` for
 * rows that must never shrink (headline numbers) and `minmax(<readable px>, <n>fr)` for panels. */
export function FitRows({ rows, children, className = "", ...rest }) {
    return <div {...rest} className={`cms-fit-rows grid gap-3 ${className}`} style={{ "--rows": rows }}>{children}</div>;
}

/** Title with the accent bar, the tabs beside the filters, and the active filters as chips. */
export function AnalyticsHeader({ title, subtitle, tabs, tab, onTab, filters, chips = [], onReset, actions }) {
    return (
        <>
            <header className="flex shrink-0 flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 gap-3">
                    <span aria-hidden="true" className="w-1 shrink-0 rounded-full bg-[var(--cms-accent)]" />
                    <div className="min-w-0">
                        <h1 className="m-0 text-[26px] font-bold leading-tight tracking-tight text-[var(--cms-ink)] sm:text-[28px]">{title}</h1>
                        {subtitle ? <p className="cms-fit-hide m-0 mt-0.5 text-[13.5px] text-[var(--cms-muted)]">{subtitle}</p> : null}
                    </div>
                </div>
                {actions}
            </header>
            <div className="flex shrink-0 flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-[var(--cms-line)]">
                {tabs ? (
                    <nav className="-mb-px flex max-w-full gap-1 overflow-x-auto" role="tablist" aria-label={`${title} sections`}>
                        {tabs.map(([id, label, icon]) => (
                            <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => onTab(id)}
                                className={`${FOCUS} inline-flex h-11 shrink-0 items-center gap-1.5 whitespace-nowrap border-0 border-b-[2.5px] border-solid bg-transparent px-2 text-[14px] transition ${tab === id ? "border-[var(--cms-accent)] font-bold text-[var(--cms-ink)]" : "border-transparent font-medium text-[var(--cms-muted)] hover:text-[var(--cms-ink)]"}`}>
                                {icon ? <Icon name={icon} size={16} /> : null}{label}
                            </button>
                        ))}
                    </nav>
                ) : null}
                {filters ? <div className="flex flex-wrap items-center gap-2 pb-2" role="group" aria-label="Filters">{filters}</div> : null}
            </div>
            {chips.length ? (
                <div className="-mt-1 flex shrink-0 flex-wrap items-center gap-1.5 text-[12px]" aria-label="Active filters">
                    <span className="font-semibold text-[var(--cms-muted)]">Showing only</span>
                    {chips.map((c) => (
                        <button key={c.key} type="button" onClick={c.onRemove} aria-label={`Remove filter ${c.label}`}
                            className={`${FOCUS} inline-flex h-7 items-center gap-1 rounded-full border border-[color-mix(in_srgb,var(--cms-accent)_35%,transparent)] bg-[var(--cms-accent-soft)] px-2.5 font-semibold text-[var(--cms-accent-strong)] hover:border-[var(--cms-accent)]`}>
                            {c.label}<Icon name="x" size={12} />
                        </button>
                    ))}
                    {onReset ? <button type="button" onClick={onReset} className={`${FOCUS} h-7 rounded-full px-2 font-semibold text-[var(--cms-muted)] underline-offset-2 hover:text-[var(--cms-ink)] hover:underline`}>Reset all</button> : null}
                </div>
            ) : null}
        </>
    );
}

/** A pill select for a filter bar. `options`: [[value, label]]. Highlighted when not on its default. */
export function FilterSelect({ label, value, onChange, options, icon, width = "w-40", defaultValue = "" }) {
    const current = options.find(([v]) => String(v) === String(value))?.[1] ?? options[0]?.[1];
    const on = String(value) !== String(defaultValue);
    return (
        <label className={`relative inline-flex h-10 ${width} items-center gap-1.5 rounded-full border px-3 text-[13px] transition focus-within:ring-2 focus-within:ring-[var(--cms-accent)]/30 ${on ? "border-[var(--cms-accent)] bg-[var(--cms-accent-soft)] font-semibold text-[var(--cms-ink)]" : "border-[var(--cms-line-strong)] bg-[var(--cms-surface)] text-[var(--cms-text)] hover:border-[var(--cms-accent)]"}`}>
            {icon ? <Icon name={icon} size={16} className="text-[var(--cms-muted)]" /> : null}
            <span className="min-w-0 flex-1 truncate">{current}</span>
            <Icon name="chevron" size={16} className="text-[var(--cms-muted)]" />
            <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className="absolute inset-0 cursor-pointer opacity-0">
                {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
        </label>
    );
}

/** Change against the previous period as a pill: "↑ 12%", "↓ 3 pts", "No change". */
export function Delta({ now, before, unit = "percent", invert = false }) {
    if (before == null || now == null) return null;
    const diff = now - before;
    const flat = unit === "points" ? Math.abs(diff) < 0.05 : diff === 0;
    if (flat) return <span className="inline-flex h-6 items-center rounded-full bg-[var(--cms-subtle)] px-2 text-[11.5px] font-semibold text-[var(--cms-muted)]" title="Same as the period before">No change</span>;
    const text = unit === "points" ? `${Math.abs(Math.round(diff * 10) / 10)} pts` : unit === "count" ? `${diff > 0 ? "+" : "−"}${num(Math.abs(diff))}` : before ? `${Math.abs(Math.round((diff / before) * 100))}%` : "New";
    const good = invert ? diff < 0 : diff > 0;
    return (
        <span className={`inline-flex h-6 items-center gap-0.5 rounded-full px-2 text-[11.5px] font-semibold ${good ? "bg-[#ECFDF3] text-[#067647]" : "bg-[#FEF3F2] text-[#B42318]"}`} title={`Against the period before (${num(before)} then)`}>
            <Icon name={diff > 0 ? "arrowUp" : "arrowDown"} size={13} />{text}
        </span>
    );
}

/** The headline numbers in one strip. `items`: [{ key, icon, label, value, delta, hint, onClick, tone }]. */
export function KpiStrip({ items }) {
    return (
        <section aria-label="Headline numbers" style={{ "--n": items.length }}
            className="grid shrink-0 grid-cols-2 gap-px overflow-hidden rounded-[var(--cms-radius)] border border-[var(--cms-line)] bg-[var(--cms-line)] shadow-[var(--cms-shadow)] md:grid-cols-3 xl:grid-cols-[repeat(var(--n),minmax(0,1fr))]">
            {items.map((k, i) => {
                const wide = i === items.length - 1 && items.length % 2 ? "max-md:col-span-2" : "";
                const body = (
                    <span className="flex items-start gap-3">
                        {k.icon ? <span className="mt-0.5 hidden h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--cms-accent-soft)] text-[var(--cms-accent-strong)] sm:flex 2xl:h-10 2xl:w-10"><Icon name={k.icon} size={19} /></span> : null}
                        <span className="min-w-0">
                            <span className="block truncate text-[12.5px] font-semibold text-[var(--cms-text-2)]" title={k.label}>{k.label}</span>
                            <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                                <span className="text-[24px] font-bold leading-none tracking-tight [font-variant-numeric:tabular-nums]" style={{ color: k.tone || "var(--cms-ink)" }}>{k.value}</span>{k.delta}
                            </span>
                            {k.hint ? <span className="mt-1 block text-[11.5px] text-[var(--cms-muted)]">{k.hint}</span> : null}
                        </span>
                    </span>
                );
                return k.onClick ? (
                    <button key={k.key || k.label} type="button" onClick={k.onClick} className={`${FOCUS} ${wide} min-w-0 bg-[var(--cms-surface)] px-4 py-3.5 text-left transition hover:bg-[var(--cms-subtle)]`}>{body}</button>
                ) : (
                    <div key={k.key || k.label} className={`${wide} min-w-0 bg-[var(--cms-surface)] px-4 py-3.5`}>{body}</div>
                );
            })}
            {Array.from({ length: (3 - (items.length % 3)) % 3 }, (_, i) => <div key={`gap-${i}`} aria-hidden="true" className="hidden bg-[var(--cms-surface)] md:block xl:hidden" />)}
        </section>
    );
}

export function Note({ children }) {
    return (
        <span className="group relative inline-flex">
            <button type="button" className={`${FOCUS} inline-flex cursor-help rounded-full text-[var(--cms-faint)] hover:text-[var(--cms-muted)]`} aria-label={typeof children === "string" ? children : "About this"}><Icon name="info" size={15} /></button>
            <span role="tooltip" className="pointer-events-none absolute left-1/2 top-6 z-30 hidden w-64 -translate-x-1/2 rounded-lg bg-[var(--cms-bar)] px-3 py-2 text-[12px] font-normal leading-relaxed text-white shadow-lg group-focus-within:block group-hover:block">{children}</span>
        </span>
    );
}

export function TextLink({ onClick, href, children }) {
    const cls = `${FOCUS} inline-flex shrink-0 items-center gap-1 rounded text-[13px] font-semibold text-[var(--cms-accent-strong)] hover:text-[var(--cms-ink)]`;
    return href ? <a href={href} className={cls}>{children}<Icon name="arrowRight" size={14} /></a> : <button type="button" onClick={onClick} className={cls}>{children}<Icon name="arrowRight" size={14} /></button>;
}

/** A panel. `fold`: on phones it starts closed and opens from its title. */
export function Panel({ title, note, action, children, className = "", bodyClassName = "", fold = false, ...rest }) {
    const [open, setOpen] = useState(!fold);
    return (
        <section {...rest} className={`cms-panel relative flex min-w-0 flex-col overflow-hidden rounded-[var(--cms-radius)] border border-[var(--cms-line)] bg-[var(--cms-surface)] p-4 shadow-[var(--cms-shadow)] ${className}`}>
            {title || action ? (
                <div className="mb-2 flex shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
                    <h2 className="m-0 flex min-w-0 items-center gap-1.5 text-[15px] font-bold text-[var(--cms-ink)]">
                        {fold ? (
                            <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={`${FOCUS} inline-flex items-center gap-1.5 rounded text-left lg:cursor-default`}>
                                {title}<Icon name="chevron" size={16} className={`text-[var(--cms-faint)] transition lg:hidden ${open ? "rotate-180" : ""}`} />
                            </button>
                        ) : title}
                        {note ? <Note>{note}</Note> : null}
                    </h2>
                    {action ? <div className={`flex min-w-0 max-w-full flex-wrap items-center gap-2 ${open ? "" : "max-lg:hidden"}`}>{action}</div> : null}
                </div>
            ) : null}
            <div className={`flex min-h-0 flex-1 flex-col ${open ? "" : "max-lg:hidden"} ${bodyClassName}`}>{children}</div>
        </section>
    );
}

/** Switch what a panel shows. */
export function Segmented({ options, value, onChange, label }) {
    return (
        <div role="tablist" aria-label={label} className="inline-flex min-w-0 max-w-full gap-0.5 overflow-x-auto rounded-full bg-[var(--cms-subtle)] p-0.5 ring-1 ring-[var(--cms-line)]">
            {options.map(([k, l]) => (
                <button key={k} type="button" role="tab" aria-selected={value === k} onClick={() => onChange(k)}
                    className={`${FOCUS} h-7 shrink-0 whitespace-nowrap rounded-full px-3 text-[12px] transition ${value === k ? "bg-[var(--cms-accent)] font-bold text-white" : "font-medium text-[var(--cms-muted)] hover:text-[var(--cms-ink)]"}`}>{l}</button>
            ))}
        </div>
    );
}

/** A thin bar for a value against the largest in its list. */
export function Meter({ value, max, color = "var(--cms-accent)", className = "" }) {
    return (
        <span className={`block h-1.5 overflow-hidden rounded-full bg-[var(--cms-subtle)] ring-1 ring-inset ring-[var(--cms-line)] ${className}`}>
            <span className="block h-full rounded-full transition-[width] duration-500" style={{ width: `${max ? Math.max(value ? 2 : 0, (value / max) * 100) : 0}%`, background: color }} />
        </span>
    );
}

/** Ranked rows with a bar under each. `rows`: [{ key, label, icon, value, sub, color }]. */
export function RankList({ rows, onPick, selected, color, share = true, empty = "Nothing in this period.", className = "", format = num, compact = false }) {
    if (!rows.length) return <p className="m-0 py-4 text-center text-[13px] text-[var(--cms-muted)]">{empty}</p>;
    const max = Math.max(...rows.map((r) => r.value || 0));
    const total = rows.reduce((a, r) => a + (r.value || 0), 0);
    return (
        <ul className={`cms-scroll m-0 min-h-0 list-none space-y-0.5 overflow-y-auto p-0 ${className}`}>
            {rows.map((r) => {
                const on = selected === r.key;
                const body = (
                    <>
                        <span className="flex items-center gap-2 text-[13px]">
                            {r.icon ? <span className="shrink-0 text-[var(--cms-muted)]">{r.icon}</span> : null}
                            <span className="min-w-0 flex-1 truncate text-left text-[var(--cms-text)]" title={r.label}>{r.label}</span>
                            <b className="[font-variant-numeric:tabular-nums] text-[var(--cms-ink)]">{format(r.value)}</b>
                            {share ? <span className="w-10 text-right text-[11.5px] [font-variant-numeric:tabular-nums] text-[var(--cms-muted)]">{total ? Math.round((r.value / total) * 100) : 0}%</span> : null}
                        </span>
                        {r.sub ? <span className="block truncate text-left text-[11px] text-[var(--cms-muted)]">{r.sub}</span> : null}
                        <Meter className={compact ? "mt-0.5 !h-1" : "mt-1"} value={r.value} max={max} color={r.color || color} />
                    </>
                );
                return (
                    <li key={r.key}>
                        {onPick ? (
                            <button type="button" aria-pressed={on} onClick={() => onPick(on ? null : r.key)} className={`${FOCUS} block w-full rounded-lg px-2 ${compact ? "py-1" : "py-1.5"} transition ${on ? "bg-[var(--cms-accent-soft)]" : "hover:bg-[var(--cms-subtle)]"}`}>{body}</button>
                        ) : <div className="px-2 py-1.5">{body}</div>}
                    </li>
                );
            })}
        </ul>
    );
}

/** A table that scrolls inside its panel, with a sticky header. `columns`: [{ key, label, align, render(row) }]. */
export function DataTable({ columns, rows, rowKey = (r) => r.key ?? r.id, onRow, selected, empty = "Nothing here yet.", minWidth = 560, className = "", card }) {
    if (!rows.length) return <p className="m-0 py-6 text-center text-[13px] text-[var(--cms-muted)]">{empty}</p>;
    const cards = card ? (
        <ul className="m-0 list-none space-y-2 p-0 md:hidden">
            {rows.map((r) => (
                <li key={rowKey(r)}>
                    {onRow ? <button type="button" onClick={() => onRow(r)} className={`${FOCUS} block w-full rounded-xl border border-[var(--cms-line)] bg-[var(--cms-surface)] p-3 text-left text-[13px] hover:border-[var(--cms-accent)]`}>{card(r)}</button>
                        : <div className="rounded-xl border border-[var(--cms-line)] p-3 text-[13px]">{card(r)}</div>}
                </li>
            ))}
        </ul>
    ) : null;
    return (
        <>
            {cards}
            <div className={`cms-scroll min-h-0 flex-1 overflow-auto ${card ? "max-md:hidden" : ""} ${className}`}>
                <table className="w-full border-collapse text-left text-[13px]" style={{ minWidth }}>
                    <thead className="sticky top-0 z-[1] bg-[var(--cms-surface)]">
                        <tr>{columns.map((c) => <th key={c.key} scope="col" className={`whitespace-nowrap border-b border-[var(--cms-line)] px-2 py-2 text-[11.5px] font-semibold uppercase tracking-[0.04em] text-[var(--cms-muted)] ${c.align === "right" ? "text-right" : ""}`}>{c.label}</th>)}</tr>
                    </thead>
                    <tbody>
                        {rows.map((r) => {
                            const k = rowKey(r);
                            const on = selected !== undefined && selected === k;
                            return (
                                <tr key={k} onClick={onRow ? () => onRow(r) : undefined} tabIndex={onRow ? 0 : undefined} onKeyDown={onRow ? (e) => { if (e.key === "Enter") onRow(r); } : undefined}
                                    className={`border-b border-[var(--cms-line)] align-middle last:border-0 ${onRow ? `cursor-pointer ${FOCUS}` : ""} ${on ? "bg-[var(--cms-accent-soft)]" : onRow ? "hover:bg-[var(--cms-subtle)]" : ""}`}>
                                    {columns.map((c) => <td key={c.key} className={`px-2 py-2 ${c.align === "right" ? "text-right [font-variant-numeric:tabular-nums]" : ""} ${c.className || ""}`}>{c.render ? c.render(r) : r[c.key]}</td>)}
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>
        </>
    );
}

/** The dark "Key takeaways" panel (the site's dark surface). `items`: [{ icon, title, text, onClick }]. */
export function Takeaways({ items, title = "Key takeaways", className = "" }) {
    return (
        <section className={`cms-panel flex min-w-0 flex-col overflow-hidden rounded-[var(--cms-radius)] bg-[var(--cms-bar)] p-4 text-white shadow-[0_10px_28px_rgba(0,0,0,.18)] ${className}`} aria-label={title}>
            <h2 className="m-0 mb-2.5 flex shrink-0 items-center gap-2 text-[15px] font-bold"><Icon name="spark" size={18} className="text-[color-mix(in_srgb,var(--cms-accent)_55%,white)]" />{title}</h2>
            {items.length ? (
                <ul className="cms-scroll m-0 min-h-0 flex-1 list-none space-y-1 overflow-y-auto p-0">
                    {items.map((t, i) => {
                        const body = (
                            <>
                                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border text-[color-mix(in_srgb,var(--cms-accent)_55%,white)]" style={{ borderColor: "color-mix(in srgb, var(--cms-accent) 60%, transparent)" }}><Icon name={t.icon || "spark"} size={16} /></span>
                                <span className="min-w-0 text-left"><b className="block text-[13px] leading-snug">{t.title}</b>{t.text ? <span className="block text-[12px] leading-snug text-white/70">{t.text}</span> : null}</span>
                            </>
                        );
                        return (
                            <li key={i}>
                                {t.onClick ? <button type="button" onClick={t.onClick} className="flex w-full items-center gap-3 rounded-xl p-1.5 text-white outline-none transition hover:bg-white/5 focus-visible:ring-2 focus-visible:ring-[var(--cms-accent)]">{body}</button>
                                    : <div className="flex items-center gap-3 p-1.5">{body}</div>}
                            </li>
                        );
                    })}
                </ul>
            ) : <p className="m-0 text-[13px] text-white/70">Takeaways appear once there is enough data in this period.</p>}
        </section>
    );
}

export function LoadingPanels({ rows = 3 }) {
    return (
        <FitRows rows={`auto repeat(${rows}, minmax(0, 1fr))`}>
            <div className="h-24 animate-pulse rounded-[var(--cms-radius)] bg-[var(--cms-line)]/60 motion-reduce:animate-none" />
            {Array.from({ length: rows }, (_, i) => <div key={i} className="min-h-40 animate-pulse rounded-[var(--cms-radius)] bg-[var(--cms-line)]/40 motion-reduce:animate-none" />)}
        </FitRows>
    );
}

export function Problem({ children }) {
    return <p role="alert" className="m-0 rounded-xl bg-[#FEF3F2] px-4 py-3 text-[13px] font-semibold text-[#B42318]">{children}</p>;
}

export function EmptyState({ title, children, action, icon = "journeys", compact = false }) {
    // compact: inside a panel (fills what is left of it); otherwise a page-level empty state.
    return (
        <div className={`flex flex-col items-center justify-center rounded-[var(--cms-radius)] border border-dashed border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-4 text-center ${compact ? "min-h-0 flex-1 py-4" : "min-h-48 py-10"}`}>
            <span className={`${compact ? "mb-2 h-9 w-9" : "mb-3 h-12 w-12"} flex items-center justify-center rounded-2xl bg-[var(--cms-accent-soft)] text-[var(--cms-accent-strong)]`}><Icon name={icon} size={compact ? 18 : 22} /></span>
            <p className="m-0 text-[15px] font-semibold text-[var(--cms-ink)]">{title}</p>
            {children ? <p className="mx-auto mb-0 mt-1 max-w-md text-[13px] text-[var(--cms-muted)]">{children}</p> : null}
            {action ? <div className="mt-3">{action}</div> : null}
        </div>
    );
}

export function SmallButton({ onClick, children, primary = false, disabled }) {
    return (
        <button type="button" disabled={disabled} onClick={onClick}
            className={`${FOCUS} inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[12px] font-semibold transition disabled:opacity-40 ${primary ? "bg-[var(--cms-accent)] text-white hover:brightness-110" : "border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] text-[var(--cms-text)] hover:border-[var(--cms-accent)]"}`}>{children}</button>
    );
}
