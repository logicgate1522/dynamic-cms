/* =========================================
   Tracking — the ONLY place the site fires analytics events (R25, R31).

   track(name, params) sends one event to every tool configured in Site tools
   → Settings → Tracking & analytics, in each tool's own vocabulary:
     - Google Tag Manager: dataLayer.push({ event: name, ...params }) and, per
       matched conversion, { event: "conversion", conversion_id, … }
     - GA4 (direct, no GTM): gtag("event", name) + gtag("event", "cv_<id>")
       per matched conversion (each can be a GA4 key event)
     - Meta / TikTok: ONE event per action (standard name where one exists),
       carrying every matched conversion id in `conversions` ("|a|b|") and the
       same event id the server copy uses (de-duplication)
     - Google Ads / LinkedIn: per matched primary conversion (ids from sync)
   Conversion-level events also go to the backend (POST events/, a beacon) for
   server-side copies, daily counts and contacts. Every event is also a step
   of the visit's journey (lib/journey.js → Site tools → Journeys, R36).

   The vocabulary, conversions and page → intent map come from the backend
   (GET tracking/config/), so the browser and server always agree.

   Event names (GA4 recommended names where they exist):
     page_view · cta_click · nav_click · section_view · scroll_depth ·
     service_engaged · faq_open · form_start · form_error · form_abandon ·
     generate_lead · contact_click · outbound_click · file_download · search

   Never call gtag/fbq/ttq/lintrk/dataLayer.push directly from components —
   check-inline.mjs fails on it. Signed-in admins are not tracked when
   "Don't track signed-in admins" is on. Consent (lib/consent.js) gates every
   non-Google tool and every stored identifier.
========================================= */

import { API } from "@/lib/api";
import { getConsent } from "@/lib/consent";
import { primary, recordEvent } from "@/lib/intentProfile";
import { journeyRecord } from "@/lib/journey";

let config = { events: {}, excludeAdmins: true };
let plan = { conversions: [], intents: [], segments: [], stages: [], pageTypes: {}, pageIntents: {}, formPages: [], vocab: null, currency: "USD" };
const queue = [];
let flushTimer = null;
let verifyToken = "";
// "Send test events" (fireTestEvents): events go to the data layer and GA4 only, flagged as debug/internal test
// traffic: never to the server beacon, the visitor profile, ad pixels or Google Ads conversions.
let fireMode = false;
let fireTools = new Set();
const fireStats = { sent: {}, missing: {} };
// GTM Preview / Tag Assistant opens the site with ?gtm_debug=…, usually in a tab where the owner is signed in
// to the CMS: track them there anyway, or Preview shows no events. Remembered while the tab navigates in-site.
let previewing = false;
function tagPreview() {
    previewing = previewing || /[?&]gtm_debug=/.test(window.location.search);
    return previewing;
}
const firing = (tool) => !fireMode || fireTools.has(tool);
const fired = (tool) => { if (fireMode) fireStats.sent[tool] = (fireStats.sent[tool] || 0) + 1; };
const absent = (tool) => { if (fireMode && fireTools.has(tool)) fireStats.missing[tool] = true; };

const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
const PHONE_RE = /\+?\d[\d\s().-]{6,}\d/g;
// Events with an on/off switch in Settings → Tracking → Automatic events.
const SWITCH = { page_view: "pageView", generate_lead: "lead", contact_click: "contactClicks" };
const ENGAGEMENT = new Set(["cta_click", "nav_click", "section_view", "scroll_depth", "service_engaged", "faq_open",
    "form_start", "form_error", "form_abandon", "outbound_click", "file_download", "search"]);
const FALLBACK_META = { page_view: "PageView", generate_lead: "Lead", contact_click: "Contact", service_engaged: "ViewContent",
    file_download: "Download", search: "Search" };
