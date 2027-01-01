#!/usr/bin/env node
/* =========================================================================
   Fresh-install test — proves the kit works in ANY Next.js project, not just
   the reference site it was extracted from.

     NODE_MODULES=/path/to/a/next-app/node_modules node fresh-install.mjs

   It scaffolds an empty App Router site in a temp folder, then follows the
   docs exactly as an integrating agent would:
     1. copy frontend-kit/src verbatim (R1)
     2. apply the MANIFEST "ADAPT" steps for a site with no built-in articles,
        no built-in pages and no legacy article components
     3. add the root layout from the spec (§2 P1 step 5) and one section
        converted with the §3 recipe (useCms, E.Text/Item/Add/Link, hidden guard)
     4. run check-inline and `next build`
   Fails if any kit file reaches for a site file the docs don't mention, if
   the reference site's brand leaks into the kit, or if the build breaks.
   NODE_MODULES must contain next, react, react-dom and tailwindcss v4.
========================================================================= */

import { execSync } from "node:child_process";
import { cpSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const KIT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const NODE_MODULES = process.env.NODE_MODULES;
if (!NODE_MODULES || !existsSync(join(NODE_MODULES, "next"))) {
    console.error("Set NODE_MODULES to a node_modules folder that has next, react, react-dom and tailwindcss.");
    process.exit(2);
}

// Next to node_modules, where Next finds it by itself: Turbopack refuses a link that leaves the project.
const app = mkdtempSync(join(resolve(NODE_MODULES, ".."), ".cms-fresh-"));
const results = [];
const check = (name, ok, detail = "") => {
    results.push(ok);
    console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  — ${detail}` : ""}`);
};
const write = (rel, text) => {
    mkdirSync(dirname(join(app, rel)), { recursive: true });
    writeFileSync(join(app, rel), text);
};
const edit = (rel, from, to) => {
    const file = join(app, rel);
    const text = readFileSync(file, "utf8");
    if (!text.includes(from)) throw new Error(`${rel}: expected to find ${JSON.stringify(from.slice(0, 60))} (MANIFEST ADAPT step out of date?)`);
    writeFileSync(file, text.replace(from, to));
};

// 1. Install the kit verbatim.
cpSync(join(KIT, "src"), join(app, "src"), { recursive: true });
cpSync(join(KIT, "scripts"), join(app, "scripts"), { recursive: true });
write("package.json", JSON.stringify({ name: "fresh-site", private: true }, null, 2));
write("jsconfig.json", JSON.stringify({ compilerOptions: { baseUrl: ".", paths: { "@/*": ["./src/*"] } } }, null, 2));
// Tailwind through whichever of its two plugins the borrowed node_modules has.
const loader = existsSync(join(resolve(NODE_MODULES), "@tailwindcss/turbopack"));
if (!loader) write("postcss.config.mjs", 'export default { plugins: { "@tailwindcss/postcss": {} } };\n');
write("next.config.mjs", `export default { turbopack: ${JSON.stringify({ root: resolve(NODE_MODULES, ".."), ...(loader ? { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } } } : {}) })} };\n`);
write(".env.local", "NEXT_PUBLIC_API_URL=http://127.0.0.1:9\nNEXT_PUBLIC_SITE_URL=http://localhost:3000\nREVALIDATE_SECRET=fresh\nNEXT_PUBLIC_SITE_NAME=Acme Plumbing\n");

// 2. MANIFEST ADAPT steps for a site with no built-in content.
try {
    edit("src/lib/blog.js", 'import { articles as localArticles } from "@/data/articles";', "const localArticles = [];");
    edit("src/components/dynamic/DynamicContentPage.jsx", 'import { BUILTIN_PAGES, builtinSections } from "@/data/pages";', "const BUILTIN_PAGES = {};\nconst builtinSections = () => [];");
    // DraftPreview: no legacy article components — keep the DynamicPageAdmin branch.
    const preview = join(app, "src/components/cms/DraftPreview.jsx");
    let text = readFileSync(preview, "utf8").replace(/^import .*@\/components\/blog\/.*\n/gm, "");
    const start = text.indexOf("    if (found.article) {");
    const end = text.indexOf("    return <DynamicPageAdmin kind={found.kind}");
    if (start < 0 || end < 0) throw new Error("DraftPreview.jsx: legacy branch not found (MANIFEST ADAPT step out of date?)");
    text = text.slice(0, start) + '    if (found.article) {\n        return found.dynamic ? <DynamicPageAdmin kind="blog" hostKey={found.key} /> : children;\n    }\n\n' + text.slice(end);
    writeFileSync(preview, text);
    check("MANIFEST ADAPT steps apply", true);
} catch (err) {
    check("MANIFEST ADAPT steps apply", false, err.message);
}

