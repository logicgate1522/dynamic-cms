"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAdmin } from "@/components/cms/AdminProvider";
import { Notice, PasteBox, PromptBox, currentSeoPath } from "@/components/cms/ai";
import Drawer, { buttonStyles } from "@/components/cms/Drawer";
import { apiRequest, mergeDefaults } from "@/lib/api";
import { containsKeyword, flattenText } from "@/lib/keywords";
import { PAGE_ASSIST_RULES, seoChecks } from "@/lib/seoChecks";

/* =========================================
   Whole-page AI assist.
   Every editable block on the page — useCms blocks AND
   CMS-page sections — goes into ONE prompt, built by the
   backend (ai/page-assist-prompt/) with a mechanical
   keyword pre-check. Opening the panel builds it; the
   coverage card is LIVE (recomputed from the blocks as
   they change, including right after Apply).
   The reply goes through ai/normalize/ (prose/fences
   stripped, lists can't silently shrink, URLs unwrapped)
   and fans out to each block's own draft.
========================================= */

export const SEO_SAVED_EVENT = "cms:seo-saved";

// The page's SEO row, refreshed whenever the SEO panel saves.
export function usePageSeo(path) {
    const { isAdmin } = useAdmin();
    const [seo, setSeo] = useState(null);
    useEffect(() => {
        if (!isAdmin) return undefined;
        let cancelled = false;
        const load = () =>
            apiRequest(`seo/${path}/`)
                .then((row) => !cancelled && setSeo(row || {}))
                .catch(() => !cancelled && setSeo({}));
        load();
        window.addEventListener(SEO_SAVED_EVENT, load);
        return () => {
            cancelled = true;
            window.removeEventListener(SEO_SAVED_EVENT, load);
        };
    }, [isAdmin, path]);
    return seo;
}

export function useKeywordCoverage(path) {
    const { editables } = useAdmin();
    const seo = usePageSeo(path);
    const keyword = String(seo?.keywords?.primary || "").trim();

    return useMemo(() => {
        // Hidden blocks aren't on the live page — they don't count.
        const blocks = Object.values(editables).filter((e) => !e.hidden);
        const rows = blocks.map((e) => ({
            id: e.name,
            label: e.label,
            excluded: Boolean(e.shared || e.excludeFromKeywordAudit),
            hasKeyword: keyword ? containsKeyword(flattenText(e.data).join(" \n "), keyword) : null,
        }));
        const counted = rows.filter((r) => !r.excluded);
        const withKeyword = counted.filter((r) => r.hasKeyword).length;
        return {
            seo,
            keyword,
            rows,
            withKeyword,
            total: counted.length,
            percent: keyword && counted.length ? Math.round((withKeyword / counted.length) * 100) : null,
        };
    }, [editables, keyword, seo]);
}

export default function PageAssist() {
    const { panel, closePanel } = useAdmin();
    if (panel?.type !== "assist") return null;
    return <PageAssistDrawer onClose={closePanel} />;
}

