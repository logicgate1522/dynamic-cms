import SPEC from "@/lib/look.json";

/* =========================================
   The look staff may change without code (block "site-look"):
     { colours: { <key>: "#RRGGBB" }, fonts: { <key>: "<choice>" },
       blocks: { "<block or section-12>": { phone: { space, headline }, wide: {…} } } }
   What exists is written in lib/look.json (ADAPT); the backend keeps a copy
   (settings.SITE_LOOK) and refuses anything else (api/look.py).

   Only what differs from the design becomes CSS, so an unchanged site ships
   nothing. Values are checked here again: a colour is six hex digits and
   everything else a known word, so stored data can never become code.
========================================= */

export const LOOK = "site-look";
const HEX = /^#[0-9a-f]{6}$/i;
// Tailwind counts every distance in --spacing: one value makes a whole block tighter or roomier, in proportion.
const SPACE = { tight: "0.21rem", roomy: "0.29rem" };
const HEADLINE = { smaller: 0.88, larger: 1.12, largest: 1.25 };
const SCREENS = { phone: "(max-width: 767px)", wide: "(min-width: 768px)" };

export function lookCss(data, spec = SPEC) {
    const root = [];
    for (const [key, colour] of Object.entries(spec.colours)) {
        const value = data?.colours?.[key];
        if (typeof value === "string" && HEX.test(value) && value.toLowerCase() !== colour.default.toLowerCase()) root.push(...colour.css.map((name) => `${name}:${value}`));
    }
    for (const [key, font] of Object.entries(spec.fonts)) {
        const value = data?.fonts?.[key];
        if (value !== font.default && Object.hasOwn(font.choices, value ?? "")) root.push(...font.css.map((name) => `${name}:${font.choices[value]}`));
    }
    // Twice :root, so it wins over the design's own values wherever they stand.
    let css = root.length ? `:root:root{${root.join(";")}}` : "";
    for (const [screen, media] of Object.entries(SCREENS)) {
        let rules = "";
        for (const [name, screens] of Object.entries(data?.blocks || {})) {
            if (!/^[-\w]{1,255}$/.test(name)) continue;
            const { space, headline } = screens?.[screen] || {};
            // The same rule as tracking: a <span data-track-block> marks its parent, any other element marks itself.
            const block = `:is(:has(>span[data-track-block="${name}"]),[data-track-block="${name}"]:not(span))`;
            if (Object.hasOwn(SPACE, space ?? "")) rules += `${block}{--spacing:${SPACE[space]}}`;
            if (Object.hasOwn(HEADLINE, headline ?? "")) rules += `${block} :is(h1,h2){zoom:${HEADLINE[headline]}}`;
        }
        if (rules) css += `@media ${media}{${rules}}`;
    }
    return css;
}
