/* =========================================
   Consent (R32) — the ONLY place consent state lives.

   Categories: necessary (always), analytics, marketing.
   Region modes (Site tools → Tracking → plan region):
     uk_eu  opt-in: analytics + marketing denied until the visitor chooses
     us     opt-out: granted unless refused or Global Privacy Control is on
     other  denied until the visitor chooses, unless Settings → Tracking → Consent default is "granted"
   Whatever the mode, a visitor in the EEA, UK or Switzerland (lib/consentRegions.js)
   is opt-in: denied until they choose, and only they see the banner.
   The choice is a first-party cookie (cms_consent, necessary) with the banner
   version: changing the banner's categories asks again.

   getConsent()            { analytics, marketing, ad_user_data, ad_personalization, decided, known }
   setConsent({analytics, marketing})   stores, updates Google Consent Mode, notifies
   onConsent(fn)           subscribe (returns unsubscribe)
   openConsentSettings()   re-opens the banner (footer "Cookie settings")
   reloadForConsent(prev, next)   from the banner's buttons only: one reload when a choice
                           can't take effect on the page as it is

   Tags inside the Tag Manager container are held by <HeadTags> with gtm.blocklist until
   marketing consent. Without consent, cookies that marketing and analytics tools left on
   this domain are removed on every page, not only at the moment of refusing.
========================================= */

import { decideConsent, ELSEWHERE, OUTSIDE, timeZone } from "@/lib/consentRegions";

const COOKIE = "cms_consent";
const MAX_AGE = 60 * 60 * 24 * 180;
let state = null;
let cfg = { region: "uk_eu", fallback: "denied", version: "1", hasTags: false };
const listeners = new Set();

function readCookie() {
    if (typeof document === "undefined") return null;
    const match = document.cookie.split("; ").find((c) => c.startsWith(`${COOKIE}=`));
    if (!match) return null;
    try {
        const value = JSON.parse(decodeURIComponent(match.slice(COOKIE.length + 1)));
        return value && typeof value === "object" ? value : null;
    } catch {
        return null;
    }
}

function writeCookie(value) {
    try {
        const secure = typeof location !== "undefined" && location.protocol === "https:" ? "; Secure" : "";
        document.cookie = `${COOKIE}=${encodeURIComponent(JSON.stringify(value))}; Max-Age=${MAX_AGE}; Path=/; SameSite=Lax${secure}`;
    } catch {
        /* blocked cookies: the choice lasts for this page only */
    }
}

function gpc() {
    return typeof navigator !== "undefined" && navigator.globalPrivacyControl === true;
}

function decide() {
    return decideConsent({ ...cfg, outside: OUTSIDE, elsewhere: ELSEWHERE }, readCookie(), gpc(), timeZone());
}

// Opt-in for this visitor: denied until they choose, with a banner.
function optIn() {
    return decide().optIn;
}

function compute() {
    const { analytics, marketing, decided } = decide();
    return finish({ analytics, marketing, decided });
}

function finish(s) {
    return { ...s, ad_user_data: s.marketing, ad_personalization: s.marketing, known: s.decided || !optIn() };
}

export function configureConsent({ region, consentDefault, version, hasTags } = {}) {
    cfg = {
        region: ["uk_eu", "us", "other"].includes(region) ? region : consentDefault === "granted" ? "other" : "uk_eu",
        fallback: consentDefault === "granted" ? "granted" : "denied",
        version: String(version || "1"),
        hasTags: Boolean(hasTags),
    };
    const prev = state;
    state = compute();
    googleUpdate(state);
    forgetVendors(state);
    // Components that read consent before this ran (e.g. tags loading
    // while tracking was still suspended) catch up now.
    if (prev && (prev.analytics !== state.analytics || prev.marketing !== state.marketing)) {
        listeners.forEach((fn) => {
            try {
                fn(state, prev);
            } catch {
                /* a listener must not break the others */
            }
        });
    }
    return state;
}

export function consentRegion() {
    return cfg.region;
}

export function getConsent() {
    if (!state) state = compute();
    return state;
}

// The banner is needed when tags are configured and an opt-in visitor hasn't
// chosen; it is always reachable via "Cookie settings".
export function needsBanner() {
    const s = getConsent();
    return cfg.hasTags && !s.decided && optIn();
}