// Nothing in the kit may reach for a site file that the docs don't mention.
const missing = [];
(function walk(dir) {
    for (const name of readdirSync(dir)) {
        const path = join(dir, name);
        if (statSync(path).isDirectory()) walk(path);
        else if (/\.(jsx?|mjs)$/.test(name)) {
            for (const [, spec] of readFileSync(path, "utf8").matchAll(/from "@\/([^"]+)"/g)) {
                const base = join(app, "src", spec);
                if (![".js", ".jsx", ".json", ""].some((ext) => existsSync(base + ext)) && !existsSync(join(base, "index.js"))) missing.push(`${path.replace(app + "/", "")} → @/${spec}`);
            }
        }
    }
})(join(app, "src"));
check("every kit import resolves inside the kit after the ADAPT steps", missing.length === 0, missing.slice(0, 3).join(" | "));

// 3. The spec's root layout and one §3-recipe section.
write("src/app/globals.css", '@import "tailwindcss";\n');
write("src/app/layout.jsx", `import "./globals.css";
import "./cms.css";
import { AdminProvider } from "@/components/cms/AdminProvider";
import AdminBar from "@/components/cms/AdminBar";
import Analytics, { GtmNoScript, HeadTags } from "@/components/seo/Analytics";
import WebVitals from "@/components/seo/WebVitals";
import CmsSection from "@/components/cms/CmsSection";
import SiteLook from "@/components/cms/SiteLook";
import { getSiteSettings } from "@/lib/cms";

export default async function RootLayout({ children }) {
    const settings = await getSiteSettings();
    return (
        <html lang={(settings.seoDefaults?.locale || "en_US").split("_")[0]}>
            <head>
                <HeadTags analytics={settings.analytics} />
            </head>
            <body>
                <GtmNoScript analytics={settings.analytics} />
                <WebVitals />
                <AdminProvider>
                    <CmsSection names={["site-look"]}><SiteLook /></CmsSection>
                    {children}
                    <AdminBar />
                    <Analytics analytics={settings.analytics} />
                </AdminProvider>
            </body>
        </html>
    );
}
`);
write("src/components/site/Pricing.jsx", `"use client";
import { useCms } from "@/components/cms/useCms";
import { submitForm } from "@/lib/forms";

const defaults = {
    emailLabel: "Your email",
    title: "Simple plans",
    plans: [
        { name: "Starter", price: "£49" },
        { name: "Growth", price: "£99" },
    ],
    buttonText: "Get in touch",
    buttonHref: "/contact",
};

export default function Pricing() {
    const { data, hidden, E, editButton } = useCms("pricing", defaults, { label: "Pricing" });
    if (hidden) return null;
    return (
        <section className="relative">
            {editButton}
            <h1><E.Text path="title" /></h1>
            <form data-cms-form="contact" onSubmit={(e) => { e.preventDefault(); submitForm("contact", { email: e.currentTarget.email.value }); }}>
                <input name="email" type="email" aria-label={data.emailLabel} />
                <button type="submit"><E.Text path="buttonText" /></button>
            </form>
            <ul>
                {data.plans.map((plan, i) => (
                    <li key={i} className="relative">
                        <E.Item path="plans" index={i} />
                        <h2><E.Text path={\`plans.\${i}.name\`} /></h2>
                        <p><E.Text path={\`plans.\${i}.price\`} /></p>
                    </li>
                ))}
                <E.Add path="plans" label="Add plan" />
            </ul>
            <a href={data.buttonHref}><E.Text path="buttonText" /><E.Link path="buttonHref" /></a>
        </section>
    );
}
`);
write("src/app/page.jsx", `import CmsSection from "@/components/cms/CmsSection";
import PageSeo from "@/components/seo/PageSeo";
import Pricing from "@/components/site/Pricing";
import { pageMetadata } from "@/lib/seo";

export function generateMetadata() {
    return pageMetadata("/", { title: "Acme Plumbing", description: "Plumbing services." });
}

export default function Home() {
    return (
        <CmsSection names={["pricing"]}>
            <main><Pricing /></main>
            <PageSeo path="/" />
        </CmsSection>
    );
}
`);

