"use client";

import { useEffect, useState } from "react";

import { Card, Notice, PageTitle } from "@/components/admin/AdminShell";
import PasteCode from "@/components/admin/tracking/PasteCode";
import SetupCard from "@/components/admin/SetupCard";
import GtmGuide from "@/components/admin/tracking/GtmGuide";
import { useApi } from "@/components/admin/useApi";
import { buttonStyles } from "@/components/cms/Drawer";
import { ObjectFields } from "@/components/cms/FieldEditor";
import { apiRequest, mergeDefaults } from "@/lib/api";
import { sendFormEmail } from "@/lib/forms";
import { parseTrackingCode } from "@/lib/trackingSnippet";
import { SITE_NAME } from "@/lib/brand";

// Canonical SiteSettings.data shape (FRONTEND_INTEGRATION_PROMPT.md §13.6).
const TEMPLATE = {
    organization: { name: "", legalName: "", logo: "", logoAlt: "", foundingDate: "", description: "", sameAs: [""] },
    contact: { email: "", phone: "", whatsapp: "", location: "", contactType: "customer service", availableLanguages: ["English"] },
    locations: [
        {
            name: "",
            streetAddress: "",
            addressLocality: "",
            addressRegion: "",
            postalCode: "",
            addressCountry: "",
            telephone: "",
            priceRange: "",
            openingHours: [{ days: ["Monday"], opens: "09:00", closes: "17:30" }],
        },
    ],
    seoDefaults: {
        siteUrl: "",
        titleTemplate: `%s | ${SITE_NAME}`,
        defaultTitle: "",
        defaultDescription: "",
        defaultOgImage: "",
        defaultOgImageAlt: "",
        twitterHandle: "",
        twitterCard: "summary_large_image",
        robots: { index: true, follow: true },
        themeColor: "",
        locale: "en_US",
        searchUrl: "",
    },
    schema: { organizationType: "Organization", enabled: true },
    ai: { brandVoice: "", audience: "", location: "" },
    robotsTxt: { disallow: ["/api/"], allow: [""] },
};

const HINTS = {
    "contact.whatsapp": { label: "WhatsApp number (digits, with country code)", help: "Only if you publish one — the WhatsApp links appear only when it is set." },
    "contact.location": { label: "Where you are based (shown to visitors)" },
    "ai.brandVoice": { label: "Brand voice", type: "textarea", help: "How writing should sound, e.g. warm, plain-spoken, never hype." },
    "ai.audience": { label: "Who you serve", type: "textarea", help: "Your customers and what they need." },
    "ai.location": { label: "Where you work", help: "Areas or countries you serve." },
    "organization.logo": { type: "image", category: "brand" },
    "organization.sameAs": { label: "Social profile URLs" },
    "organization.description": { type: "textarea" },
    "seoDefaults.siteUrl": { label: "Public site URL", help: "e.g. https://www.yourdomain.co.uk — used for canonical URLs and the sitemap." },
    "seoDefaults.titleTemplate": { help: "%s is replaced by each page's title." },
    "seoDefaults.defaultDescription": { type: "textarea" },
    "seoDefaults.defaultOgImage": { label: "Default social share image (1200×630)", type: "image", category: "seo" },
    "seoDefaults.twitterCard": { type: "select", options: ["summary_large_image", "summary"] },
    "seoDefaults.robots.index": { label: "Allow search engines to index the site (turn off on staging)" },
    "seoDefaults.searchUrl": { help: "Optional. e.g. https://site/search?q={query}" },
    "seoDefaults.locale": { help: "Language_REGION, e.g. en_GB or en_US." },
    "schema.organizationType": { help: "The schema.org type that best fits the business (LocalBusiness subtypes only with a real address)." },
    "schema.organizationType": { type: "select", options: ["Organization", "LocalBusiness", "ProfessionalService", "AccountingService", "LegalService", "FinancialService", "HomeAndConstructionBusiness", "Store", "Restaurant", "MedicalBusiness"] },
    "locations[].openingHours[].days": { label: "Days" },
};