const FALLBACK_TIKTOK = { generate_lead: "SubmitForm", contact_click: "Contact", service_engaged: "ViewContent", cta_click: "ClickButton",
    file_download: "Download", search: "Search" };
const SERVER_EVENTS = new Set(["service_engaged", "generate_lead"]);

/** Called once by <AnalyticsEvents> with SiteSettings.analytics and GET tracking/config/. */
export function configureTracking(analytics = {}, tracking = null) {
    config = {
        events: { pageView: true, lead: true, contactClicks: true, engagement: true, ...(analytics.events || {}) },
        excludeAdmins: analytics.excludeAdmins !== false,
        googleAdsId: analytics.googleAdsId || "",
        googleAdsLeadLabel: analytics.googleAdsLeadLabel || "",
        linkedinLeadConversionId: analytics.linkedinLeadConversionId || "",
        hasGa4: Boolean(analytics.ga4Id),
    };
    if (tracking && typeof tracking === "object") plan = { ...plan, ...tracking };
}

export function trackingPlan() {
    return plan;
}

export function setVerifyToken(token) {
    verifyToken = token || "";
}

/**
 * True while a tracking check or gate runs in this tab (a signed run token, from ?cms-verify or kept for the visit).
 * A multi-step form shows its form step at once when this or ?cms-form / ?cms-verify is set (§P4): the checks reach
 * the form by clicking links, as visitors do, so the address doesn't carry the flag.
 */
export function verificationRun() {
    return Boolean(verifyToken) || (typeof window !== "undefined" && /[?&]cms-(form|verify)\b/.test(window.location.search));
}

export function newEventId() {
    try {
        return crypto.randomUUID();
    } catch {
        return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    }
}

function clean(value) {
    if (value == null || typeof value === "number" || typeof value === "boolean") return value;
    if (Array.isArray(value)) return value.map(clean).join(", ").slice(0, 100);
    return String(value).replace(EMAIL_RE, "[email]").replace(PHONE_RE, "[number]").replace(/\?[^\s#]*=[^\s#]*/g, "").trim().slice(0, 100);
}

function pagePath() {
    return typeof window === "undefined" ? "" : window.location.pathname.replace(/\/+$/, "") || "/";
}

/** Context every event carries: page type, intent, profile segment/stage. */
function context(params) {
    const path = params.page_path || pagePath();
    const who = primary();
    return {
        page_path: path,
        page_type: plan.pageTypes?.[path] || params.page_type || "other",
        intent: params.intent || plan.pageIntents?.[path] || who.intent || undefined,
        segment: params.segment || who.segment || undefined,
        stage: params.stage || who.stage || undefined,
        cms_v: 2,
    };
}

function matches(where = {}, p) {
    const has = (list, v) => Array.isArray(list) && list.includes(v);
    if (where.form && where.form !== p.form_name) return false;
    if (where.intent && where.intent !== p.intent) return false;
    if (where.stage && !(p.stage === where.stage || has(p.stages, where.stage))) return false;
    if (where.segment && where.segment !== p.segment) return false;
    if (where.blocks?.length && !where.blocks.includes(p.block)) return false;
    if (where.ctaTargets?.length && !where.ctaTargets.includes(p.cta_target)) return false;
    if (where.ctaLabel && !String(p.cta_label || "").toLowerCase().includes(String(where.ctaLabel).toLowerCase())) return false;
    if (where.path && where.path !== p.page_path) return false;
    if (where.pathPrefix && !String(p.page_path || "").startsWith(`${where.pathPrefix.replace(/\/+$/, "")}/`)) return false;
    if (where.pageType && where.pageType !== p.page_type) return false;
    if (where.percent && Number(where.percent) !== Number(p.percent)) return false;
    if (where.method && where.method !== p.method) return false;
    if (where.field && where.option != null) {
        const chosen = p._values?.[where.field];
        const list = Array.isArray(chosen) ? chosen.map(String) : chosen != null ? [String(chosen)] : [];
        if (!list.includes(String(where.option))) return false;
    }
    return true;
}

/** Plan conversions this event satisfies (leads come from the server). */
export function matchConversions(name, params) {
    if (name === "generate_lead") {
        const byId = Object.fromEntries((plan.conversions || []).map((c) => [c.id, c]));
        return (params._conversions || []).map((c) => ({ ...c, currency: c.currency || plan.currency,
            adsSendTo: byId[c.id]?.adsSendTo, linkedinConversionId: byId[c.id]?.linkedinConversionId }));
    }
    return (plan.conversions || []).filter((c) => c.trigger?.event === name && matches(c.trigger.where, params))
        .map((c) => ({ id: c.id, tier: c.tier, value: c.value?.mode === "fixed" ? c.value.amount : null, currency: plan.currency,
                       meta: c.meta, tiktok: c.tiktok, adsSendTo: c.adsSendTo, linkedinConversionId: c.linkedinConversionId }));
}

/**
 * Real-user Core Web Vitals for GTM/GA4, from next/web-vitals (see <WebVitals>):
 *   { event: "web_vitals", metric_name: "LCP", metric_value: 2310, metric_id, metric_rating }
 * CLS is sent as is (a unitless score); the others in milliseconds.
 */
export function reportWebVital(metric) {
    if (typeof window === "undefined" || !metric?.name) return;
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
        event: "web_vitals", metric_name: metric.name,
        metric_value: metric.name === "CLS" ? Math.round(metric.value * 1000) / 1000 : Math.round(metric.value),
        metric_id: metric.id, metric_rating: metric.rating, non_interaction: true,
    });
}