export function setConsent({ analytics, marketing }) {
    const prev = getConsent();
    const next = finish({ analytics: Boolean(analytics), marketing: Boolean(marketing), decided: true });
    writeCookie({ v: cfg.version, analytics: next.analytics, marketing: next.marketing, at: Date.now() });
    state = next;
    googleUpdate(next);
    if (!next.marketing) revokeMarketing();
    forgetVendors(next);
    listeners.forEach((fn) => {
        try {
            fn(next, prev);
        } catch {
            /* a listener must not break the others */
        }
    });
    return next;
}

export function onConsent(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
}

export function openConsentSettings() {
    if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("cms:consent-open"));
}

function googleUpdate(s) {
    if (typeof window === "undefined" || typeof window.gtag !== "function") return;
    const v = (on) => (on ? "granted" : "denied");
    window.gtag("consent", "update", {
        analytics_storage: v(s.analytics),
        ad_storage: v(s.marketing),
        ad_user_data: v(s.ad_user_data),
        ad_personalization: v(s.ad_personalization),
    });
}

function revokeMarketing() {
    if (typeof window === "undefined") return;
    try {
        if (typeof window.fbq === "function") window.fbq("consent", "revoke");
        if (window.ttq?.holdConsent) window.ttq.holdConsent();
        if (window.ttq?.revokeConsent) window.ttq.revokeConsent();
    } catch {
        /* vendors may not be loaded */
    }
}

// Cookies the tools set on this site's own domain. A refusal removes them, also those from an earlier visit.
const MARKETING_COOKIES = /^(_fbp|_fbc|_gcl_[a-z]+|_ttp|_tt_enable_cookie|_uetsid|_uetvid|_uetmsclkid|_pin_unauth|_epik|_scid|_scid_r|_rdt_uuid|_twclid|_li_fat_id|li_fat_id|_kla_id|cto_bundle)$/;
const ANALYTICS_COOKIES = /^(_ga|_ga_.+|_gid|_gat.*|_clck|_clsk|_hj.*)$/;

function forgetVendors(s) {
    if (typeof document === "undefined" || (s.marketing && s.analytics)) return;
    try {
        const host = location.hostname.split(".");
        const domains = ["", ...host.map((_, i) => host.slice(i).join(".")).filter((d) => d.includes("."))];
        for (const name of document.cookie.split("; ").map((c) => c.split("=")[0])) {
            if (!((!s.marketing && MARKETING_COOKIES.test(name)) || (!s.analytics && ANALYTICS_COOKIES.test(name)))) continue;
            for (const d of domains) document.cookie = `${name}=; Max-Age=0; Path=/${d ? `; Domain=${d}` : ""}`;
        }
    } catch {
        /* blocked cookies: nothing was stored either */
    }
}

/* A container that was loaded with its tags held keeps them held until the next full page load, and a
   vendor script that is running can't be unloaded. So one reload, only from the banner's buttons, only
   when the choice was really stored, and never over something the visitor has typed. */
export function reloadForConsent(prev, next) {
    const start = next.marketing && window.__cmsTagsHeld;
    const stop = prev.marketing && !next.marketing && ((window.__cmsGtm && !window.__cmsTagsHeld) || window.fbq || window.ttq || window.lintrk);
    if (!(start || stop)) return false;
    const saved = readCookie();
    if (!saved || Boolean(saved.marketing) !== next.marketing) return false;
    const typed = [...document.querySelectorAll("textarea, input")].some((el) =>
        (el.tagName === "TEXTAREA" || ["text", "email", "tel", "password", "url", "search"].includes(el.type)) && el.value.trim() !== "" && el.offsetParent);
    if (typed) return false;
    window.setTimeout(() => window.location.reload(), 250); // consent updates already on their way get out first
    return true;
}

// Verification runs force a consent state (granted, or denied for the
// "denied" run) without touching the visitor's cookie.
export function forceConsent(s) {
    state = finish({ analytics: Boolean(s.analytics), marketing: Boolean(s.marketing), decided: true });
    googleUpdate(state);
    listeners.forEach((fn) => fn(state, state));
}