// 4. The gates a real integration must pass.
const run = (cmd) => {
    try {
        return { ok: true, out: execSync(cmd, { cwd: app, stdio: "pipe", env: { ...process.env, NEXT_TELEMETRY_DISABLED: "1" } }).toString() };
    } catch (err) {
        return { ok: false, out: `${err.stdout || ""}${err.stderr || ""}` };
    }
};
const inline = run("node scripts/check-inline.mjs src");
check("check-inline passes on a fresh install", inline.ok, inline.ok ? "" : inline.out.split("\n").slice(0, 3).join(" | "));
const layoutFile = join(app, "src/app/layout.jsx");
const layout = readFileSync(layoutFile, "utf8");
writeFileSync(layoutFile, layout.replace(/<HeadTags[^>]*\/>/, ""));
check("check-inline refuses a layout without <HeadTags>", /without <HeadTags/.test(run("node scripts/check-inline.mjs src").out));
writeFileSync(layoutFile, layout);
const imageFile = join(app, "src/components/BareImage.jsx");
writeFileSync(imageFile, 'import Image from "next/image";\nexport default function BareImage({ src }) {\n    return <Image data-cms-static src={src} alt="" fill unoptimized sizes="64px" />;\n}\n');
check("check-inline refuses an image sent at full size", /bare unoptimized/.test(run("node scripts/check-inline.mjs src").out));
rmSync(imageFile);
// CMS-062: two different components that share a file name, each on its own route, are not one shared block;
// the same component on two routes is.
const promo = (name) => `"use client";\nimport { useCms } from "@/components/cms/useCms";\nconst defaults = { title: "Promo" };\nexport default function Promo() {\n    const { hidden, E, editButton } = useCms("${name}", defaults, { label: "Promo" });\n    if (hidden) return null;\n    return <section className="relative">{editButton}<h2><E.Text path="title" /></h2></section>;\n}\n`;
const route = (from) => `import Promo from "${from}";\nexport default function Page() {\n    return <main><Promo /></main>;\n}\n`;
write("src/components/left/Promo.jsx", promo("promo-left"));
write("src/components/right/Promo.jsx", promo("promo-right"));
write("src/app/left/page.jsx", route("@/components/left/Promo"));
write("src/app/right/page.jsx", route("@/components/right/Promo"));
const twoPromos = run("node scripts/check-inline.mjs src");
write("src/app/right/page.jsx", route("@/components/left/Promo"));
const onePromo = run("node scripts/check-inline.mjs src");
check("check-inline tells a component used on two routes from two components with one file name",
    !/promo-(left|right)/.test(twoPromos.out) && /promo-left.*appears on many pages/.test(onePromo.out), twoPromos.ok ? "" : twoPromos.out.split("\n")[0]);
for (const f of ["src/components/left", "src/components/right", "src/app/left", "src/app/right"]) rmSync(join(app, f), { recursive: true, force: true });

