"use client";

import Link from "next/link";

import { Card, Notice, PageTitle } from "@/components/admin/AdminShell";
import InternalLinks from "@/components/admin/InternalLinks";
import { KpiStrip } from "@/components/admin/panels";
import { useApi } from "@/components/admin/useApi";
import { buttonStyles } from "@/components/cms/Drawer";

function tone(score) {
    if (score >= 80) return "bg-[#ECFDF3] text-[#067647]";
    if (score >= 50) return "bg-[#FFFAEB] text-[#B54708]";
    return "bg-[#FEF3F2] text-[#B42318]";
}

const publicPath = (path) => (path === "home" ? "/" : `/${path}`);

export default function SeoAuditPage() {
    const { data, error, loading, reload } = useApi("seo/analyze/");
    const pages = data?.pages || [];

    return (
        <div className="cms-page">
            <PageTitle
                title="SEO audit"
                description="Every page with saved SEO settings, worst first. Open a page and use SEO in the CMS bar to fix issues and re-run its audit against the live page."
                actions={<button type="button" className={buttonStyles.secondary} onClick={reload} disabled={loading}>{loading ? "Running…" : "Re-run"}</button>}
            />
            <Notice error={error} />

            {data ? (
                <div className="mb-3">
                    <KpiStrip items={[
                        { icon: "seo", label: "Average score", value: data.average_score, hint: `${pages.length} page${pages.length === 1 ? "" : "s"} audited` },
                        ...["A", "B", "C", "D", "F"].map((g) => ({ label: `Grade ${g}`, value: data.count_by_grade?.[g] || 0, tone: g === "A" || g === "B" ? undefined : (data.count_by_grade?.[g] ? "#B42318" : undefined), hint: g === "A" ? "90 and over" : g === "B" ? "80–89" : g === "C" ? "70–79" : g === "D" ? "60–69" : "below 60" })),
                    ]} />
                </div>
            ) : null}

            <div className="cms-split grid gap-3 xl:grid-cols-[minmax(0,1.6fr)_minmax(340px,1fr)]">
            <Card className="overflow-x-auto p-0">
                <table className="w-full min-w-[560px] text-left text-[13px]">
                    <thead className="border-b border-[var(--cms-line)] bg-[var(--cms-subtle)] text-[11px] uppercase tracking-[0.08em] text-[var(--cms-muted)]">
                        <tr>
                            <th scope="col" className="px-4 py-3">Page</th>
                            <th scope="col" className="px-2 py-3">Overall</th>
                            <th scope="col" className="px-2 py-3" title="Technical">Tech.</th>
                            <th scope="col" className="px-2 py-3">Content</th>
                            <th scope="col" className="px-2 py-3" title="Metadata">Meta</th>
                            <th scope="col" className="px-2 py-3">Schema</th>
                            <th scope="col" className="px-2 py-3">Issues</th>
                        </tr>
                    </thead>
                    <tbody>
                        {!data && loading ? <tr><td colSpan={7} className="px-5 py-6 text-[var(--cms-muted)]">Running audit…</td></tr> : null}
                        {data && pages.length === 0 ? (
                            <tr><td colSpan={7} className="px-5 py-6 text-[var(--cms-muted)]">No pages have SEO settings yet. Run <code>npm run cms:seed</code> or save SEO on any page.</td></tr>
                        ) : null}
                        {pages.map((p) => (
                            <tr key={p.path} className="border-b border-[var(--cms-canvas)] last:border-0">
                                <td className="max-w-[260px] px-4 py-2.5"><Link href={publicPath(p.path)} target="_blank" title={publicPath(p.path)} className="block truncate font-semibold text-[var(--cms-accent)] hover:underline">{publicPath(p.path)}</Link></td>
                                {["overall", "technical_score", "content_score", "metadata_score", "schema_score"].map((k) => (
                                    <td key={k} className="px-2 py-2.5"><span className={`rounded-md px-2 py-0.5 font-semibold ${tone(p[k])}`}>{p[k]}</span></td>
                                ))}
                                <td className="px-2 py-2.5">{p.issue_count}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </Card>

            <div className="min-w-0"><InternalLinks /></div>
            </div>
        </div>
    );
}