function PageAssistDrawer({ onClose }) {
    const pathname = usePathname();
    const { editables, openPanel, seoPath } = useAdmin();
    // The page's own SEO key wins over the URL: /en-my/app and /en-sg/app share one record (en-sg/app).
    const path = seoPath || currentSeoPath(pathname);
    const coverage = useKeywordCoverage(path);
    const [prompt, setPrompt] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState("");
    const [warnings, setWarnings] = useState("");
    // Hidden blocks are not on the live page: not audited, not rewritten. Shared blocks (navbar,
    // footer, site-wide banners) belong to many pages: never sent to the AI, never rewritten.
    const blocks = Object.values(editables).filter((e) => !e.hidden && !e.shared && !e.excludeFromKeywordAudit);
    const built = useRef(false);

    const rules = useMemo(() => {
        if (!coverage.seo) return [];
        const byId = Object.fromEntries(seoChecks(coverage.seo).map((c) => [c.id, c]));
        return PAGE_ASSIST_RULES.map((id) => byId[id]).filter(Boolean);
    }, [coverage.seo]);
    const failingRules = rules.filter((r) => !r.pass && !r.skip);

    const build = useCallback(async () => {
        if (!blocks.length) return;
        setBusy(true);
        setError("");
        try {
            const sections = Object.fromEntries(
                Object.values(editables).filter((e) => !e.hidden).map((e) => [e.name, { label: e.label, content: e.data, shared: Boolean(e.shared || e.excludeFromKeywordAudit) }])
            );
            const data = await apiRequest("ai/page-assist-prompt/", { method: "POST", body: { path, sections } });
            setPrompt(data.prompt);
        } catch (err) {
            setError(err.message);
        } finally {
            setBusy(false);
        }
    }, [blocks, path]);

    // Opening the panel IS the first step: build the prompt straight away.
    useEffect(() => {
        if (built.current || !blocks.length) return;
        built.current = true;
        build();
    }, [blocks.length, build]);

    async function apply(raw) {
        setError("");
        setResult("");
        setWarnings("");
        try {
            const current = Object.fromEntries(blocks.map((e) => [e.name, e.data]));
            const data = await apiRequest("ai/normalize/", { method: "POST", body: { kind: "page_assist", raw, current } });
            // Only this page's own blocks, even if a stale or malformed reply names shared ones.
            const allowed = new Set(blocks.map((e) => e.name));
            const applied = Object.entries(data.applied).filter(([name]) => allowed.has(name));
            applied.forEach(([name, content]) => {
                const entry = editables[name];
                entry?.replace(entry.defaults && Object.keys(entry.defaults).length ? mergeDefaults(entry.defaults, content) : content);
            });
            if (!applied.length) {
                if (data.unmatched.length) setError(`None of the ids in that reply match this page's sections (${data.unmatched.join(", ")}). Copy the prompt again — the ids must match exactly.`);
                else setResult("The AI found nothing to change.");
                return !data.unmatched.length;
            }
            setResult(
                `Applied to ${applied.length} section${applied.length === 1 ? "" : "s"} as drafts: ${applied.map(([n]) => editables[n]?.label || n).join(", ")}.\nReview them on the page, then Publish from the admin bar.` +
                    (data.unmatched.length ? `\nIgnored unknown ids: ${data.unmatched.join(", ")}.` : "")
            );
            setWarnings(data.warnings.join("\n"));
            // The panel dims and locks the page, so the drafts can't be seen behind it: close it once applied.
            if (!data.warnings.length) setTimeout(onClose, 2200);
            return true;
        } catch (err) {
            setError(err.message);
            return false;
        }
    }

    return (
        <Drawer open title="◆ Whole-page AI assist" subtitle={`${blocks.length} editable section${blocks.length === 1 ? "" : "s"} on /${path === "home" ? "" : path}`} onClose={onClose} width={560}>
            <div className="space-y-4" data-cms-panel="page-assist">
                <p className="text-[13px] leading-5 text-[var(--cms-text-2)]">
                    One prompt covers every editable section on this page. Paste the AI&apos;s reply back once and it fans out to each section&apos;s own draft automatically — no per-section copy/paste.
                </p>

                {!blocks.length ? (
                    <Notice tone="warning">This page has no editable sections yet.</Notice>
                ) : (
                    <CoverageCard coverage={coverage} rules={rules} failingRules={failingRules} onOpenSeo={seoPath ? () => openPanel("seo") : null} />
                )}

                <Notice tone="error">{error}</Notice>
                <Notice tone="success">{result}</Notice>
                {result.startsWith("Applied") ? <button type="button" className={buttonStyles.primary} onClick={onClose}>Close and review on the page</button> : null}
                <Notice tone="warning">{warnings ? `⚠ Blocked likely data loss:\n${warnings}` : ""}</Notice>

                {busy && !prompt ? <p className="text-[12px] text-[var(--cms-muted)]">Building the prompt…</p> : null}
                {prompt ? (
                    <div className="space-y-3">
                        <PromptBox prompt={prompt} rows={9} />
                        <PasteBox onApply={apply} applyLabel="Apply to every section (as drafts)" placeholder="Paste the AI's whole reply for the page here…" />
                        <button type="button" className={buttonStyles.link} onClick={build} disabled={busy}>
                            {busy ? "Rebuilding…" : "↻ Rebuild the prompt with the latest content"}
                        </button>
                    </div>
                ) : null}
            </div>
        </Drawer>
    );
}

