/* Saved redirects, without a site or a browser: lib/cms-middleware.js follows them, and never to the same page
   ("/about/" → "/about" would go round for ever).   Run: node redirects.mjs */
import { registerHooks } from "node:module";

const rows = [["/old", "/new"], ["/about/", "/about"], ["/Shop", "/shop/"], ["/away", "https://partner.test/away"]];
globalThis.fetch = async (url) => ({ ok: true, json: async () => (String(url).includes("resolve") ? {} : rows.map(([source, destination]) => ({ source, destination }))) });
const nextServer = "export const NextResponse = { next: () => ({ to: null }), redirect: (url, status) => ({ to: String(url), status }) };";
registerHooks({ resolve: (name, context, next) => (name === "next/server" ? { url: `data:text/javascript,${encodeURIComponent(nextServer)}`, shortCircuit: true } : next(name, context)) });
const { middleware } = await import("../src/lib/cms-middleware.js");

let failed = 0;
for (const [path, want] of [["/old", "https://site.test/new"], ["/old/?a=1", "https://site.test/new?a=1"], ["/about", null], ["/about/", null], ["/shop", null], ["/away", "https://partner.test/away"], ["/other", null]]) {
    const url = new URL(path, "https://site.test");
    const { to } = await middleware({ url: url.href, nextUrl: url });
    const ok = to === want;
    if (!ok) failed++;
    console.log(`${ok ? "PASS" : "FAIL"}  redirects: ${path} → ${want || "stays"}${ok ? "" : `  — got ${to}`}`);
}
process.exit(failed ? 1 : 0);