// Shown in their own cards at the top (not in the generic form below).
const VERIFICATION_DEFAULTS = { google: "", bing: "", yandex: "", pinterest: "", facebookDomain: "" };
const VERIFICATION_FIELDS = [
    ["google", "Google Search Console", "google-site-verification", "Search Console → Add property → URL prefix → HTML tag."],
    ["bing", "Bing Webmaster Tools", "msvalidate.01", "Or skip this: Bing can import your site from Search Console."],
    ["yandex", "Yandex Webmaster", "yandex-verification", ""],
    ["pinterest", "Pinterest", "p:domain_verify", ""],
    ["facebookDomain", "Meta (Facebook) domain", "facebook-domain-verification", "Business settings → Brand safety → Domains → Meta-tag."],
];
// Owners paste the whole <meta> tag; keep only its content="…" code.
const verificationCode = (text) => (String(text).match(/content\s*=\s*["']([^"']+)["']/i)?.[1] ?? text).trim();

const APP_LINKS_DEFAULTS = { ios: { enabled: true, url: "" }, android: { enabled: true, url: "" } };
const FORMS_DEFAULTS = { notifyEmail: "", subjectPrefix: "New website enquiry" };
const ANALYTICS_DEFAULTS = {
    gtmId: "", ga4Id: "", googleAdsId: "", googleAdsLeadLabel: "", metaPixelId: "", tiktokPixelId: "",
    linkedinPartnerId: "", linkedinLeadConversionId: "", clarityId: "", hotjarId: "",
    dataLayer: [], consentDefault: "", excludeAdmins: true,
    events: { pageView: true, lead: true, contactClicks: true },
    customHead: [], customBodyStart: [], customBodyEnd: [],
};
const TRACKING_FIELDS = [
    ["gtmId", "Google Tag Manager container", "GTM-ABC1234", /^GTM-[A-Z0-9]{4,12}$/, "Recommended: manage every other tag inside GTM, using the data layer events below."],
    ["ga4Id", "Google Analytics 4 measurement ID", "G-ABC123XYZ", /^G-[A-Z0-9]{4,16}$/, "Only if you don't load GA4 through GTM."],
    ["googleAdsId", "Google Ads tag ID", "AW-123456789", /^AW-\d{6,14}$/, ""],
    ["googleAdsLeadLabel", "Google Ads lead conversion label", "AbC-D_efG-h12", /^[A-Za-z0-9_-]{4,40}$/, "Fires on every stored form submission."],
    ["metaPixelId", "Meta (Facebook) Pixel ID", "123456789012345", /^\d{10,20}$/, "Sends PageView, Lead and Contact."],
    ["tiktokPixelId", "TikTok Pixel ID", "C4ABCDEFGH1234567890", /^[A-Z0-9]{15,30}$/, ""],
    ["linkedinPartnerId", "LinkedIn Insight partner ID", "1234567", /^\d{4,12}$/, ""],
    ["linkedinLeadConversionId", "LinkedIn lead conversion ID", "12345678", /^\d{4,12}$/, ""],
    ["clarityId", "Microsoft Clarity project ID", "abcd1234ef", /^[a-z0-9]{8,16}$/, ""],
    ["hotjarId", "Hotjar site ID", "1234567", /^\d{5,12}$/, ""],
];

function clean(value) {
    if (Array.isArray(value)) {
        return value.map(clean).filter((v) => v !== "" && v !== null && !(typeof v === "object" && !Array.isArray(v) && Object.values(v).every((x) => x === "" || (Array.isArray(x) && !x.length))));
    }
    if (value && typeof value === "object") {
        return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, clean(v)]));
    }
    return value;
}

const TABS = [
    ["business", "Your business"],
    ["search", "Search & sharing"],
    ["leads", "Enquiries"],
    ["tracking", "Tracking"],
    ["advanced", "Advanced"],
];
// Setup groups (api/settings_setup.py) -> the tab that holds their fields.
const GROUP_TAB = { business: "business", voice: "business", search: "search", leads: "leads", tracking: "tracking" };
const TAB_KEYS = {
    business: ["organization", "contact", "ai"],
    search: ["seoDefaults", "schema"],
    advanced: ["robotsTxt", "locations"],
};
const pick = (source, keys) => Object.fromEntries(keys.filter((k) => k in source).map((k) => [k, source[k]]));
// The voice fields are everyday settings; page kinds and house rules are edited by whoever tunes the AI.
const VOICE_KEYS = ["brandVoice", "audience", "location"];
const forTab = (draft, tab) => {
    const value = pick(draft, TAB_KEYS[tab]);
    if (value.ai) value.ai = pick(draft.ai, VOICE_KEYS);
    return value;
};
const fromTab = (draft, next) => ({ ...draft, ...next, ...(next.ai ? { ai: { ...draft.ai, ...next.ai } } : {}) });