function CoverageCard({ coverage, rules, failingRules, onOpenSeo }) {
    const { keyword, percent, withKeyword, total, rows } = coverage;
    const sharedRows = rows.filter((r) => r.excluded);
    const pageRows = rows.filter((r) => !r.excluded);
    return (
        <div className="space-y-3 rounded-2xl border border-[var(--cms-line)] bg-[var(--cms-subtle)] p-4" data-cms-coverage>
            <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-black uppercase tracking-[0.1em] text-[var(--cms-ink)]">Keyword coverage</span>
                {percent === null ? (
                    <span className="rounded-full bg-[var(--cms-line)] px-2.5 py-0.5 text-[12px] font-bold text-[var(--cms-text-2)]">No keyword set</span>
                ) : (
                    <span data-cms-coverage-percent={percent} className={`rounded-full px-2.5 py-0.5 text-[12px] font-black ${percentTone(percent)}`}>{percent}%</span>
                )}
            </div>
            <p className="text-[12px] leading-5 text-[var(--cms-text-2)]">
                {keyword
                    ? `“${keyword}” appears in ${withKeyword} of ${total} section${total === 1 ? "" : "s"} below.`
                    : "Set a primary keyword in this page's SEO (Ask AI → Find keywords can choose one) to see per-section coverage."}
            </p>
            {sharedRows.length ? (
                // Site-wide blocks (navbar, footer…) are edited on their own and never counted: one small
                // muted line, not chips, so they don't make this page's coverage look incomplete.
                <p data-cms-coverage-shared className="text-[11px] leading-4 text-[var(--cms-muted)]" title="Shared across pages: edited on their own, never sent to the AI and not counted here">
                    Site-wide, not counted: {sharedRows.map((r) => r.label).join(" · ")}
                </p>
            ) : null}
            <div className="flex flex-wrap gap-1.5">
                {pageRows.map((r) => (
                    <span
                        key={r.id}
                        data-cms-coverage-chip={r.hasKeyword ? "yes" : "no"}
                        title={r.hasKeyword ? `Contains “${keyword}”` : keyword ? `Does not contain “${keyword}”` : ""}
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.02em] ${
                            r.hasKeyword ? "border-[#86EFAC] bg-[#F0FDF4] text-[#15803D]" : "border-[var(--cms-line)] bg-[var(--cms-surface)] text-[var(--cms-muted)]"
                        }`}
                    >
                        {r.hasKeyword ? <span aria-hidden="true">✓</span> : null}
                        {r.label}
                    </span>
                ))}
            </div>

            {rules.length ? (
                <div className="space-y-1.5 border-t border-[var(--cms-line)] pt-3">
                    <span className="text-[12px] font-black uppercase tracking-[0.1em] text-[var(--cms-ink)]">Other SEO rules</span>
                    <ul className="space-y-1">
                        {rules.map((rule) => (
                            <li key={rule.id} data-cms-rule={rule.id} data-pass={rule.skip ? "skip" : String(rule.pass)} className={`flex items-start gap-2 text-[13px] leading-5 ${rule.skip ? "text-[var(--cms-muted)]" : rule.pass ? "text-[#15803D]" : "text-[#B45309]"}`}>
                                <span aria-hidden="true" className="w-3 shrink-0">{rule.skip ? "—" : rule.pass ? "✓" : "✕"}</span>
                                {rule.label}
                            </li>
                        ))}
                    </ul>
                    {failingRules.length ? (
                        <div className="space-y-2 pt-1">
                            <p className="text-[11px] leading-4 text-[var(--cms-muted)]">These are SEO fields (title, description, keyword, schema), not page copy — pasting section JSON can&apos;t fix them. Fix them in the SEO panel.</p>
                            {onOpenSeo ? <button type="button" onClick={onOpenSeo} className={`${buttonStyles.secondary} w-full`}>Open SEO panel</button> : null}
                        </div>
                    ) : null}
                </div>
            ) : null}
        </div>
    );
}

function percentTone(percent) {
    return percent >= 60 ? "bg-[#DCFCE7] text-[#15803D]" : percent > 0 ? "bg-[#FEF3C7] text-[#92400E]" : "bg-[#FEE2E2] text-[#991B1B]";
}

export function CoverageBadge({ percent }) {
    if (percent === null || percent === undefined) {
        return <span className="rounded-full bg-[var(--cms-surface)]/15 px-2 py-0.5 text-[11px] font-bold text-white/80">no keyword</span>;
    }
    return <span data-cms-badge-percent={percent} className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${percentTone(percent)}`}>{percent}% kw</span>;
}
