/* =========================================================================
   Consent, seen from outside (R32): what really leaves the browser, and which
   cookies appear, with the REAL Tag Manager container of the site.

   tracking-edge.mjs runs it against the test site, verify-tracking.mjs against
   the live site (the result is shown by the launch check). Alone:

     SITE_URL=https://www.example.com node consent-tags.mjs

   What it does, as somebody in a country where consent is opt-in:
     before choosing → "Reject all" → the next page → a visitor who refused
     earlier and still has old cookies → "Accept all", and later withdrawing
   "Accept all" matters as much as the rest: a check that never sees a tag
   run would also pass on a site whose tags are simply broken.

   The vendors' scripts load, because only then do their cookies appear. What
   they would report about the visit is stopped in the browser, so nothing is
   counted in anybody's account.
========================================================================= */

import { pathToFileURL } from "node:url";

const MARKETING = /(^|\.)(facebook\.(com|net)|tiktok\.com|licdn\.com|linkedin\.com|snapchat\.com|sc-static\.net|pinterest\.com|pinimg\.com|redditstatic\.com|reddit\.com|ads-twitter\.com|t\.co|bat\.bing\.(com|net)|criteo\.(com|net)|taboola\.com|outbrain\.com|quora\.com|klaviyo\.com|adroll\.com|clarity\.ms|hotjar\.(com|io)|amazon-adsystem\.com|adnxs\.com)$/;
const GOOGLE = /(^|\.)(google-analytics\.com|analytics\.google\.com|googleadservices\.com|doubleclick\.net|googlesyndication\.com|google\.[a-z.]+)$/;
const REPORT = /\/(collect|tr|conversion|viewthroughconversion|pixel|events?|track|ccm|pagead|px|attribution_trigger|batch|log)(\/|\?|$)/;
const COOKIES = /^(_fbp|_fbc|_gcl_[a-z]+|_ttp|_tt_enable_cookie|_uetsid|_uetvid|_pin_unauth|_epik|_scid|_scid_r|_rdt_uuid|_twclid|li_fat_id|_ga|_ga_.+|_gid|_clck|_clsk|_hj.*)$/;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** `fake` answers instead of the internet: (url) → { body, contentType, headers } or null. */
export async function checkConsentTags({ browser, site, gtmId = "", check, paths = ["/"], fake = null, label = "consent tags" }) {
    const domain = new URL(site).hostname;
    const failed = [];
    const say = (ok, name, detail = "") => {
        if (!ok) failed.push(name);
        check(`${label}: ${name}`, ok, detail);
    };

    async function visitor(cookies = []) {
        const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, timezoneId: "Europe/Berlin", locale: "en-GB" });
        if (cookies.length) await ctx.addCookies(cookies);
        const seen = { bad: [], all: [], container: false };
        await ctx.route((u) => u.hostname !== domain || /\/tracking\//.test(u.pathname), async (route) => {
            const url = new URL(route.request().url());
            // The site's own statistics must not count this check as visits either.
            if (route.request().method() === "POST" && /\/tracking\//.test(url.pathname)) return route.abort();
            const marketing = MARKETING.test(url.hostname);
            if (marketing) seen.bad.push(url.hostname + url.pathname.slice(0, 40));
            // Google may measure without cookies while consent is denied (Consent Mode): gcs=G100 says so.
            else if (GOOGLE.test(url.hostname) && REPORT.test(url.pathname + "?") && url.searchParams.get("gcs") !== "G100") seen.bad.push(`${url.hostname}${url.pathname.slice(0, 40)} gcs=${url.searchParams.get("gcs")}`);
            if (marketing) seen.all.push(url.hostname);
            const answer = fake?.(url);
            if (url.pathname === "/gtm.js") {
                if (answer) seen.container = true;
                else {
                    const res = await route.fetch().catch(() => null);
                    seen.container = Boolean(res?.ok());
                    return res ? route.fulfill({ response: res }) : route.abort();
                }
            }
            if (answer) return route.fulfill({ status: 200, contentType: "application/javascript", ...answer });
            if ((marketing || GOOGLE.test(url.hostname)) && (REPORT.test(url.pathname + "?") || route.request().method() !== "GET")) return route.abort();
            return route.continue();
        });
        const page = await ctx.newPage();
        const open = async (path) => {
            await page.goto(`${site}${path}`, { waitUntil: "load", timeout: 60000 });
            await sleep(fake ? 1500 : 5000);
        };
        const cookiesNow = async () => (await ctx.cookies()).filter((c) => COOKIES.test(c.name) && domain.endsWith(c.domain.replace(/^\./, ""))).map((c) => c.name);
        const quiet = async (name) => {
            const kept = await cookiesNow();
            say(!seen.bad.length && !kept.length, name, [...new Set(seen.bad)].concat(kept.map((k) => `cookie ${k}`)).join(", "));
            seen.bad = [];
        };
        return { ctx, page, seen, open, quiet, cookiesNow };
    }

    // What the container does by itself, on an empty page that holds nothing back.
    let alone = [];
    if (gtmId) {
        const v = await visitor();
        await v.ctx.route(`${site}/__consent-control`, (r) => r.fulfill({ contentType: "text/html", body:
            `<!doctype html><html><head><script>window.dataLayer=[];window.gtag=function(){dataLayer.push(arguments)};gtag('consent','default',{ad_storage:'granted',ad_user_data:'granted',ad_personalization:'granted',analytics_storage:'granted'});dataLayer.push({'gtm.start':Date.now(),event:'gtm.js'});</script><script async src="https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(gtmId)}"></script></head><body></body></html>` }));
        await v.open("/__consent-control");
        alone = [...new Set(v.seen.all)];
        say(v.seen.container, "the Tag Manager container could be read", gtmId);
        await v.ctx.close();
        // Without JavaScript nobody can be asked, so that version of the container must hold no other company's pixel.
        const noscript = fake ? "" : await fetch(`https://www.googletagmanager.com/ns.html?id=${encodeURIComponent(gtmId)}`).then((r) => r.text()).catch(() => null);
        const inside = [...String(noscript).matchAll(/https?:\\?\/\\?\/([a-z0-9.-]+)/gi)].map((m) => m[1]).filter((h) => MARKETING.test(h));
        say(noscript !== null && !inside.length, "nothing for visitors without JavaScript, who can't be asked", inside.join(", "));
    }

    const first = await visitor();
    await first.open(paths[0]);
    const banner = first.page.locator("[data-cms-consent-banner]");
    say(await banner.waitFor({ timeout: 10000 }).then(() => true, () => false), "the banner asks");
    await first.quiet("before choosing, no marketing request and no cookie");
    await first.page.locator("[data-cms-consent='reject']").click({ timeout: 5000 }).catch(() => {});
    await sleep(1500);
    await first.quiet("after “Reject all”, none either");
    await first.open(paths[1] || paths[0]);
    await first.quiet("… nor on the next page");
    const choice = (await first.ctx.cookies()).find((c) => c.name === "cms_consent");
    await first.ctx.close();

    const old = await visitor([...(choice ? [choice] : []), { name: "_fbp", value: "fb.1.1.1", domain, path: "/" }, { name: "_gcl_au", value: "1.1.1.1", domain, path: "/" }]);
    await old.open(paths[0]);
    await old.quiet("a visitor who refused loses marketing cookies from before");
    await old.ctx.close();

    const yes = await visitor();
    await yes.open(paths[0]);
    yes.seen.all = [];
    await yes.page.locator("[data-cms-consent='accept']").click({ timeout: 5000 }).catch(() => {});
    await sleep(fake ? 4000 : 9000);
    const missing = alone.filter((h) => !yes.seen.all.includes(h));
    say(!missing.length, "after “Accept all” the container's tags run", missing.length ? `not seen: ${missing.join(", ")}` : alone.join(", ") || "the container calls no other company by itself");
    const loads = await yes.page.evaluate(() => performance.getEntriesByType("navigation")[0]?.type);
    yes.seen.all = [];
    await yes.open(paths[1] || paths[0]);
    const again = alone.filter((h) => !yes.seen.all.includes(h));
    say(!again.length, "… and on the next page, without asking again", again.join(", ") || `page ${loads}`);
    await yes.page.evaluate(() => window.dispatchEvent(new CustomEvent("cms:consent-open")));
    await yes.page.locator("[data-cms-consent='reject']").click({ timeout: 5000 }).catch(() => {});
    await sleep(fake ? 3000 : 6000); // it may load the page once more, to end what is running
    yes.seen.bad = [];
    await yes.open(paths[0]);
    await yes.quiet("who agrees and later withdraws is left alone again");
    await yes.ctx.close();
    return { alone, failed };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    const { chromium } = await import("playwright");
    const site = (process.env.SITE_URL || "http://localhost:3000").replace(/\/+$/, "");
    const html = await (await fetch(`${site}/`)).text();
    const gtmId = process.env.GTM_ID || (html.match(/GTM-[A-Z0-9]{4,12}/) || [""])[0];
    let bad = 0;
    if (!gtmId && !/consent-banner|cms-tags-bootstrap/.test(html)) {
        console.log("No tracking tag on this site: nothing to ask about, nothing to check.");
        process.exit(0);
    }
    const browser = await chromium.launch();
    console.log(gtmId ? `Tag Manager container: ${gtmId}` : "No Tag Manager container on this site.");
    await checkConsentTags({ browser, site, gtmId, paths: ["/", process.env.SECOND_PATH || "/"], check: (name, ok, detail) => {
        if (!ok) bad += 1;
        console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  — ${detail}` : ""}`);
    } });
    await browser.close();
    process.exit(bad ? 1 : 0);
}
