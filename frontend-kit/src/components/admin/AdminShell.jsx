"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAdmin } from "@/components/cms/AdminProvider";
import Icon from "@/components/admin/icons";
import { SITE_LOGO, SITE_LOGO_ON_DARK, SITE_NAME } from "@/lib/brand";

const NAV = [
    { group: "Site", items: [
        { href: "/admin", label: "Overview", icon: "overview" },
        { href: "/admin/pages", label: "Pages & builder", icon: "pages" },
        { href: "/admin/blog", label: "Blog posts", icon: "blog" },
        { href: "/admin/images", label: "Images", icon: "images" },
    ] },
    { group: "People", items: [
        { href: "/admin/submissions", label: "Form submissions", icon: "inbox" },
        { href: "/admin/contacts", label: "Contacts", icon: "contacts" },
    ] },
    { group: "Growth", items: [
        { href: "/admin/journeys", label: "Journeys", icon: "journeys" },
        { href: "/admin/tracking", label: "Tracking", icon: "tracking" },
        { href: "/admin/seo", label: "SEO audit", icon: "seo" },
        { href: "/admin/sitemap", label: "Sitemap", icon: "sitemap" },
        { href: "/admin/redirects", label: "Redirects", icon: "redirects" },
    ] },
    { group: "Setup", items: [{ href: "/admin/settings", label: "Site settings", icon: "settings" }] },
];
const ALL = NAV.flatMap((g) => g.items);
// Pages that use the whole width and, on a laptop or larger, exactly the window's height (R37).
/** The site's logo (or its name) — on the dark sidebar, the dark variant. */
export function Brand({ dark = false, className = "" }) {
    const logo = dark ? SITE_LOGO_ON_DARK || SITE_LOGO : SITE_LOGO;
    // eslint-disable-next-line @next/next/no-img-element
    return logo ? <img src={logo} alt={SITE_NAME} className={`block h-16 w-auto max-w-[200px] object-contain object-left ${className}`} /> : <span className={`block text-[18px] font-bold leading-tight ${className}`}>{SITE_NAME}</span>;
}