/**
 * GA4 ecommerce events for GTM, pushed from the real action (not from button text):
 * view_item, add_to_cart, begin_checkout, purchase. The ecommerce object is cleared
 * first, as GA4 requires. value is a plain number (no currency symbol).
 *   trackEcommerce("add_to_cart", { currency: "SGD", items: [{ item_id, item_name, price, quantity }] })
 *   trackEcommerce("purchase", { currency, value, transaction_id, items })
 */
export function trackEcommerce(name, { currency = "", items = [], value, transaction_id: transactionId } = {}) {
    if (typeof window === "undefined") return;
    if (config.excludeAdmins && window.__cmsAdmin && !fireMode && !tagPreview()) return;
    const list = items.map((item) => ({
        item_id: String(item.item_id), item_name: String(item.item_name || item.item_id),
        price: Number(item.price) || 0, quantity: Number(item.quantity) || 1, ...(currency ? { currency } : {}),
    }));
    const total = Number.isFinite(Number(value)) && value !== undefined && value !== null
        ? Number(value) : Math.round(list.reduce((sum, item) => sum + item.price * item.quantity, 0) * 100) / 100;
    const ids = transactionId ? { transaction_id: String(transactionId) } : {};
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ ecommerce: null });
    window.dataLayer.push({
        event: name, ...(transactionId ? { order_id: String(transactionId) } : {}), value: total, ...(currency ? { currency } : {}),
        ecommerce: { ...ids, value: total, ...(currency ? { currency } : {}), items: list },
    });
}

/**
 * trackJourney(name, params) — a step for the site's own journey record only (R36), never sent to the tags:
 * clicks that are not a call to action or a link (tabs, switches, buttons), repeated clicks, each form field
 * filled. Same rules as track(): nothing for signed-in staff or during a test fire.
 */
export function trackJourney(name, params = {}) {
    if (typeof window === "undefined" || fireMode) return;
    if (config.excludeAdmins && window.__cmsAdmin && !verifyToken && !tagPreview()) return;
    const ctx = context(params);
    const out = {};
    for (const [k, v] of Object.entries({ ...params, ...Object.fromEntries(Object.entries(ctx).filter(([k]) => params[k] == null)) })) {
        if (k.startsWith("_") || v == null || v === "" || !/^[a-z][a-z0-9_]{0,39}$/.test(k)) continue;
        out[k] = clean(v);
    }
    journeyRecord(name, out, { verifyToken });
}

