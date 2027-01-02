/* =========================================
   Journeys (R36) — the site's own record of every visit: each page, click,
   form step and conversion, how long the page was really read and how far it
   was scrolled. Staff read it in Site tools → Journeys (overview, funnels,
   page-to-page flow, single visits, live).

   Fed by lib/track.js (every event it sends) and lib/trackCapture.js (the
   reading time and scroll of each page when it is left). Nothing to call
   from components.

   Storage (R32): this module writes NOTHING on the visitor's device. With
   analytics consent it sends the intent profile's visitor id, so returning
   visitors are recognised; without it the server joins the pages of a visit
   with a key that changes every day and keeps no IP or user agent.

   Beacon: POST journeys/collect/ (text/plain JSON, sendBeacon), batched for
   two seconds, sent at once for a lead or a purchase, and on page hide.
========================================= */

import { API } from "@/lib/api";
import { getConsent } from "@/lib/consent";
import { visitorId } from "@/lib/intentProfile";

const KEEP = ["page_type", "intent", "block", "item", "form_name", "cta_label", "cta_target", "nav_area", "nav_label",
    "link_domain", "method", "faq_topic", "last_field", "field", "file_ext", "search_term", "percent", "conversions",
    "value", "currency", "item_id", "quantity", "transaction_id",
    // Plain words for each step (Site tools → Journeys): what was clicked and where, the question, the form's progress.
    "block_title", "click_text", "click_kind", "faq_question", "field_label", "last_label", "next_field", "next_label",
    "filled", "fields", "count"];
const NOW = new Set(["generate_lead", "purchase", "begin_checkout", "outbound_click"]);
const CLICK_IDS = ["gclid", "gbraid", "wbraid", "msclkid", "fbclid", "ttclid", "li_fat_id"];
const UTM = ["source", "medium", "campaign", "term", "content"];

const queue = [];
let timer = null;
let tab = "";
let sentContext = false;
let verify = "";

function id() {
    try {
        return crypto.randomUUID().replace(/-/g, "").slice(0, 24);
    } catch {
        return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`;
    }
}

function landingContext() {
    const url = new URL(window.location.href);
    const utm = Object.fromEntries(UTM.map((k) => [k, url.searchParams.get(`utm_${k}`)]).filter(([, v]) => v));
    let ref = "";
    try {
        const r = document.referrer ? new URL(document.referrer) : null;
        if (r && r.host !== window.location.host) ref = `${r.protocol}//${r.host}/`; // the site, never the page
    } catch {
        /* no referrer */
    }
    let tz = "";
    try {
        tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch {
        /* older browsers */
    }
    return { ref, utm, click: CLICK_IDS.filter((k) => url.searchParams.get(k)), lang: navigator.language || "", tz,
             landing: Boolean(Object.keys(utm).length || ref) };
}

function path() {
    return window.location.pathname.replace(/\/+$/, "") || "/";
}

/** One step of the visit. Called by track() with the cleaned event. */
export function journeyRecord(name, params = {}, { verifyToken = "" } = {}) {
    if (typeof window === "undefined") return;
    if (verifyToken) verify = verifyToken;
    const d = {};
    for (const k of KEEP) {
        const v = params[k];
        if (v == null || v === "") continue;
        d[k] = typeof v === "number" || typeof v === "boolean" ? v : String(v).slice(0, 100);
    }
    if (name === "page_view") d.page_title = String(document.title || "").slice(0, 100);
    queue.push({ n: name, p: params.page_path || path(), t: Date.now(), d });
    schedule(NOW.has(name));
}

/** The page is left (navigation, tab hidden or closed): its real reading time, deepest scroll and the last section seen. */
export function journeyLeave(pagePath, seconds, scroll, { lastBlock = "", lastBlockTitle = "" } = {}) {
    if (typeof window === "undefined" || !pagePath) return;
    const d = { ms: Math.round(Math.max(0, seconds) * 1000), scroll: Math.round(scroll || 0) };
    if (lastBlock) d.last_block = String(lastBlock).slice(0, 80);
    if (lastBlockTitle) d.last_block_title = String(lastBlockTitle).slice(0, 100);
    queue.push({ n: "page_leave", p: pagePath, t: Date.now(), d });
    schedule(false);
}

function schedule(now) {
    if (now || queue.length >= 30) return journeyFlush();
    if (!timer) timer = setTimeout(journeyFlush, 2000);
}

export function journeyFlush() {
    clearTimeout(timer);
    timer = null;
    if (!queue.length || typeof window === "undefined") return;
    if (!tab) tab = id();
    const consent = getConsent();
    const body = {
        s: tab, e: queue.splice(0, 40),
        consent: { analytics: Boolean(consent.analytics) },
        k: consent.analytics ? visitorId() || undefined : undefined,
        verify: verify || undefined,
        w: navigator.webdriver && !verify ? true : undefined,
    };
    if (!sentContext) {
        body.c = landingContext();
        sentContext = true;
    }
    const text = JSON.stringify(body);
    const url = `${API}/journeys/collect/`;
    try {
        if (navigator.sendBeacon && navigator.sendBeacon(url, new Blob([text], { type: "text/plain" }))) {
            if (queue.length) journeyFlush();
            return;
        }
    } catch {
        /* fall through */
    }
    fetch(url, { method: "POST", body: text, keepalive: true, headers: { "Content-Type": "text/plain" }, credentials: "include" }).catch(() => {});
    if (queue.length) journeyFlush();
}
