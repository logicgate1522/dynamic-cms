"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { useAdmin } from "@/components/cms/AdminProvider";
import { Brand } from "@/components/admin/AdminShell";
import Icon from "@/components/admin/icons";
import { SITE_NAME } from "@/lib/brand";

function LoginForm() {
    const router = useRouter();
    const params = useSearchParams();
    const { signIn } = useAdmin();
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);

    async function onSubmit(event) {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            await signIn(email.trim(), password);
            // Back to the page the admin came from: editing happens on the site.
            const next = params.get("next");
            router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
        } catch (err) {
            setError(err.status === 429 ? "Too many attempts. Please wait a minute." : err.message);
            setBusy(false);
        }
    }

    const input = "h-12 w-full rounded-xl border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-4 text-[14px] text-[var(--cms-ink)] outline-none transition focus:border-[var(--cms-accent)] focus:ring-4 focus:ring-[var(--cms-accent)]/15";

    return (
        <div className="grid min-h-screen lg:grid-cols-[minmax(0,1.1fr)_minmax(420px,0.9fr)]" data-cms-login>
            {/* The site's own look (theme block: --cms-login-bg, --cms-login-ink, brand.js logos) — R37. */}
            <section className="relative flex flex-col justify-between overflow-hidden px-8 py-8 lg:px-14 lg:py-12" style={{ background: "var(--cms-login-bg)", color: "var(--cms-login-ink)" }}>
                <span aria-hidden="true" className="pointer-events-none absolute -right-40 top-1/3 h-[520px] w-[520px] rounded-full opacity-60 blur-3xl"
                    style={{ background: "radial-gradient(circle, color-mix(in srgb, var(--cms-accent) 55%, transparent), transparent 70%)" }} />
                <Brand dark className="relative" />
                <div className="relative hidden max-w-[520px] lg:block">
                    <p className="text-[12px] font-semibold uppercase tracking-[0.2em] opacity-70">Content &amp; growth</p>
                    <p className="mt-3 text-[40px] font-bold leading-[1.1] tracking-tight">Edit the site where you see it.</p>
                    <ul className="mt-8 space-y-3 text-[15px] opacity-90">
                        {["Click any text or picture on the site to change it", "Drafts stay private until you publish", "Enquiries, contacts and every visitor's journey in one place"].map((t, i) => (
                            <li key={i} className="flex items-start gap-3"><span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full" style={{ background: "color-mix(in srgb, var(--cms-accent) 30%, transparent)" }}><Icon name="check" size={14} /></span>{t}</li>
                        ))}
                    </ul>
                </div>
                <p className="relative hidden text-[12px] opacity-60 lg:block">{SITE_NAME} · staff only</p>
            </section>

            <div className="flex items-center justify-center bg-[var(--cms-canvas)] px-5 py-10">
                <form onSubmit={onSubmit} className="w-full max-w-[400px]">
                    <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[var(--cms-ink)]">Welcome back</h1>
                    <p className="mt-1.5 text-[14px] text-[var(--cms-muted)]">Sign in to manage {SITE_NAME}. Staff accounts only.</p>

                    <label className="mt-8 block text-[12.5px] font-semibold text-[var(--cms-text-2)]" htmlFor="email">Email or username</label>
                    <input id="email" type="text" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} className={`mt-1.5 ${input}`} />

                    <label className="mt-5 block text-[12.5px] font-semibold text-[var(--cms-text-2)]" htmlFor="password">Password</label>
                    <input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className={`mt-1.5 ${input}`} />

                    {error ? <p role="alert" className="mt-4 rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{error}</p> : null}

                    <button type="submit" disabled={busy} className="mt-7 flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[var(--cms-accent)] text-[15px] font-semibold text-white shadow-[0_10px_24px_color-mix(in_srgb,var(--cms-accent)_30%,transparent)] transition hover:brightness-110 disabled:opacity-60">
                        {busy ? "Signing in…" : <>Sign in <Icon name="arrowRight" size={17} /></>}
                    </button>
                    <a href="/" className="mt-6 inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--cms-muted)] hover:text-[var(--cms-ink)]">← Back to {SITE_NAME}</a>
                </form>
            </div>
        </div>
    );
}

export default function AdminLoginPage() {
    return (
        <Suspense>
            <LoginForm />
        </Suspense>
    );
}