/**
 * track(name, params, { initial }) — initial: the first page view, which the
 * tags record themselves (only matching, profile and beacon run).
 */
export function track(name, params = {}, { initial = false } = {}) {
    if (typeof window === "undefined") return null;
    if (config.excludeAdmins && window.__cmsAdmin && !verifyToken && !fireMode && !tagPreview()) return null;
    // The switches decide what the tags get; the site's own journey record (R36) keeps every step.
    const off = (SWITCH[name] && config.events[SWITCH[name]] === false) || (ENGAGEMENT.has(name) && config.events.engagement === false);

    const eventId = params.event_id || (fireMode ? `test-${newEventId()}` : newEventId());
    const ctx = context(params);
    const raw = { ...params, ...Object.fromEntries(Object.entries(ctx).filter(([k]) => params[k] == null)) };
    const matched = matchConversions(name, raw);
    const out = {};
    for (const [k, v] of Object.entries(raw)) {
        if (k.startsWith("_") || v == null || v === "") continue;
        if (!/^[a-z][a-z0-9_]{0,39}$/.test(k)) continue;
        out[k] = clean(v);
    }
    out.event_id = eventId;
    if (verifyToken || fireMode) {
        out.debug_mode = true;
        out.traffic_type = "internal";
    }
    if (fireMode) out.cms_test = true;
    const conversions = matched.length ? `|${matched.map((c) => c.id).join("|")}|` : "";
    if (conversions) out.conversions = conversions;
    const primaryValue = matched.filter((c) => c.tier === "primary" && c.value != null).map((c) => c.value);
    if (primaryValue.length && out.value == null) {
        out.value = Math.max(...primaryValue);
        out.currency = plan.currency;
    }

    if (!fireMode) journeyRecord(name, out, { verifyToken });
    if (off) return null;
    if (!fireMode) recordEvent(name, raw, { stages: raw.stages, segments: raw.segments, intents: raw.intents });
    const consent = getConsent();

    if (!initial) {
        window.dataLayer = window.dataLayer || [];
        if (firing("datalayer")) window.dataLayer.push({ event: name, ...out });
        if (firing("datalayer")) for (const c of matched) {
            window.dataLayer.push({ event: "conversion", conversion_id: c.id, tier: c.tier, event_id: `${eventId}:${c.id}`,
                ...(c.value != null ? { value: c.value, currency: c.currency } : {}) });
        }
        // GA4 loaded directly (no GTM) listens through gtag; GTM users map the
        // dataLayer events above in their container instead.
        if (typeof window.gtag === "function" && !window.__cmsGtm && config.hasGa4) {
            window.gtag("event", name, out);
            for (const c of matched) window.gtag("event", `cv_${c.id}`.slice(0, 40), { ...out, conversion_id: c.id });
        }
        sendAds(name, matched, out, eventId);
        if (fireMode || consent.marketing || verifyToken) {
            sendMeta(name, matched, out, eventId);
            sendTikTok(name, matched, out, eventId);
            sendLinkedIn(name, matched);
        }
    } else if (matched.length) {
        // First load: the tags sent page_view; conversions still need sending.
        window.dataLayer = window.dataLayer || [];
        for (const c of matched) window.dataLayer.push({ event: "conversion", conversion_id: c.id, tier: c.tier, event_id: `${eventId}:${c.id}` });
        if (typeof window.gtag === "function" && !window.__cmsGtm && config.hasGa4) {
            for (const c of matched) window.gtag("event", `cv_${c.id}`.slice(0, 40), { ...out, conversion_id: c.id });
        }
    }

    if (!fireMode && name !== "generate_lead" && (SERVER_EVENTS.has(name) || matched.length || name === "cta_click" || name === "faq_open" || name === "form_abandon")) {
        enqueue({ name, event_id: eventId, params: out, conversions: matched.map((c) => c.id) });
    }
    window.__cmsVerify?.record?.({ name, params: out, matched: matched.map((c) => c.id), eventId, initial });
    return { eventId, matched };
}

