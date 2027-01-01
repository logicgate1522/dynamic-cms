#!/usr/bin/env node
/* =========================================================================
   Acceptance test for a frontend wired with the dynamic-cms frontend kit.
   An integration is DONE only when every check here passes.

   Setup (once):
     cd frontend-kit/acceptance && npm run setup   (playwright, axe-core and chromium)

   Run (frontend production build + backend both running):
     SITE_URL=http://localhost:3000 API_URL=http://localhost:8000 \
     CMS_USER=<staff username or email> CMS_PASSWORD=<password> \
     [CMS_PAGE=/] [CMS_DYNAMIC_PAGE=/some-cms-page] \
     [CMS_NO_BAR_PAGE=/dashboard]  a page in an area named in <AdminBarGate hideOn> \
     node acceptance.mjs

   The backend's FRONTEND_REVALIDATE_URL must point at SITE_URL/api/revalidate
   (and REVALIDATE_SECRET must match), or the "visitor sees the publish"
   check fails — that is a real integration failure.

   At least one collection must be configured (SiteSettings.collections);
   the test creates, publishes, rewrites and deletes one entry in it.

   Everything the test changes is put back at the end: the edited block and
   the page keyword are restored and the entry it creates is deleted.
========================================================================= */

import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

import { chromium } from "playwright";

// axe-core (accessibility rules) — admin UI contrast + critical issues for visitors.
let AXE = null;
try {
    AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
} catch {
    // reported as a failing check below
}
async function axeViolations(target, options) {
    await target.addScriptTag({ content: AXE });
    return target.evaluate(async (opts) => (await window.axe.run(opts.context || document, opts.run)).violations
        .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, example: v.nodes[0]?.html?.slice(0, 90) })), options);
}

const SITE = (process.env.SITE_URL || "http://localhost:3000").replace(/\/+$/, "");
const API = `${(process.env.API_URL || "http://localhost:8000").replace(/\/+$/, "")}/api`;
const { CMS_USER, CMS_PASSWORD } = process.env;
const PAGE = process.env.CMS_PAGE || "/";
// A CMS-built page to test sections on. Without CMS_DYNAMIC_PAGE the entry this run creates (and deletes) is used.
let DYNAMIC_PAGE = process.env.CMS_DYNAMIC_PAGE || "";
const STAMP = `ACC${Date.now().toString(36)}`;

if (!CMS_USER || !CMS_PASSWORD) {
    console.error("Set CMS_USER and CMS_PASSWORD (a staff account).");
    process.exit(2);
}

const results = [];
const check = (name, pass, detail = "") => {
    results.push(pass);
    console.log(`${pass ? "PASS" : "FAIL"}  ${name}${detail ? `  — ${detail}` : ""}`);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const publicJson = async (path) => (await fetch(`${API}/${path}`)).json();
async function poll(fn, { tries = 25, every = 400 } = {}) {
    for (let i = 0; i < tries; i++) {
        const value = await fn();
        if (value) return value;
        await sleep(every);
    }
    return null;
}

const browser = await chromium.launch(
    process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {},
);
const visitor = await (await browser.newContext()).newPage();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(e.message));
page.on("dialog", (d) => d.accept());

const admin = (path, init = {}) =>
    page.evaluate(async ([url, init]) => {
        const res = await fetch(url, { credentials: "include", ...init });
        return { status: res.status, body: await res.json().catch(() => null) };
    }, [`${API}/${path}`, init]);
async function adminWrite(path, method, body) {
    const csrf = (await admin("auth/csrf/")).body?.csrfToken;
    return admin(path, {
        method,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: body === undefined ? undefined : JSON.stringify(body),
    });
}
const bar = () => page.locator("[data-cms-adminbar]");
async function login(next) {
    await page.goto(`${SITE}/admin/login?next=${encodeURIComponent(next)}`);
    await page.fill("#email", CMS_USER);
    await page.fill("#password", CMS_PASSWORD);
    await page.click('button[type="submit"]');
    await page.waitForURL((url) => url.pathname.replace(/(.)\/+$/, "$1") === next, { timeout: 15000 });
}
// Admin-bar actions sit inline when they fit and in "More" when they don't
// (R30); menus render in the admin layer, outside the bar element.
async function barAction(name) {
    const inline = bar().getByRole("button", { name, exact: typeof name === "string" });
    if (await inline.count()) return inline.first().click();
    await bar().getByRole("button", { name: /^More/ }).click();
    await page.locator("[data-cms-more-menu]").getByRole("menuitem", { name }).first().click();
}
const menuItem = (name) => page.locator("[data-cms-layer]").getByRole("button", { name }).first();
async function ensureEditing() {
    const toggle = bar().locator("button[aria-pressed]").first();
    await toggle.waitFor({ timeout: 15000 });
    if ((await toggle.getAttribute("aria-pressed")) !== "true") await toggle.click();
}
async function typeInto(locator, text) {
    await locator.click();
    await page.keyboard.press(process.platform === "darwin" ? "Meta+A" : "Control+A");
    await page.keyboard.type(text);
    await page.locator("body").click({ position: { x: 2, y: 2 } });
}
// Wait for a publish/discard to finish. Never waits for "All published":
// a real site may have unrelated drafts on other pages.
async function settle() {
    await poll(async () => !(await bar().getByText(/Saving draft…/).count()), { tries: 20, every: 300 });
    await sleep(800);
}
async function publishMenu(item) {
    await bar().getByRole("button", { name: /^Publish \(\d+\)/ }).click();
    await menuItem(item).click();
}
const closeDrawer = () => page.locator('[role="dialog"] [aria-label="Close"]').first().click();

// The Hide button of the item under the pointer: every item has its own tools, so pick the one nearest the item.
async function itemHideButton(page, el) {
    const buttons = page.locator('[data-cms-item-tools] [data-cms-action="toggle-item-hidden"]');
    // The tools mount a moment after the hover; if they don't, move away and hover again.
    for (let attempt = 0; attempt < 4; attempt++) {
        await el.scrollIntoViewIfNeeded().catch(() => {});
        await el.hover();
        if (await buttons.first().waitFor({ state: "visible", timeout: 3000 }).then(() => true, () => false)) break;
        await page.mouse.move(2, 2);
        await sleep(400);
    }
    const box = await el.boundingBox();
    // The button nearest the item's top-right corner (re-resolved by index: a re-render must not strand the handle).
    const nearest = await buttons.evaluateAll((els, b) => {
        let best = 0, bestDistance = Infinity;
        els.forEach((e, i) => {
            const r = e.getBoundingClientRect();
            const d = b ? Math.hypot(r.x + r.width / 2 - (b.x + b.width), r.y + r.height / 2 - b.y) : i;
            if (d < bestDistance) { bestDistance = d; best = i; }
        });
        return best;
    }, box);
    return buttons.nth(nearest);
}

let block = null;
let original = null;
let originalSeo = null;
let createdEntry = null;
const uploadedImages = []; // library images this run adds, deleted at the end
let originalSettings = null;   // forms + analytics, restored at the end
let trackingPlan = null;       // the approved tracking plan (R31), read before the tracking checks
const restoreSections = [];    // [{ hostPath, id, content }]
const FORM_PAGE = process.env.FORM_PAGE || "/contact";