export default function SettingsPage() {
    const { data, error: loadError, setData, reload } = useApi("settings/site/");
    const [draft, setDraft] = useState(null);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [tab, setTab] = useState("business");
    const [setupKey, setSetupKey] = useState(0);

    useEffect(() => {
        if (data) {
            setDraft({
                ...mergeDefaults(TEMPLATE, data),
                forms: { ...FORMS_DEFAULTS, ...(data.forms || {}) },
                appLinks: { ios: { ...APP_LINKS_DEFAULTS.ios, ...(data.appLinks?.ios || {}) }, android: { ...APP_LINKS_DEFAULTS.android, ...(data.appLinks?.android || {}) } },
                verification: { ...VERIFICATION_DEFAULTS, ...(data.verification || {}) },
                analytics: { ...ANALYTICS_DEFAULTS, ...(data.analytics || {}), events: { ...ANALYTICS_DEFAULTS.events, ...(data.analytics?.events || {}) } },
            });
        }
    }, [data]);

    async function save() {
        setSaving(true);
        setError("");
        setSuccess("");
        try {
            const saved = await apiRequest("settings/site/", { method: "PATCH", body: clean(draft) });
            setData(saved);
            setSetupKey((k) => k + 1);
            setSuccess("Settings saved. Metadata, analytics and structured data update across the site.");
        } catch (err) {
            setError(err.message);
        } finally {
            setSaving(false);
        }
    }

    return (
        <div className="cms-page">
            <PageTitle
                title="Site settings"
                description="Form notifications, tracking, organisation details, search defaults and verification codes."
                actions={<button type="button" className={buttonStyles.primary} onClick={save} disabled={!draft || saving}>{saving ? "Saving…" : "Save settings"}</button>}
            />
            <Notice error={error || loadError} success={success} />
            {draft ? (
                <>
                    <div role="tablist" className="mb-3 flex flex-wrap gap-1 border-b border-[var(--cms-line)]">
                        {TABS.map(([key, label]) => (
                            <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)} data-cms-settings-tab={key}
                                className={`-mb-px border-b-2 px-4 py-2.5 text-[13px] font-semibold ${tab === key ? "border-[var(--cms-accent)] text-[var(--cms-ink)]" : "border-transparent text-[var(--cms-muted)] hover:text-[var(--cms-ink)]"}`}>
                                {label}
                            </button>
                        ))}
                    </div>
                    <div className="cms-page-fill mb-2 space-y-4" data-cms-settings-body>
                        <SetupCard
                            refreshKey={setupKey}
                            onJump={(group) => { setTab(GROUP_TAB[group] || "business"); document.querySelector("[data-cms-settings-body]")?.scrollTo({ top: 0, behavior: "smooth" }); window.scrollTo({ top: 0, behavior: "smooth" }); }}
                            onApplied={() => { setSetupKey((k) => k + 1); reload(); }}
                        />
                        {tab === "business" ? <AppLinksCard value={draft.appLinks} onChange={(appLinks) => setDraft({ ...draft, appLinks })} /> : null}
                        {tab === "leads" ? <FormNotificationsCard value={draft.forms} onChange={(forms) => setDraft({ ...draft, forms })} /> : null}
                        {tab === "tracking" ? (
                            <>
                                <TrackingActions />
                                <GtmGuide analytics={draft.analytics} />
                                <PasteCode onApplied={({ analytics, verification }) => setDraft((d) => ({ ...d, analytics: { ...d.analytics, ...analytics }, verification: { ...d.verification, ...verification } }))} />
                                <TrackingCard value={draft.analytics} onChange={(analytics) => setDraft({ ...draft, analytics })} />
                            </>
                        ) : null}
                        {tab === "search" ? <VerificationCard value={draft.verification} siteUrl={draft.seoDefaults?.siteUrl} onChange={(verification) => setDraft({ ...draft, verification })} /> : null}
                        {TAB_KEYS[tab] ? (
                            <Card>
                                <div className="space-y-5">
                                    <ObjectFields
                                        value={forTab(draft, tab)}
                                        template={pick(TEMPLATE, TAB_KEYS[tab])}
                                        hints={HINTS}
                                        onChange={(next) => setDraft(fromTab(draft, next))}
                                    />
                                </div>
                            </Card>
                        ) : null}
                    </div>
                </>
            ) : (
                <p className="text-[13px] text-[var(--cms-muted)]">Loading…</p>
            )}
        </div>
    );
}