function sendAds(name, matched, out, eventId) {
    if (fireMode && !fireTools.has("ads")) return;
    if (typeof window.gtag !== "function") return absent("ads");
    if (verifyToken) return;
    if (fireMode && !matched.some((c) => c.tier === "primary" && c.adsSendTo)) return;
    for (const c of matched) {
        if (c.tier === "primary" && c.adsSendTo) {
            window.gtag("event", "conversion", { send_to: c.adsSendTo, transaction_id: `${eventId}:${c.id}`,
                ...(c.value != null ? { value: c.value, currency: c.currency } : {}) });
            fired("ads");
        }
    }
    if (name === "generate_lead" && config.googleAdsId && config.googleAdsLeadLabel && !matched.some((c) => c.adsSendTo)) {
        window.gtag("event", "conversion", { send_to: `${config.googleAdsId}/${config.googleAdsLeadLabel}`, transaction_id: eventId });
    }
}

function sendMeta(name, matched, out, eventId) {
    if (!firing("meta") || name === "page_view") return;
    if (typeof window.fbq !== "function") return absent("meta");
    const mapped = matched.find((c) => c.tier === "primary" && c.meta && c.meta !== "custom")?.meta;
    const standard = mapped || plan.vocab?.events?.[name]?.meta || FALLBACK_META[name];
    if (!standard && !matched.length) return;
    const eventName = standard || name.split("_").map((p) => p[0].toUpperCase() + p.slice(1)).join("");
    const isStandard = Boolean(standard) && !["CtaClick"].includes(standard);
    const data = { ...out };
    if (out.intent) data.content_category = out.intent;
    window.fbq(isStandard ? "track" : "trackCustom", eventName, data, { eventID: eventId });
    fired("meta");
}

function sendTikTok(name, matched, out, eventId) {
    if (!firing("tiktok") || name === "page_view") return;
    if (!window.ttq?.track) return absent("tiktok");
    const mapped = matched.find((c) => c.tier === "primary" && c.tiktok)?.tiktok;
    const event = mapped || plan.vocab?.events?.[name]?.tiktok || FALLBACK_TIKTOK[name];
    if (!event) return;
    window.ttq.track(event, { content_category: out.intent, value: out.value, currency: out.currency, description: out.conversions }, { event_id: eventId });
    fired("tiktok");
}

function sendLinkedIn(name, matched) {
    if (!firing("linkedin")) return;
    if (typeof window.lintrk !== "function") return absent("linkedin");
    const ids = matched.filter((c) => c.tier === "primary" && c.linkedinConversionId).map((c) => c.linkedinConversionId);
    if (!ids.length && name === "generate_lead" && config.linkedinLeadConversionId) ids.push(config.linkedinLeadConversionId);
    for (const id of ids) { window.lintrk("track", { conversion_id: Number(id) }); fired("linkedin"); }
}

/* ---------------------------------------------------------- beacon */

function enqueue(event) {
    queue.push(event);
    if (queue.length >= 10) flush();
    else if (!flushTimer) flushTimer = setTimeout(flush, 2000);
}

