"use client";

import { useEffect } from "react";

import { getConsent, onConsent } from "@/lib/consent";

/* =========================================
   Admin-supplied HTML snippets (SiteSettings.analytics.custom*), inserted as they are.
   Scripts inserted via innerHTML never execute, so each <script> is re-created.

   Consent (R32): nobody can tell what a pasted script does, so whatever can run code or call
   another company (script, iframe, image, embed, on… handlers) waits for marketing consent.
   Someone who knows better says so on the element: data-consent="necessary" (runs at once) or
   data-consent="analytics". <meta>, <style>, plain HTML and JSON-LD never wait.
========================================= */

const ACTIVE = "script, iframe, img, object, embed, video, audio, link";

function needs(node) {
    if (node.nodeType !== 1) return null;
    const own = node.getAttribute("data-consent");
    if (["necessary", "analytics", "marketing"].includes(own)) return own === "necessary" ? null : own;
    const waits = (el) => [...el.attributes].some((a) => /^on/i.test(a.name))
        || (el.matches(ACTIVE) && !(el.matches("script") && /json/i.test(el.type)) && !(el.matches("link") && !/stylesheet|preload|prefetch|preconnect/i.test(el.rel)));
    return [node, ...node.querySelectorAll("*")].some(waits) ? "marketing" : null;
}

const live = (node) => {
    if (node.nodeName !== "SCRIPT") return node;
    const el = document.createElement("script");
    for (const attr of node.attributes) el.setAttribute(attr.name, attr.value);
    el.text = node.textContent;
    return el;
};

export default function RawHtmlInjector({ snippets = [], target = "head", position = "end" }) {
    const key = JSON.stringify(snippets);

    useEffect(() => {
        const parent = target === "head" ? document.head : document.body;
        const inserted = [];
        let waiting = [];
        for (const snippet of JSON.parse(key).filter((s) => typeof s === "string" && s.trim())) {
            const template = document.createElement("template"); // inert: nothing in it loads or runs
            template.innerHTML = snippet;
            for (const node of Array.from(template.content.childNodes)) waiting.push({ node, consent: needs(node) });
        }

        const insert = (c) => {
            const ready = waiting.filter((w) => !w.consent || c[w.consent]);
            waiting = waiting.filter((w) => !ready.includes(w));
            for (const { node } of ready) {
                const el = live(node);
                if (el.dataset) el.dataset.cmsInjected = "1";
                if (position === "start") parent.insertBefore(el, parent.firstChild);
                else parent.appendChild(el);
                inserted.push(el);
            }
        };
        insert(getConsent());
        const stop = onConsent(insert);

        return () => {
            stop();
            inserted.forEach((el) => el.remove());
        };
    }, [key, target, position]);

    return null;
}