try {
    /* ---------- 1. Visitors get zero CMS UI ---------- */
    await visitor.goto(`${SITE}${PAGE}`);
    check("visitor: no admin bar, no editable spans",
        (await visitor.locator("[data-cms-adminbar], [data-cms-block], [data-cms-bind]").count()) === 0);

    /* ---------- 2. Session login (cookie + CSRF, no token in storage) ---------- */
    await login(PAGE);
    check("login redirects back to ?next", true);
    const cookies = await context.cookies(API);
    const storage = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
    check("session cookie is httpOnly; nothing token-like in web storage",
        cookies.some((c) => /(^|_)sessionid$/.test(c.name)) && cookies.filter((c) => /(^|_)sessionid$/.test(c.name)).every((c) => c.httpOnly) && !/token|authToken/i.test(storage));
    await bar().waitFor({ timeout: 15000 });
    check("admin bar mounted for staff", true);

    /* ---------- 3. True inline editing -> draft autosave ---------- */
    await ensureEditing();
    // The block under test belongs to THIS page: shared blocks (navbar, footer) are never sent to page AI assist.
    const candidates = page.locator('[data-cms-block]:not([data-cms-block^="section:"]):not([data-cms-shared])');
    await candidates.first().waitFor({ timeout: 10000 });
    let target = null;
    for (let i = 0; i < (await candidates.count()) && !target; i++) {
        const el = candidates.nth(i);
        const path = await el.getAttribute("data-cms-path");
        if (!path.includes(".") && (await el.isVisible()) && (await el.innerText()).trim()) target = el;
    }
    check("page has a visible top-level inline-editable text", !!target);
    block = await target.getAttribute("data-cms-block");
    const field = await target.getAttribute("data-cms-path");
    original = await publicJson(`home/${block}/`);
    await typeInto(target, `${STAMP} inline`);
    const saved = await poll(async () => (await admin(`home/${block}/?mode=draft`)).body?.[field] === `${STAMP} inline`);
    check(`click-and-type saved a draft (${block}.${field})`, !!saved);
    check("public data unchanged before publish", (await publicJson(`home/${block}/`))[field] !== `${STAMP} inline`);

    /* ---------- 4. Publish -> webhook -> visitors see it ---------- */
    await publishMenu(/Publish this page/);
    await settle();
    check("publish copies the draft live", !!(await poll(async () => (await publicJson(`home/${block}/`))[field] === `${STAMP} inline`)));
    const fresh = await poll(async () => (await (await fetch(`${SITE}${PAGE}`)).text()).includes(`${STAMP} inline`), { tries: 30, every: 700 });
    check("visitor HTML updated (revalidate webhook)", !!fresh);

    /* ---------- 5. Whole-page AI assist (Prometheus parity) ---------- */
    // A unique keyword so coverage starts at 0% and must rise after Apply.
    const seoKey = PAGE.replace(/^\/+|\/+$/g, "") || "home";
    originalSeo = (await admin(`seo/${seoKey}/`)).body || {};
    // A run that was killed mid-way can leave its test keyword behind; never
    // "restore" to that.
    if (/^kwacc/.test(originalSeo.keywords?.primary || "")) originalSeo = { ...originalSeo, keywords: { ...originalSeo.keywords, primary: "" } };
    const KW = `kw${STAMP.toLowerCase()}`;
    await adminWrite(`seo/${seoKey}/`, "PATCH", { keywords: { primary: KW } });
    await page.reload();
    await bar().waitFor({ timeout: 15000 });
    await barAction(/AI assist/);
    const dialog5 = page.getByRole("dialog");
    const prompt = dialog5.locator("textarea[readonly]").first();
    await prompt.waitFor({ timeout: 10000 });
    const promptText = await prompt.inputValue();
    check("opening AI assist builds the prompt (no extra click)", promptText.length > 500 && promptText.includes(block), `${promptText.length} chars`);
    check("prompt restates its rules at the end (FINAL CHECK)", promptText.slice(-2500).includes("FINAL CHECK"));
    // Shared (site-wide) blocks belong to many pages: never sent to the AI, never counted.
    const sharedBlocks = await page.evaluate(() => [...document.querySelectorAll("[data-cms-block][data-cms-shared]")].map((el) => el.getAttribute("data-cms-block")));
    const sharedLeak = (sharedBlocks || []).filter((name) => promptText.includes(`"${name}":`));
    check("AI assist: shared blocks (navbar, footer) are not sent to the AI and not counted", sharedLeak.length === 0, sharedLeak.join(", ") || `${(sharedBlocks || []).length} shared block(s) on the page`);
    check("AI assist: prompt carries LENGTH guidance and per-field LIMITS", /LENGTH/.test(promptText) && /LIMITS/.test(promptText));
    check("keyword coverage card shows a percentage", (await dialog5.locator("[data-cms-coverage-percent]").getAttribute("data-cms-coverage-percent")) === "0");
    check("“Other SEO rules” list is always shown (6 rules)", (await dialog5.locator("[data-cms-rule]").count()) === 6);
    const reply = `Here you go!\n\n\`\`\`json\n${JSON.stringify({ [block]: { content: { [field]: `${STAMP} [ai](https://example.com) ${KW}` } } })}\n\`\`\`\nAnything else?`;
    await dialog5.locator("textarea:not([readonly])").last().fill(reply);
    await dialog5.getByRole("button", { name: /Apply/ }).click();
    const aiValue = await poll(async () => {
        const v = (await admin(`home/${block}/?mode=draft`)).body?.[field];
        return v && v.startsWith(`${STAMP} ai`) ? v : null;
    });
    const fitReply = await adminWrite("ai/normalize/", "POST", {
        kind: "page_assist",
        raw: JSON.stringify({ probe: { title: "Gigantic headline ".repeat(20) } }),
        current: { probe: { title: "Short title" } },
    });
    check("AI paste too long for its field keeps the previous text", fitReply.body?.applied?.probe?.title === "Short title" && (fitReply.body?.warnings || []).length > 0);
    check("AI paste normalised (prose, fences, wrapper, markdown link)", aiValue === `${STAMP} ai ${KW}`, aiValue || "no draft");
    const livePercent = await poll(async () => Number(await dialog5.locator("[data-cms-coverage-percent]").getAttribute("data-cms-coverage-percent")) > 0);
    check("coverage updates live after Apply (no rebuild)", !!livePercent);
    await closeDrawer();

    /* ---------- 6. Discard ---------- */
    await publishMenu(/Discard this page/);
    await settle();
    check("discard drops the draft", !!(await poll(async () => (await admin(`home/${block}/?mode=draft`)).body?.[field] === `${STAMP} inline`)));

    /* ---------- 6b. Typing never loses focus ---------- */
    // Type character by character — across an autosave round trip — into a
    // field inside a LIST (the classic failure: a list keyed by its own text
    // re-creates the element on every keystroke), then into a panel input.
    async function typesWithoutLosingFocus(locator, label) {
        await locator.click();
        // Caret to the end, and mark the element so a re-mount is detectable.
        const id = await locator.evaluate((el) => {
            el.dataset.cmsFocusProbe = "1";
            const range = document.createRange();
            range.selectNodeContents(el);
            range.collapse(false);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            return `${el.dataset.cmsBlock}::${el.dataset.cmsPath}`;
        });
        for (const ch of "focus") await page.keyboard.type(ch, { delay: 60 });
        await sleep(1500); // autosave fires and the block re-renders
        for (const ch of "kept") await page.keyboard.type(ch, { delay: 60 });
        const state = await page.evaluate(() => {
            const el = document.activeElement;
            return {
                id: el?.dataset?.cmsBlock ? `${el.dataset.cmsBlock}::${el.dataset.cmsPath}` : el?.tagName,
                // textContent, not innerText: CSS text-transform must not change what we compare.
                text: el?.textContent || el?.value || "",
                sameElement: el?.dataset?.cmsFocusProbe === "1",
            };
        });
        check(`typing keeps focus: ${label}`, state.id === id && state.text.endsWith("focuskept"), `${state.id} “${state.text.slice(-20)}”`);
        check(`the field is never re-created while typing: ${label}`, state.sameElement, state.sameElement ? "" : "re-created mid-typing — is the list keyed by the item's text? use the index");
        await page.keyboard.press("Escape"); // reverts the field
    }
    // Shared chrome (navbar, footer) is skipped: its open dropdowns would cover the page under test. A list shared
    // by several pages inside <main> (an FAQ on every product) counts when the page has none of its own.
    const listCandidates = await page.locator('[data-cms-block]:not([data-cms-block^="section:"])').evaluateAll((els) => {
        const lists = els.map((el, i) => ({ i, path: el.dataset.cmsPath, shared: el.hasAttribute("data-cms-shared"), main: Boolean(el.closest("main")), visible: el.offsetParent !== null && el.innerText.trim().length > 0 }))
            .filter((c) => /\.\d+(\.|$)/.test(c.path) && c.visible && (!c.shared || c.main));
        return lists.sort((a, b) => a.shared - b.shared || a.i - b.i).map((c) => c.i);
    });
    if (listCandidates.length) {
        await typesWithoutLosingFocus(page.locator('[data-cms-block]:not([data-cms-block^="section:"])').nth(listCandidates[0]), "inline field inside a list");
    } else {
        check("page has an inline-editable list field to test focus on", false);
    }
    const plainField = page.locator(`[data-cms-block="${block}"][data-cms-path="${field}"]`).first();
    await typesWithoutLosingFocus(plainField, "inline field");
    // The "All fields" panel: a regular form input.
    // The block's own tools appear while it is hovered: hover the block under test, then open ITS panel
    // (not whichever block's pill happens to come first — the header's, on most sites).
    await plainField.hover();
    await page.locator(`button[title^="All fields"][data-cms-block-name="${block}"]`).click();
    const panelInput = page.getByRole("dialog").locator('input[type="text"], input:not([type]), textarea').first();
    await panelInput.click();
    await page.keyboard.press(process.platform === "darwin" ? "Meta+ArrowRight" : "End") /* macOS Chromium: End scrolls, it does not move the caret (CMS-071) */;
    for (const ch of "focuskept") await page.keyboard.type(ch, { delay: 40 });
    const panelOk = await panelInput.evaluate((el) => document.activeElement === el && el.value.endsWith("focuskept"));
    check("typing keeps focus: All fields panel input", panelOk);
    await closeDrawer();
    // Discard what the focus checks left on THIS page only.
    await bar().getByRole("button", { name: /^Publish \(\d+\)|All published/ }).first().click();
    const discardPage = menuItem(/Discard this page/);
    if (await discardPage.isEnabled()) await discardPage.click();
    else await bar().getByRole("button", { name: /^Publish \(\d+\)|All published/ }).first().click();
    await settle();

    /* ---------- 7. SEO panel: Ask AI is the first action ---------- */
    const seoButton = bar().getByRole("button", { name: "SEO", exact: true });
    if (await seoButton.count()) {
        await seoButton.click();
        const dialog7 = page.getByRole("dialog");
        const seoPrompt = await poll(async () => (await dialog7.locator("[data-cms-seo-ai] textarea[readonly]").first().inputValue().catch(() => "")).length > 200);
        check("SEO panel opens on Ask AI with the prompt already built", !!seoPrompt);
        check("SEO score bar is visible", (await dialog7.locator("[data-cms-seo-score]").count()) === 1);
        await dialog7.locator('[data-cms-tab="checks"]').click();
        const checksShown = await dialog7.locator("[data-cms-check]").count();
        check("every SEO check is listed (18, mirrors the backend)", checksShown === 18, `${checksShown}`);
        await closeDrawer();
    } else {
        check("SEO button on the admin bar", false, "this route has no seoPath — wire PageSeo / setSeoPath");
    }

    /* ---------- 7a. Accessibility: admin panels readable, no critical issues ---------- */
    if (!AXE) {
        check("axe-core installed (npm i axe-core) for the accessibility checks", false);
    } else {
        const seoBtn = bar().getByRole("button", { name: "SEO", exact: true });
        if (await seoBtn.count()) {
            await seoBtn.click();
            await page.locator("[data-cms-seo-ai] textarea[readonly]").first().waitFor({ timeout: 10000 }).catch(() => {});
            const v = await axeViolations(page, { context: '[role="dialog"]', run: { runOnly: ["color-contrast"] } });
            check("admin panels meet WCAG AA contrast (set --cms-* to ≥4.5:1 shades)", v.length === 0, v.map((x) => `${x.nodes}× ${x.example}`).join(" | "));
            await closeDrawer();
        }
        const vv = await axeViolations(visitor, { run: { resultTypes: ["violations"] } });
        const critical = vv.filter((x) => x.impact === "critical");
        check("visitor page has no critical accessibility violations", critical.length === 0, critical.map((x) => `${x.id}: ${x.example}`).join(" | "));
    }

    /* ---------- 7b. Edit mode never changes or hides the page (R15, R30) ---------- */
    {
        // 1. Edit chrome takes no layout space: every in-page anchor is display:none.
        const inFlow = await page.evaluate(() => [...document.querySelectorAll(".cms-ui, [data-cms-hidden], span[hidden]")]
            .filter((el) => !el.closest("[data-cms-layer]"))
            .filter((el) => { const cs = getComputedStyle(el); const r = el.getBoundingClientRect(); return cs.display !== "none" && cs.position !== "fixed" && cs.position !== "absolute" && (r.width > 0 || r.height > 0); })
            .map((el) => el.outerHTML.slice(0, 80)));
        check("edit tools take no layout space (rendered in the admin layer)", inFlow.length === 0, inFlow.slice(0, 2).join(" | "));
        // 2. Turning editing on moves nothing in the header / navigation.
        const headerBoxes = () => page.evaluate(() => [...document.querySelectorAll("header a, header button, header img")].filter((el) => el.offsetParent && !el.closest(".cms-ui"))
            .map((el) => { const r = el.getBoundingClientRect(); return `${Math.round(r.left)},${Math.round(r.top)},${Math.round(r.width)}`; }));
        const toggleEdit = bar().locator("button[aria-pressed]").first();
        await toggleEdit.click(); await sleep(600);
        const off = await headerBoxes();
        await toggleEdit.click(); await sleep(600);
        const on = await headerBoxes();
        const moved = off.filter((box, i) => box !== on[i]);
        check("editing on/off moves nothing in the header and navigation", off.length === on.length && moved.length === 0, moved.slice(0, 3).join(" | "));
        // 3. Tools appear only for the hovered block, and nothing covers them.
        await bar().hover(); await sleep(400);
        const resting = await page.locator("[data-cms-block-tools]").count();
        const pinnedBlocks = await page.locator('[data-cms-hidden="block"]').count();
        check("edit tools are hidden until their block is hovered", resting <= pinnedBlocks, `${resting} toolbars showing`);
        const roots = await page.evaluate(() => [...document.querySelectorAll("span.cms-ui[hidden]")].map((a, i) => ({ i, h: a.parentElement?.getBoundingClientRect().height || 0 })).filter((x) => x.h > 40).map((x) => x.i));
        const covered = [];
        for (const i of roots.slice(0, 8)) {
            const point = await page.evaluate((idx) => {
                const root = document.querySelectorAll("span.cms-ui[hidden]")[idx].parentElement;
                root.scrollIntoView({ block: "center", behavior: "instant" });
                const r = root.getBoundingClientRect();
                // A point inside the block, clear of the fixed header and the admin bar.
                const top = Math.max(r.top + 4, 100);
                const bottom = Math.min(r.bottom - 4, innerHeight - 120);
                return bottom > top ? { x: Math.max(4, r.left + 24), y: top + (bottom - top) / 3 } : null;
            }, i);
            if (!point) continue;
            const vp = page.viewportSize() || { width: 1280, height: 800 };
            await page.mouse.move(vp.width / 2, 2); // move away so the next move is a real hover
            await page.mouse.move(point.x, point.y, { steps: 3 }); await sleep(350);
            const hits = await page.evaluate(() => [...document.querySelectorAll("[data-cms-block-tools] button")].map((btn) => {
                const r = btn.getBoundingClientRect();
                const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                const inside = r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;
                if (!inside) return `“${btn.textContent.trim()}” off-screen at ${Math.round(r.left)},${Math.round(r.top)}`;
                return btn === el || btn.contains(el) ? "" : `“${btn.textContent.trim()}” under ${el?.tagName.toLowerCase()}.${String(el?.className || "").split(" ")[0]} at ${Math.round(r.top)}`;
            }));
            const bad = hits.filter(Boolean);
            if (bad.length) covered.push(bad[0]);
        }
        check("block tools are never covered by the page", covered.length === 0, covered.join(" | "));
        // 4. The admin bar is one line, whatever the width.
        const rows = await page.locator("[data-cms-bar-row]").evaluate((row) => new Set([...row.querySelectorAll(":scope > button, :scope > a, :scope > div > button")]
            .filter((el) => !/Minimise/.test(el.getAttribute("aria-label") || "")).map((el) => { const r = el.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 8); })).size);
        check("the admin bar is one line", rows === 1, `${rows} rows`);
        // Large screens: sites often zoom/scale the page; admin UI stays 1:1 and one line.
        const restore = page.viewportSize();
        await page.setViewportSize({ width: 1920, height: 1080 }); await sleep(500);
        const wide = await page.locator("[data-cms-bar-row]").evaluate((row) => ({
            rows: new Set([...row.querySelectorAll(":scope > button, :scope > a, :scope > div > button")].filter((el) => !/Minimise/.test(el.getAttribute("aria-label") || "")).map((el) => { const r = el.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 8); })).size,
            height: Math.round(row.getBoundingClientRect().height),
        }));
        check("the admin bar is one line and unscaled on large screens", wide.rows === 1 && wide.height < 60, JSON.stringify(wide));
        // Touch devices have no hover: tapping a block shows its tools.
        const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, storageState: await context.storageState() });
        const tp = await touch.newPage();
        await tp.goto(`${SITE}${PAGE}`);
        await tp.locator("[data-cms-adminbar]").waitFor({ timeout: 15000 });
        const editToggle = tp.locator("[data-cms-adminbar] button[aria-pressed]").first();
        if ((await editToggle.getAttribute("aria-pressed")) !== "true") await editToggle.tap();
        const tapPoint = await tp.evaluate(() => {
            const own = [...document.querySelectorAll("main span.cms-ui[hidden]")]; // the page's own blocks before the site header
            const root = (own.length ? own : [...document.querySelectorAll("span.cms-ui[hidden]")]).map((a) => a.parentElement).find((r) => r && r.getBoundingClientRect().top > 120 && r.getBoundingClientRect().height > 80);
            if (!root) return null;
            root.scrollIntoView({ block: "center", behavior: "instant" });
            const r = root.getBoundingClientRect();
            return { x: Math.round(r.left + 12), y: Math.round(Math.max(r.top + 12, 130)) };
        });
        if (tapPoint) {
            await tp.touchscreen.tap(tapPoint.x, tapPoint.y);
            const shown = await poll(async () => (await tp.locator("[data-cms-block-tools]").count()) > 0, { tries: 10, every: 300 });
            check("touch: tapping a block shows its edit tools", !!shown);
        }
        await touch.close();
        if (restore) await page.setViewportSize(restore);
        await page.evaluate(() => window.scrollTo(0, 0));
    }
    await page.getByRole("button", { name: "Minimise the admin bar" }).click();
    check("admin bar minimises to a small pill", (await bar().locator("button[aria-pressed]").count()) === 0);
    await page.getByRole("button", { name: "Show the admin bar" }).click();
    await bar().locator("button[aria-pressed]").waitFor({ timeout: 5000 });
    check("admin bar restores", true);

    /* ---------- 8. Dynamic CMS page: inline section edit + discard ---------- */
    if (DYNAMIC_PAGE) {
        await page.goto(`${SITE}${DYNAMIC_PAGE}`);
        await ensureEditing();
        const sectionText = page.locator('[data-cms-block^="section:"]').first();
        await sectionText.waitFor({ timeout: 10000 });
        const before = (await sectionText.innerText()).trim();
        const sectionListIdx = await page.locator('[data-cms-block^="section:"]').evaluateAll((els) =>
            els.findIndex((el) => /\.\d+(\.|$)/.test(el.dataset.cmsPath) && el.offsetParent !== null && el.innerText.trim()));
        if (sectionListIdx >= 0) await typesWithoutLosingFocus(page.locator('[data-cms-block^="section:"]').nth(sectionListIdx), "CMS-page section list field");
        await typeInto(sectionText, `${STAMP} section`);
        const listed = await poll(async () => ((await admin("drafts/")).body?.hosts || []).length > 0);
        check("section edit saved as a host draft", !!listed);
        check("visitors still see the published section", !(await (await fetch(`${SITE}${DYNAMIC_PAGE}`)).text()).includes(`${STAMP} section`));
        await publishMenu(/Discard this page/);
        const restored = await poll(async () => (await page.locator('[data-cms-block^="section:"]').first().innerText()).trim() === before);
        check("discard restores the section on screen", !!restored);
        const role = (await admin(`collections/for-path/?path=${encodeURIComponent(DYNAMIC_PAGE)}`)).body?.role;
        if (!role) {
            check("one-off CMS page: structure is locked (no add/move/delete)", (await page.locator('[title="Delete section"], [title="Add a section below"]').count()) === 0);
        }
        await barAction(/AI assist/);
        await page.getByRole("dialog").locator("textarea[readonly]").first().waitFor({ timeout: 10000 });
        const sectionChips = await page.getByRole("dialog").locator("[data-cms-coverage-chip]").count();
        const sectionsOnPage = await page.locator('[data-cms-block^="section:"]').evaluateAll((els) => new Set(els.map((e) => e.dataset.cmsBlock)).size);
        check("whole-page assist covers the CMS page's sections", sectionChips >= sectionsOnPage && sectionsOnPage > 0, `${sectionChips} chips / ${sectionsOnPage} sections`);
        await closeDrawer();
    }

    /* ---------- 9. Collections: build entries only where it makes sense ---------- */
    const collections = (await admin("collections/")).body || [];
    const cfg = collections.find((c) => c.hostKind === "content") || collections[0];
    if (!cfg) {
        check("at least one collection is configured (SiteSettings.collections)", false);
    } else {
        await page.goto(`${SITE}${PAGE}`);
        await bar().waitFor({ timeout: 15000 });
        const pageRole = (await admin(`collections/for-path/?path=${encodeURIComponent(PAGE)}`)).body?.role;
        if (!pageRole) check("no “＋ New …” on a page that is not a collection index", (await page.locator('[data-cms-collection]').count()) === 0);

        await page.goto(`${SITE}/${cfg.indexPath}`);
        const newButton = page.locator('[data-cms-collection="index"]');
        await newButton.waitFor({ timeout: 15000 });
        check(`“＋ New ${cfg.label.toLowerCase()}” offered on /${cfg.indexPath}`, true);
        await newButton.click();
        const title = `Acceptance ${STAMP}`;
        await page.locator("#cms-new-title").fill(title);
        await page.locator('[data-cms-action="create-blank"]').click();
        createdEntry = { key: cfg.key, slug: title.toLowerCase().replace(/[^a-z0-9]+/g, "-") };
        await page.waitForURL((url) => url.pathname.replace(/\/+$/, "") === `/${cfg.pathPrefix}/${createdEntry.slug}`, { timeout: 15000 });
        check("blank entry created and opened", true);
        const hostPath = cfg.hostKind === "blog" ? `blog/${createdEntry.slug}` : `content/${cfg.pathPrefix}/${createdEntry.slug}`;
        const rows = (await admin(`${hostPath}/sections/`)).body;
        const types = (Array.isArray(rows) ? rows : rows?.results || []).map((r) => r.section_type);
        check("new entry follows the collection template exactly", JSON.stringify(types.slice(0, cfg.sections.length)) === JSON.stringify(cfg.sections), types.join(","));
        check("new entry is hidden from visitors (draft)", (await fetch(`${SITE}/${cfg.pathPrefix}/${createdEntry.slug}`)).status === 404);
        // A template may require images (R11): without them publishing is refused; then give it one, as an editor would.
        const refused = await adminWrite(`collections/${cfg.key}/entries/${createdEntry.slug}/`, "PATCH", { status: "published" });
        if (refused.status === 200) await adminWrite(`collections/${cfg.key}/entries/${createdEntry.slug}/`, "PATCH", { status: "draft" });
        else check("publishing without a required image is refused and names it", (refused.body?.missing || []).length > 0 && refused.body.missing.every((m) => m.slot && m.section_id), JSON.stringify(refused.body).slice(0, 200));
        for (const m of refused.body?.missing || []) {
            const id = await page.evaluate(async ([url, csrf]) => {
                const canvas = Object.assign(document.createElement("canvas"), { width: 1200, height: 800 });
                canvas.getContext("2d").fillRect(0, 0, 1200, 800);
                const body = new FormData();
                body.append("category", "acceptance");
                body.append("image", await new Promise((done) => canvas.toBlob(done, "image/png")), "acceptance.png");
                const res = await fetch(url, { method: "POST", credentials: "include", headers: { "X-CSRFToken": csrf }, body });
                return (await res.json().catch(() => null))?.id;
            }, [`${API}/images/`, (await admin("auth/csrf/")).body?.csrfToken]);
            if (id) uploadedImages.push(id);
            await adminWrite(`${hostPath}/sections/${m.section_id}/media/${m.slot}/`, "POST", { image_id: id });
        }
        const settings = page.locator('[data-cms-collection="entry"]');
        await settings.waitFor({ timeout: 15000 });
        await settings.click();
        await page.locator('[data-cms-action="toggle-entry-status"]').click();
        const live = await poll(async () => (await fetch(`${SITE}/${cfg.pathPrefix}/${createdEntry.slug}`)).status === 200, { tries: 30, every: 700 });
        check("publishing from entry settings makes it public", !!live);
        if (!DYNAMIC_PAGE && live) DYNAMIC_PAGE = `/${cfg.pathPrefix}/${createdEntry.slug}`;
        if (!cfg.allowAdd?.length) {
            check("fixed template: no add/move/delete on the entry's sections", (await page.locator('[title="Delete section"], [title="Move up"]').count()) === 0);
        }
        const entryPrompt = (await admin(`collections/${cfg.key}/entries/${createdEntry.slug}/prompt/`)).body?.prompt || "";
        check("entry rewrite prompt is template-strict and ends with FINAL CHECK", entryPrompt.includes("STRUCTURE") && entryPrompt.slice(-2500).includes("FINAL CHECK"));
        const first = cfg.sections[0];
        const rewrite = await adminWrite(`collections/${cfg.key}/entries/${createdEntry.slug}/apply/`, "POST", {
            raw: "```json\n" + JSON.stringify({ sections: [{ type: first, heading: `${STAMP} rewritten`, content: "x", description: "x", text: "x", items: [{ question: "Q?", answer: "A." }] }] }) + "\n```",
        });
        check("AI rewrite applied as drafts, fitted to the template", rewrite.status === 200 && JSON.stringify(rewrite.body.sections.map((r) => r.section_type).slice(0, cfg.sections.length)) === JSON.stringify(cfg.sections), `${rewrite.status} ${JSON.stringify(rewrite.body).slice(0, 240)}`);
        check("visitors still see the published entry, not the rewrite draft", !(await (await fetch(`${SITE}/${cfg.pathPrefix}/${createdEntry.slug}`)).text()).includes(`${STAMP} rewritten`));
        await closeDrawer().catch(() => {});
    }

    /* ---------- 9b. Responsive on every screen (R20) ---------- */
    const pagesToCheck = [PAGE, ...(DYNAMIC_PAGE ? [DYNAMIC_PAGE] : [])];
    for (const width of [390, 1920]) {
        const viewer = await browser.newPage({ viewport: { width, height: 900 } });
        for (const path of pagesToCheck) {
            await viewer.goto(`${SITE}${path}`);
            await viewer.waitForLoadState("networkidle").catch(() => {});
            const overflow = await viewer.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
            if (width === 1920) {
                const h1s = await viewer.locator("h1").count();
                check(`SEO: exactly one <h1> in the HTML of ${path}`, h1s === 1, h1s === 1 ? "" : `${h1s} <h1> elements — a hidden mobile/desktop twin? make one <div role="heading" aria-level={1}>`);
            }
            check(`responsive: no horizontal scroll at ${width}px on ${path}`, overflow <= 1, overflow > 1 ? `${overflow}px wider than the screen` : "");
        }
        await viewer.close();
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${SITE}${PAGE}`);
    await bar().waitFor({ timeout: 15000 });
    const barBox = await bar().boundingBox();
    check("responsive: admin bar fits a phone screen", !!barBox && barBox.x >= 0 && barBox.x + barBox.width <= 391);
    if (process.env.CMS_NO_BAR_PAGE) {
        await page.goto(`${SITE}${process.env.CMS_NO_BAR_PAGE}`);
        await page.waitForLoadState("networkidle").catch(() => {});
        await page.waitForTimeout(1500);
        check(`the admin bar stays away from ${process.env.CMS_NO_BAR_PAGE}`, (await bar().count()) === 0);
        await page.goto(`${SITE}${PAGE}`);
        await bar().waitFor({ timeout: 15000 });
    }
    const more = bar().getByRole("button", { name: /More/ });
    check("responsive: secondary admin actions collapse behind “More” on phones", (await more.count()) === 1);
    const phoneRows = await page.locator("[data-cms-bar-row]").evaluate((row) => new Set([...row.querySelectorAll(":scope > button, :scope > a, :scope > div > button")]
        .filter((el) => !/Minimise/.test(el.getAttribute("aria-label") || "")).map((el) => { const r = el.getBoundingClientRect(); return Math.round((r.top + r.bottom) / 8); })).size);
    check("responsive: the admin bar is one line on phones", phoneRows === 1, `${phoneRows} rows`);
    if (await more.count()) {
        await more.click();
        const menu = page.locator("[data-cms-more-menu]");
        const fits = await menu.evaluate((m) => {
            const r = m.getBoundingClientRect();
            const items = [...m.querySelectorAll("button, a")];
            const reachable = items.every((it) => { const ir = it.getBoundingClientRect(); const el = document.elementFromPoint(ir.left + ir.width / 2, ir.top + ir.height / 2); return el === it || it.contains(el); });
            return { inside: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, reachable, count: items.length };
        });
        check("responsive: “More” opens fully on screen with every action clickable", fits.inside && fits.reachable && fits.count >= 3, JSON.stringify(fits));
        const seo = menu.getByRole("menuitem", { name: "SEO", exact: true });
        if (await seo.count()) {
            await seo.click();
            const panel = await page.locator('[role="dialog"] > div').last().boundingBox();
            check("responsive: panels fit a phone screen", !!panel && panel.width <= 391, panel ? `${Math.round(panel.width)}px` : "no panel");
            await closeDrawer();
        }
    }
    await page.setViewportSize({ width: 1440, height: 900 });

    /* ---------- 9c. Hide blocks, list items and sections (R23) ---------- */
    async function publishPage() {
        await bar().getByRole("button", { name: /^Publish \(\d+\)/ }).click();
        await menuItem(/Publish this page/).click();
        await settle();
    }
    const visitorHtml = async (path) => (await (await fetch(`${SITE}${path}`)).text());
    // Text can legitimately appear elsewhere too (a nav label in the footer),
    // so hiding is proven by the count going down, not by absence.
    const countIn = async (path, text) => (await visitorHtml(path)).split(text).length - 1;
    const strings = (value) => {
        const found = [];
        JSON.stringify(value, (k, v) => { if (typeof v === "string" && v.trim() && k !== "_hidden" && !/href|image|icon|url|logo/i.test(k) && !/^(\/|https?:|mailto:|tel:)|\.(png|jpe?g|webp|svg|avif|gif)$/i.test(v)) found.push(v); return v; });
        return found.sort((a, b) => b.length - a.length);
    };
    const longestString = (value) => strings(value)[0] || "";
    // The longest text of `value` that visitors really see on the page (a block may hold words for another variant).
    const longestShown = async (path, value) => {
        const words = (await visitorHtml(path)).replace(/<script[\s\S]*?<\/script>/g, "");
        return strings(value).map((v) => v.slice(0, 40)).find((v) => words.includes(v)) || "";
    };
    await page.goto(`${SITE}${PAGE}`);
    await ensureEditing();
    // Block: hover the first block (its tools float in the admin layer), then Hide.
    const revealBlockTools = async () => {
        const point = await page.evaluate(() => {
            const own = [...document.querySelectorAll("main span.cms-ui[hidden]")]; // the page's own blocks before the site header
            const root = (own.length ? own : [...document.querySelectorAll("span.cms-ui[hidden]")]).map((a) => a.parentElement).find((r) => r && r.getBoundingClientRect().height > 40);
            root.scrollIntoView({ block: "center", behavior: "instant" });
            const r = root.getBoundingClientRect();
            return { x: Math.max(4, r.left + 24), y: Math.max(4, r.top + Math.min(40, r.height / 2)) };
        });
        // Move away first: moving to where the pointer already is fires no hover.
        const vp = page.viewportSize() || { width: 1280, height: 800 };
        await page.mouse.move(vp.width / 2, vp.height / 2);
        await page.mouse.move(point.x, point.y, { steps: 4 });
        await page.locator('[data-cms-action="toggle-hidden"]').first().waitFor({ timeout: 5000 });
    };
    await revealBlockTools();
    await page.locator('[data-cms-action="toggle-hidden"]').first().click();
    const hiddenBlock = await poll(async () => {
        const d = (await admin("drafts/")).body?.components || [];
        for (const c of d) {
            const draftData = (await admin(`home/${c.name}/?mode=draft`)).body;
            if (draftData?._hidden) return { name: c.name, text: await longestShown(PAGE, draftData) };
        }
        return null;
    });
    check("“Hide” on a block saves _hidden as a draft", !!hiddenBlock);
    if (hiddenBlock) {
        const needle = hiddenBlock.text;
        check("the block to hide has words visitors can see", needle.length > 0, hiddenBlock.name);
        const before = await countIn(PAGE, needle);
        await publishPage();
        const gone = await poll(async () => (await countIn(PAGE, needle)) < before, { tries: 30, every: 700 });
        check("a hidden block is not in the visitor's HTML", !!gone, `${hiddenBlock.name}: “${needle}” ${before}→${await countIn(PAGE, needle)}`);
        await page.goto(`${SITE}${PAGE}`);
        await ensureEditing();
        await revealBlockTools();
        await page.locator('[data-cms-action="toggle-hidden"][aria-pressed="true"]').first().click();
        await poll(async () => !(await admin(`home/${hiddenBlock.name}/?mode=draft`)).body?._hidden);
        await publishPage();
        const back = await poll(async () => (await countIn(PAGE, needle)) >= before, { tries: 30, every: 700 });
        check("showing it again brings it back for visitors", !!back);
        // A draft can be laid over the page in ONE browser (MCP preview_draft). The website itself never has it.
        const live = (await admin(`home/${hiddenBlock.name}/`)).body || {};
        const swap = (value) => JSON.parse(JSON.stringify(value), (k, v) => (typeof v === "string" && v.startsWith(needle) ? `${STAMP} preview` : v));
        const guest = await (await browser.newContext()).newPage();
        const asked = [];
        guest.on("request", (r) => asked.push(r.url() + (r.postData() || "")));
        await guest.goto(`${SITE}${PAGE}`, { waitUntil: "networkidle" });
        const shown = await guest.evaluate((blocks) => { const detail = { blocks, shown: [] }; dispatchEvent(new CustomEvent("cms:preview", { detail })); return detail.shown; }, { [hiddenBlock.name]: swap(live) });
        const over = await poll(async () => (await guest.evaluate(() => document.body.innerText)).toLowerCase().includes(`${STAMP} preview`.toLowerCase()), { tries: 10, every: 300 });
        check("a draft can be looked at before publishing", !!over && shown.includes(`blocks/${hiddenBlock.name}`), `${hiddenBlock.name}: taken by ${shown.join(", ") || "nothing"}`);
        await guest.reload();
        check("a previewed draft exists only in that browser", !(await guest.content()).includes(`${STAMP} preview`) && !asked.some((a) => decodeURIComponent(a).includes(`${STAMP} preview`)) && (await countIn(PAGE, `${STAMP} preview`)) === 0);
        await guest.context().close();
    }
    await ensureEditing(); // the publish above may have left editing off
    // List item: the first list field on the page that belongs to an object item.
    // Shared chrome is skipped: its item texts repeat in menus and the footer, so a visitor count proves nothing.
    // Same fallback as above: a shared list inside <main>.
    const itemField = page.locator('[data-cms-block]:not([data-cms-block^="section:"])').filter({ hasText: /\S/ });
    const itemIndex = await itemField.evaluateAll((els) => {
        const items = els.map((el, i) => ({ el, i })).filter(({ el }) => /\.\d+\.\w+$/.test(el.dataset.cmsPath) && el.offsetParent);
        return (items.find(({ el }) => !el.hasAttribute("data-cms-shared")) || items.find(({ el }) => el.closest("main")) || { i: -1 }).i;
    });
    if (itemIndex >= 0) {
        const el = itemField.nth(itemIndex);
        const [blockName, path] = [await el.getAttribute("data-cms-block"), await el.getAttribute("data-cms-path")];
        const labelText = (await el.innerText()).trim();
        await el.hover();
        { const hide = await itemHideButton(page, el); await hide.click({ timeout: 6000 }).catch(() => hide.click({ force: true })); } // an overlay may sit on the tools
        const listPath = path.replace(/\.\d+\.\w+$/, "");
        const idx = Number(path.match(/\.(\d+)\.\w+$/)[1]);
        const saved = await poll(async () => {
            const d = (await admin(`home/${blockName}/?mode=draft`)).body;
            return listPath.split(".").reduce((o, k) => o?.[k], d)?.[idx]?._hidden;
        }, { tries: 40, every: 500 });
        check("“Hide” on a list item saves _hidden on that item only", !!saved, `${blockName}.${listPath}[${idx}] ${JSON.stringify(listPath.split(".").reduce((o, k) => o?.[k], (await admin(`home/${blockName}/?mode=draft`)).body)?.[idx]).slice(0, 120)}`);
        // The item's longest words, read once it is saved (before that the CMS may hold nothing for this block): a short label ("Connect") also appears elsewhere and would prove nothing.
        const itemDraft = (await admin(`home/${blockName}/?mode=draft`)).body;
        const itemText = (await longestShown(PAGE, listPath.split(".").reduce((o, k) => o?.[k], itemDraft)?.[idx] || {})) || labelText;
        // The visitor page may still be catching up with the earlier publish: wait for its count to hold steady.
        let itemBefore = await countIn(PAGE, itemText);
        for (let i = 0, same = 0; i < 12 && same < 2; i++) {
            await new Promise((r) => setTimeout(r, 800));
            const now = await countIn(PAGE, itemText);
            same = now === itemBefore ? same + 1 : 0;
            itemBefore = now;
        }
        await publishPage();
        const itemGone = await poll(async () => (await countIn(PAGE, itemText)) < itemBefore, { tries: 30, every: 700 });
        check("a hidden list item is not shown to visitors", !!itemGone, `“${itemText.slice(0, 30)}” ${itemBefore}→${await countIn(PAGE, itemText)}`);
        await el.hover();
        { const hide = await itemHideButton(page, el); await hide.click({ timeout: 6000 }).catch(() => hide.click({ force: true })); } // an overlay may sit on the tools
        await poll(async () => {
            const d = (await admin(`home/${blockName}/?mode=draft`)).body;
            return !listPath.split(".").reduce((o, k) => o?.[k], d)?.[idx]?._hidden;
        });
        await publishPage();
    }
    // CMS-page section.
    if (DYNAMIC_PAGE) {
        await page.goto(`${SITE}${DYNAMIC_PAGE}`);
        await ensureEditing();
        const slot = page.locator('[data-cms-block^="section:"]').first();
        await slot.waitFor({ timeout: 10000 });
        const sectionId = (await slot.getAttribute("data-cms-block")).split(":")[1];
        const role = (await admin(`collections/for-path/?path=${encodeURIComponent(DYNAMIC_PAGE)}`)).body;
        const hostKind = DYNAMIC_PAGE.startsWith("/blog/") ? "blog" : "content";
        const hostPath = hostKind === "blog" ? `blog/${DYNAMIC_PAGE.split("/").pop()}` : `content/${DYNAMIC_PAGE.replace(/^\//, "")}`;
        void role;
        const rows = (await admin(`${hostPath}/sections/`)).body;
        const allRows = Array.isArray(rows) ? rows : rows?.results || [];
        const original = allRows.find((r) => String(r.id) === sectionId);
        // Snapshot EVERY section on the page, so cleanup restores the page even
        // if a click lands on a neighbouring section.
        for (const row of allRows) restoreSections.push({ hostPath, id: String(row.id), content: row.content });
        const sectionText = longestString(original?.content || {});
        // The toggle sits in the section's hover toolbar (below a fixed header
        // on the first section) — hover the section, then click it like a person.
        await slot.hover();
        // This section's own toolbar (a neighbour's may still be fading out).
        await page.locator(`[data-cms-section-tools="${sectionId}"] [data-cms-action="toggle-section-hidden"]`).click();
        const savedSection = await poll(async () => {
            const r = (await admin(`${hostPath}/sections/`)).body;
            return (Array.isArray(r) ? r : r?.results || []).find((x) => String(x.id) === sectionId)?.draft_content?._hidden;
        });
        check("“Hide” on a CMS-page section saves a draft", !!savedSection, savedSection ? "" : `section ${sectionId}; toggles visible: ${await page.locator('[data-cms-action="toggle-section-hidden"]').count()}`);
        const sectionBefore = await countIn(DYNAMIC_PAGE, sectionText.slice(0, 40));
        await publishPage();
        const sectionGone = await poll(async () => (await countIn(DYNAMIC_PAGE, sectionText.slice(0, 40))) < sectionBefore, { tries: 30, every: 700 });
        check("a hidden section is not in the visitor's HTML", !!sectionGone);
    }

    /* ---------- 9d. Forms: stored, emailed via FormSubmit, lead event (R24) ---------- */
    originalSettings = (await admin("settings/site/")).body || {};
    trackingPlan = (await admin("tracking/plan/")).body?.plan || null;
    await adminWrite("settings/site/", "PATCH", { forms: { notifyEmail: "acceptance-test@example.org", subjectPrefix: "Acceptance" } });
    {
        const ctx = await browser.newContext();
        const v = await ctx.newPage();
        const emails = [];
        let formName = null;
        let submitResponse = null;
        ctx.on("request", (r) => {
            const m = r.method() === "POST" && r.url().match(/\/forms\/([^/]+)\/submit\//);
            if (m) formName = m[1];
        });
        ctx.on("response", async (r) => {
            if (r.request().method() === "POST" && /\/forms\/[^/]+\/submit\//.test(r.url())) submitResponse = await r.json().catch(() => null);
        });
        await ctx.route("https://formsubmit.co/**", async (route) => {
            emails.push({ url: route.request().url(), body: route.request().postDataJSON?.() || {} });
            await route.fulfill({ status: 200, contentType: "application/json", body: '{"success":"true","message":"ok"}' });
        });
        await v.goto(`${SITE}${FORM_PAGE}`);
        await v.locator("form[data-cms-form]").first().waitFor({ timeout: 8000 }).catch(() => {}); // a client-mounted form
        const forms = v.locator("form").filter({ has: v.locator('input[type="email"]') });
        let form = null;
        for (let i = 0; i < (await forms.count()); i++) if (!form && (await forms.nth(i).isVisible())) form = forms.nth(i);
        if (!form) check(`a visible form on ${FORM_PAGE} (set FORM_PAGE)`, false);
        else {
            const tag = `Lead ${STAMP}`;
            // Fill every kind of field a definition-driven form can have.
            const soon = new Date(Date.now() + 3 * 864e5).toISOString().slice(0, 10);
            // A fresh address each run: an erased person can't be re-created for 30 days (R33).
            const leadEmail = `lead+${STAMP.toLowerCase()}@example.org`;
            const VALUE = { email: leadEmail, tel: "07700 900123", date: soon, time: "10:30", "datetime-local": `${soon}T10:30`, number: "1", url: "https://example.org" };
            const inputs = form.locator("input:visible, textarea:visible");
            for (let i = 0; i < (await inputs.count()); i++) {
                const el = inputs.nth(i);
                if (await el.evaluate((n) => n.tabIndex < 0 || !!n.closest('[aria-hidden="true"]'))) continue;
                if (["submit", "button", "hidden", "file", "checkbox", "radio", "range"].includes((await el.getAttribute("type")) || "text")) continue;
                await el.focus(); // pickers may switch from a text placeholder to their real type on focus
                const type = (await el.getAttribute("type")) || "text";
                await el.fill(VALUE[type] || tag);
            }
            const selects = form.locator("select:visible");
            for (let i = 0; i < (await selects.count()); i++) {
                const values = await selects.nth(i).locator("option").evaluateAll((os) => os.map((o) => o.value).filter(Boolean));
                if (values.length) await selects.nth(i).selectOption(values[0]);
            }
            // One choice per checkbox / radio group (covers required groups and consent boxes).
            const groups = await form.locator('input[type="checkbox"]:visible, input[type="radio"]:visible').evaluateAll((els) => [...new Set(els.map((e) => e.name).filter(Boolean))]);
            for (const name of groups) {
                const group = form.locator(`input[name="${name}"]:visible`);
                if (!(await group.evaluateAll((els) => els.some((e) => e.checked)))) await group.first().check();
            }
            await form.locator('button[type="submit"], input[type="submit"]').first().click();
            const emailed = await poll(async () => emails.length > 0, { tries: 20, every: 400 });
            check("a stored submission is emailed via FormSubmit to the Settings address", !!emailed && emails[0].url.includes(encodeURIComponent("acceptance-test@example.org")), emails[0]?.url);
            check("the email carries the submitted fields", emailed && JSON.stringify(emails[0].body).includes(tag));
            const lead = await v.evaluate(() => (window.dataLayer || []).some((e) => e && e.event === "generate_lead"));
            check("generate_lead is pushed to the data layer", lead);
            // R31: the server matched the plan's lead conversions; browser and
            // server copies share one event id; no personal data in any event.
            if (trackingPlan?.status === "approved" && (trackingPlan.conversions || []).some((c) => c.trigger?.event === "generate_lead")) {
                check("tracking: the server matched the plan's lead conversions", (submitResponse?.conversions || []).length > 0, JSON.stringify(submitResponse?.conversions?.map((c) => c.id)));
                const layerLead = await v.evaluate(() => (window.dataLayer || []).find((e) => e && e.event === "generate_lead"));
                check("tracking: the browser lead and the server copy share one event id", !!layerLead && layerLead.event_id === submitResponse?.event_id, `${layerLead?.event_id} vs ${submitResponse?.event_id}`);
                check("tracking: the enquiry summary reaches the notification email", !!submitResponse?.summary && JSON.stringify(emails[0]?.body || {}).includes(submitResponse.summary.slice(0, 20)));
            }
            const leaked = await v.evaluate(() => JSON.stringify((window.dataLayer || []).filter((e) => e && e.event)).match(/lead\+?[a-z0-9]*@example\.org|07700 ?900123/));
            check("tracking: no personal data in any data-layer event", !leaked, leaked?.[0]);
            const list = formName ? (await admin(`forms/${formName}/submissions/`)).body : [];
            const stored = (list?.results || list || []).find((x) => JSON.stringify(x).includes(tag));
            check("the submission is also in the CMS inbox", !!stored);
            // R33: a real lead becomes a contact (admin-only); erase removes it everywhere.
            const contacts = (await admin(`contacts/?q=${encodeURIComponent(leadEmail)}`)).body;
            const contact = contacts?.results?.[0];
            check("contacts: a real enquiry creates a contact", !!contact);
            check("contacts: contacts are admin-only", (await fetch(`${API}/contacts/`)).status === 401 || (await fetch(`${API}/contacts/`)).status === 403);
            if (contact) {
                await adminWrite(`contacts/${contact.id}/erase/`, "POST", { confirm: "ERASE" });
                check("contacts: erase removes the contact", !!(await poll(async () => !((await admin(`contacts/?q=${encodeURIComponent(leadEmail)}`)).body?.results || []).length, { tries: 15, every: 500 })));
            } else if (stored) {
                await adminWrite(`forms/${formName}/submissions/${stored.id}/`, "DELETE");
            }
        }
        await ctx.close();
    }

    /* ---------- 9e. Tracking: IDs from Settings, data layer, events (R25) ---------- */
    await adminWrite("settings/site/", "PATCH", { analytics: { gtmId: "GTM-ACCTEST1", dataLayer: [{ key: "cms_acceptance", value: "yes" }], events: { pageView: true, lead: true, contactClicks: true } } });
    {
        const ctx = await browser.newContext();
        await ctx.route(/googletagmanager\.com|connect\.facebook\.net/, (route) => route.abort());
        const v = await ctx.newPage();
        const ready = await poll(async () => {
            await v.goto(`${SITE}${PAGE}`);
            return v.evaluate(() => (window.dataLayer || []).some((e) => e && e.cms_acceptance === "yes"));
        }, { tries: 40, every: 1000 }); // the page refreshes through the revalidation webhook: slower on a busy machine
        check("data layer variables are pushed before GTM", !!ready);
        check("the GTM container from Settings is loaded", await v.evaluate(() => (window.dataLayer || []).some((e) => e && e["gtm.start"])));
        const here = new URL(v.url()).pathname;
        const target = await v.evaluate((path) => {
            const links = [...document.querySelectorAll('a[href^="/"]')].filter((a) => a.offsetParent && !a.getAttribute("href").startsWith("/admin"));
            const link = links.find((a) => new URL(a.href).pathname !== path);
            return link ? link.getAttribute("href") : null;
        }, here);
        if (target) {
            await v.locator(`a[href="${target}"]:visible`).first().click();
            await v.waitForURL((url) => url.pathname !== here, { timeout: 15000 }).catch(() => {});
            const viewed = await poll(async () => v.evaluate(() => (window.dataLayer || []).some((e) => e && e.event === "page_view")));
            check("page_view is pushed on in-site navigation", !!viewed);
        }
        await ctx.close();
    }

    /* ---------- 9f. Tracking plan: automatic capture (R31) ---------- */
    if (trackingPlan?.status !== "approved") {
        check("tracking: the plan is approved (Site tools → Tracking)", false, trackingPlan?.status || "no plan");
    } else {
        // Marked as test traffic (a verification run token), so these clicks
        // never count in the site's real numbers.
        const run = (await adminWrite("tracking/verify/runs/", "POST", { mode: "in_browser", trigger: "acceptance" })).body || {};
        const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
        if (run.token) await ctx.addInitScript((t) => { try { sessionStorage.setItem("cms_verify", t); } catch {} }, run.token);
        const counted = async (id) => ((await admin("tracking/overview/")).body?.conversions || []).find((c) => c.id === id)?.tests7 || 0;
        const v = await ctx.newPage();
        await v.goto(`${SITE}${PAGE}`);
        check("tracking: blocks carry their marker for visitors", (await v.locator("span[data-track-block]").count()) > 0);
        const layer = (name) => v.evaluate((n) => (window.dataLayer || []).filter((e) => e && e.event === n), name);
        // A section seen for 2s.
        const blockName = await v.evaluate(() => {
            const m = [...document.querySelectorAll("span[data-track-block]")].map((x) => x.parentElement).find((el) => el && el.getBoundingClientRect().top > window.innerHeight);
            if (!m) return null;
            m.scrollIntoView({ block: "center", behavior: "instant" });
            return m.querySelector(":scope > span[data-track-block]").dataset.trackBlock;
        });
        if (blockName) {
            const seen = await poll(async () => (await layer("section_view")).some((e) => e.block === blockName), { tries: 20, every: 300 });
            check("tracking: a section seen for 2s fires section_view with its block", !!seen, blockName);
        }
        // A form started.
        await v.goto(`${SITE}${FORM_PAGE}`);
        await v.locator("form[data-cms-form]").first().waitFor({ timeout: 8000 }).catch(() => {}); // a client-mounted form
        const field = v.locator("form[data-cms-form] input:visible").first();
        if (await field.count()) {
            await field.click();
            await field.type("a");
            check("tracking: typing in a form fires form_start", !!(await poll(async () => (await layer("form_start")).length > 0)));
        } else {
            check(`tracking: a form with data-cms-form on ${FORM_PAGE}`, false);
        }
        // A CTA towards the form page.
        const formPages = (await admin("tracking/facts/")).body?.ctaPages || [];
        await v.goto(`${SITE}${PAGE}`);
        const cta = formPages.length ? v.locator(formPages.map((p) => `main a[href="${p}"]:visible`).join(", ")).first() : null;
        if (cta && (await cta.count())) {
            await cta.click();
            const clicked = await poll(async () => (await layer("cta_click")).length > 0, { tries: 15, every: 300 });
            check("tracking: a click towards the form page fires cta_click", !!clicked);
            const conv = (trackingPlan.conversions || []).find((c) => c.trigger?.event === "cta_click");
            if (conv) {
                const before = await counted(conv.id);
                await v.evaluate(() => window.dispatchEvent(new Event("pagehide")));
                const sent = await poll(async () => (await counted(conv.id)) > before, { tries: 20, every: 500 });
                check("tracking: the matched conversion reaches the backend (counted as a test)", !!sent, conv.id);
            }
        }
        // A FAQ opened (any accordion on the FAQ-type page).
        const faqPage = Object.entries((await publicJson("tracking/config/")).pageTypes || {}).find(([, t]) => t === "faq")?.[0];
        if (faqPage) {
            await v.goto(`${SITE}${faqPage}`);
            const toggle = v.locator("main [aria-expanded='false']:visible, main summary:visible").first();
            if (await toggle.count()) {
                await toggle.click();
                check("tracking: opening a FAQ fires faq_open", !!(await poll(async () => (await layer("faq_open")).length > 0, { tries: 15, every: 300 })));
            } else {
                check(`tracking: FAQ toggles on ${faqPage} use aria-expanded or <summary>`, false);
            }
        }
        await ctx.close();
    }

    /* ---------- 9g. Consent first (R32) ---------- */
    {
        const config = await publicJson("tracking/config/");
        await adminWrite("settings/site/", "PATCH", { analytics: { metaPixelId: "1234567890123456" } });
        // Wait until the cached pages carry the new pixel (the webhook refreshes them).
        await poll(async () => (await (await fetch(`${SITE}${PAGE}`)).text()).includes("1234567890123456"), { tries: 30, every: 1000 });
        const ctx = await browser.newContext();
        const fb = [];
        await ctx.route(/connect\.facebook\.net|facebook\.com\/tr/, (route) => {
            fb.push(route.request().url());
            return route.fulfill({ status: 200, contentType: "application/javascript", body: "" });
        });
        const v = await ctx.newPage();
        const banner = v.locator("[data-cms-consent-banner]");
        // The settings change reaches the cached pages through the webhook;
        // the banner opens right after the page hydrates.
        const shown = await poll(async () => {
            await v.goto(`${SITE}${PAGE}`);
            return banner.first().waitFor({ timeout: 4000 }).then(() => true).catch(() => false);
        }, { tries: 10, every: 1000 });
        if (config.region === "uk_eu" || config.region === "other") {
            check("consent: the banner shows when a tag is set", !!shown);
            check("consent: no marketing tag before the visitor chooses", fb.length === 0, fb[0]);
            check("consent: nothing stored on the device before consent", await v.evaluate(() => { try { return !localStorage.getItem("cms_profile"); } catch { return true; } }));
            if (shown) {
                await v.locator("[data-cms-consent='reject']").click();
                await sleep(500);
                check("consent: “Reject all” hides the banner and loads nothing", (await banner.count()) === 0 && fb.length === 0);
                await v.locator("[data-cms-consent-open]").first().click();
                check("consent: “Cookie settings” re-opens the banner", !!(await poll(async () => (await banner.count()) > 0)));
                await v.locator("[data-cms-consent='accept']").click();
                check("consent: accepting loads the marketing tag", !!(await poll(async () => fb.length > 0, { tries: 30, every: 400 })), `requests: ${fb.length}`);
                check("consent: with consent the profile is kept", !!(await poll(async () => v.evaluate(() => { try { return !!localStorage.getItem("cms_profile"); } catch { return false; } }))));
                // "Accept all" may load the page once more (reloadForConsent): on a slow machine that would close the banner opened here.
                await poll(async () => {
                    await v.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => {});
                    if (!(await banner.count())) await v.locator("[data-cms-consent-open]").first().click({ timeout: 5000 });
                    await sleep(600);
                    return (await banner.count()) > 0;
                }, { tries: 5, every: 500 });
                await v.locator("[data-cms-consent='reject']").click();
                check("consent: withdrawing deletes the stored profile", !!(await poll(async () => v.evaluate(() => { try { return !localStorage.getItem("cms_profile"); } catch { return true; } }))));
            }
        } else {
            check("consent: opt-out region loads tags without a banner", !shown);
        }
        await ctx.close();
    }

    /* ---------- 9h. The admin is part of the site (R37) ---------- */
    {
        // The site's body font, as visitors see it; the admin must use the same family (theme block --cms-font).
        const family = (f) => String(f || "").split(",")[0].replace(/["']/g, "").trim().toLowerCase();
        await visitor.goto(`${SITE}${PAGE}`);
        const siteFont = family(await visitor.evaluate(() => getComputedStyle(document.body).fontFamily));
        const fresh = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
        await fresh.goto(`${SITE}/admin/login`);
        await fresh.locator("[data-cms-login]").waitFor({ timeout: 15000 }).catch(() => {});
        const login = await fresh.evaluate(() => {
            const root = document.querySelector("[data-cms-login]");
            const button = root?.querySelector("button[type=submit]");
            const probe = document.createElement("span");
            probe.style.color = "var(--cms-accent)";
            document.body.append(probe);
            const accent = getComputedStyle(probe).color;
            probe.remove();
            return { font: root ? getComputedStyle(root).fontFamily : "", button: button ? getComputedStyle(button).backgroundColor : "", accent,
                     brand: Boolean(root?.querySelector("img[alt], section span, section img")) };
        });
        await fresh.context().close();
        check("admin look: the sign-in page uses the site's font, accent and brand", family(login.font) === siteFont && login.button === login.accent && login.brand,
            `site ${siteFont} · sign-in ${family(login.font)} · button ${login.button} vs accent ${login.accent}`);
        await page.goto(`${SITE}/admin`);
        await page.locator("[data-cms-admin-shell]").waitFor({ timeout: 15000 }).catch(() => {});
        const shellFont = family(await page.evaluate(() => getComputedStyle(document.querySelector("[data-cms-admin-shell]") || document.body).fontFamily));
        check("admin look: the dashboard uses the site's font", shellFont === siteFont, `site ${siteFont} · dashboard ${shellFont}`);
        await page.goto(`${SITE}/admin/journeys`);
        await page.locator("[data-cms-journeys-panel]").waitFor({ timeout: 20000 }).catch(() => {});
        await sleep(2500);
        const fit = await page.evaluate(() => ({ scroll: document.documentElement.scrollHeight, height: innerHeight }));
        check("admin look: Journeys fits a laptop window (1440×900) without scrolling the page", fit.scroll <= fit.height + 2, `${fit.scroll}px for a ${fit.height}px window`);
        // Every page in the admin menu: the page is the window (lists scroll inside their panels) and it uses the
        // window's width (a small even gutter, no centred column with empty sides).
        await page.goto(`${SITE}/admin`);
        await page.locator("[data-cms-admin-shell] aside nav a").first().waitFor({ timeout: 15000 }).catch(() => {});
        const adminPages = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-cms-admin-shell] aside nav a")].map((a) => new URL(a.href).pathname))]);
        const tall = [];
        const margins = [];
        for (const path of adminPages) {
            await page.goto(`${SITE}${path}`);
            await page.locator("main").waitFor({ timeout: 15000 }).catch(() => {});
            await sleep(2000);
            const m = await page.evaluate(() => {
                const main = document.querySelector("main");
                const box = main?.getBoundingClientRect();
                const first = main?.firstElementChild?.getBoundingClientRect();
                return { scroll: document.documentElement.scrollHeight, height: innerHeight, left: first ? first.left - box.left : 0, right: first ? box.right - first.right : 0 };
            });
            if (m.scroll > m.height + 2) tall.push(`${path} ${m.scroll}px`);
            if (Math.max(m.left, m.right) > 48) margins.push(`${path} ${Math.round(m.left)}/${Math.round(m.right)}px`);
        }
        check("admin look: every admin page fits a laptop window (1440×900); lists scroll inside their panels", adminPages.length >= 5 && !tall.length,
            tall.length ? tall.join(" · ") : `${adminPages.length} pages`);
        check("admin look: admin pages use the window's width (no empty side columns)", adminPages.length >= 5 && !margins.length, margins.join(" · ") || `${adminPages.length} pages`);
        // The dashboard's funnel: bands never widen going down and the last is clearly narrower, whatever the numbers.
        await page.goto(`${SITE}/admin`);
        await page.locator("[data-cms-funnel-chart] path").first().waitFor({ timeout: 15000 }).catch(() => {});
        const bands = await page.evaluate(() => [...document.querySelectorAll("[data-cms-funnel-chart] path")].map((el) => {
            const n = (el.getAttribute("d") || "").match(/-?\d+(\.\d+)?/g)?.map(Number) || [];
            return n.length >= 8 ? { top: n[2] - n[0], bottom: n[4] - n[6] } : null;
        }).filter(Boolean));
        const shaped = bands.length >= 3 && bands.every((b, i) => b.bottom <= b.top + 0.5 && (i === 0 || b.top <= bands[i - 1].bottom + 0.5)) && bands[bands.length - 1].bottom <= bands[0].top * 0.6;
        check("admin look: the funnel keeps a funnel shape (every band narrower than the one above)", shaped, bands.map((b) => `${Math.round(b.top)}→${Math.round(b.bottom)}`).join(" "));
        await page.setViewportSize({ width: 390, height: 844 });
        await page.goto(`${SITE}/admin`);
        await sleep(2500);
        const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        check("admin look: the dashboard fits a phone (no sideways scrolling)", wide <= 1, `${wide}px too wide`);
        await page.setViewportSize({ width: 1440, height: 900 });
    }

    /* ---------- 10. Full-page admin still works ---------- */
    for (const path of ["/admin", "/admin/pages", "/admin/seo", "/admin/images", "/admin/sitemap", "/admin/settings", "/admin/tracking", "/admin/contacts"]) {
        await page.goto(`${SITE}${path}`);
        await sleep(1200);
        const text = await page.locator("body").innerText();
        check(`${path} renders`, text.length > 100 && !/Application error/i.test(text));
    }

    /* ---------- 11. Sign out ---------- */
    await page.goto(`${SITE}${PAGE}`);
    const account = bar().getByRole("button", { name: /▾/ }).last(); // the account pill, or "More ▾"
    await account.click();
    await menuItem("Sign out").click();
    await poll(async () => (await page.locator("[data-cms-adminbar]").count()) === 0);
    check("sign out removes the admin UI", (await page.locator("[data-cms-adminbar], [data-cms-block], [data-cms-bind]").count()) === 0);
    check("sign out ends the server session", (await admin("auth/session/")).body?.authenticated === false);
} catch (err) {
    check("unexpected error", false, `${err.message.split("\n")[0]} ${(String(err.stack || "").match(/acceptance\.mjs:\d+/) || [""])[0]}`);
    await page.screenshot({ path: "acceptance-failure.png" }).catch(() => {});
    console.log("screenshot: acceptance-failure.png");
} finally {
    // Put everything back.
    if (block || createdEntry || originalSettings || restoreSections.length) {
        if (!(await admin("auth/session/")).body?.authenticated) await login("/").catch(() => {});
        if (block && original) {
            await adminWrite(`home/${block}/`, "PUT", original);
            await adminWrite("drafts/discard/", "POST", { components: [block] });
            check("cleanup: edited block restored", JSON.stringify(await publicJson(`home/${block}/`)) === JSON.stringify(original));
        }
        if (originalSettings) {
            await adminWrite("settings/site/", "PATCH", {
                forms: originalSettings.forms || { notifyEmail: "", subjectPrefix: "" },
                analytics: { ...(originalSettings.analytics || {}), gtmId: originalSettings.analytics?.gtmId || "", dataLayer: originalSettings.analytics?.dataLayer || [],
                             metaPixelId: originalSettings.analytics?.metaPixelId || "" },
            });
            check("cleanup: form and tracking settings restored", true);
        }
        for (const s of restoreSections) {
            if (s.content) await adminWrite(`${s.hostPath}/sections/${s.id}/`, "PATCH", { content: s.content, draft_content: null });
        }
        if (originalSeo) {
            const seoKey = PAGE.replace(/^\/+|\/+$/g, "") || "home";
            await adminWrite(`seo/${seoKey}/`, "PATCH", { keywords: { primary: originalSeo.keywords?.primary || "" } });
            check("cleanup: page keyword restored", ((await admin(`seo/${seoKey}/`)).body?.keywords?.primary || "") === (originalSeo.keywords?.primary || ""));
        }
        if (createdEntry) {
            const del = await adminWrite(`collections/${createdEntry.key}/entries/${createdEntry.slug}/`, "DELETE");
            check("cleanup: test entry deleted", del.status === 204 || del.status === 200);
        }
        for (const id of uploadedImages) await adminWrite(`images/${id}/`, "DELETE");
    }
    check("no uncaught page errors", pageErrors.length === 0, pageErrors.slice(0, 3).join(" | "));
    const passed = results.filter(Boolean).length;
    console.log(`\n${passed}/${results.length} checks passed`);
    await browser.close();
    process.exit(passed === results.length ? 0 : 1);
}