// Consent before any choice (R32): region, Settings → Consent default, the visitor's time zone → tracked?, banner?
const probe = join(app, "consent-probe.mjs");
writeFileSync(join(app, "consentRegions.mjs"), readFileSync(join(app, "src/lib/consentRegions.js"), "utf8"));
writeFileSync(join(app, "consent.mjs"), readFileSync(join(app, "src/lib/consent.js"), "utf8").replace("@/lib/consentRegions", "./consentRegions.mjs"));
writeFileSync(probe, `import { configureConsent, needsBanner, getConsent } from "./consent.mjs";
const [region, consentDefault] = process.argv.slice(2);
configureConsent({ region, consentDefault, version: "1", hasTags: true });
console.log(getConsent().analytics, needsBanner());`);
const wrong = [["other", "", "Asia/Singapore", "false true"], ["other", "granted", "Asia/Singapore", "true false"], ["other", "granted", "Europe/Paris", "false true"],
    ["other", "granted", "Asia/Nicosia", "false true"], ["us", "", "America/New_York", "true false"], ["us", "", "Europe/London", "false true"], ["uk_eu", "granted", "Asia/Singapore", "false true"],
].filter(([region, fallback, zone, expected]) => run(`TZ=${zone} node consent-probe.mjs ${region} "${fallback}"`).out.trim() !== expected);
check("consent before a choice follows region, setting and time zone", wrong.length === 0, JSON.stringify(wrong));
// A headline in pieces keeps the space between them when a piece is edited (CMS-037).
writeFileSync(join(app, "api-probe.mjs"), `import { readFileSync } from "node:fs";
const s = readFileSync("src/lib/api.js", "utf8");
const from = s.indexOf("function isPlainObject"), to = s.indexOf('// "items.2.title"');
const merge = new Function(s.slice(from, to).replace("export ", "") + "; return mergeDefaults;")();
console.log(JSON.stringify([merge({ a: "A clock", b: " for you." }, { b: "Home." }).b, merge("with ", "near"), merge(" x", ", y"), merge(" x", ""), merge("x", "y")]));`);
const joined = run("node api-probe.mjs").out.trim();
check("an edited piece of a headline keeps its joining space", joined === '[" Home.","near ",", y","","y"]', joined);
// The look chosen by staff becomes CSS; anything else never does.
writeFileSync(join(app, "look-probe.mjs"), `import { readFileSync, writeFileSync } from "node:fs";
writeFileSync("look.mjs", readFileSync("src/lib/look.js", "utf8").replace('import SPEC from "@/lib/look.json";', "const SPEC = " + readFileSync("src/lib/look.json", "utf8") + ";"));
const { lookCss } = await import("./look.mjs");
const own = { colours: { accent: "#0f9e86" }, fonts: {}, blocks: { hero: { phone: { space: "normal", headline: "normal" } } } };
const bad = { colours: { accent: "red}body{display:none", nope: "#000000", toString: "#000000" }, fonts: { toString: "x" }, blocks: { 'a"]{}': { phone: { space: "tight" } }, hero: { wide: { space: "constructor", headline: "</style>" }, other: { space: "tight" } } } };
console.log(JSON.stringify([lookCss(undefined), lookCss(own), lookCss(bad), lookCss({ colours: { accent: "#112233" }, blocks: { hero: { wide: { headline: "larger" }, phone: { space: "tight" } } } })]));`);
const look = JSON.parse(run("node look-probe.mjs").out.trim() || "[]");
check("the look: nothing without a change, nothing foreign, and what staff chose", look.slice(0, 3).join("") === "" && look.length === 4
    && look[3].startsWith(":root:root{--site-accent:#112233}@media (max-width: 767px){") && look[3].includes("{--spacing:0.21rem}") && look[3].includes(" :is(h1,h2){zoom:1.12}"), JSON.stringify(look));
const build = run(`node ${JSON.stringify(join(resolve(NODE_MODULES), "next/dist/bin/next"))} build`);
check("next build passes on a fresh install (backend unreachable is fine)", build.ok, build.ok ? "" : build.out.split("\n").filter((l) => /error|Error|Module not found|Can't resolve/.test(l)).slice(0, 4).join(" | "));

check("the build includes the request hook (CMS redirects)", build.ok && /Proxy|Middleware/.test(build.out));

const failed = results.filter((ok) => !ok).length;
console.log(`\n${results.length - failed}/${results.length} checks passed${failed ? `  (app kept for debugging: ${app})` : ""}`);
if (!failed) rmSync(app, { recursive: true, force: true });
process.exit(failed ? 1 : 0);