// One click: push every conversion to every connected tool, then fire each one once so the tools
// start receiving them (the Checks run), instead of waiting for a real visitor.
function TrackingActions() {
    return (
        <Card data-cms-settings="tracking-actions">
            <h2 className="text-[15px] font-bold">Send every conversion to every tool</h2>
            <p className="mt-1 text-[13px] text-[var(--cms-text-2)]">
                Creates the conversions in each connected tool, then triggers every one of them once on the live site (marked as tests) so Google, Meta and the others
                see them straight away. The full plan, tools and results are under Tracking.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
                <a className={buttonStyles.primary} href="/admin/tracking/?run=all" data-cms-action="run-all-events">Set up &amp; fire all events</a>
                <a className={buttonStyles.secondary} href="/admin/tracking/">Open Tracking</a>
            </div>
        </Card>
    );
}

const inputClass = "w-full rounded-lg border border-[var(--cms-line-strong)] bg-[var(--cms-surface)] px-3 py-2 text-[13px] outline-none focus:border-[var(--cms-accent)] focus:ring-2 focus:ring-[var(--cms-accent)]/20";

function Label({ children, help }) {
    return (
        <span className="mb-1 block text-[12px] font-semibold text-[var(--cms-text)]">
            {children}
            {help ? <span className="mt-0.5 block text-[11px] font-normal text-[var(--cms-muted)]">{help}</span> : null}
        </span>
    );
}

// App download links. Switch a store off when the app is not out there yet: it disappears everywhere at once.
function AppLinksCard({ value, onChange }) {
    const stores = [["ios", "App Store (iPhone / iPad)", "https://apps.apple.com/…"], ["android", "Google Play (Android)", "https://play.google.com/store/apps/details?id=…"]];
    return (
        <Card data-cms-settings="app-links">
            <h2 className="text-[15px] font-bold">App download links</h2>
            <p className="mt-1 text-[13px] text-[var(--cms-text-2)]">
                Add your store links once. They appear on every app page, every download button and in the footer (with a scan-to-download QR code).
                Untick a store to hide it everywhere, for example while only one app is live.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {stores.map(([key, label, placeholder]) => {
                    const entry = value[key];
                    const url = entry.url.trim();
                    const valid = !url || /^https?:\/\/\S+$/.test(url);
                    return (
                        <div key={key} className="rounded-xl border border-[var(--cms-line)] p-3">
                            <label className="flex items-center gap-2 text-[13px] font-semibold text-[var(--cms-ink)]">
                                <input type="checkbox" checked={entry.enabled} onChange={(e) => onChange({ ...value, [key]: { ...entry, enabled: e.target.checked } })} data-cms-field={`appLinks.${key}.enabled`} />
                                {label}
                            </label>
                            <input className={`${inputClass} mt-2`} value={entry.url} disabled={!entry.enabled} placeholder={placeholder} onChange={(e) => onChange({ ...value, [key]: { ...entry, url: e.target.value } })} data-cms-field={`appLinks.${key}.url`} />
                            {!valid ? <span className="mt-1 block text-[12px] text-[#B42318]">Enter the full link, starting with https://</span> : null}
                            {entry.enabled && !url ? <span className="mt-1 block text-[12px] text-[var(--cms-muted)]">Not shown until you add a link.</span> : null}
                        </div>
                    );
                })}
            </div>
            <p className="mt-3 text-[12px] text-[var(--cms-muted)]">Save settings after changing a link. The site updates within a minute.</p>
        </Card>
    );
}

// Where form submissions are emailed (FormSubmit.co). Kept at the top: a site
// whose leads reach nobody is not ready to launch.
function FormNotificationsCard({ value, onChange }) {
    const [test, setTest] = useState({ busy: false, message: "", ok: null });
    const email = value.notifyEmail.trim();
    const valid = !email || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) || /^[A-Za-z0-9]{16,64}$/.test(email);
    return (
        <Card data-cms-settings="forms">
            <h2 className="text-[15px] font-bold">Form notifications</h2>
            <p className="mt-1 text-[13px] text-[var(--cms-text-2)]">
                Every enquiry is saved in the Form inbox <strong>and</strong> emailed to this address (sent by FormSubmit.co).
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <label className="block">
                    <Label help="Your inbox, e.g. enquiries@yourfirm.co.uk — or the private alias FormSubmit emails you after activation.">Send enquiries to</Label>
                    <input className={inputClass} value={value.notifyEmail} onChange={(e) => onChange({ ...value, notifyEmail: e.target.value })} placeholder="enquiries@yourfirm.co.uk" data-cms-field="forms.notifyEmail" />
                    {!valid ? <span className="mt-1 block text-[12px] text-[#B42318]">Enter an email address (or the FormSubmit alias).</span> : null}
                </label>
                <label className="block">
                    <Label help="Starts the subject of every notification email.">Email subject</Label>
                    <input className={inputClass} value={value.subjectPrefix} onChange={(e) => onChange({ ...value, subjectPrefix: e.target.value })} />
                </label>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3">
                <button
                    type="button"
                    className={buttonStyles.secondary}
                    disabled={!email || !valid || test.busy}
                    onClick={async () => {
                        setTest({ busy: true, message: "", ok: null });
                        const result = await sendFormEmail("test", { message: "This is a test from Site settings." }, { to: email, subjectPrefix: value.subjectPrefix, test: true });
                        setTest({ busy: false, ok: result.ok, message: result.ok ? "Sent. The FIRST time, FormSubmit emails an activation link — click it, then save the alias it gives you here." : result.message });
                    }}
                >
                    {test.busy ? "Sending…" : "Send a test email"}
                </button>
                {test.message ? <span className={`text-[12px] ${test.ok ? "text-[#067647]" : "text-[#B42318]"}`}>{test.message}</span> : null}
            </div>
            <p className="mt-3 text-[12px] text-[var(--cms-muted)]">Save settings after changing the address. Spam caught by the form&apos;s trap is never emailed.</p>
        </Card>
    );
}