export function flush() {
    clearTimeout(flushTimer);
    flushTimer = null;
    if (!queue.length || typeof window === "undefined") return;
    const events = queue.splice(0, 20);
    const consent = getConsent();
    const body = JSON.stringify({
        events, consent: { analytics: consent.analytics, marketing: consent.marketing, ad_user_data: consent.ad_user_data },
        profile: consent.analytics ? { vid: window.__cmsVisitorId || undefined } : {}, page: pagePath(),
        ga4_loaded: Boolean(window.google_tag_data || window.google_tag_manager), verify: verifyToken || undefined,
        webdriver: navigator.webdriver && !verifyToken ? true : undefined,
    });
    const url = `${API}/events/`;
    try {
        if (navigator.sendBeacon && navigator.sendBeacon(url, new Blob([body], { type: "text/plain" }))) return;
    } catch {
        /* fall through */
    }
    fetch(url, { method: "POST", body, keepalive: true, headers: { "Content-Type": "text/plain" }, credentials: "omit" }).catch(() => {});
    if (queue.length) flush();
}

if (typeof window !== "undefined") {
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", () => document.visibilityState === "hidden" && flush());
}

/* ---------------------------------------------------------- test events */

const TEST_EVENTS = ["cta_click", "nav_click", "section_view", "scroll_depth", "service_engaged", "faq_open", "form_start",
    "form_error", "form_abandon", "contact_click", "outbound_click", "file_download", "search"];

/**
 * Fire every event and every approved conversion once into the data layer (and GA4 when loaded directly),
 * flagged cms_test / debug_mode / internal traffic, so Google Tag Manager (Preview / Tag Assistant), GA4
 * DebugView and the ad tools' own test screens (Meta Test events, TikTok, LinkedIn) receive them straight
 * after setup, without waiting for a visitor. `tools` picks who gets them ("datalayer", "meta", "tiktok",
 * "linkedin", "ads"); the pixels only exist on a page where the visitor gave marketing consent. The server beacon
 * and the visitor profile are never touched. Resolves { events, conversions, sent, missing }.
 */
export async function fireTestEvents({ onProgress, delay = 300, tools = ["datalayer", "meta", "tiktok", "linkedin"] } = {}) {
    if (typeof window === "undefined") return { events: 0, conversions: 0 };
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    fireMode = true;
    fireTools = new Set(tools);
    fireStats.sent = {};
    fireStats.missing = {};
    let events = 0;
    let conversions = 0;
    try {
        const names = Object.keys(plan.vocab?.events || {}).filter((n) => n !== "page_view" && n !== "generate_lead");
        for (const name of names.length ? names : TEST_EVENTS) {
            onProgress?.({ step: "event", name });
            track(name, { cta_label: "Test", cta_target: "/", block: "test" });
            events += 1;
            await wait(delay);
        }
        for (const c of plan.conversions || []) {
            const t = c.trigger || {};
            const w = t.where || {};
            onProgress?.({ step: "conversion", name: c.id });
            const params = {
                form_name: w.form, intent: w.intent, stage: w.stage, segment: w.segment, block: w.blocks?.[0],
                cta_target: w.ctaTargets?.[0], cta_label: w.ctaLabel || "Test", page_path: w.path || (w.pathPrefix ? `${w.pathPrefix}/` : undefined),
                page_type: w.pageType, percent: w.percent, method: w.method, ...(w.field ? { _values: { [w.field]: w.option } } : {}),
                ...(t.event === "generate_lead" ? { _conversions: [{ id: c.id, tier: c.tier, value: c.value?.mode === "fixed" ? c.value.amount : null, currency: plan.currency }] } : {}),
            };
            const result = track(t.event || "cta_click", params);
            // The trigger could not be reproduced from the plan alone: still send the conversion event itself.
            if (firing("datalayer") && !result?.matched?.some((m) => m.id === c.id)) {
                window.dataLayer = window.dataLayer || [];
                window.dataLayer.push({ event: "conversion", conversion_id: c.id, tier: c.tier, event_id: `test-${newEventId()}:${c.id}`, cms_test: true, debug_mode: true, traffic_type: "internal" });
            }
            conversions += 1;
            await wait(delay);
        }
    } finally {
        fireMode = false;
    }
    return { events, conversions, sent: { ...fireStats.sent }, missing: Object.keys(fireStats.missing) };
}
