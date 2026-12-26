/* =========================================
   Open every page once as signed-in staff, so the server learns the text built
   into each block (AdminProvider sends it) and AI access can read and edit
   blocks nobody has saved yet. Changes no content.

     SITE_URL=http://localhost:3000 CMS_USER=… CMS_PASSWORD=… node built-in-content.mjs
     python manage.py builtin_content save builtin-content.json   # then ship the file and `load` it on release
========================================= */
import { chromium } from "playwright";
import { workers } from "./resources.mjs";

const { SITE_URL: SITE = "http://localhost:3000", CMS_USER, CMS_PASSWORD } = process.env;
if (!CMS_USER || !CMS_PASSWORD) throw new Error("Set CMS_USER and CMS_PASSWORD");
const sitemap = await (await fetch(`${SITE}/sitemap.xml`)).text();
const paths = [...new Set(["/", ...[...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => new URL(m[1].trim()).pathname)])];

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
const first = await context.newPage();
await first.goto(`${SITE}/admin/login?next=%2F`, { waitUntil: "load" });
await first.fill("input[type=email], #email, #username", CMS_USER);
await first.fill("#password", CMS_PASSWORD);
await Promise.all([first.waitForURL((u) => !u.pathname.includes("login"), { timeout: 30000 }), first.click("button[type=submit]")]);

const queue = [...paths];
let told = 0;
const silent = [];
async function visit(page) {
    for (let path = queue.shift(); path !== undefined; path = queue.shift()) {
        const sent = page.waitForResponse((r) => r.url().includes("/content/built-in/"), { timeout: 20000 }).catch(() => null);
        await page.goto(`${SITE}${path}`, { waitUntil: "domcontentloaded", timeout: 60000 });
        const res = await sent;
        if (res?.ok()) told += 1; else silent.push(path);
    }
}
const pages = await Promise.all(Array.from({ length: Math.max(1, Math.min(4, workers("requests"))) }, (_, i) => (i ? context.newPage() : first)));
await Promise.all(pages.map(visit));
await browser.close();
console.log(`${told} of ${paths.length} pages read${silent.length ? ` · nothing from: ${silent.join(", ")}` : ""}`);
process.exit(silent.length === paths.length ? 1 : 0);