function TrackingCard({ value, onChange }) {
    const set = (patch) => onChange({ ...value, ...patch });
    const rows = value.dataLayer || [];
    return (
        <Card data-cms-settings="tracking">
            <h2 className="text-[15px] font-bold">Tracking &amp; analytics</h2>
            <p className="mt-1 text-[13px] text-[var(--cms-text-2)]">
                Paste only the ID — the tags are added for you. Events sent automatically: <code>page_view</code> (navigation),
                {" "}<code>generate_lead</code> (form submitted), <code>contact_click</code> (phone / email links).
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {TRACKING_FIELDS.map(([key, label, example, pattern, help]) => {
                    const v = String(value[key] || "").trim();
                    return (
                        <label key={key} className="block">
                            <Label help={help}>{label}</Label>
                            <input className={inputClass} value={value[key] || ""} placeholder={example} onChange={(e) => set({ [key]: parseTrackingCode(e.target.value).analytics[key] || (["gtmId", "ga4Id", "googleAdsId"].includes(key) ? e.target.value.trim().toUpperCase() : e.target.value.trim()) })} data-cms-field={`analytics.${key}`} />
                            {v && !pattern.test(v) ? <span className="mt-1 block text-[12px] text-[#B42318]">Doesn&apos;t look right — expected e.g. {example}</span> : null}
                        </label>
                    );
                })}
            </div>

            <div className="mt-6">
                <Label help="Pushed to window.dataLayer before Google Tag Manager loads — use them as Data Layer Variables in GTM.">Data layer variables</Label>
                <div className="space-y-2">
                    {rows.map((row, index) => (
                        <div key={index} className="flex gap-2">
                            <input className={inputClass} value={row.key} placeholder="site_section" onChange={(e) => set({ dataLayer: rows.map((r, i) => (i === index ? { ...r, key: e.target.value.trim() } : r)) })} />
                            <input className={inputClass} value={String(row.value ?? "")} placeholder="accounting" onChange={(e) => set({ dataLayer: rows.map((r, i) => (i === index ? { ...r, value: e.target.value } : r)) })} />
                            <button type="button" className={buttonStyles.danger} onClick={() => set({ dataLayer: rows.filter((_, i) => i !== index) })} aria-label="Remove variable">✕</button>
                        </div>
                    ))}
                    <button type="button" className={buttonStyles.secondary} onClick={() => set({ dataLayer: [...rows, { key: "", value: "" }] })}>+ Add variable</button>
                </div>
            </div>

            <div className="mt-6 grid gap-4 sm:grid-cols-2">
                <fieldset>
                    <Label>Automatic events</Label>
                    {[["pageView", "Page views on in-site navigation"], ["lead", "Lead when a form is submitted"], ["contactClicks", "Phone and email link clicks"]].map(([k, l]) => (
                        <label key={k} className="flex items-center gap-2 text-[13px]">
                            <input type="checkbox" checked={value.events?.[k] !== false} onChange={(e) => set({ events: { ...value.events, [k]: e.target.checked } })} />
                            {l}
                        </label>
                    ))}
                    <label className="mt-2 flex items-center gap-2 text-[13px]">
                        <input type="checkbox" checked={value.excludeAdmins !== false} onChange={(e) => set({ excludeAdmins: e.target.checked })} />
                        Don&apos;t track signed-in admins
                    </label>
                </fieldset>
                <label className="block">
                    <Label help="Google Consent Mode v2 default before a visitor chooses. Use “denied” with a cookie banner (EU/UK).">Consent default</Label>
                    <select className={inputClass} value={value.consentDefault || ""} onChange={(e) => set({ consentDefault: e.target.value })}>
                        <option value="">Not set</option>
                        <option value="denied">Denied until the visitor agrees</option>
                        <option value="granted">Granted</option>
                    </select>
                </label>
            </div>

            <details className="mt-6">
                <summary className="cursor-pointer text-[13px] font-semibold text-[var(--cms-text)]">Other tags (custom code)</summary>
                {[["customHead", "In <head>"], ["customBodyStart", "Start of <body>"], ["customBodyEnd", "End of <body>"]].map(([k, l]) => (
                    <label key={k} className="mt-3 block">
                        <Label help="Paste the vendor's snippet exactly; one snippet per box. Tag Manager, Analytics, Meta, TikTok, LinkedIn, Clarity and Hotjar snippets become their ID above when you save. A script waits until the visitor accepts marketing cookies; add data-consent='necessary' to one the site can not do without.">{l}</Label>
                        <textarea rows={3} className={`${inputClass} font-mono text-[12px]`} value={(value[k] || []).join("\n\n<!-- next -->\n\n")} onChange={(e) => set({ [k]: e.target.value.split("\n\n<!-- next -->\n\n").filter((x) => x.trim()) })} />
                    </label>
                ))}
            </details>
        </Card>
    );
}