export default function AdminShell({ children }) {
    // Sites served with trailingSlash: true report "/admin/login/": compare without it.
    const pathname = (usePathname() || "/").replace(/(.)\/+$/, "$1");
    const router = useRouter();
    const { signOut, isAdmin, checked } = useAdmin();
    const isLogin = pathname === "/admin/login";
    const ready = isLogin || (checked && isAdmin);

    // The server decides who is an admin (GET auth/session/).
    useEffect(() => {
        if (!isLogin && checked && !isAdmin) router.replace(`/admin/login?next=${encodeURIComponent(pathname)}`);
    }, [isLogin, checked, isAdmin, pathname, router]);

    if (isLogin) return <div className="cms-admin min-h-screen" style={{ background: "var(--cms-login-bg)" }}>{children}</div>;
    if (!ready) return <div className="cms-admin min-h-screen bg-[var(--cms-canvas)]" />;
    const active = (href) => (href === "/admin" ? pathname === "/admin" : pathname.startsWith(href));

    return (
        <div className="cms-ui cms-admin flex min-h-screen bg-[var(--cms-canvas)] text-[var(--cms-text)]" data-cms-admin-shell>
            <aside className="sticky top-0 hidden h-screen w-[232px] shrink-0 flex-col bg-[var(--cms-bar)] text-white lg:flex">
                <Link href="/" className="block shrink-0 px-5 pb-3 pt-5 [@media(max-height:760px)]:pt-3" title="View the site">
                    <Brand dark />
                    <span className="mt-2 block text-[10px] font-semibold uppercase tracking-[0.22em] text-white/45">Content &amp; growth</span>
                </Link>
                <nav className="min-h-0 flex-1 space-y-3 overflow-y-auto px-3 pb-3 [@media(max-height:760px)]:space-y-2" aria-label="CMS">
                    {NAV.map((g) => (
                        <div key={g.group}>
                            <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-white/40">{g.group}</p>
                            {g.items.map((item) => (
                                <Link key={item.href} href={item.href} aria-current={active(item.href) ? "page" : undefined}
                                    className={`relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition [@media(max-height:760px)]:py-1.5 ${active(item.href) ? "bg-white/10 text-white" : "text-white/65 hover:bg-white/5 hover:text-white"}`}>
                                    {active(item.href) ? <span aria-hidden="true" className="absolute inset-y-1.5 left-0 w-[3px] rounded-full bg-[var(--cms-accent)]" /> : null}
                                    <Icon name={item.icon} size={17} className={active(item.href) ? "text-white" : "text-white/50"} />
                                    {item.label}
                                </Link>
                            ))}
                        </div>
                    ))}
                </nav>
                <div className="shrink-0 space-y-0.5 border-t border-white/10 p-3 [@media(max-height:760px)]:p-2">
                    <Link href="/" className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] text-white/65 hover:bg-white/5 hover:text-white"><Icon name="external" size={16} />View site</Link>
                    <button
                        type="button"
                        onClick={async () => {
                            await signOut();
                            router.replace("/admin/login");
                        }}
                        className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] text-white/65 hover:bg-white/5 hover:text-white"
                    >
                        <Icon name="logout" size={16} />Sign out
                    </button>
                </div>
            </aside>

            <div className="min-w-0 flex-1">
                <div className="sticky top-0 z-20 flex items-center gap-3 overflow-x-auto bg-[var(--cms-bar)] px-3 py-2 lg:hidden">
                    <Link href="/" className="shrink-0 pr-1"><Brand dark className="!h-7 !text-[15px] text-white" /></Link>
                    {ALL.map((item) => (
                        <Link key={item.href} href={item.href} className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 py-1.5 text-[12px] ${active(item.href) ? "bg-white/15 text-white" : "text-white/70"}`}>
                            <Icon name={item.icon} size={14} />{item.label}
                        </Link>
                    ))}
                </div>
                {/* Every page uses the window: a small even gutter, never a centred column with empty sides (R37). */}
                <main className="cms-admin-wide w-full max-w-[1920px] px-4 py-4 sm:px-5 lg:px-6">{children}</main>
            </div>
        </div>
    );
}

export function PageTitle({ title, description, actions, eyebrow, className = "mb-4" }) {
    return (
        <div className={`${className} flex shrink-0 flex-wrap items-end justify-between gap-3`}>
            <div className="flex min-w-0 gap-3">
                <span aria-hidden="true" className="w-1 shrink-0 rounded-full bg-[var(--cms-accent)]" />
                <div className="min-w-0">
                    {eyebrow ? <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--cms-accent-strong)]">{eyebrow}</p> : null}
                    <h1 className="text-[24px] font-bold leading-tight tracking-tight text-[var(--cms-ink)] sm:text-[26px]">{title}</h1>
                    {description ? <p className="mt-0.5 max-w-[760px] text-[13px] leading-snug text-[var(--cms-muted)]">{description}</p> : null}
                </div>
            </div>
            {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
        </div>
    );
}

export function Card({ children, className = "", ...rest }) {
    return <div {...rest} className={`rounded-[var(--cms-radius)] border border-[var(--cms-line)] bg-[var(--cms-surface)] p-4 shadow-[var(--cms-shadow)] ${className}`}>{children}</div>;
}

export function Notice({ error, success }) {
    if (error) return <p className="mb-4 rounded-lg bg-[#FEF3F2] px-3 py-2 text-[13px] text-[#B42318]">{error}</p>;
    if (success) return <p className="mb-4 rounded-lg bg-[#ECFDF3] px-3 py-2 text-[13px] text-[#067647]">{success}</p>;
    return null;
}

export function StatusBadge({ status }) {
    const published = status === "published";
    return (
        <span className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${published ? "bg-[#ECFDF3] text-[#067647]" : "bg-[#FFFAEB] text-[#B54708]"}`}>
            {status}
        </span>
    );
}