// Search engine ownership. Without it the owner can't see indexing, queries or
// errors, or submit the sitemap — the launch check warns until one is set.
function VerificationCard({ value, siteUrl, onChange }) {
    const base = String(siteUrl || "").replace(/\/+$/, "");
    const live = /^https:\/\//.test(base) && !/localhost|127\.0\.0\.1/.test(base);
    return (
        <Card data-cms-settings="verification">
            <h2 className="text-[15px] font-bold">Search engine verification</h2>
            <p className="mt-1 text-[13px] text-[var(--cms-text-2)]">
                Proves you own the site so you can use Google Search Console and Bing Webmaster Tools. Paste the code or the whole
                {" "}<code>&lt;meta&gt;</code> tag you were given; the tag is added to every page. Verifying the whole domain with a DNS
                record at your domain registrar works too and needs nothing here.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {VERIFICATION_FIELDS.map(([key, label, meta, help]) => (
                    <label key={key} className="block">
                        <Label help={help}>{label}</Label>
                        <input className={inputClass} value={value[key] || ""} placeholder={`code from <meta name="${meta}" …>`} onChange={(e) => onChange({ ...value, [key]: verificationCode(e.target.value) })} data-cms-field={`verification.${key}`} />
                    </label>
                ))}
            </div>
            <p className="mt-4 text-[12px] text-[var(--cms-muted)]">
                After saving, click <strong>Verify</strong> in the search tool, then submit your sitemap:{" "}
                <code>{live ? `${base}/sitemap.xml` : "https://your-domain/sitemap.xml"}</code>
                {live ? null : " (set the Public site URL below to your live https:// domain first)"}.
            </p>
        </Card>
    );
}
