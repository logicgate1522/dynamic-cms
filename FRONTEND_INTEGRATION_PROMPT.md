# Frontend Integration Spec — dynamic-cms (v3)

You are the frontend integration agent for this CMS. This file is the whole
contract. Follow it exactly. Do not invent endpoints, fields, flows or UI
patterns that are not here, and do not "simplify" any rule. If something here
conflicts with your habits, with the site's existing code or with older docs,
this file wins.

> ## ⛔ READ THIS FIRST — five things no agent may skip
>
> 1. **Done means one thing:** `frontend-kit/acceptance/run-gates.mjs`
>    printed **`ALL GATES GREEN — 3 of 3 passes`**. Not "the build works",
>    not "the tests I ran pass", not "it looks right". Until that line is on
>    your screen, you are not done and you must not say you are.
> 2. **Three passes, in order, every time** (P8): `--pass 1` until green →
>    fresh build, change nothing → `--pass 2` → write `CMS_REPORT.md` →
>    `--pass 3 --report CMS_REPORT.md`. Pass 2 refuses to run if any file
>    changed after pass 1; pass 3 refuses if any file changed after pass 2.
>    Any change, however small, sends you back to pass 1.
> 3. **Take both baselines before you change anything** (P0): the visual
>    baseline `node frontend-kit/acceptance/visual.mjs --baseline --dir <frontend>/.gates/visual`
>    (R9) and the SEO baseline `AUDIT_JSON=<frontend>/.gates/seo-baseline.json node frontend-kit/acceptance/site-audit.mjs`
>    (R34: the "before" of the SEO audit). Without them run-gates stays red.
> 4. **Never weaken a gate.** Never edit a kit CORE file (only ADAPT files
>    and the `cms.css` theme block), never edit `rules-map.json`, a gate
>    script or a check to make it pass, never skip or comment out a check,
>    never delete content to dodge a check. Fix the cause.
> 5. **Every rule R1–R37 is checked by a machine** (`rules-map.json` maps
>    each rule to the gate lines that prove it). Your report ticks every rule
>    with its evidence and quotes the pass-2 fingerprint; pass 3 checks this.
>
> These five points are repeated in §2 P8, §12, §13 and the FINAL CHECK at
> the end of this file, on purpose.

## How to use this file

1. **Read all of it before writing code.** Every rule below exists because it
   was missed once and broke a real site.
2. **There are 37 rules, R1–R37 (§0).** Each rule is stated five times, on
   purpose. A test (`IntegrationSpecTests`) fails the CMS build if any copy is
   missing:
   - the **rule index** (§0.1): one line, its gate, its phase
   - the **rule card** (§0.2): **Must**, **Never**, **Proven by**
   - the **phase** that builds it (§2)
   - the **anti-pattern** that breaks it (§11)
   - the **final checklist** line you tick in your report (§13)
3. **Work in the order of §2** (phases P0–P8). Each phase lists the rules it
   builds, so nothing is left for "later".
4. **Rely on the gates, not memory.** Every rule has an automatic gate, and
   `rules-map.json` lists the exact gate lines that prove each one. If a rule
   isn't proven, run-gates says which line is missing.
5. **Audit at three levels, not once at the end:**
   - **every change:** after each component, `npm run check:inline` and a
     visual comparison (P3);
   - **every phase:** each phase ends with an **Exit check**. Don't start the
     next phase until it passes;
   - **at the end:** P8 runs three passes: fix until green, a clean
     re-verification with no code changes, then a rule-by-rule audit against
     §13 and §11. Only Pass 2 output counts.

**Definition of done (no exceptions).** `run-gates.mjs` runs every gate
below against the running **production build** (`rm -rf .next && next build
&& next start`, never `next dev`), maps every result to R1–R37, and is green
only when every gate passed AND every rule has its evidence in the same run:

```
cd frontend-kit/acceptance && npm run setup                 # once
export SITE_URL=… API_URL=… CMS_USER=… CMS_PASSWORD=… FORM_PAGE=/contact \
       CMS_DYNAMIC_PAGE=/<a CMS page> RUNNER_SECRET=<backend REVALIDATE_SECRET>
node run-gates.mjs --frontend <frontend> --pass 1            # fix until green
node run-gates.mjs --frontend <frontend> --pass 2            # fresh build, no changes
node run-gates.mjs --frontend <frontend> --pass 3 --report <frontend>/CMS_REPORT.md
```

| Gate | Proves |
|---|---|
| dependencies | `npm audit --omit=dev` finds no high or critical advisory in the site's production dependencies — R22 |
| kit-verbatim | every kit CORE file and gate script is byte-identical to the kit (theme block excepted) — R1 |
| inline-coverage | as a signed-in editor, every sitemap page has ≥ 85% of its visible text and ≥ 80% of its content images editable in place (R2, R11); names what is not |
| check-inline | no hard-coded copy, index keys, `hidden` guard, `{editButton}` marker, forms via `submitForm` + `data-cms-form`, tracking via `track`, uploads via `E.Image`, no unsafe HTML, no secrets, no prompt text, no visitor storage without consent |
| check-sections | renderer registry = backend section types |
| production-build | the server under test is THIS build (build id matches) |
| visual | every page has the same words, headings, links and images as the P0 baseline — a code check, seconds (R9) |
| acceptance | editing, drafts, AI, SEO panel, collections, focus, hover tools, responsive, hide, forms, tracking, consent, contacts, auth |
| tracking-edge | every tracking, consent and contacts edge case |
| verify-tracking | every plan conversion triggered and checked in a real browser |
| seo-baseline | the P0 SEO audit of the site as it was exists (`.gates/seo-baseline.json`) — R34 |
| site-audit | 0 failures: SEO on every page, internal linking (orphans, depth, contextual links, anchors, redirects — analysed by the backend's `api/link_audit.py`), contacts, claims, placeholders, forms, responsive, consent, privacy page |
| report (pass 3) | `CMS_REPORT.md` ticks every rule with evidence, quotes the pass-2 fingerprint, and has the "SEO audit" before/after section |

Until run-gates prints `ALL GATES GREEN — 3 of 3 passes`, the work is not
finished. Do not report success early, and never weaken a gate to make it
pass.

**Definition of launched.** Additionally, `LAUNCH=1 node site-audit.mjs`
passes, i.e. `GET launch-check/` has no blockers (R22). Blockers that need
real business data are listed for the owner, never invented.

---

## §0 — The rules

Every rule is a MUST. Rule numbers are referenced throughout this file.

### §0.1 Rule index

| # | Area | Rule | Proven by | Built in |
|---|---|---|---|---|
| R1 | Foundation | Install the kit verbatim; change only ADAPT files and the theme block | kit-verbatim, `check:sections` | P1 |
| R2 | Editing | Inline editing for EVERYTHING a page shows (text, images, image lists); no popup-only path; content from the CMS, not code files | `check:inline`, `inline-coverage`, acceptance | P3 |
| R3 | Editing | Every edit is a draft; only Publish goes live | acceptance | P3 |
| R4 | Foundation | Session cookie + CSRF auth only | `check:inline`, acceptance | P1 |
| R5 | AI | The backend owns every AI prompt | `check:inline`, acceptance | P1, P8 |
| R6 | AI | Every pasted AI/JSON reply goes through `ai/normalize` | acceptance | P1, P8 |
| R7 | Foundation | The signed backend webhook refreshes caches | acceptance | P1 |
| R8 | Foundation | Visitors get zero CMS UI and zero CMS cost | acceptance | P1, P3 |
| R9 | Editing | Defaults = the original copy, verbatim | visual (P0 baseline) | P3 |
| R10 | Editing | Plain text only; no `dangerouslySetInnerHTML` for CMS text | `check:inline` | P3 |
| R11 | Editing | Images are uploaded, never typed | `check:inline`, acceptance | P3 |
| R12 | Process | No clarifying questions; take the stated default | run-gates report | P0–P8 |
| R13 | Pages | Only collections are buildable from the site | acceptance | P5 |
| R14 | Pages | New entries look exactly like their siblings | acceptance | P5 |
| R15 | Editing | Edit tools never cover the page | acceptance | P1, P3 |
| R16 | AI | SEO panel and whole-page assist are the kit's, unchanged | acceptance | P2, P8 |
| R17 | Look | Admin UI themed via `--cms-*`, never restyled; ≥4.5:1 contrast | acceptance (axe) | P1 |
| R18 | Editing | Typing never loses focus: lists keyed by index | `check:inline`, acceptance | P3 |
| R19 | Foundation | The site's server sends `X-CMS-Frontend` | `check:inline`, acceptance | P1 |
| R20 | Look | Responsive at 390 / 768 / 1024 / 1280 / 1920px: readable, nothing cut off, admin included | acceptance, site-audit | P3 |
| R21 | Quality | Every page passes the site audit | site-audit | P2, P6, P7 |
| R22 | Launch | No launch-check blockers; no high/critical dependency advisories; never invent business details | `LAUNCH=1` site-audit, dependencies | P7, P8 |
| R23 | Editing | Blocks, items and sections can be hidden; hidden = gone for visitors | `check:inline`, acceptance | P3, P5 |
| R24 | Leads | Forms use `submitForm()`; email via FormSubmit to Settings address | `check:inline`, acceptance | P4, P7 |
| R25 | Tracking | Tracking and search verification configured in Site tools; events via `track()` | `check:inline`, acceptance, site-audit | P1, P7 |
| R26 | Truth | Every claim is true: no invented stats, ratings, reviews, credentials or price promises | launch-check, site-audit | P0, P3, P7 |
| R27 | Identity | Brand and contact details come from one place, and only what the owner publishes | `check:inline`, site-audit | P0, P3, P7 |
| R28 | Pages | What the business sells is its real list, each a complete, linked page; articles filed under the site's own categories | site-audit, acceptance, launch-check | P5, P7 |
| R29 | Structure | One primary action, an honest pricing story, keyword-led headings | site-audit | P3, P4 |
| R30 | Editing | Edit mode never changes, hides or crowds the page; every list is editable | `check:inline`, acceptance | P1, P3 |
| R31 | Tracking plan | A complete tracking plan derived from the business; automatic events; every conversion checked | `check:inline`, acceptance, site-audit, launch-check | P0, P3, P7 |
| R32 | Consent | Consent first: banner, Consent Mode, tags and visitor storage only with consent | `check:inline`, acceptance, site-audit | P1, P7 |
| R33 | Contacts | Contacts are privacy-safe: unticked opt-in, retention, export/erase, admin-only | backend tests, `check:inline`, acceptance | P4, P7 |
| R34 | SEO audit | The site is SEO-audited before and after, and every page is properly linked: no orphans, ≤3 clicks, contextual links with descriptive anchors | seo-baseline, site-audit, launch-check, report | P0, P5, P7 |
| R35 | AI access | Staff can run the site from Claude or ChatGPT: signed in as themselves, drafts first, sensitive actions approved by a person; every part of the application has a tool or a stated reason | mcp-access | P7 |
| R36 | Journeys | Every visit is recorded first-party, step by step in plain words (what was clicked, the field they stopped at, where they left), with its town, consent-aware; funnels come from the business; staff see the whole journey in Site tools → Journeys | tracking-edge, mcp-access | P1, P7 |
| R37 | Admin look | The CMS admin (sign-in, dashboard, Site tools, Journeys) is part of the site: its font, palette and logo through the theme block, the kit's panel system; every page fits the window on a laptop and uses its width, funnels keep their shape; never a generic or half-styled admin | acceptance | P1, P8 |

### §0.2 Rule cards

#### R1 — Install the kit verbatim
- **Must:** copy `frontend-kit/src/**` into the app's `src/` unchanged. Edit
  only (a) the ADAPT files listed in `frontend-kit/MANIFEST.md`, as it says,
  (b) the theme block at the top of `app/cms.css` (R17, R15), and (c) the
  classes (never the hooks) of the section adapters `sections.jsx` /
  `interactive.jsx` (§9).
- **Never:** rewrite, "improve", re-implement or hand-roll a kit file — no
  custom admin bar, editor modal, API client, SEO panel, form sender or
  tracking loader. If a kit file seems wrong, report it; don't fork it.
- **Proven by:** run-gates `kit-verbatim` (every CORE file and gate script byte-identical to the kit; only the `cms.css` theme block may differ); `check:sections`.

#### R2 — Inline editing is the primary way to edit
- **Must:** every visible string in a CMS-wired component is
  `<E.Text path="…" />` (`multiline` for line breaks). Every image has
  `<E.Image>`, every list item `<E.Item>`, every list ends with `<E.Add>`,
  every link's URL has `<E.Link>` right after its text. Panels (All fields,
  AI, JSON, History) are secondary. Subcomponents receive
  `data={{ ...data, E }}` and use `data.E.Text`. CSS background images use
  `bgImage(data.x)` from `lib/bgImage.js`.
- **Never:** a "click Edit → modal form → Save/Cancel" flow as the main path;
  literal copy left in JSX (except `{/* cms-static: reason */}` for units,
  legal marks, the honeypot label, the staff-login link); a bare `E` in a
  function that didn't receive it; a raw `url('/file.png')`; a client-only
  helper imported into a server component (prerender crashes).
- **Everything on the page, not a sample (the "coverage" rule).** A page where
  one hero is inline and the rest opens a popup, or where whole sections are
  blank to the editor, is NOT done. Concretely:
  - **No popup-only editing, anywhere.** A component whose copy arrives as props
    (`withCmsProps`, a data file) is still edited on the page: the block's
    binder (`components/cms/Binder.jsx`, installed by `useCms`) outlines every
    string and image the block shows and edits it in place. The "All fields"
    panel is an extra (AI, history, bulk), never the only way.
  - **Every content image** has "Replace image" on the image itself (`<E.Image>`
    or bound by the binder). **Every list of images** (carousel, 3D card stack,
    gallery, logo wall) gets a strip below it — thumbnails, ‹ › reorder, ✕
    remove, "+ Add image" — automatically, as long as the images are in the
    block's data (`items: [{ src, alt }]`). Images imported in code
    (`import hero from "./hero.png"`) are not editable: put the URL in the
    block's defaults.
  - **Content comes from the CMS, not a code file.** Services, case studies,
    products, projects and the like are rendered from block / collection data
    (defaults = the original wording), never from a constants file read
    straight into JSX: text in a constants file is dead to the editor.
  - **Text the code builds itself** (templates, truncation, `.toUpperCase()` in
    JS) can't be bound: print it through `<E.Text>` or restructure it.
  - Decoration that is not content (aria-hidden art, mock screens) is
    `aria-hidden` or `data-cms-static`.
- **Proven by:** `check:inline`; **`inline-coverage`** (as a signed-in editor,
  every sitemap page: ≥ 85% of visible text and ≥ 80% of content images are
  editable in place; failures name the dead strings and their section);
  acceptance "page has a visible top-level inline-editable text", "public data
  unchanged before publish".

#### R3 — Drafts, then Publish
- **Must:** every edit — inline, panel, AI paste, JSON paste, hide/show,
  section change — autosaves as a draft (`?mode=draft`). Visitors see only
  what was published from the admin bar's Publish menu.
- **Never:** an editor that writes live data; a component with its own Save
  button; an address, parameter or cookie that shows a draft. A draft is
  previewed by handing it to one browser as a `cms:preview` event
  (`lib/preview.js`, used by MCP `preview_draft`).
- **Proven by:** acceptance "public data unchanged before publish", "publish
  copies the draft live", "discard drops the draft", "a draft can be looked at
  before publishing", "a previewed draft exists only in that browser".

#### R4 — Session cookie + CSRF auth only
- **Must:** `isAdmin` comes from `GET auth/session/`. Every admin fetch goes
  through `apiRequest` / `apiFetch` in `lib/api.js` (`credentials: "include"`
  + `X-CSRFToken`). Host the API on the same site, or set
  `SESSION_COOKIE_SAMESITE=None` + `Secure` (§6.1).
- **Never:** a token in `localStorage` / `sessionStorage` / a cookie you set;
  `isAdmin` derived from client storage; token login in the browser.
- **Proven by:** `check:inline` (no auth token written to browser storage);
  acceptance "session cookie is httpOnly; nothing token-like in web
  storage", "sign out ends the server session".

#### R5 — The backend owns every AI prompt
- **Must:** prompts come from `ai/*-prompt/`, `content/<key>/build-prompt/`
  and `collections/…/prompt/`, shown in the kit's `<PromptBox>`. Site context
  goes into `SiteSettings.ai` (seeded in P7), not into frontend strings.
  Every backend prompt ends with its FINAL CHECK. Every prompt that writes
  copy carries the LENGTH guide and a `LIMITS` object (maximum characters per
  field, same shape as the content) so the reply fits the design.
  **Whole-page AI assist is scoped to the page:** a block that appears on
  more than one page — navbar, footer, site-wide banner / CTA / cookie text,
  or any component imported by two or more routes — declares
  `useCms(name, defaults, { shared: true })`. A shared block is never sent to
  the AI, never rewritten, and never counted in the page's keyword
  percentage (that percentage is only the page's own blocks). Every block
  named in a layout's `<CmsSection names>` must be shared.
  **This includes blocks created through a wrapper**: `withCmsProps(Navbar,
  { label, props, shared: true })`, `cmsCopy(Footer, …, { shared: true })`, and
  both blocks of a component that is registered twice (the header's menus
  block AND its copy block). A local helper such as
  `const page = (C, label, props) => withCmsProps(C, { label, props })`
  cannot pass `shared`, so never route site chrome or a multi-route component
  through one — call `withCmsProps` directly. Two routes that render the
  same component (a clock page for each model, localized copies of a page)
  share its blocks.
- **Never:** prompt wording in the frontend; a prompt without a FINAL CHECK;
  a site-wide block that lets page-level AI rewrite or score it; AI copy
  longer than the field it replaces.
- **Proven by:** `check:inline` (prompt wording in the frontend; a layout /
  multi-route block without `shared: true`, including through
  `withCmsProps` / `cmsCopy` and helpers that wrap them); acceptance "prompt restates its
  rules at the end (FINAL CHECK)", "AI assist: shared blocks (navbar, footer)
  are not sent to the AI and not counted", "AI assist: prompt carries LENGTH
  guidance and per-field LIMITS".

#### R6 — Every pasted reply is normalised by the backend
- **Must:** pasted AI or JSON goes through `POST ai/normalize/` (or
  `paste-to-build` / `paste-to-edit` / `collections/…/apply/`, which
  normalise server-side) before it touches content.
  The backend also **fits** the reply: a text field longer than its limit
  (about 25% over the text it replaces, capped by its role — label, button,
  headline) keeps its previous text and a warning says why, so oversized AI
  copy never reaches the page.
- **Never:** `JSON.parse` a pasted reply yourself, or write one straight into
  content.
- **Proven by:** acceptance "AI paste normalised (prose, fences, wrapper,
  markdown link)", "AI paste too long for its field keeps the previous text".

#### R7 — The backend webhook refreshes caches
- **Must:** public reads use `lib/cms.js` (ISR with `cms:*` tags);
  `app/api/revalidate/route.js` verifies the HMAC webhook (§6.5).
  `REVALIDATE_SECRET` is identical on both sides; the backend has
  `FRONTEND_REVALIDATE_URL`.
- **Never:** `revalidatePath` / `revalidateTag` from the browser or an editor.
- **Proven by:** acceptance "visitor HTML updated (revalidate webhook)".

#### R8 — Visitors get zero CMS UI and zero CMS cost
- **Must:** published content is server-rendered: wrap server pages in
  `<CmsSection names={[…]}>`; CMS pages render through
  `DynamicPageRenderer`. Admin code paths load only for staff.
- **Never:** admin markup, `contentEditable` or extra client content fetches
  for visitors.
- **Proven by:** acceptance "visitor: no admin bar, no editable spans".

#### R9 — Preserve 100% of design, animation and copy
- **Must:** the current hard-coded copy becomes the module-level `defaults`,
  **verbatim**, so the page is identical before anything is saved. Keep every
  animation, provider, font and wrapper. Keep good existing metadata as the
  `pageMetadata` fallback.
- **Never:** reworded, shortened or "cleaned up" defaults; dropped styling.
- **Proven by:** run-gates `visual`: every sitemap page at 390px and 1280px matches the baseline taken in P0 (`visual.mjs --baseline`), ≤0.5% pixels differing. The capture scrolls the whole page so scroll-revealed content is in the screenshot; a baseline from an older capture version (`baseline/capture.json`) is refused.

#### R10 — Plain text only
- **Must:** CMS and AI text renders as text; paragraphs come from blank-line
  splits (`EditableParagraphs`).
- **Never:** `dangerouslySetInnerHTML` for CMS or AI text.
- **Proven by:** `check:inline` (fails on `dangerouslySetInnerHTML` anywhere
  but `components/seo/JsonLd.jsx`).

#### R11 — Images are uploaded, never typed
- **Must:** `<E.Image>`, `SlotUpload` or `uploadImage()`; alt text in its own
  key.
- **Never:** an image-URL text input.
- **Proven by:** `check:inline` (every image a block renders from its data has an `<E.Image>` for that field); acceptance "/admin/images renders".

#### R12 — Don't ask clarifying questions
- **Must:** take the default this file states and list it in the report.
- **Never:** stop to ask about something this file decides. Exception: real
  business details (phone, email, address, company numbers, lead email,
  domain) — ask the owner, never invent them (R22).
- **Proven by:** run-gates pass 3 `report` (a "Defaults taken" section, every rule ticked with evidence).

#### R13 — Only collections are buildable from the site
- **Must:** a *collection* is a set of pages sharing ONE section structure,
  listed on an index page (articles on /blog, services on /services). Configure
  each in `SiteSettings.collections` (§6.3). "＋ New …" appears only on a
  collection's index page. One-off pages (home, about, contact, legal…) keep a
  fixed structure: admins edit copy, never layout.
- **Must (cascade):** anything that is "an index page with child pages" — services, industries, case studies, countries, locations, team members, products — is a collection, never a code array. The index shows "＋ New …"; the entry's own fields hold the facts; **every list derived from the set** (index cards, map pins, nav/footer, sitemap, related links, schema `areaServed`/`ItemList`, `generateStaticParams`) reads the published entries through `getContentPages()` (tag `cms:pages`), so creating, publishing, editing or deleting an entry refreshes all of them. Page copy that follows from the facts (titles, descriptions, FAQs, local sections) is generated from those fields in code, so a new entry is a complete, unique, SEO-ready page without anyone writing code. Keep the old code list only as the **seed** (the seed script creates one entry per item and the site falls back to it while the CMS has none), and render with `dynamicParams = true` so a new entry works before the next deploy. Reference: Logic Gate's `markets` collection (`data/markets.js`, `lib/markets.js`, `scripts/seed-cms.mjs`).
- **Never:** a free-form "new page" / "page builder" button on the site;
  section add / move / delete on one-off pages.
- **Proven by:** acceptance "no “＋ New …” on a page that is not a collection
  index", "one-off CMS page: structure is locked".

#### R14 — New entries look exactly like their siblings
- **Must:** a collection's `sections` equals, in order, the section types of
  its existing detail pages. Blank entries copy the newest published sibling's
  fields and list lengths; AI entries are fitted to the template server-side.
- **Never:** a hand-designed entry layout, or a `sections` list that differs
  from the existing pages.
- **Proven by:** acceptance "new entry follows the collection template
  exactly", "fixed template: no add/move/delete on the entry's sections".

#### R15 — Edit tools never cover the page
- **Must:** block pills, item tools, 🔗 link buttons, "＋ Add", "Replace
  image" and Hide chips appear only while their own block / item is hovered,
  focused or tapped (R30 says how they are drawn). The admin bar minimises.
  Set `--cms-first-section-tools-top` in `app/cms.css` to the site's fixed
  header height + 8px, so the first section's tools are never under the
  header.
- **Never:** an always-visible overlay on content; tools a fixed header
  covers.
- **Proven by:** acceptance "edit tools are hidden until their block is
  hovered", "admin bar minimises to a small pill".

#### R16 — SEO and AI parity is fixed
- **Must:** use the kit's SEO panel and whole-page assist unchanged. The SEO
  panel opens on **✦ Ask AI** with the audit prompt built, shows the score bar
  on every tab and lists all 18 checks (`lib/seoChecks.js` ↔
  `prompts.seo_rule_checks`). The whole-page assist builds its prompt on open,
  shows KEYWORD COVERAGE (%, sentence, a chip per section) and OTHER SEO
  RULES (6 ✓/✕), stays live after Apply, and covers CMS-page sections.
  Shared blocks pass `excludeFromKeywordAudit: true`.
- **Never:** a rebuilt or "simplified" panel; Ask AI not first; fewer checks;
  coverage that is stale after Apply.
- **Proven by:** acceptance "SEO panel opens on Ask AI…", "every SEO check is
  listed (18…)", "keyword coverage card shows a percentage", "coverage updates
  live after Apply".

#### R17 — The admin UI is themed, not restyled
- **Must:** set the five `--cms-*` colour variables at the top of
  `app/cms.css` to the site's palette (accent = primary action colour, bar =
  darkest brand surface). Shades need **≥4.5:1 contrast with white**: white
  text sits on `--cms-accent`; `--cms-accent-strong` is text on white. Darken
  the brand colour if needed.
- **Never:** admin markup, layout or wording changed to "match the site";
  colours hard-coded outside the variables.
- **Proven by:** acceptance "admin panels meet WCAG AA contrast".

#### R18 — Typing never loses focus
- **Must:** every `.map` that renders editable fields uses the index as its
  key (`key={i}`).
- **Never:** a key built from the item's text or any admin-editable value
  (`key={item.title}`, `` key={`${item.name}-${i}`} ``): it changes on every
  keystroke, React re-creates the element and the cursor is gone. The kit
  restores focus as a safety net only.
- **Proven by:** `check:inline`; acceptance "typing keeps focus…" and "never
  re-created".

#### R19 — The site's server identifies itself
- **Must:** every server-side CMS request (`lib/cms.js`, `lib/cms-middleware.js` —
  the kit does both) sends `X-CMS-Frontend: <REVALIDATE_SECRET>`, so the one
  IP rendering every page isn't rate-limited as an anonymous visitor.
- **Never:** this header from browser code; the secret in a `NEXT_PUBLIC_`
  variable.
- **Proven by:** `check:inline` (fails on the header or secret outside
  `lib/cms.js` / `lib/cms-middleware.js` / the revalidate route, in a client file, or
  in a `NEXT_PUBLIC_` variable); acceptance runs without 429s.

#### R20 — Responsive on every screen
- **Must:** every converted section keeps its behaviour at 390px, 768px,
  1024px, 1280px and ≥1920px. Content stays in a max-width container on large
  screens. No horizontal scroll at any width. Text is readable: nothing
  visible below 11px. Nothing is pushed past the screen edge — fixed-width or
  absolutely positioned cards scale with the viewport (`clamp()`, `%`) and
  stay inside their container at tablet and laptop widths; decorative images
  never sit on top of copy (keep copy in its own column or a faded area). The
  admin UI follows R30 (one-line bar, panels fit the screen). A strip the
  visitor swipes (`overflow-x: auto`) is fine: its items are one swipe away.
  A continuously moving strip (logo marquee, drifting tiles) carries
  `data-ticker` on the strip itself — never on a whole section — and a
  strip of interactive items keeps them reachable by keyboard.
- **Never:** a section that overflows on phones or stretches edge to edge on
  large screens; `text-[8px]`-style sizes; cards positioned with negative
  offsets that leave the screen; layouts designed only for 390px and 1440px.
- **Proven by:** acceptance "responsive: …" checks; site-audit at 390px and
  1024px fails visible text under 11px and text off the screen (after in-view
  animations finish).

#### R21 — Every page passes the site audit
- **Must:**
  - **SEO:** every sitemap URL returns 200 and is indexable; unique title
    25–65 chars (ideal 50–60) and description 110–165 (ideal 120–160); self
    canonical; og:title/description/image; twitter:card; `<html lang>`;
    exactly one `<h1>`; no skipped heading levels; valid JSON-LD with
    BreadcrumbList (Article/BlogPosting on articles, FAQPage on FAQ pages);
    `alt` on every `<img>`; robots.txt with a Sitemap line on the canonical
    origin.
  - **Consistency:** no broken internal links; ONE phone and ONE email across
    every `tel:` / `mailto:` link and the Organization JSON-LD (all read from
    `SiteSettings.contact`); titles never repeat the brand.
  - **Data:** a default social image (`seoDefaults.defaultOgImage`, used on
    every page without its own); real meta descriptions for every page and
    article.
  - **Forms:** client validation blocks bad input, a valid submit is stored
    as a real (non-spam) submission, people never fill the honeypot.
- **Never:** two `<h1>`s (hidden mobile/desktop twins: make the hidden copy
  `<div role="heading" aria-level={1}>`); a card `<h3>` straight under the
  `<h1>`; contact details typed separately into the footer, contact page and
  JSON-LD.
- **Proven by:** site-audit (0 failures); acceptance "exactly one <h1>".

#### R22 — Nothing launches with a launch-check blocker
- **Must:** `GET launch-check/` (dashboard "Launch readiness") reports no
  blockers: no placeholder text (`[Insert …]`, `example.com` emails,
  `0000 000000`, "New section"…); `seoDefaults.siteUrl` is the live https
  domain; indexing on; lead forms email a real, activated address (R24); the
  cache webhook is configured. Anything left is listed in the report under
  "Needs from the owner". Launch-check **warnings** cover the owner's own
  launch steps (search verification, analytics, consent default, FormSubmit
  alias, default social image); `LAUNCH_GUIDE.md` explains each one step by
  step, and the P8 report hands it to the owner. The site's production
  dependencies have no known high or critical advisory (`npm audit
  --omit=dev`): upgrade the package, or pin a fixed nested version with
  npm `overrides`.
- **Never:** invent business details to clear a blocker (this is the one
  case where R12 does not apply); ship a framework or library version with a
  known high/critical advisory; silence `npm audit` instead of upgrading.
- **Proven by:** `LAUNCH=1 node site-audit.mjs`; the dashboard card;
  run-gates `dependencies` (`npm audit --omit=dev`: 0 high/critical).

#### R23 — Admins can hide anything; hidden means gone
- **Must:** every `useCms` block, object list item and CMS-page section can
  be hidden with the kit's **Hide** toggle (block: beside "All fields"; item:
  floating item tools; section: section toolbar). Hiding stores
  `_hidden: true` **as a draft** (R3) and goes live on Publish. `useCms`
  returns `data` with hidden items already removed for visitors
  (`stripHidden`, `lib/visibility.js`) and a `hidden` flag. **Every component
  that calls `useCms` does `if (hidden) return null;` before its markup**; a
  component rendering several blocks guards each one's JSX with its own flag.
  Admins see hidden things dimmed with "Hidden · Show". Blocks that must
  always render (a blog template) pass `{ hideable: false }`.
- **Never:** filter `_hidden` by hand, delete content to "hide" it, or add a
  separate show/hide setting.
- **Proven by:** `check:inline` (hidden guard); acceptance "“Hide” on a
  block / list item / CMS-page section…" and "a hidden … is not in the
  visitor's HTML".

#### R24 — Forms use `submitForm()` and email the address set in Site tools
- **Must:** components call only `submitForm(name, payload, { honeypotField })`
  from `lib/forms.js`. It stores the submission (`POST forms/<name>/submit/`),
  then for real leads (honeypot empty) emails it through **FormSubmit.co** to
  `forms.notifyEmail` and fires `track("generate_lead")`. The address is set
  in **Site tools → Settings → Form notifications**, the FIRST settings card,
  with **Send a test email**. FormSubmit emails an activation link on the
  first send. After activating, the owner replaces the address with
  FormSubmit's private alias before launch (launch-check warns until then); the
  address is never displayed on the site (R27).
- **Never:** `fetch` the submit endpoint or formsubmit.co from a component;
  `mailto:` / EmailJS / Formspree; a hard-coded or invented recipient.
- **Proven by:** `check:inline`; acceptance "a stored submission is emailed
  via FormSubmit to the Settings address", "generate_lead is pushed…", "the
  submission is also in the CMS inbox".

#### R25 — Tracking and verification are configured in Site tools, never in code
- **Must:** search engine verification codes (Google, Bing, Yandex,
  Pinterest, Meta domain) are set in **Site tools → Settings → Search engine
  verification** (a pasted `<meta>` tag is reduced to its code, then
  validated) and rendered in every page's `<head>` by `verificationFrom()` in
  `lib/seo.js` through the root layout's metadata. GTM, GA4, Google Ads (+ lead label), Meta Pixel, TikTok, LinkedIn
  (+ lead conversion id), Clarity and Hotjar are IDs in **Site tools →
  Settings → Tracking & analytics** (validated server-side), together with
  **data layer variables** (pushed before GTM loads), the Google
  **consent-mode default**, event toggles, "Don't track signed-in admins" and
  custom head/body code. `<Analytics analytics={settings.analytics} />` in the
  root layout renders every tag. Events go through `track(name, params)` in
  `lib/track.js` only. The kit fires `page_view` (in-site navigation),
  `generate_lead` (`{form_name}`) and `contact_click` (`{method, value}`);
  with GTM present it does not also call gtag (no double counting).
- **Never:** a tag snippet, ID or verification `<meta>` hard-coded in the
  layout; `gtag` / `fbq` / `dataLayer.push` called from a component; data
  layer variables added in code.
- **Proven by:** `check:inline`; acceptance "data layer variables are pushed
  before GTM", "the GTM container from Settings is loaded", "page_view is
  pushed on in-site navigation"; site-audit fails when a verification code set
  in Settings is missing from the home page `<head>`; launch-check warns while
  no verification code, no analytics ID or no consent default is set.

#### R26 — Every claim is true
- **Must:** publish only numbers, ratings, reviews, credentials, memberships,
  awards, guarantees and price claims the owner has confirmed. A new business
  ships with no stats. Placeholder social proof (testimonials, client logos,
  star ratings) ships **hidden** (`_hidden: true` in its defaults, R23) until
  the owner supplies real ones. Describe pricing exactly as the owner does.
  Industry or regulatory facts in the copy (thresholds, deadlines, rates) are
  current and checked against the official source.
- **Never:** invented counts ("250+ clients"), ratings ("4.9/5", ★★★★★),
  satisfaction percentages, years of experience, "trusted by …", awards,
  certifications or accreditation logos the business doesn't hold, made-up
  testimonials (fake reviews are illegal in many countries), or price
  promises ("fixed fees", "from £X") the owner didn't make.
- **Proven by:** launch-check "Confirm these claims are true" (published CMS
  content and visible testimonials) and site-audit `[claims]` on every
  rendered page (code defaults included). With `LAUNCH=1` these fail until
  the owner confirms them (`CLAIMS_CONFIRMED=1`). The report lists every claim
  kept.

#### R27 — Brand and contact details come from one place, and only what the owner publishes
- **Must:** the brand name comes from `SITE_NAME` / `organization.name`.
  Renaming a business means changing settings and brand assets (logo,
  favicon, app icon, default social image) and nothing else; no old name
  survives in code, images, alt text or metadata. Contact channels (phone,
  email, address, hours) come only from `SiteSettings.contact` (or one CMS
  block). An empty field means that channel appears **nowhere**: header,
  footer, legal page, contact page and JSON-LD. Ask the owner which channels
  are public; some businesses publish none and use a form as the only route
  in. The form-notification address (`forms.notifyEmail`) is private and never
  displayed (R24).
- **Never:** a hard-coded `tel:` / `mailto:` link or a phone/address typed
  into a component; a channel the owner didn't approve; the notification
  address on a page; a leftover old brand name or logo.
- **Proven by:** `check:inline` (hard-coded `tel:`/`mailto:`); site-audit
  (every phone/email shown must equal `SiteSettings.contact`; the
  notification address is never shown; one phone/email site-wide);
  launch-check (`formsubmit-alias`).

#### R28 — What the business sells is its real list, each a complete, linked page
- **Must:** one collection entry per service or product line the owner
  actually offers, named the way the owner names it. Every entry follows one
  template (R14) with real substance: a hero with a keyword H1 and (where it
  helps) an "at a glance" card (`highlights`), what's included, who it's
  for, how it works, what the customer needs to know or provide, 5–8 FAQs
  and a call to action — at least 600 words of real content. Each entry is
  linked from its index page (cards are links), from the main navigation
  areas (home, footer) and from related guides, and links to its related
  guide (hero `secondary_*`). Service and FAQPage JSON-LD come
  automatically (§9). Retiring an offering: unpublish or delete its page,
  add a 301 to the nearest page, and remove every link, card, FAQ and article
  that sells it. **Article categories** are the site's real topics, derived
  in P7 from what the articles and offerings actually cover, and live in ONE
  place: the blog collection's `fields.category.options` in Settings (the
  article editor and "＋ New" offer exactly that list; `ARTICLE_CATEGORIES`
  in `lib/blog.js` is only a fallback). Every published article uses one of
  them.
- **Never:** a page for something the owner doesn't offer; thin entry pages;
  cards that aren't links; a renamed or removed URL without a 301; articles
  with no category list, the kit's placeholder categories ("News", "Guides",
  "Updates"), invented topics the site doesn't cover, or an article filed
  under a category that isn't in the list.
- **Proven by:** site-audit (every published entry linked from its index;
  at least `ENTRY_MIN_WORDS`, default 600, words; `PASS categories: articles
  use the site's own category list` from the launch-check item
  `article-categories`, which fails at any level); acceptance (template fit).

#### R29 — One primary action, an honest pricing story, keyword-led structure
- **Must:** one primary call to action, chosen with the owner and worded
  identically everywhere (header, heroes, section CTAs, footer); secondary
  actions are outline buttons. The contact/enquiry page is a real page: its
  H1 at the top, then what happens next, what to have ready and links to the
  main offerings (at least 120 words besides the form). The form is
  definition-driven (§5.4) and asks for what the owner needs. If prices vary,
  explain what shapes a price instead of inventing one. On every page the H1
  names the topic with its keyword (slogans go in the eyebrow or subtitle),
  the H1 is the first visible heading, and footer titles are styled text,
  not headings. Put the main things (offerings, how the business works, the
  primary action) in the main places (hero, overview section, CTA, footer)
  without departing from the site's theme (R9, R17).
- **Never:** competing CTA wordings; a contact page that is only a form;
  slogan-only H1s; h1–h3 in the footer; a redesign that leaves the existing
  look.
- **Proven by:** site-audit (the H1 shares a keyword with the page title —
  slogan-only H1s fail; first visible heading is the H1; no footer headings;
  contact page has content beyond the form); review (grep the CTA wording
  across `src`).

#### R30 — Edit mode never changes, hides or crowds the page
- **Must:** every edit tool — the block pill and Hide, item tools, "＋ Add",
  🔗, "Replace image", section toolbars, labels and notices — is a kit
  floating tool (`components/cms/floating.jsx`): it leaves only a hidden
  zero-size anchor in the page and is drawn in the admin layer at the end of
  `<body>`. So turning editing on moves nothing (outlines only), no
  overlapping section or `overflow-hidden` card can cover or clip a tool, and
  tools stay inside the viewport, below the fixed header, clear of the admin
  bar and outside small targets (they never cover the text they edit or its
  neighbours). The admin bar, its menus and every panel live in the same
  layer, unaffected by any zoom/scale the site puts on the page: the bar is
  always **one line** (actions that don't fit move into "More"; none are
  dropped) and every menu opens fully on screen. **Every list a block owns is
  editable:** `<E.Item>` on each item and `<E.Add>` for the list, nested lists
  included (cards, reviews, steps, links, logos…). Interactive wrappers
  (carousels, `pointer-events-none` layers, whole-card overlay links) let an
  admin reach the editable content while editing (e.g. the visible card
  accepts clicks; overlay links render only when editing is off).
- **Never:** edit buttons placed in the page flow or positioned inside a
  section; z-index fights with the site; a bar that wraps or hides actions;
  menus positioned inside a transformed container; a list that can't grow or
  shrink; site markup that blocks clicks on editable text in edit mode.
- **Proven by:** `check:inline` (every list in a block's defaults has
  `E.Item` and `E.Add`, or a `cms-fixed-list: reason` comment); acceptance
  "edit tools take no layout space", "editing on/off moves nothing in the
  header", "edit tools are hidden until their block is hovered", "block tools
  are never covered", "the admin bar is one line" (desktop, phone, 1920px),
  "“More” opens fully on screen with every action clickable", "touch: tapping
  a block shows its edit tools".


#### R31 — Every site ships a tracking plan derived from its business
- **Must:** the plan (`SiteSettings.analytics.plan`, edited in Site tools →
  Tracking) is built from the site's real facts: the panel's **Scan site**
  (every page as a visitor sees it) plus the database (forms, collections,
  settings). **Build from library** (`api/tracking_library.py`: base set,
  business packs, page-type rules, stage detectors — each only where it
  applies: no phone shown → no call conversion) and/or **Ask AI**
  (`ai/tracking-plan/prompt|apply`, references checked against the facts)
  propose; the owner reviews the diff and **Approves**. It holds
  **intents** (one per real offering), **segments** (customer types),
  **stages** (switching, deadline, price, starting, concerns),
  **conversions** (primary = real leads; secondary = signals) and
  **audiences** (each with a purpose). The kit captures events with no site
  code: every `useCms` block renders `{editButton}` first inside its root
  (for visitors a hidden marker naming the block), CMS-page sections are
  wrapped in `[data-track-block]`, every `<form>` has `data-cms-form`, and
  `lib/trackCapture.js` records CTA clicks, section views, scroll depth,
  engaged service views, FAQ opens, form start/error/abandon, outbound
  links, downloads and contact clicks. `track()` sends each to every tool in
  its own vocabulary (one Meta event per action with every matched
  conversion id; GA4 `cv_<id>` per conversion), with the same event id as
  the server copy; `submitForm()` sends the visitor's intent profile and the
  server matches lead conversions. Every enabled conversion passes the
  **Checks** (trigger → sent → received); connected tools are synced through
  their APIs (`api/tracking_sync.py`). The approved plan is **complete**
  (`tracking_plan.completeness`, shown as `report.gaps`): every lead form
  has a primary `generate_lead` conversion, every offering page an intent,
  every booking/contact page (`ctaPages`) a `cta_click` conversion, and
  every option of a "who are you" form field (business type, industry,
  size…) a segment. A full Checks run passes only if it tested at least one
  lead conversion per lead form (zero tests is a fail).
- **Must (installed on every environment):** after the plan is approved in the
  integration database, export it —
  `python manage.py tracking_export ../frontend/scripts/tracking-seed.json` —
  and have the site's seed script run `scripts/tracking-seed.mjs` last (the
  kit ships it; `npm run cms:seed` calls it). It installs the scan and the plan
  **approved** on any environment that has none, so the conversions set up
  during integration are there from day one, visible under Tracking, and the
  owner only adjusts them. It never overwrites a plan the owner already has
  (`--force` does), and tool IDs (GA4, GTM, Meta…) are never in the fixture.
  Re-export after the page paths or forms change.
- **Never:** a valid but thin plan (an empty or partial plan "passes" nothing);
  conversions, events or audiences written in code; triggers that
  depend on text the owner can edit (bind to blocks, paths, form option
  values); personal data in any event; telling the owner to set events up
  inside Meta Events Manager, GTM, GA4 or Google Ads (only account creation
  and the one-time Connect are theirs).
- **Proven by:** `check:inline` (every block renders `{editButton}`; every
  form with `submitForm` has `data-cms-form`; no tracking calls outside the
  kit's tracking modules); acceptance "tracking: …" checks (CTA, section,
  FAQ, form start/abandon, lead with server conversions and matching event
  ids, no personal data); site-audit (every intent page carries the block
  markers; no dangling trigger; no plan gap — `PASS tracking: the approved
  plan covers every lead form, offering page, booking page and segment`);
  verify-tracking (a full run that tested every lead form); launch-check
  (plan approved, complete, not stale, checks passing, worker running); backend `api/tests_tracking.py`; `tracking-edge.mjs` (edge cases).

#### R32 — Consent first
- **Must:** `<HeadTags>` (in `<head>`) sets Google Consent Mode
  v2 defaults from the plan's region (uk_eu → denied until the visitor
  chooses; us → granted, Global Privacy Control honoured; other → Settings
  → Consent default, and denied while that is empty) before any tag. Visitors in the
  EEA, UK and Switzerland are opt-in whatever the region says
  (`lib/consentRegions.js`). Meta, TikTok and LinkedIn load only
  with marketing consent, Clarity and Hotjar only with analytics consent
  (`components/seo/ConsentedTags.jsx`). Tags that somebody added **inside
  the Tag Manager container** (a Meta pixel as custom HTML ignores Consent
  Mode) are held with `gtm.blocklist` until marketing consent; Google's own
  tags stay with Consent Mode. Pasted code from Settings waits too, unless
  its element says `data-consent="necessary"` or `"analytics"`. Google applies
  the list when the container loads, so "Accept" loads the page once more,
  never over typed text. Without consent, cookies those tools left earlier
  are removed on every page. When any tag is set, the kit's
  `ConsentBanner` shows to every visitor who is opt-in (editable text, Accept all and Reject all equally
  prominent, Choose per category) and every page has a "Cookie settings"
  control (`data-cms-consent-open` / `<CookieSettingsLink>`). Without
  analytics consent nothing is written to the visitor's device except the
  consent choice itself; the intent profile lives in page memory. Server
  copies honour the same consent (hashed identifiers only with
  `ad_user_data`). The privacy/cookie policy describes analytics cookies,
  enquiry records and how long they're kept.
- **Never:** a tag before consent in an opt-in region; a pre-ticked choice;
  a "Reject" that is harder to find than "Accept"; `localStorage` /
  `sessionStorage` / cookies written by site components.
- **Proven by:** `check:inline` (no visitor storage outside the kit's
  consent and profile modules); acceptance "consent: …" checks (denied → no
  Meta/TikTok/LinkedIn requests and no `_fbp`; accepted → tags load;
  withdrawn → stored profile gone); site-audit (banner and Cookie settings
  present when tags are set; privacy page keywords); `tracking-edge.mjs` (edge cases;
  section G opens a container with a pixel in it, then **the site's real container**: from
  Settings, or `GTM_ID=GTM-… ` when the test site has none, and it prints when it had neither);
  on the live site `verify-tracking.mjs` or `SITE_URL=… node consent-tags.mjs`, and the
  launch check `consent-tags` shows the runner's last answer.

#### R33 — Contacts are privacy-safe
- **Must:** every stored, non-test enquiry with an email or phone creates or
  updates a **Contact** (Site tools → Contacts): what they wanted (form
  answers + intent profile), customer type, stage, source, approximate
  location (CDN headers / optional GeoLite2 — never the IP), pipeline
  status, notes. Forms that offer marketing use the `consent_marketing`
  field type, **unticked**; only opted-in contacts ever reach an ad-tool
  audience (hashed). Non-clients are erased after the retention period;
  "Export" gives a person everything held; "Erase" removes them everywhere
  (including synced audiences) and blocks re-creation from in-flight events.
  Contact endpoints are admin-only and never cached; exports, erasures and
  connections are written to the audit log.
- **Never:** contact data in a public response, an AI prompt or a tracking
  event; merging contacts automatically on a shared phone number; adding
  people who didn't opt in to marketing lists.
- **Proven by:** backend tests (permissions, opt-in gate, purge, erase
  cascade + tombstone, export content, audit log); `check:inline` (opt-in
  never pre-ticked); acceptance "contacts: a test lead creates no contact; a
  real lead does; erase removes it"; `tracking-edge.mjs` (edge cases).

#### R34 — Audited before and after; every page properly linked
- **Must:** in P0, before any change, record the **SEO baseline**:
  `AUDIT_JSON=<frontend>/.gates/seo-baseline.json node site-audit.mjs`
  against the site as it was. Every failure in it is fixed by P8, and
  `CMS_REPORT.md` has a `### SEO audit` section: `before: N failures …`,
  `after: M failures …` (M is pass 2's, so 0), what was fixed, and
  `internal links: …`. **Keywords:** every indexable page except legal
  pages has its own primary keyword (SEO → Essentials), and no two pages
  share one. **Internal linking** follows one architecture
  (§10 "Internal linking"): home → indexes → entries; every page has at
  least one link from another page's content (menus and footers don't
  count as context), is reachable within **3 clicks** of the home page,
  and is in the sitemap; every **offering page** is linked from the content
  of at least **2** pages (its index card and the home page or a related
  guide) and links at least one related article; every **article** is
  linked from content (index, related articles) and links the offering it
  supports; anchor text names the target's topic — never "read more",
  "click here", "learn more" or empty (a card whose visible text is
  generic gets an `aria-label` that names the page); links point at the
  final URL, never a redirect; internal links are never `rel=nofollow`.
  Articles get their keyword in the article editor ("Primary keyword",
  needed to publish) or the SEO panel; AI-made entries get it from the reply.
  Body copy links inline with `[anchor words](/path)` in a section's
  `content` (the kit renders it; AI prompts list the pages and the missing
  links). **Site tools → SEO → Internal links** (`lib/siteScan.js` +
  `api/link_audit.py`) shows the graph's problems and **suggested links**
  (copy that already mentions another page's topic); the improvement loop
  is: Scan → fix every "Must fix" → add the suggestions that help the
  reader → Scan again.
- **Never:** an orphan or buried page; an offering or article reachable
  only through menus; "read more"/"click here" anchors; one anchor text for
  two different pages; links to redirected URLs; a page or link hidden to
  dodge the audit; skipping or retaking the SEO baseline; a report without
  the before/after numbers; a page without a primary keyword, or two pages
  chasing the same one.
- **Proven by:** `seo-baseline` gate (`.gates/seo-baseline.json` exists);
  site-audit (the backend link audit of the production build: orphan,
  unreachable, too deep, offering/article contextual links, generic/empty
  anchors, redirected links, nofollow, missing or shared primary keywords —
  `PASS links: every page is linked in
  context, within 3 clicks, with descriptive anchors`); launch-check
  `internal-links`; report gate (`### SEO audit` with the baseline's and
  pass 2's failure counts and an `internal links:` line); backend tests
  (`api/tests_links.py`).

#### R35 — AI access (MCP) is part of the integration
- **Must:** install `mcp_access` in the Django project and deploy `mcp_server`
  next to it as `MCP_GUIDE.md` says; give the project's own business functions
  tools in a `capability_modules` module that calls the **existing** views, so
  one set of validation and role checks decides; run `manage.py mcp coverage`
  until nothing is undecided — every route has a tool or a reason in
  `mcp_project.json`; money, refunds, deletions and anything without history is
  `risk=SENSITIVE` with a `preview`; actions that must not happen twice take an
  `idempotency_key`; text from customers is `untrusted=True`; run `site_eyes`
  so the assistant can look at the published page, with staff pages and
  counting links in `EYES_CLOSED_PATHS`.
- **Never:** a tool that takes SQL, code, a shell command or a web address to
  fetch (a picture handed over by the chat app, `mcp_access/files.py`, comes
  only from that app's own file host); business logic or a database connection in `mcp_server`; a tool that
  writes live content when a draft exists; one shared token for everyone; an
  approval the AI can give itself; a real refund, payout or shipment as a test.
- **Proven by:** `mcp-access` gate (`mcp_server/tests/e2e.py`: a real sign-in and
  MCP client against this project's code on a throwaway database — discovery,
  consent, wrong address, missing permission, draft → publish, approval, replay,
  disconnect, coverage); backend tests (`mcp_access/tests/`).
#### R36 — Journeys: the whole customer journey, first-party
- **Must:** the kit's `lib/journey.js` records every visit on the site's own
  server (`POST journeys/collect/`, `api/journeys.py`): each page with its
  real reading time and scroll depth, every click, FAQ, form step, lead and
  purchase that `track()` sees, where the visit came from (channel, source,
  campaign, referrer site, ad click id by name, AI assistants), device and
  town (the host's location headers or the server's IP-to-town file,
  `manage.py geoip_update`; never the IP). Every step reads as the action the
  person took (`api/journey_words.py`): the words of every button, tab, switch
  or link they clicked and the section it was in (clicks that are not a call
  to action go to Journeys only, `trackJourney`), each question they opened,
  each form field they filled (its label, never its value) and the one they
  stopped at, where they left (last section seen, how far down); each stage
  says what it means and which step got the visit there. It is fed by
  `lib/track.js` and `lib/trackCapture.js` only, so a
  site needs no code of its own: every block renders `{editButton}` and every
  form has `data-cms-form` (R31), and the steps carry them. Without analytics
  consent nothing is written on the device: the server joins a visit's pages
  with a key that changes every day and keeps no IP, user agent or personal
  data; with consent the profile's visitor id (hashed) follows a visitor over
  visits and an enquiry shows the visits before it on its contact card (R33).
  Staff read it in **Site tools → Journeys**: overview against the period
  before, the stage ladder (Arrived → Engaged → Interested → Ready to act →
  Started → Converted), funnels, the page-to-page flow, pages (reading time,
  exits, conversion lift), single visits step by step and live. In P7 open
  Journeys → Funnels → **Build from the site**: there is a funnel ending in
  each lead form's lead (and the shop's purchase), built from the business,
  not from code. Retention, cookieless counting and stage names are
  owner settings (Journeys → Settings); the privacy page says visits are
  counted without cookies (LAUNCH_GUIDE.md).
- **Never:** a second analytics collector, beacon or visitor id written by
  the site; a funnel or stage list in code; an IP address, user agent, name,
  email or phone in a step; a field's value; visitor storage without consent;
  signed-in staff or bots counted as visitors; a contact's visits shown without
  their analytics consent; a step shown as an event name or a code key
  ("cta_click", "home-hero", "questions.4") instead of what the person saw.
- **Proven by:** `tracking-edge` section J (a test visit's pages, reading
  time and clicks stored in order; every step a plain action with the words
  clicked and where the visit stopped; counted without consent with nothing on
  the device; an admin's browsing not recorded; a funnel for every lead form;
  every Journeys tab opens); `mcp-access` (the analytics tools answer through
  the gateway); backend tests (`api/tests_journeys.py`: channels, stages,
  ordered funnels, visitor funnels, flow, pages, purge, forget, erase,
  `PlainWordsTests`, `TownTests`).
#### R37 — The admin is part of the site
- **Must:** set the site's identity in the `cms.css` theme block and `lib/brand.js`, so the sign-in page,
  the dashboard, every Site tools page and Journeys read as part of the site: `--cms-font` (the site's
  body font, e.g. `var(--font-x)`), the five `--cms-*` colours (R17), `--cms-canvas`, `--cms-login-bg` and
  `--cms-login-ink` (the sign-in page in the site's own look: its dark hero, gradient or colour), and
  `SITE_LOGO` / `SITE_LOGO_ON_DARK` in `lib/brand.js` (the site's logo files). The kit's admin is built
  from one panel system (`components/admin/panels.jsx`: KPI strip, panels, ranked lists, tables, charts,
  takeaways, fitted pages) and reads only theme tokens (`--cms-ink`, `--cms-muted`, `--cms-line`,
  `--cms-surface` …), so it follows every site without per-page styling. On a laptop (≥1280×640) **every**
  admin page is exactly the window's height: the dashboard and Journeys share the height between rows
  (`FitPage` / `FitRows`), list pages keep their header and filters and scroll the list inside its panel
  (`cms-page` + `cms-page-fill` / `cms-split`, sticky table headers). Pages use the window's width with a
  small even gutter, never a centred column with empty sides. A funnel always has a funnel's shape (one
  tapering silhouette; the numbers go in the bands), so flat or empty steps still read as a funnel. On a
  phone nothing scrolls sideways. Look at the sign-in page, the dashboard, every Site tools page and every
  Journeys tab at 1440×900, 1280×720 and 390px before P8, with real or sample data, and fix what looks
  unfinished: wrapped labels, cut-off columns, empty space, a cramped or clipped sidebar.
- **Never:** a hard-coded colour or font in an admin component (kit or site); the kit's default accent,
  font or sign-in background left on a site that has its own; restyling the admin page by page instead of
  through the theme tokens; an admin page that scrolls on a laptop when its list could scroll inside its
  panel; a centred column with empty sides; a funnel whose bands are sized by the numbers (flat data turns
  it into blocks); an admin page that scrolls sideways on a phone; a dashboard that counts one
  hard-coded form.
- **Proven by:** acceptance "admin look: …" (the sign-in page uses the site's font, accent and brand; the
  dashboard uses the site's font; Journeys fits a 1440×900 window; every admin page fits a laptop window;
  admin pages use the window's width; the funnel keeps a funnel shape; the dashboard fits a phone); backend
  tests `KitAdminTokenTests` (no palette colour in a kit admin file) and `KitAdminLayoutTests` (every admin
  page is a fitted page, no centred column).
---

## §0.3 — Field notes (lessons from production integrations)

Each note below cost a real project hours. They are mandatory in the same way
the rules are; `check:inline` proves F1, the rest are listed in the
final checklist.

**F1 — Shared means shared, through every wrapper.** See R5. A navbar that is
registered as `withCmsProps(Navbar, …)` *and* `cmsCopy(Navbar, "header-copy", …)`
has two blocks; both need `shared: true`, otherwise the header's words are
counted in (and rewritten by) every page's AI assist. Verify in the AI assist
panel: the "Site-wide, not counted" line must list the header, footer, cookie
banner and every block shared between routes.

**F2 — Number inputs never coerce on keystroke.** Typing `0.5` passes through
`"0."`; `Number("0.")` is `0`, so a controlled `value={String(Number(v)||0)}`
eats the dot and only `0` or `1` can ever be typed. Use
`components/cms/NumberInput.jsx` (keeps the typed text, accepts `,` or `.`, clamps
to min/max only on blur). Never write `onChange={(e)=>set(Number(e.target.value))}`
on a controlled input; the same applies to slugs, phone numbers and any field
that is reformatted while typing — normalise on blur or on save.

**F3 — Proxying `/cms/api` through Next.** The kit's default is a separate API
origin. If the site proxies the CMS through Next `rewrites()` (one origin, no CORS)
then: set `skipTrailingSlashRedirect: true` (Next otherwise strips the slash the
kit sends, Django redirects back, and every panel stalls until a timeout);
redirect trailing slashes for *pages* yourself in `middleware`/`proxy` (build the
address from the site's public origin and strip leading slashes: a cloned `nextUrl`
puts the slash back and goes round for ever, and `new URL("//other.com", …)` leaves
the site); exclude
`cms/` from the matcher (the kit's `proxy.js` already does); and in
production route `/cms/api/` straight to the backend in the web server. Proof:
open the SEO panel and Page AI assist — each must load in well under a second
(`curl -w '%{time_total}' …/cms/api/settings/site/` is the quick check).

**F4 — Admin code never reaches visitors.** `AdminBar`, `SeoEditPanel` and
everything they import (Site tools embeds every `/admin/*` page) must be loaded
lazily after the session says the visitor is an admin:
`components/cms/AdminGates.jsx` (`<AdminBarGate />` in the layout,
`<SeoPanelGate path>` inside `<PageSeo>`). Never import `AdminBar`,
`SeoEditPanel` or `SiteTools` statically from a layout or a page.

**F5 — After "Apply", the admin must see the result.** Drawers dim and lock the
page, so drafts applied behind one are invisible. Page AI assist closes itself
shortly after a clean apply and offers "Close and review on the page". Any new
apply flow does the same.

**F6 — Images.** Never write a bare `unoptimized` on `next/image`; it ships the
original file (often 1–2 MB PNGs) — thumbnails included. Only uploaded media
served through a rewrite may be `unoptimized={isUploadedMedia(src)}`. Source
images over ~300 KB need `sizes`; hero/LCP images get `priority`.

**F7 — App store links are settings, not code.** If the site promotes a mobile
app: Settings → Your business → *App download links* (`appLinks`, validated by
the backend) is the only place the iOS and Android links live. The layout reads
them with `getSiteSettings()` and provides them through `AppLinksProvider`
(`appLinksFrom` in `lib/appLinks.js` is server-safe; `components/app/StoreBadges.jsx`
is the client half). Every "Download the app" button renders
`<StoreOr>` / `withStoreLinks(...)` (store badges when links exist, otherwise the
fallback link), the footer renders `<StoreQrCodes />` (scan-to-download QR plus
a link per store), and a store ticked off or without a link is hidden
everywhere at once so a one-platform launch works. Never hard-code a store URL,
and never show a store the owner has not confirmed (R26). Pages are cached, so `AppLinksProvider` also re-reads `settings/site/` in the browser (kept in memory for 2 minutes): a link saved in Settings shows up without waiting for the page cache or the webhook. Needs the
`qrcode-generator` dependency.

**F8 — Builds must not depend on the CMS being up.** Every server read has a
timeout (`lib/cms.js` aborts after 4 s) and falls back to built-in content. A
page built while the CMS was unreachable carries the fallback until its ISR
window ends or the revalidation webhook fires (R7), so after a first deploy
save Settings once (or hit the webhook) and re-check the footer and app
buttons. Check CI builds with the CMS offline.

**F9 — One backend when the host project already has one.** Mount the `api`
app inside the host Django project (`path("cms/api/", include("api.urls"))`),
keep the project's own user model (the CMS follows `settings.AUTH_USER_MODEL`;
its `CustomUser` is swapped out, like Django's `auth.User`, so never switch a
live project to `api.CustomUser`), keep staff sessions in their own
cookie (`/cms/api/` uses the admin session), add the origin to
`CSRF_TRUSTED_ORIGINS`, and run `createcachetable`. Do not run a second Django
for the CMS.

**F11 — No manual keys for the owner.** Tracking credentials are encrypted with `TRACKING_SECRET_KEY`; when it is unset the backend derives one from the Django secret key, so "Connect" works with zero setup. Never tell the owner to set an environment variable for something the dashboard can do; if a feature needs a secret, generate or derive it.

**F12 — Paste the code, not each ID.** Site tools → Tracking and Settings → Tracking both start with *Paste your tracking code* (`components/admin/tracking/PasteCode.jsx`, `lib/trackingSnippet.js`): the owner pastes the head/body snippets the tools give them; GTM, GA4, Google Ads, Meta, TikTok, LinkedIn, Clarity, Hotjar IDs and search-console meta tags are read out, saved at once and shown as connected. The site loads the tags itself, so pasted code is never injected twice. Extend the parser when a new tool is added.

**F13 — A page's SEO key comes from the page, not the URL.** Several URLs can share one SEO record (e.g. `/en-my/app` canonicalises to `/en-sg/app`). Coverage, page AI assist and the section prompt use `useAdmin().seoPath` (set by that page's `<PageSeo>`), falling back to the URL only when none is set; otherwise switching country on a market-neutral page shows 0%. Market-neutral pages must keep one record; per-market records exist only for pages whose content differs by market.

**F14 — One request hook per site.** Next 16 calls it `proxy.js`, older versions
`middleware.js`, and a build with both fails. The kit's redirects therefore live
in `lib/cms-middleware.js` (CORE) and `proxy.js` is ADAPT: a site that already
has a hook keeps it and calls the kit from it (MANIFEST). `kit-verbatim` fails
when there are two hooks, none, or one that skips the CMS redirects.

**F10 — Verify on a production build.** `next build` + the gates, not `next dev`:
dev hides prerender failures, and a blocked font host makes dev serve broken pages.
A build that "passes" must be grepped for `Error occurred prerendering`.

---

## §1 — Modes

| Attached with this file… | Do this |
|---|---|
| A whole frontend repo, no other instruction | **§2 Autonomous mode**: all phases, in order. Report after each phase, then continue. |
| One or more specific files | **§5 Input router**, once per file, in dependency order (layout → pages → sections → forms → lists → blog). Every rule still applies. |
| A brief, screenshot or markup for a new page | **§7** (collections / one-off pages) or **§8 Copy Structure** (from a reference). |
| One phase heading from §2 | Run only that phase, end green, stop. |

Framework: Next.js App Router (`src/app`), React 18+, Tailwind. On another
framework, map each concept (server components, `generateMetadata`, route
handlers) to its equivalent and say so in the report. Kit files assume the
`@/` alias → `src/`.

---

## §2 — Autonomous mode (whole repo)

Each phase ends green: build passes, no hydration warnings, public pages
unchanged. Each phase names the rules it builds; tick them as you go.

**P0 — Audit (no code changes). Rules: R12, R26, R27, R31, R34.** List the framework and
version, router, styling, every route, every section component and its
hard-coded copy, lists, images, links, forms and their submit code (R24),
tracking snippets and IDs (R25), existing SEO/metadata, the fixed-header
height (R15), and every phone number / email / address in the code (R21,
R22). List every claim on the site (numbers, ratings, testimonials,
credentials, price promises — R26), what the business actually offers (R28)
and which contact channels the owner wants public (R27). Note what a lead
looks like for this business, its offerings, customer types and the
questions visitors ask — the tracking plan is built from them in P7 (R31).
Output one table: `file → what's hard-coded → useCms name → phase`, and
a list of the business details you'll need from the owner.

**Before any change, take the visual baseline** of the site as it is today
(production build running): `node frontend-kit/acceptance/visual.mjs
--baseline --dir <frontend>/.gates/visual`. It is what R9 is measured
against in every later pass. Never retake it after you start changing code.

The baseline records each page's server-rendered words, headings, links and
images (no browser, no screenshots). Content that is meant to differ per visit
(a live counter, a random quote) gets `data-visual-ignore`. If a rule *requires*
a change the baseline can't contain (a staff link, one contact address, one H1, a
guide block for R34), retake only those pages' baselines from the converted site
and list them in the report. Carousels and auto-advancing slides should also stand
still under `prefers-reduced-motion` (a WCAG rule).

**Then record the SEO baseline** (R34) the same way, on the same untouched
build: `AUDIT_JSON=<frontend>/.gates/seo-baseline.json node
frontend-kit/acceptance/site-audit.mjs` (it runs without the CMS; with
`CMS_USER`/`CMS_PASSWORD` and a running backend it also audits the link
graph). It exits non-zero — that's expected; it is the "before". Turn every
failure in it into a line of your plan (which phase fixes it), and list the
site's link structure: which pages link to which in their content, orphans,
pages only reachable through menus, generic anchors.

**Exit check P0:** the audit table covers every file under `src/app` and `src/components` (count them); the owner-details list exists; `<frontend>/.gates/visual/baseline/index.json` and `<frontend>/.gates/seo-baseline.json` exist; every baseline failure has a phase that fixes it. No file changed (`git status` clean, `.gates/` aside).

**P1 — Install the kit. Rules: R1, R4, R5, R6, R7, R8, R15, R17, R19, R25, R30, R32, R36, R37.**
1. Copy `frontend-kit/src/**` into `src/` (R1). Do not overwrite site files
   that aren't in the manifest; if a path collides, stop and report it. The
   kit brings the API client (R4), prompt/paste UI (R5, R6), revalidate route
   (R7), server reads with `X-CMS-Frontend` (R19) and SSR data (R8).
2. Set `SITE_NAME`, `SITE_LOGO` and `SITE_LOGO_ON_DARK` in `src/lib/brand.js`
   (or `NEXT_PUBLIC_SITE_NAME`). At the top of `src/app/cms.css`, set the five
   `--cms-*` colours to the site's palette at ≥4.5:1 contrast (R17),
   `--cms-first-section-tools-top` to the fixed header height + 8px (R15), and
   the admin's identity (R37): `--cms-font` (the site's body font),
   `--cms-canvas`, `--cms-login-bg` and `--cms-login-ink`.
3. Copy `frontend-kit/scripts/check-inline.mjs` and `check-sections.mjs` to
   `scripts/` and add the npm scripts
   `"check:inline": "node scripts/check-inline.mjs src"` and
   `"check:sections": "node scripts/check-sections.mjs"`.
4. Env (`.env.local`): `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SITE_URL`,
   `REVALIDATE_SECRET` (the same value as the backend; never `NEXT_PUBLIC_`).
   On the backend: `FRONTEND_REVALIDATE_URL=<site>/api/revalidate` (several,
   comma-separated, when one backend serves two domains or builds), plus the
   site origin in `CORS_ALLOWED_ORIGINS` **and** `CSRF_TRUSTED_ORIGINS`.
5. Root layout (exact shape):
   ```jsx
   import "./globals.css";
   import "./cms.css";
   import { AdminProvider } from "@/components/cms/AdminProvider";
   import AdminBar from "@/components/cms/AdminBar";
   import CmsSection from "@/components/cms/CmsSection";
   import SiteLook from "@/components/cms/SiteLook";
   import Analytics, { GtmNoScript, HeadTags } from "@/components/seo/Analytics";
   import WebVitals from "@/components/seo/WebVitals";
   // …site imports…
   export default async function RootLayout({ children }) {
     const settings = await getSiteSettings();               // lib/cms.js
     return (
       <html lang={(settings.seoDefaults?.locale || "en_US").split("_")[0]}>
         <head>
           {/* Google tags and consent defaults, before anything else runs (R25, R32). */}
           <HeadTags analytics={settings.analytics} />
         </head>
         <body>
           <GtmNoScript analytics={settings.analytics} />
           <WebVitals />
           <AdminProvider>
             {/* Colours, fonts and spacing chosen by staff (lib/look.json). */}
             <CmsSection names={["site-look"]}><SiteLook /></CmsSection>
             {children}
             <AdminBar />
             {/* Inside the provider: the cookie banner is editable (R32). */}
             <Analytics analytics={settings.analytics} />
           </AdminProvider>
         </body>
       </html>
     );
   }
   ```
   Write the site's own colours and fonts into `lib/look.json`, with the CSS
   variables they set, and use those variables in the components instead of
   repeating the hex value: a colour written out in a class never changes with
   the look. Copy the file next to the backend and set `SITE_LOOK` to it.
   Keep every existing provider, font and wrapper. **Delete** every
   hard-coded tracking snippet (GTM, gtag, Meta Pixel, …) and note its IDs
   for P7 (R25). `generateMetadata` and `generateViewport` come from
   `settings/site/`, as in §5.1.
6. Add a footer link `Staff login {/* cms-static: admin entry point */}` →
   `/admin/login?next=<current path>` with `rel="nofollow"`. Use `usePathname`;
   on `/admin*` routes, link without `next`.

**Exit check P1:** `next build` passes; `npm run check:inline` runs (it may still list unconverted copy); `/admin/login` signs in and the admin bar appears; `grep -rn "gtag\|fbq\|GTM-" src/app` finds no hard-coded tag; the site looks unchanged.

**P2 — Per-route metadata. Rules: R16, R21.** Every route:
`generateMetadata()` = `pageMetadata("/<path>", fallback)` (from
`lib/seo.js`, which reads `seo/resolve/`), and `<PageSeo path="/<path>" />`
once in the page. That emits JSON-LD and gives the admin bar its SEO button
(R16). Fix heading structure now: one `<h1>`, no skipped levels (R21).

**Exit check P2:** every route file exports `generateMetadata` and renders `<PageSeo>` (grep both, compare counts with the route list); the SEO button opens on each route.

**P3 — Convert every section (§3 recipe). Rules: R2, R3, R8, R9, R10, R11,
R15, R18, R20, R23, R26, R27, R29, R30, R31.** One component at a time. After each one,
`npm run check:inline` passes for it, it renders identically (R9), it
returns `null` when `hidden` (R23), its lists are index-keyed (R18), and it
works at 390px, 768px, 1280px and 1920px (R20). Contact details come from
`SiteSettings.contact` or one shared block, never typed twice, and only the
channels the owner publishes (R21, R27). Unconfirmed claims are removed and
placeholder social proof ships hidden (R26). Every CTA uses the one primary
action wording, H1s carry the keyword and footer titles are not headings
(R29). Every list gets `E.Item` + `E.Add`, and carousels / overlay links
stay editable with editing on (R30). Every block renders `{editButton}` as
the first child of its root (the tracking marker for visitors); accordions
use `aria-expanded` or `<details>`; primary buttons that aren't links to the
form page get `data-track-cta` (R31).

**Exit check P3:** `npm run check:inline` reports **0 problems** for the whole of `src`; `next build` passes; side-by-side screenshots of every page at 390px and 1280px match the originals (R9); with editing on, each converted block shows Hide and All fields on hover.

**P4 — Forms (§5.4). Rules: R24, R29, R33.** Every form submits with `submitForm()`
from `lib/forms.js`; the recipient is `forms.notifyEmail` (Settings → Form
notifications). Delete all old submit code (fetch, `mailto:`, EmailJS,
Formspree, a hard-coded FormSubmit URL). Make the contact/enquiry page a
real page around the form: H1 first, what happens next, what to have ready,
links to the main offerings (R29). Every `<form>` has
`data-cms-form="<name>"` (R31). A form that offers updates/marketing uses a
`consent_marketing` field, unticked and never required (R33).

**Multi-step forms.** If the form only mounts on a later step, also mount it
straight away when `verificationRun()` (`lib/track.js`) is true: the URL has
`?cms-form` or `?cms-verify`, or a check's run token is active in the tab (the
checks reach the form by clicking links, as visitors do). Run the gates with
`FORM_PAGE=/path?cms-form=1`.
Declare the form in the server HTML with `<span hidden data-cms-form-declared="name" />` so the site scan and the tracking plan find it. Server-render an `<h1>` in the `Suspense` fallback when the step UI is client-only,
so the page has exactly one crawlable H1 (R29).

**Exit check P4:** `grep -rn "fetch(.*submit\|formsubmit\|mailto:.*body" src --include=*.jsx` finds nothing outside `lib/forms.js`; each form submits once in the browser and the entry appears in Dashboard → Form inbox.

**P5 — Collections, CMS pages and blog. Rules: R13, R14, R23, R28, R34.** First decide
the collections (R13). A page type IS a collection when there is an index page
listing entries AND (two or more detail pages share one section structure, OR
it is a blog/news/projects-style list that will grow). For each one:
1. Make every detail page a CMS page (`body_mode: "dynamic"`) rendered by the
   kit's renderer at `/<pathPrefix>/<slug>`, including its existing entries
   (seed them).
2. Configure it in `SiteSettings.collections` (§6.3, seeded in P7):
   - `sections` = the existing detail pages' section types, in order (R14)
   - `allowAdd` = `[]` for fixed layouts (service, project, location pages);
     body types (`rich_text`, `image_text`, `faq`, `cta`) only for long-form
     articles
   - `fields` = whatever the listing cards show that isn't a section
     (excerpt, category with its exact options, cover image). Blog
     categories (R28): the site's own topics, taken from what its existing
     articles and offerings cover (e.g. one per service area plus the
     general topics the articles share), never the kit's "News / Guides /
     Updates" and never a topic no article or offering covers. This list is
     the only source: the editor reads it.
   - `listingNote` = where admins must link a new entry from, when the index
     page doesn't list entries automatically
3. Make the index page list entries from the CMS when the site's design
   allows it (blog index: `GET blog/`; content collections:
   `GET content/pages/` filtered by prefix). Otherwise rely on `listingNote`.
4. One-off pages stay one-off: no collection, locked structure.
5. Offerings (R28): one entry per service or product line the owner offers,
   each on the full template (≥600 words, keyword H1, link to its guide),
   linked from the index cards, home, footer and contact page. Retired
   offerings get a 301 and lose every link.
6. Internal linking (R34, §10 "Internal linking"): index cards are links
   whose accessible name is the entry's title; every offering links its
   related guide (hero `secondary_*` or an inline `[anchor](/path)` in its
   copy) and every article links the offering it supports, inline, with the
   offering's name as the anchor; article pages show related articles;
   breadcrumbs on every page below the home page. No page ends up reachable
   only through the header or footer.

Then the catch-all route for CMS pages, using
`components/dynamic/DynamicContentPage.jsx` (ADAPT), which wraps the
server-rendered `DynamicPageRenderer` in `DynamicPageAdmin`. That gives admins
inline section editing, per-section AI, section Hide (R23) and (on collection
entries) the collection panel. Dynamic blog posts work the same way with
`kind="blog"`.

**Exit check P5:** `npm run check:sections` passes; `GET collections/` lists every collection with the right `count`; "＋ New …" shows only on the collection index pages; every existing detail page renders from the CMS identically.

**P6 — Sitemap, robots, redirects. Rules: R21.** `app/sitemap.js` builds
from static routes, `seo/`, `blog/` and `content/pages/`, honouring
`sitemap.include:false` and `robots.index:false`. `app/robots.js` reads
`settings/site/`. The kit's `proxy.js` calls `redirects/resolve/?path=`. Add the
static routes to `SiteSettings.sitemap.extraPaths` so the backend sitemap
report covers them.

**Exit check P6:** `/sitemap.xml` lists every public route and no noindex page; `/robots.txt` has a Sitemap line on the canonical origin; a CMS redirect returns its status.

**P7 — Seed. Rules: R5, R21, R22, R24, R25, R26, R27, R28, R31, R32, R33, R34, R35, R36.** A `scripts/seed-cms.mjs` that
fills the CMS:
- site settings, **including the `ai` block (R5) and `collections` (§6.3)**,
  with the blog's `fields.category.options` set to the site's real topics
  and every seeded article filed under one of them (R28)
- `seoDefaults.defaultOgImage`: a 1200×630 brand card (R21)
- `SiteSettings.contact` with ONLY the channels the owner publishes (R21,
  R27) — possibly none, if the owner wants the form to be the only route
- no invented claims; placeholder testimonials stored hidden (R26)
- form definitions
- `forms.notifyEmail` ONLY if the owner gave a real address (never invent
  one; otherwise it is a launch blocker, R22/R24)
- `analytics`: the tracking IDs removed from code in P1 (R25)
- per-route `seo/<path>/` with real meta descriptions (120–160 chars) for
  every page and article (R21)
- `sitemap.extraPaths`
- the privacy/cookie text: analytics cookies, enquiry records, retention
  (R32/R33; the owner confirms the wording)

Then the tracking plan (R31), in the browser as an admin: Site tools →
Tracking → **Scan site** → **Build from library** (and, if useful, **Ask
AI**) → review until the panel shows no "Not covered yet" line (every lead
form, offering page, booking page and segment option is covered) →
**Approve** → Checks → **Run checks** until every conversion passes and every
lead form was tested (connected tools also show "received"). Set the plan's
region for consent (R32) and Contacts retention (R33).

Then the SEO audit and internal links (R34), on the production build:
Site tools → SEO → **Internal links** → **Scan site**; fix every "Must fix"
at its cause (add the missing content link, rename the generic anchor,
point the link at the final URL); add each suggested link that helps the
reader (inline `[anchor](/path)` in a text block, or Ask AI on that page —
its prompt lists the missing links); scan again until "Must fix" is 0. Then
`node site-audit.mjs` until it reports 0 failures, and compare with
`.gates/seo-baseline.json`: every baseline failure is gone.

It must be idempotent. Without `--force` it fills only what is still missing
(at any depth) and never overwrites an admin's edit. It never writes invented
business details (R22).

**AI access (R35).** Follow `MCP_GUIDE.md` → "Add it to a project": install
`mcp_access`, write tools for the project's own functions, get
`manage.py mcp coverage` to 0 undecided, and add the service to the deployment.
MCP stays off (`MCP_ENABLED=0`) until the owner has its address and certificate.

**Journeys (R36).** Nothing to code: `<Analytics>` starts the capture and
`lib/journey.js` sends every step. Browse the production build once as a
visitor (a private window), then Site tools → Journeys → **Live** shows the
visit and **Funnels → Build from the site** makes one funnel per lead form
(plus "Visit to enquiry", "Reading to enquiry" and the shop when there is one).
Add the privacy sentence about counting without cookies (LAUNCH_GUIDE.md §5,
Journeys; §6 wording). Rename the stages in Journeys → Settings if the owner
uses other words (for example "Booked a call").

**Exit check P7:** run the seed **twice**; the second run changes nothing (idempotent); `GET settings/site/` shows `ai`, `collections`, `contact`, `seoDefaults.defaultOgImage` and the moved `analytics` IDs; no invented business detail was written; `GET tracking/plan/` shows an approved plan with no dangling triggers and `report.gaps` empty, and the latest check passed; `GET launch-check/` has no `article-categories` item; `GET seo/links/` shows `summary.fail` = 0; `GET journeys/funnels/` has a funnel ending in each lead form's `generate_lead`, and `GET journeys/overview/` counts the visits you made.

**P8 — Verify (three passes). Rules: all, R1–R37.** One green run is not
proof: a fix for one gate can break another. `run-gates.mjs` enforces the
order; you cannot skip a pass.

1. **Pass 1 — fix until green.** Production build (`rm -rf .next && next
   build && next start`), backend running, seed applied, tracking plan
   approved (Site tools → Tracking → Scan → Build → Approve). Run
   `node run-gates.mjs --frontend <frontend> --pass 1`. Fix every failure at
   its cause (never by weakening a gate, skipping a check or deleting
   content), then rerun **every gate** with `--pass 1` again, not just the
   one that failed (`--only` helps you iterate but never counts as a pass).
   Repeat until it prints `PASS 1 GREEN`.
2. **Pass 2 — clean re-verification.** Change nothing. `rm -rf .next`,
   rebuild, restart, rerun the seed (it must change nothing), then
   `--pass 2`. It refuses to run if any file changed since pass 1 and fails
   if the build id didn't change. If anything fails, go back to Pass 1. The
   outputs you report come from this pass; note its **fingerprint**.
3. **Pass 3 — rule-by-rule audit.** Write `<frontend>/CMS_REPORT.md` (format
   in §13): walk §13 line by line and tick each rule with its evidence, using
   `.gates/pass-2-rules.md` (the gate lines that proved it); read §11 top to
   bottom and confirm that none of the anti-patterns exist (search for each
   one); list "Defaults taken" and "Needs from the owner"; write the
   "SEO audit" section (before: the baseline's failure count, after: pass
   2's site-audit failure count from `.gates/pass-2-site-audit.json`, what
   was fixed, internal links: pages, links, links added); quote the pass-2
   fingerprint. Then `--pass 3 --report <frontend>/CMS_REPORT.md`. Any gap
   sends you back to Pass 1 (or to the report).

Then report:
1. the last line of each pass (`PASS 1 GREEN`, `PASS 2 GREEN — fingerprint …`,
   `ALL GATES GREEN — 3 of 3 passes`) and `.gates/pass-2-rules.md`, verbatim
2. the §13 checklist from `CMS_REPORT.md`, one line per rule, with evidence
3. "Defaults taken" (R12)
4. "Needs from the owner": every launch-check blocker that needs real
   business data or production config (R22), plus the FormSubmit activation
   step (R24), every remaining launch-check warning, and a pointer to
   `LAUNCH_GUIDE.md` (domain, leads, Search Console, Bing, GTM/GA4, consent)

**Exit check P8:** run-gates printed `ALL GATES GREEN — 3 of 3 passes`; no file changed after pass 2.

---

## §3 — Section conversion recipe (exact)

Before:

```jsx
export default function Pricing() {
  return (
    <section className="py-20">
      <p className="eyebrow">Pricing</p>
      <h2>Simple, <span className="text-accent">fixed fees</span></h2>
      <img src="/pricing.jpg" alt="Calculator" />
      <ul>
        {[["Starter", "£49"], ["Growth", "£99"]].map(([name, price]) => (
          <li key={name}><h3>{name}</h3><p>{price}</p></li>
        ))}
      </ul>
      <a href="/contact" className="btn">Get a quote</a>
    </section>
  );
}
```

After:

```jsx
"use client";
import { useCms } from "@/components/cms/useCms";

// Module-level constant. The ORIGINAL copy, verbatim (R9).
const defaults = {
  eyebrow: "Pricing",
  title: "Simple,",
  titleHighlight: "fixed fees",
  image: "/pricing.jpg",
  imageAlt: "Calculator",
  plans: [
    { name: "Starter", price: "£49" },
    { name: "Growth", price: "£99" },
  ],
  buttonText: "Get a quote",
  buttonHref: "/contact",
};

export default function Pricing() {
  const { data, hidden, E, editButton } = useCms("pricing", defaults, { label: "Pricing" });
  if (hidden) return null; // R23 — admins hid this block
  return (
    <section className="relative py-20">
      {editButton}
      <p className="eyebrow"><E.Text path="eyebrow" /></p>
      <h2><E.Text path="title" /> <span className="text-accent"><E.Text path="titleHighlight" /></span></h2>
      <div className="relative">
        <img src={data.image} alt={data.imageAlt} />
        <E.Image path="image" />
      </div>
      <ul>
        {data.plans.map((plan, i) => (
          <li key={i} className="relative">
            <E.Item path="plans" index={i} />
            <h3><E.Text path={`plans.${i}.name`} /></h3>
            <p><E.Text path={`plans.${i}.price`} /></p>
          </li>
        ))}
        <E.Add path="plans" label="Add plan" />
      </ul>
      <a href={data.buttonHref} className="btn"><E.Text path="buttonText" /><E.Link path="buttonHref" /></a>
    </section>
  );
}
```

Rules (this recipe builds R2, R8, R9, R10, R11, R18, R20 and R23 — every
step is mandatory):

1. `useCms(name, defaults, { label })`. `name` is kebab-case, unique, and
   descriptive (`home-hero`, `services-process`, `footer`). `defaults` is
   module-level. Shared blocks (header, footer, site-wide CTA) pass
   `excludeFromKeywordAudit: true`.
2. **Every** visible string → `<E.Text path>`. Text with line breaks →
   `multiline`. Split styled fragments into separate keys (`title` +
   `titleHighlight`). Never leave literal copy in JSX. `check:inline` enforces
   this. The only exceptions are marked `{/* cms-static: reason */}` (units,
   legal marks, the honeypot label, the staff-login link).
3. Every `<img>`/`next/image` → `src={data.x}` plus `<E.Image path="x" />`
   inside a `relative` parent. Put alt text in its own key. CSS background
   images use `style={{ backgroundImage: bgImage(data.x) }}` (`lib/bgImage.js`,
   the Next image optimiser), never a raw `url('/file.png')`. `check:inline`
   flags raw `url(`.
4. Every array: `<E.Item path index>` inside each item (the item gets
   `relative`), and `<E.Add path label>` after the list. Lists of plain strings
   work too (`path={`lines.${i}`}`).
5. Every link: `href={data.xHref}`, with `<E.Link path="xHref" />` directly after
   the link's `<E.Text>`.
6. Render `{editButton}` once at the top of the section root. The root must be
   `relative`.
7. **Subcomponents:** pass `data={{ ...data, E }}` and use `data.E.Text` inside.
   Never use a bare `E` in a function that didn't receive it.
8. Wrap server pages in `<CmsSection names={["pricing", …]}>`, or in one line
   `export default withBlocks(Page, ["pricing", …])`
   (`components/cms/CmsSection.jsx`; site-audit names any block you miss), so visitors get server-rendered published
   content with no client fetch (R8).
9. Hard-coded arrays (icons and similar) stay in code. Only the copy moves into
   `defaults`. Pick an icon by index or with a `fields` select hint
   (`options.fields["plans[].icon"] = { type: "select", options: [...] }`).
10. **Keys:** any `.map(...)` that renders editable fields uses the index as
    the key (R18). Never use the item's text or a value an admin can edit.
11. Stateful UI such as accordions, carousels and search filters must keep
    working with editing on.
12. **Responsive (R20):** after converting, check the section at 390px,
    768px, 1280px and 1920px. Same behaviour as before, no horizontal scroll,
    and content held in its max-width container on large screens. Clicking editable text never triggers the parent
    link or toggle, because the kit stops propagation; Cmd/Ctrl-click follows
    the link.
13. **Hidden guard (R23):** destructure `hidden` from `useCms` and return
    `null` before the section's markup:
    ```jsx
    const { data, hidden, E, editButton } = useCms("pricing", defaults, { label: "Pricing" });
    if (hidden) return null;
    ```
    Hidden list items are already removed from `data` for visitors — just
    `map` over it. A component rendering several blocks guards each one
    (`{!faqHidden ? <section>…</section> : null}`). `check:inline` fails a
    component that calls `useCms` without using `hidden`.

---

## §4 — What the admin gets (the editing contract)

The kit already provides all of this. Your job is to keep it working on every
route:

- **Floating admin bar** (bottom centre; collapses behind "More" on phones;
  "–" minimises it to a small "CMS" pill in the corner):
  - Editing toggle, plus the Publish menu (this page / everything / discard,
    with a list of pending drafts).
  - **✦ AI assist** (whole page) with a live keyword-coverage badge.
  - **SEO** (when the route has `<PageSeo>`).
  - **＋ New <item>**, ONLY on a collection's index page. **<Item> settings**
    ONLY on a collection entry. Nothing on one-off pages.
  - **Site tools** (settings, images, form inbox, blog, redirects, sitemap —
    the same panels as `/admin/*`), **Dashboard**, and an account menu with
    Sign out.
- **Inline:** click text and type. Enter ends a single-line field, Esc
  reverts, and paste is plain text. Floating hover tools (R15, R30): item tools (↑ ↓ ⧉ ✕),
  "＋ Add", 🔗 link editor, "Replace image", and the block's "All fields" pill.
- **Hide / Show (R23):** a "Hide" chip beside every block's "All fields"
  pill, a hide button in every object item's tools, and "Hide" in every
  CMS-page section toolbar. Hidden things stay visible to admins (dimmed,
  outlined, labelled "Hidden · Show") and disappear for visitors after
  Publish.
- **Site tools → Settings** opens on **Form notifications** (R24: address,
  subject, Send a test email) then **Tracking & analytics** (R25: IDs, data
  layer variables, events, consent default, custom code).
- **"All fields" pill** per block: tabs for All fields, **AI assist** (prompt
  → paste → preview → apply as draft), **JSON** (copy / paste / validate,
  normalised), and **History** (revisions, revert).
- **SEO panel** — tabs in this order:
  - **✦ Ask AI** (the default tab): the audit prompt is pre-built with every
    field, the failing checks and their fixes, and the visible page text.
    "Find keywords" switches to the keyword-research prompt. Both are pasted
    back through `ai/normalize` and saved. A button leads on to the
    whole-page AI assist.
  - Essentials (with a snippet preview), Sharing & indexing, Advanced — each
    shows its failing-check count and offers Auto-fill for empty fields.
  - Checks: the 18 rules, with failing ones first, each showing its fix and
    jumping to its field.
  - History.
  - A score bar sits above the tabs on every tab.
- **Whole-page AI assist** (layout fixed by R16):
  - KEYWORD COVERAGE card: the % pill, "“kw” appears in N of M sections
    below.", and a chip per section (✓ green = has the keyword, grey =
    missing, dashed = shared block not counted)
  - OTHER SEO RULES: 6 ✓/✕ rules, plus "Open SEO panel" when any fail
  - the prompt (built on open), Copy, the paste box, and "Apply to every
    section (as drafts)"
  - the coverage card recomputes live from the page
- **Collection panel:**
  - **＋ New <item>**: a title, then either "Start from the template" (a blank
    draft that copies a sibling's layout) or "Write it with AI" (strict
    template prompt → paste → draft). Either way it opens the new draft.
  - **All <items>**: open, publish/unpublish, delete.
  - **This <item>** (on an entry): publish toggle, title, URL (a live rename
    adds a 301 redirect), configured fields, "Rewrite with AI" (applied as
    drafts and fitted to the template), and delete.
- **CMS pages:** inline editing, per-section ✦ AI / Fields / JSON. ↑ ↓ ＋ ✕
  appear only on collection entries whose `allowAdd` includes that section
  type.
- **Tooling hooks:** each editable span has `data-cms-block` (the useCms name,
  or `section:<id>`) and `data-cms-path`. Hide toggles carry
  `data-cms-action="toggle-hidden" | "toggle-item-hidden" | "toggle-section-hidden"`
  and hidden things carry `data-cms-hidden`. The admin bar root has
  `data-cms-adminbar`. Don't remove them; the acceptance test depends on them.

---

## §5 — Input router

### 5.1 `layout.jsx`

Use §2 P1 step 5. `generateMetadata` reads `settings/site/`:
- `metadataBase` = `seoDefaults.siteUrl`
- `title.template` (`seoDefaults.titleTemplate`, which must contain `%s`)
- `title.default`, `description`
- `openGraph` (siteName, locale, default image 1200×630 + alt)
- `twitter`
- `robots`
- `verification`, from `verificationFrom()` in `lib/seo.js`

`generateViewport` returns `themeColor`. `<html lang>` comes from
`seoDefaults.locale`.

### 5.2 `page.jsx` for a route

- `export const generateMetadata = () => pageMetadata("/<path>", fallback)`,
  with the old static metadata as the fallback. Never delete good existing
  metadata.
- Render `<PageSeo path="/<path>" />` once.
- Wrap CMS sections in `<CmsSection names={[…]}>`.
- Listing pages use paginated reads (`{count,next,previous,results}`).
  CMS-page detail routes branch on `body_mode === "dynamic"` →
  `DynamicContentPage`.

### 5.3 A section component

Use the §3 recipe. Output the component, its `useCms` name, and its sample
`GET home/<name>/` shape (which equals `defaults`).

### 5.4 A form

- The definition lives in `home/form-<name>/` via `useCms`, with the default
  definition JSON as `defaults`. Fields render from `definition.fields`.
- Every visible string — headings, `submitText`, `successTitle`,
  `successMessage`, `resetText`, `privacyNote` — is `E.Text` on the definition.
- Include a hidden honeypot named `definition.honeypotField || "website"`.
- Submit with `submitForm(name, payload, { honeypotField })` from
  `lib/forms.js` — never a raw fetch (R24). It returns
  `{ ok, status, errors, message }`; show `errors[field]` under each field.
  Validate on the client for UX, but trust the server's errors.
- The email goes to Settings → Form notifications (`forms.notifyEmail`) via
  FormSubmit.co, and `generate_lead` is tracked — both done by `submitForm`.
- Seed the definition in P7.

### 5.5 Blog index / article

- **Index:** paginated `GET blog/`.
- **Article:** `generateMetadata` from `seo/resolve/blog/<slug>/`, JSON-LD from
  `resolved.jsonLd`.
  - `body_mode === "dynamic"` → the dynamic renderer inside
    `DynamicPageAdmin kind="blog"`.
  - Legacy bodies keep their existing pipeline.
- Admins create posts from **＋ New article** on the blog index (the blog collection) or from `/admin/blog`.

---

## §6 — Backend contract

### 6.1 Auth (session + CSRF)

```
GET  auth/csrf/                    -> {csrfToken}          (sets the session cookie)
POST auth/login/  {username|email, password, session: true}
     headers: X-CSRFToken           -> {authenticated: true, user}
GET  auth/session/                 -> {authenticated, user?}   (staff only = true)
POST auth/logout/                  (X-CSRFToken)
```

`lib/api.js` does all of this. Every admin call is
`apiRequest(path, {method, body})`, which adds `credentials:"include"` and
`X-CSRFToken`, and refreshes the token once on a CSRF 403. Public reads on the
server go through `lib/cms.js`. Token login (`{key}`, `Authorization: Token`)
exists only for scripts such as `seed-cms.mjs`; never use it in the browser.

Deployment: in production the session cookie is `SameSite=Strict`. Host the
API on the **same site** as the frontend (`api.example.com` +
`www.example.com`). For an API on another domain, set
`SESSION_COOKIE_SAMESITE=None` + `SESSION_COOKIE_SECURE=True` (HTTPS) on the
backend. Without one of these, login appears to succeed but every admin call
returns 403.

### 6.2 Endpoints

**Content (upsert, name-keyed).** `GET` of an unknown key returns `200 {}`.
`PATCH` deep-merges objects and replaces arrays.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `home/<name>/` | public | Published JSON (`?mode=draft` returns the admin's working copy) |
| PATCH/PUT/DELETE | `home/<name>/` | admin | `?mode=draft` writes `draft_data`; without it, writes live (scripts only) |
| GET | `home/<name>/history/` · POST `…/revert/<id>/` | admin | Revisions |
| GET | `home/schemas/` | public | ComponentSchema field contracts |

**Collections** (R13, R14).

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `collections/` | admin | Every configured collection (with entry `count`) |
| GET | `collections/for-path/?path=` | admin | `{collection, role: "index"\|"entry"\|null, entry?}` for a site path |
| GET | `collections/<key>/entries/` | admin | Entries, newest first (drafts included) |
| POST | `collections/<key>/entries/` | admin | Body `{title, slug?, fields?, raw?}`: a blank template draft, or an AI reply (`raw`) fitted to the template |
| GET | `collections/<key>/prompt/?title&topic&slug&<brief>` | admin | Strict new-entry prompt: exact structure, a sibling as STYLE REFERENCE, field options, FINAL CHECK |
| GET | `collections/<key>/entries/<slug>/prompt/?instruction&strategy` | admin | Rewrite prompt for one entry |
| POST | `collections/<key>/entries/<slug>/apply/` | admin | Body `{raw}`: AI rewrite, fitted to the template, saved as drafts |
| PATCH/DELETE | `collections/<key>/entries/<slug>/` | admin | Body `{title?, slug?, status?, fields?}` (publish guard applies; renaming a live entry adds a 301) |

**Drafts.**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `drafts/` | admin | `{components:[{name}], hosts:[{kind,key,title,sections}], total}` |
| POST | `drafts/publish/` · `drafts/discard/` | admin | Body `{}` (everything) or a scope `{components:[…], hosts:[{kind,key}]}` |

**Settings and SEO.**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET/PATCH | `settings/site/` | public / admin | Site identity, SEO defaults, `forms` (R24), `analytics` (R25), `ai`, `collections`, `sitemap` (validated) |
| GET | `tracking/config/` | public | Runtime tracking config for the kit: approved conversions, page → intent/type maps, intent/segment/stage keywords, form pages, region, vocabulary (R31) |
| GET/PUT | `tracking/plan/` | admin | The plan + validation report (`errors`, `dangling`, `unverified`, `warnings`), facts summary, per-tool "use it for", sync status, latest check. PUT saves a **draft** (locked items survive) |
| POST | `tracking/plan/approve/` · `tracking/plan/build/` | admin | Approve (refused while anything dangles; queues sync) · library proposal + diff (not saved) |
| GET · POST | `tracking/facts/` · `tracking/scan/` | admin | Everything a plan may reference · store the rendered-site scan (`lib/siteScan.js`) |
| GET | `tracking/overview/` | admin | Conversions (7-day counts, last seen), checks, anomalies, alerts |
| POST · GET | `tracking/verify/runs/` (`<id>/`) | admin | Create a check run → `{id, token, tests}` · history / one run with results |
| POST | `tracking/verify/runs/<id>/results/` | run token | Harness/runner results (`X-CMS-Verify`), `done: true` finalises |
| GET | `tracking/verify/pending/` | runner secret | Next queued run for `verify-tracking.mjs` (`X-CMS-Runner` = REVALIDATE_SECRET; `?schedule=1` starts one) |
| GET · POST/DELETE | `tracking/connections/` · `<tool>/` | admin | Connection status (secrets never returned) · connect (checked with the tool, stored encrypted) / disconnect (`?remote=1` archives what the CMS created) |
| POST | `tracking/sync/` (`?preview=1`) · `tracking/sync/items/<id>/` | admin | Sync now / dry run · keep_theirs / restore_ours |
| GET · POST | `tracking/gtm/` | admin | Container JSON download · push a workspace (`?publish=<path>` publishes) |
| POST | `ai/tracking-plan/prompt/` · `ai/tracking-plan/apply/` | admin | Plan prompt (ends with FINAL CHECK) · paste reply → fitted proposal + diff + dropped items |
| POST | `events/` · `events/forget/` | public (origin-checked, throttled) | Beacon for conversion-level events (text/plain JSON) · consent withdrawn: unlink a visitor id |
| GET/PATCH · POST | `contacts/` · `contacts/<id>/` (`erase/`, `export/`, `merge/`) | admin | Contacts list/detail/status/notes · erase (confirm "ERASE"), access export, manual merge (R33); detail and export carry `journeys` (the person's visits, analytics consent only, R36) |
| POST | `journeys/collect/` | public (origin-checked, throttled `journeys`, 32 KB) | The kit's journey beacon (`lib/journey.js`, text/plain JSON `{s, k?, consent, c?, e:[{n,p,t,d}], verify?, w?}`); bots, webdriver and signed-in staff are dropped; `k` (the profile's visitor id) only with analytics consent (R36) |
| GET | `journeys/overview/` · `journeys/flow/` · `journeys/pages/` · `journeys/visits/` · `journeys/visits/<sid>/` · `journeys/live/` | admin, never cached | KPIs vs the period before, daily series, channels/sources/campaigns/landing/exit/devices/countries, stage ladder, insights · page-to-page flow (`mode=landing\|from\|converting`, `page`, `depth`) and top paths · per-page reading time, scroll, exits, conversion lift · visits (`stage`, `stopped`, `converted`, `offset`, `order=recent` for the most lately active; each row has `did`, one line of what the visit did, and `city`) · one visit step by step (each step has `text`, `detail`, `kind` in plain words; `stopped` {text, path, title, seconds, scroll, section, form}; `stages` [{key, label, means, at, why}]) · live (`feed[].text`). The overview adds `towns`, `regions` and `ladder[].means`. All take `days` or `from`/`to` and the filters `channel, source, campaign, medium, device, browser, os, country, region, city, landing, in_app, converted, returning, page` |
| GET/POST · GET/PUT/DELETE · POST | `journeys/funnels/` · `journeys/funnels/<id>/` · `journeys/funnels/suggest/` | admin | Funnels (built from the business on first use; `{label, steps:[{label, any:[{event, path, pathPrefix, pageType, intentPage, form, block, conversion}]}], scope: session\|visitor, windowDays}`) · report (`breakdown=channel\|device\|…`) / edit (no longer automatic) / delete · rebuild the automatic ones |
| GET/PUT | `journeys/settings/` | admin | `SiteSettings.data.journeys` (private): `enabled`, `cookieless`, `retentionDays` 30–1825 (395), `stepRetentionDays` 7–1825 (190), `sessionMinutes` 5–240 (30), `excludePaths`, `stageLabels`, `timezone`; plus `health` |
| GET/POST/PATCH/DELETE | `contacts/groups/` · `contacts/settings/` · `contacts/export/` · `contacts/audit/` | admin | Groups (auto + custom rules, Meta sync) · retention/statuses/webhooks · CSV · audit log |
| GET | `launch-check/` | admin | `{ready, blockers, warnings, items:[{id, level: blocker\|warning, label, detail, fix, where?}]}` (R22; owner steps for the warnings: `LAUNCH_GUIDE.md`) |
| GET | `settings/site/schema/organization/` | public | Organization + WebSite JSON-LD |
| GET | `seo/` · GET/PATCH `seo/<path>/` | public / admin | Per-page SEO blob (home = `seo/home/`) |
| GET | `seo/resolve/` · `seo/resolve/<path>/` | public | Fully resolved metadata + JSON-LD (root = home) |
| GET/POST | `seo/analyze/<path>/` · GET `seo/analyze/` | admin | SEO audits, judged on what visitors get (defaults included); the roll-up lists `to_fix` per page and leaves pages hidden from search out of the score |
| GET · POST | `seo/links/` · `seo/links/analyze/` | admin | Internal-link audit (R34) of the last stored site scan (`tracking/scan/` stores each page's internal links, H1 and main text) · analyse a posted scan without storing it (site-audit) → `{summary, pages, issues: [{id, level: fail\|warn, path, text, fix}], suggestions: [{from, to, anchor, reason}]}` |
| POST | `seo/validate-schema/` | admin | Validate pasted JSON-LD |
| GET | `seo/<path>/history/` · POST `…/revert/<id>/` | admin | SEO history |

**AI** (R5, R6).

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `ai/section-schema/` | public | Section types (sync `SECTION_REGISTRY`), plus `starters`: placeholder content per type |
| GET | `ai/new-page-prompt/?title&topic&path&page_type&host_kind&sections&<brief>` | admin | New page prompt |
| GET | `content/<key>/build-prompt/?mode=create\|edit&strategy=expand\|override&<brief>` (and `blog/<slug>/…`) | admin | Prompt for an existing page |
| POST | `ai/section-prompt/` | admin | Body `{content, section_type?, label?, path?, fields?, keyword?, strategy?, instruction?}` — prompt for one block |
| POST | `ai/page-assist-prompt/` | admin | Body `{path, sections:{id:{label,content,excludeFromKeywordAudit?}}}` → `{prompt, audit}` |
| POST | `ai/seo-prompt/` | admin | Body `{path, page_text?}` → `{prompt, checks}` |
| POST | `ai/keyword-prompt/` | admin | Body `{path, page_text?, <brief>}` → `{prompt}` |
| POST | `ai/normalize/` | admin | Body `{kind: section\|page_assist\|seo\|keywords\|page, raw, current?, path?}` |
| POST | `ai/assistants/` | admin | Body `{path?, about?: [{type, id, label?}], drafts?}` → `{enabled, project, connect_url, assistants: [{id, name, link, connected}], prompt, marker, no_request}`. Behind "Ask ChatGPT / Claude" (`AskAssistant.jsx`): the kit puts the admin's words in place of `marker` and opens `link` + the encoded prompt. Ids only, never content or personal data |
| PATCH | `home/site-look/` | admin | The look: `{colours: {key: "#RRGGBB"}, fonts: {key: choice}, blocks: {name: {phone\|wide: {space, headline}}}}`. A normal block (draft, publish, history), but only what `lib/look.json` lists is accepted, and no text colour that is harder to read than allowed (`api/look.py`) |
| POST | `content/built-in/` | admin | Body `{path, blocks: [{name, label, data}]}` → `{saved}`. `AdminProvider` sends each block's defaults once per page, so AI access can read and edit blocks nobody has saved yet and the first publish keeps an `original` revision. Never shown to visitors. See `MCP_GUIDE.md` step 6 |
| GET | `ai/copy-structure-prompt/` | admin | Copy-structure prompt |

`<brief>` = `keyword, intent, location, audience, supporting, cta`.

What `ai/normalize/` does to a pasted reply:
- strips prose and code fences
- unwraps markdown links (whole-value and inline)
- unwraps a stray `{"content": …}` wrapper
- maps flat SEO keys onto the nested shape
- refuses list shrinkage (returns `warnings`)

It returns `400 {detail}` when the reply can't be used.

**CMS pages and sections.**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `content/paste-to-build/` | admin | Body `{raw, path?, page_type?}` → creates a draft page + sections + page SEO |
| POST | `content/<key>/paste-to-edit/` | admin | Body `{raw, as_draft: true}` — apply to an existing page (always `as_draft` from the UI) |
| GET/POST | `content/pages/` · GET/PATCH/DELETE `content/pages/<path>/` | public / admin | Pages (publish guard on `status:"published"`) |
| GET | `content/<key>/sections/` | public | Sections (admins also get `draft_content`) |
| PATCH | `content/<key>/sections/<id>/?mode=draft` | admin | Section draft |
| POST | `content/<key>/sections/add/` | admin | Body `{section_type, content, position?}` |
| POST | `…/sections/reorder/` | admin | Body `{order:[ids]}` |
| POST | `…/sections/<id>/media/<slot>/` | admin | Multipart upload into a slot (or JSON `{image_id}` for an image already in the library) |

Blog posts mirror all of these under `blog/<slug>/…`.

**Images, forms, redirects, sitemap.**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET/POST | `images/` (`?category&unused=1&missing_alt=1`) | public / admin | Library. Upload is multipart, auto-optimised to WebP, and deduplicated by checksum |
| GET/PATCH/DELETE | `images/<id>/` (`?force=1` to delete an image in use → otherwise 409) · GET `images/<id>/usage/` | public / admin | One image |
| POST | `forms/<name>/submit/` · GET `forms/<name>/submissions/` (+ `export/`) | public / admin | Forms |
| GET | `redirects/resolve/?path=` · CRUD `redirects/` · `redirects/io/` | public / admin | Redirects |
| GET | `sitemap/report/` | admin | Every URL the backend sitemap would list, plus why pages are excluded |
| GET | `/robots.txt`, `/sitemap.xml` (backend root) | public | Optional backend-served copies |

### 6.3 `SiteSettings.data` (validated)

```jsonc
{
  "organization": { "name", "legalName", "logo", "description", "sameAs": [] },
  "contact": { "email", "phone", "contactType", "availableLanguages": [] },
  "locations": [ { "name", "streetAddress", "addressLocality", "postalCode", "addressCountry",
                   "latitude": null, "longitude": null, "openingHours": [] } ],
  "seoDefaults": { "siteUrl", "titleTemplate": "%s | Site", "defaultTitle", "defaultDescription",
                   "defaultOgImage", "defaultOgImageAlt", "twitterHandle", "twitterCard",
                   "robots": { "index": true, "follow": true }, "themeColor", "locale": "en_US" },
  // R25 — Settings → Search engine verification. Codes only; a pasted
  // <meta … content="…"> is reduced to its content before validation.
  "verification": { "google", "bing", "yandex", "pinterest", "facebookDomain" },
  // R24 — Settings → Form notifications (first card). FormSubmit.co recipient:
  // a plain email, or the FormSubmit alias (16–64 letters/digits) after activation.
  "forms": { "notifyEmail": "", "subjectPrefix": "New website enquiry" },
  // F7 — Settings → Your business → App download links. One place for the store links of a
  // mobile app; shown everywhere the app is offered, and in the footer with QR codes.
  // A store shows only when enabled !== false AND url is an http(s) link.
  "appLinks": { "ios": { "enabled": true, "url": "" }, "android": { "enabled": true, "url": "" } },
  // R25 — Settings → Tracking & analytics. Every ID is format-validated.
  "analytics": {
    "gtmId": "GTM-XXXXXXX", "ga4Id": "G-XXXXXXXXXX",
    "googleAdsId": "AW-123456789", "googleAdsLeadLabel": "",          // label needs googleAdsId
    "metaPixelId": "1234567890123456", "tiktokPixelId": "", "linkedinPartnerId": "",
    "linkedinLeadConversionId": "", "clarityId": "", "hotjarId": "",
    "dataLayer": [ { "key": "site_section", "value": "marketing" } ],  // pushed before GTM
    "consentDefault": "",                                             // "" | "granted" | "denied"
    "events": { "pageView": true, "lead": true, "contactClicks": true },
    "excludeAdmins": true,
    "customHead": [], "customBodyStart": [], "customBodyEnd": [],
    // R31 — admin-only (never in the public response; edited via tracking/plan/):
    "plan": { "version", "status": "draft|approved", "region": "uk_eu|us|other", "currency",
              "intents": [], "segments": [], "stages": [], "conversions": [], "audiences": [] }
  },
  // R33 — admin-only (contacts/settings/): retention and pipeline.
  "contacts": { "enabled": true, "retentionMonths": 24, "deleteSubmissionsOnErase": true,
                "statuses": ["new", "contacted", "consultation_done", "client", "not_proceeding"],
                "webhooks": [ { "url", "secret", "events": [] } ] },
  // R36 — admin-only (journeys/settings/): the site's own record of visits.
  "journeys": { "enabled": true, "cookieless": true, "retentionDays": 395, "stepRetentionDays": 190,
                "sessionMinutes": 30, "excludePaths": ["/admin"], "timezone": "",
                "stageLabels": { "arrived", "engaged", "interested", "ready", "started", "converted" } },
  "schema": { "organizationType": "Organization", "enabled": true },
  // Injected into EVERY AI prompt. Seed it (P7) — prompts are generic without it.
  "ai": {
    "brandVoice": "clear, warm, plain English",
    "audience": "who the site serves",
    "location": "default service area",
    "pageKinds": { "services": "Service page", "blog": "Blog article" },   // path prefix -> label
    "extraRules": ["House style rules, one per string"]
  },
  // R13 — pages admins can create from the site. Key = lowercase-hyphen id.
  "collections": {
    "services": {
      "label": "Service", "plural": "Services",
      "hostKind": "content",                 // "content" (ContentPage) | "blog" (BlogPost, one per site)
      "indexPath": "services",               // the listing page that shows "＋ New service"
      "pathPrefix": "services",              // entries live at /services/<slug>
      "pageType": "service",
      "sections": ["hero", "features", "steps", "rich_text", "faq", "cta"],   // = existing detail pages, in order
      "allowAdd": [],                        // [] = fixed layout
      "fields": {},                          // extra entry fields (see articles)
      "listingNote": "Link new services from the home Services cards."
    },
    "articles": {
      "label": "Article", "plural": "Articles", "hostKind": "blog",
      "indexPath": "blog", "pathPrefix": "blog", "pageType": "article",
      "sections": ["rich_text", "rich_text", "faq"],
      "allowAdd": ["rich_text", "image_text", "faq", "cta"],
      "fields": {
        "excerpt": { "label": "Excerpt", "type": "textarea" },          // model field on BlogPost
        "category": { "label": "Category", "options": ["<the site's own topics>"] },   // stored in content.category; the ONE category list (R28)
        "coverImage": { "label": "Cover image", "type": "image", "category": "blog" }
      }
    }
  },
  "sitemap": {
    "extraPaths": ["/", "about", "contact"],          // static routes the CMS doesn't own
    "overrides": { "about": { "priority": 0.8, "changefreq": "monthly", "include": true } }
  }
}
```

### 6.4 `seo/resolve` precedence (hard rule)

`PageSEO.data` > `BlogPost.seo_*` (blog paths) > `SiteSettings.seoDefaults` >
built-in default. `generateMetadata` is a thin mapping of the response
(`lib/seo.js#metadataFromResolved`). Never re-implement precedence.

### 6.5 Revalidation webhook (R7)

On every committed write the backend sends:

```
POST <FRONTEND_REVALIDATE_URL>
X-CMS-Timestamp: <unix seconds>
X-CMS-Signature: sha256=<hex HMAC-SHA256(REVALIDATE_SECRET, "<timestamp>.<raw body>")>
{"tags": ["cms:home:footer", "cms:seo:about", …]}
```

Tags:
- `cms` — everything
- `cms:settings`
- `cms:home:<name>`
- `cms:seo`, `cms:seo:<path>` (home = `cms:seo:home`)
- `cms:blog`, `cms:blog:<slug>`
- `cms:pages`, `cms:page:<path>`
- `cms:redirects`

Every server read in `lib/cms.js` is tagged to match. The kit's route handler
rejects bad signatures and a clock skew over 5 minutes, and only revalidates
`cms*` tags.

### 6.5b AI access (MCP)
Mounted at the site root by `mcp_access.urls`; off until `MCP_ENABLED=1`.
`/oauth/authorize|token|revoke/` and `/.well-known/oauth-authorization-server`
sign AI clients in (OAuth 2.1, PKCE S256, staff only); `/mcp-admin/` has the
connections, off switch and approvals; `/api/mcp/v1/*` answers only the MCP
container and must not be public. Tools: `manage.py mcp tools`. See `MCP_GUIDE.md`.

### 6.6 Errors

- Validation: `400 {field: msg}` (settings), `400 {errors:{field}}` (forms),
  `400 {errors:[{section_index, message}]}` (pages).
- Publish guard: `400 {detail, missing:[{section_id, slot, image_prompt}]}`.
- Auth: `401`/`403`. CSRF failure: `403 {detail: "CSRF Failed…"}` (`apiFetch`
  retries once with a fresh token).
- Image in use: `409 {detail, usage}`.

---

## §7 — New entries (collections) and one-off pages

**On the site** (admins), on a collection's index page: **＋ New <item>** →
title → "Start from the template" or "Write it with AI". The AI prompt
(`collections/<key>/prompt/`) states:
- the exact section list and order
- a published sibling as the STYLE REFERENCE (match list lengths, depth and
  tone, but not its wording)
- the entry fields with their allowed options
- the brand voice and SEO principles
- a FINAL CHECK that repeats every hard rule

`POST collections/<key>/entries/` with the reply fits it to the template:
- missing slots get placeholders
- foreign types are dropped (with warnings)
- images are required only where siblings have them
- page SEO is seeded from the reply

**From code** (agent-driven), the same endpoint: build the reply JSON
`{title, seo:{title, description, keywords}, fields:{…}, sections:[{type, …}]}`
against the collection's `sections`, and POST it as `raw`.

**One-off pages** (rare; not collections) are created only from Dashboard →
Pages (`ai/new-page-prompt/` → `content/paste-to-build/`). Never from the
site.

## §8 — Copy Structure (from a reference)

`GET ai/copy-structure-prompt/` → paste the reference into the AI → paste the
reply into Dashboard → Pages → **Copy an existing page** (one-off pages are never built from the site; see R13). The AI must:
- keep headings, copy, list items and order **verbatim**
- map each visual block to the closest section type
- flag images

If the reference is one reusable component rather than a page, convert it with
the §3 recipe instead.

## §9 — Renderer contract

- `components/dynamic/registry.js` keys must equal
  `Object.keys(ai/section-schema.section_schema)`. `check:sections` enforces
  this.
- Unknown type → a dashed fallback box. Never crash and never drop content.
- **Adapters** (`sections.jsx`, `interactive.jsx`) are where site design lives.
  Restyle them to the site, but keep their editing hooks:
  - `T` for text (with `keyOf` from `media.js` for alias fields; `media.js` stays server-safe — never import a client module's plain functions into server adapters)
  - `ItemTools` / `AddItem` for lists
  - `SlotUpload` for images
  - `EditableParagraphs` for `content`
- Video `src` is allowlisted to YouTube/Vimeo embeds. Rich text = blank-line
  paragraphs (R10); lines starting `- ` render as a ticked list (still plain
  text).
- Optional fields every adapter supports (all plain text, all inline-editable):
  - `hero`: `eyebrow`, `secondary_text` / `secondary_href` (an outline button,
    e.g. to the matching guide), `highlights_title` + `highlights`
    `[{label, value}]` (an "at a glance" card beside the copy)
  - `rich_text`: `eyebrow`; the heading sits beside the text on large screens
  - `cta`: `secondary_text` / `secondary_href`
  Collection templates should use them consistently across every entry (R14):
  e.g. every service page's hero has the same four highlights.
- Service pages (`page_type: "service"`) and any page with a `faq` section get
  Service / FAQPage JSON-LD automatically from their published content —
  don't configure it by hand.

---

## §10 — Exhaustive SEO reference

Every item below has concrete Next App Router code expectations. When you build
a page, you are responsible for all of these.

### Metadata API

- `metadata` (static) vs `generateMetadata()` (dynamic, always used here since
  data comes from `seo/resolve`).
- `metadataBase` — set once in `layout` to `seoDefaults.siteUrl`; all relative
  OG/canonical URLs resolve against it.
- `title`: `{ template: "%s | Site", default: "Site" }` in layout;
  `{ absolute: resolved.fullTitle }` per page (the backend already applied the
  template, so use `absolute`).
- `alternates`: `{ canonical: resolved.canonical, languages: fromHreflang(resolved.hreflang),
  types: { "application/rss+xml": resolved.alternates.rss } }`. `x-default` in
  `languages` when present.
- `robots`: map every directive — `index`, `follow`, `nocache`, `googleBot:
  { index, follow, "max-snippet": resolved.robots.maxSnippet,
  "max-image-preview": resolved.robots.maxImagePreview,
  "max-video-preview": resolved.robots.maxVideoPreview }`,
  `unavailable_after` from `robots.unavailableAfter`.
- `openGraph`: `type` (`website` / `article` — from `resolved.social.ogType`),
  `locale`, `siteName`, `url` = canonical, `images: [{ url, width: 1200,
  height: 630, alt }]`; for articles add `publishedTime`, `modifiedTime`,
  `authors`, `section`, `tags`.
- `twitter`: `card` (`summary_large_image`), `site`, `creator`, `images`,
  `title`, `description`.
- `icons` / `manifest` / `appleWebApp`; `themeColor` + `colorScheme`;
  `verification` (google, other for bing/yandex/pinterest); `formatDetection:
  { telephone: false }` unless a phone CTA; `referrer`; `authors`/`creator`/
  `publisher`; `category`; pagination via `alternates` `prev`/`next` (App Router:
  emit `<link rel="prev/next">` manually in the page since `metadata` has no
  first-class field — use `other` or a raw `<link>`).

### Canonical strategy

Self-canonical by default (`canonicalSelf: true` in `PageSEO.data`).
Cross-domain, param, pagination, faceted-nav, trailing-slash, www/non-www,
http/https, uppercase, session-id: all normalise to one lowercased, no-param,
trailing-slash-consistent `https://` URL. The backend's `resolved.canonical`
already does this when `seoDefaults.siteUrl` is set — just render it.

### Structured data

Use `resolved.jsonLd` (`@graph`). It already composes: Organization/
LocalBusiness (+ multi-location + `openingHoursSpecification` + `geo` +
`areaServed`), WebSite (+ `SearchAction` when `searchUrl` set), BreadcrumbList
(matching URL depth), Article/BlogPosting family, Product+Offer+Review+
AggregateRating, Service, FAQPage, HowTo, Event, VideoObject, Person, plus any
raw JSON-LD from `PageSEO.data.schema.data` appended last. Nodes reference by
`@id`. Validate with `POST seo/validate-schema/` and Google's Rich Results
Test. `<` is already escaped. **Never mark up hidden or inaccurate content.**

### robots.txt & sitemaps

The backend serves `/robots.txt`, `/sitemap.xml`, `/sitemap-index.xml`,
`/sitemap-<section>.xml`. Either reverse-proxy those paths to the backend, or
mirror them in `app/robots.js` / `app/sitemap.js` from `seo/` + `blog/` +
`content/pages/`. `noindex` / `sitemap.include:false` pages are auto-excluded
by the backend. Respect the 50k-URL / 50MB split via the index. Staging: set
`seoDefaults.robots.index:false` → backend returns a full `Disallow: /`.
`X-Robots-Tag` header for non-HTML assets you control.

### hreflang / i18n

Reciprocal tags on every locale + `x-default`. Per-locale `generateMetadata`.
`Content-Language` header. Locale-prefixed routes. `resolved.hreflang` feeds
`alternates.languages`. Translated words: only through `lib/languages.js`
(ADAPT), never by changing `useCms` or `CmsSection` (R1). Words the code swaps
by comparing them with an English sentence (for example "we email you", when
no email can be sent) must be known in every language too (CMS-051).

### Core Web Vitals

- **LCP**: `next/image` with `priority` on the hero, explicit `sizes`,
  `preconnect` to the image origin, no CLS from late images/fonts.
- **INP**: minimise client JS, `next/dynamic` for below-fold sections, avoid
  long tasks, defer third-party scripts (`strategy="lazyOnload"`).
- **CLS**: width/height on every image, `next/font` `display:"swap"` with a
  matched fallback, reserved height for embeds/ads/banners.
- **TTFB**: ISR (`revalidate`), edge where possible, streaming.
- Bundle budget; `next/font` self-hosting; `next/script` strategies
  (`beforeInteractive` / `afterInteractive` / `lazyOnload`).

### Rendering & indexability

SSG/ISR by default; `revalidate` per content type (site settings ~1h, pages
~5m, blog ~5m). `notFound()` → real 404. `redirect()` with the right code.
`loading.js` / `error.js` must not block the crawler from primary content.
Infinite scroll must have crawlable paginated `<a>` links underneath. Avoid
soft-404s (a "not found" body with a 200 status).

### On-page

One H1; logical heading outline, no skipped levels; `<title>` ~50–60;
meta description ~120–160, unique per page; semantic landmarks
(`<header><nav><main><footer>`); descriptive link text;
`rel="nofollow ugc sponsored"` where appropriate; `alt` on every content
image; `<figure>/<figcaption>`; tables with `<th scope>`; `lang`;
breadcrumb UI parity with the markup; internal-link depth ≤ 3; related-content
blocks; keyword in title/H1/first paragraph/URL/alt **without stuffing**;
`dateModified` freshness; E-E-A-T (author `Person` + `sameAs`, citations,
about/contact pages).

### Internal linking (R34)

The architecture every site gets:
- **Hub and spoke.** Home → collection indexes (services, blog…) →
  entries. Index cards are real links whose accessible name is the entry's
  title. The home page links every offering (or its index) from content.
- **Context, not menus.** Header, footer and nav links make a page
  reachable, but search engines weigh links in the content. Every page
  other than home and legal pages has at least one link from another
  page's content; every offering page has at least two (index card + home
  or a guide).
- **Offering ↔ article.** Each article links the offering it supports,
  inline, with the offering's name as the anchor; each offering links its
  related guide. Articles show related articles (same category) at the end.
- **Depth ≤ 3** clicks from the home page; no orphans; every linked page is
  in the sitemap.
- **Anchors** name the target's topic (its keyword or title), one anchor
  text per target. "Read more" / "Learn more" buttons on cards carry an
  `aria-label` with the title. No empty links, no internal `rel=nofollow`,
  no links to redirected URLs (update them when you add a redirect).
- **In copy:** a section's `content` may contain `[anchor words](/path)`
  (internal paths only); `EditableParagraphs` renders it as a link and
  `ai/normalize` keeps it there (and strips it everywhere else). Every AI
  prompt lists the pages the copy may link to and, after a scan, the links
  that page is missing (`prompts.link_block`).
- **Audit and improve:** Site tools → SEO → Internal links (Scan site →
  Must fix / Improve / Suggested links); the same analyser
  (`api/link_audit.py`) runs in site-audit against the production build,
  so what passes in the admin passes the gate.

### SEO audit, before and after (R34)

1. **P0 baseline:** `AUDIT_JSON=<frontend>/.gates/seo-baseline.json node
   site-audit.mjs` on the untouched site.
2. **Plan:** every baseline failure gets a phase that fixes it (titles and
   descriptions in P7's `seo/<path>/` seed, headings in P3, schema and
   canonicals in P2, links in P5/P7).
3. **Per page:** its own primary keyword (no two pages share one), the SEO
   panel (Ask AI first; 18 checks green), the
   whole-page assist (keyword coverage), and `seo/analyze/<path>/` against
   the live page.
4. **Site-wide:** `site-audit.mjs` (0 failures), Site tools → SEO (every
   page's score; fix the worst first), Internal links (0 "Must fix"),
   launch check (no `page-seo`, `internal-links`, `placeholders` items).
5. **Report:** `### SEO audit` in `CMS_REPORT.md` — `before: N failures`,
   `after: 0 failures`, the main fixes, `internal links: P pages, L links,
   K added`. The report gate checks the numbers against the files.

### URL design

Lowercase, hyphenated, shallow, stable, no dates unless semantically needed,
no params for primary content. On any URL change, add a `Redirect` row.

### Redirects

301 permanent / 302–307 temporary / 308 permanent-no-method-change. Chains ≤ 1
hop (backend rejects loops, walks ≤ 20). Update internal links after
redirecting. `proxy.js` (through `lib/cms-middleware.js`) calls `redirects/resolve/?path=` and issues the
returned `status`. Prefer `next.config` `redirects()` for build-time-known
rules, the runtime resolver for CMS-managed ones.

### Verification & analytics

GSC + Bing Webmaster via `settings/site/verification` (R25), edited in the
"Search engine verification" settings card; Search Console's DNS (Domain
property) method needs nothing in the site. Every tracking tag via IDs in
`analytics` (R25), rendered by `<Analytics>`, events via `track()`
(`page_view` on in-site navigation, `generate_lead`, `contact_click`). With
GTM, leave the GA4 field empty and fire GA4 from GTM; turn off GA4's
"page changes based on browser history events" (the kit already sends
those). Consent: set `analytics.consentDefault` to `denied` where the law
requires opt-in, and let a consent banner (GTM template or custom code)
update it. The owner-facing steps are in `LAUNCH_GUIDE.md`.
UTM hygiene; `referrerPolicy`.

### Social / preview

OG image 1200×630, < 8MB, text in the safe area; per-page `ogImage`;
`og:image:alt` always; Twitter large card; LinkedIn/Slack/Discord unfurl uses
OG. Dynamic OG images: `app/<route>/opengraph-image.jsx` with `next/og` (pull
title/desc from `seo/resolve`).

### Feeds & discovery

RSS/Atom/JSON Feed route from `blog/`; declare in `alternates.types`.
IndexNow / WebSub optional. Google News / Merchant feeds via extra
`SITEMAP_SOURCES` on the backend.

### Accessibility ↔ SEO overlap

Contrast, focus order, ARIA only when native HTML can't express it, reduced
motion, semantic HTML first.

### Anti-patterns to actively remove

Keyword stuffing, hidden text, doorway pages, cloaking, duplicate
titles/descriptions, thin/auto content, orphan pages, broken canonicals,
`noindex` leaking to prod, render-blocking JS for primary content, layout
shift, intrusive interstitials, mixed content, infinite redirect chains,
unclosed/invalid JSON-LD, marking up invisible content.

### Per-page checklist (run before declaring a page done — mirrors `seo/analyze/`)

- [ ] `generateMetadata()` sourced from `seo/resolve/<path>/`, no hand-rolled precedence
- [ ] `<title>` present, 50–60 chars, unique across the site
- [ ] meta description present, 120–160 chars, unique
- [ ] canonical present, absolute, `https://`, self unless intentionally cross-page
- [ ] `robots` correct — not accidentally `noindex`
- [ ] exactly one H1; heading levels have no gaps
- [ ] every content image has meaningful `alt`
- [ ] OG title/description/image(1200×630)/image:alt all present; Twitter card valid
- [ ] JSON-LD `@graph` emitted, valid (`seo/validate-schema/` + Rich Results Test), `@type` matches page
- [ ] BreadcrumbList matches URL depth; breadcrumb UI parity
- [ ] linked from at least one other page's content, ≤3 clicks from home, descriptive anchors, no links to redirects (R34; Site tools → SEO → Internal links)
- [ ] hreflang reciprocal + `x-default` (if multilingual)
- [ ] `rel=prev/next` on paginated routes
- [ ] no mixed content; no CLS; LCP image has `priority`
- [ ] included in sitemap (or intentionally `sitemap.include:false`)
- [ ] admin round-trip works (inline edit → draft → publish → visitor sees it); public view unchanged

---

## §11 — Anti-patterns (each one fails review)

- **Site chrome behind a wrapper without `shared: true`** (`withCmsProps`,
  `cmsCopy`, a `page()` helper) → its text counts toward every page's keyword
  percentage and page AI assist rewrites it (R5, F1).
- **A number/slug field that rewrites its value on every keystroke** → decimals
  cannot be typed (F2).
- **`/cms/api` proxied through Next without `skipTrailingSlashRedirect`** →
  every admin panel hangs on "Loading…" (F3).
- **Admin bar / SEO panel imported statically** → editing code in every
  visitor's JavaScript (F4).
- **A bare `unoptimized` on `next/image`** → full-size originals for thumbnails (F6).
- **An app-store URL typed into a component** → store links must come from
  Settings → App download links and appear everywhere at once (F7).

One line per rule: the mistake that breaks it. If you catch yourself doing
any of these, stop and undo it.

- **R1** Rewriting, "improving" or re-implementing a kit file, or hand-rolling
  an admin bar, modal, API client, SEO panel, form sender or tag loader.
- **R2** A modal / "Edit → form → Save" as the main way to change copy;
  literal copy without `cms-static`; a bare `E` in a subcomponent; a raw
  `url('/big.png')`; a client-only helper imported into a server component.
- **R3** An editor that writes live data, or a component with its own Save
  button.
- **R4** A token in `localStorage`, or `isAdmin` derived from client storage.
- **R5** Prompt text written in the frontend, or a backend prompt without its
  FINAL CHECK.
- **R6** A paste box that `JSON.parse`s and writes directly.
- **R7** `revalidatePath` / `revalidateTag` called from the browser or an
  editor.
- **R8** Admin markup, `contentEditable` or extra client content fetches for
  visitors.
- **R9** Defaults that differ from the original copy, so the page changes
  before any edit.
- **R10** `dangerouslySetInnerHTML` for CMS or AI text.
- **R11** Image URLs typed into text fields instead of uploaded.
- **R12** Stopping to ask about something this spec already decides — or,
  the reverse, inventing business details instead of asking.
- **R13** A "new page" / "page builder" button on the site, or section add /
  move / delete on one-off pages.
- **R14** A collection entry whose layout differs from its siblings, or a
  `sections` list that doesn't match the existing detail pages.
- **R15** Edit chrome always visible on top of content, or a first-section
  toolbar hidden under the fixed header.
- **R16** A rebuilt or "simplified" SEO panel or whole-page assist: Ask AI
  not first, no score bar, fewer than 18 checks, coverage stale after Apply.
- **R17** Admin colours hard-coded to the site instead of the `--cms-*`
  variables, admin markup changed to match the site, or an accent too light
  for white text.
- **R18** A list keyed by its own editable text, so fields lose focus after
  one keystroke.
- **R19** Server-side CMS fetches without `X-CMS-Frontend`, or the secret in
  browser code.
- **R20** A section that overflows on phones or stretches edge to edge on
  large screens, text under 11px, cards that leave the screen at tablet or
  laptop widths, or admin panels wider than a phone.
- **R21** Duplicate or brand-doubled titles; descriptions outside 110–165
  chars; a page without og:image; two `<h1>`s (hidden mobile/desktop twins);
  a card `<h3>` straight under the `<h1>`; broken links; a sitemap URL that
  404s or is noindex; contact details that differ between footer, contact
  page and JSON-LD; a form that sends empty data or stores real leads as
  spam.
- **R22** Launching with placeholder business details, a localhost site URL,
  indexing off, or lead forms nobody is notified about.
- **R23** A CMS component without `if (hidden) return null`; hidden content
  left in the visitor HTML; "hiding" by deleting content; a hand-rolled
  show/hide flag.
- **R24** A form posted with its own `fetch`, `mailto:`, EmailJS / Formspree
  or a hard-coded recipient instead of `submitForm()` and the Settings
  address; a lead address invented to clear the launch check.
- **R25** A tracking snippet, ID or verification `<meta>` hard-coded in the layout; `gtag` / `fbq` /
  `dataLayer.push` called from a component; a data layer variable added in
  code instead of Settings → Tracking.
- **R26** Invented stats, ratings, testimonials, credentials or "fixed fees";
  placeholder reviews left visible; out-of-date industry facts.
- **R27** A hard-coded phone/email/address, a contact channel the owner
  didn't approve, the notification address on a page, or a leftover old
  brand name/logo.
- **R28** Pages for things the owner doesn't offer, thin entry pages, cards
  that don't link, a removed URL without a 301, or article categories that
  are missing, the kit's placeholders, invented, or kept in code instead of
  the blog collection.
- **R29** Competing CTA wordings, a contact page that is only a form, slogan-only
  H1s, headings in the footer, or a redesign that leaves the site's look.
- **R30** Edit buttons in the page flow (editing shifts the layout), tools a
  neighbouring section covers, an admin bar that wraps or hides actions, menus
  that open off-screen, a list that can't be added to or removed from, or a
  carousel / overlay link that blocks editing.
- **R31** Conversions or events coded per site; a generic "track everything"
  plan; triggers bound to editable text; a block without `{editButton}`; a
  form without `data-cms-form`; personal data in events; asking the owner to
  configure events inside a tool; a plan nobody approved or checked; a
  valid but thin plan (a lead form, offering page, booking page or segment
  option it doesn't cover); a Checks run that tested no lead form.
- **R32** Tags that load before consent, also those inside the Tag Manager
  container; a consent check that never opened the real container; a pre-ticked or hard-to-find
  "Reject"; visitor data in `localStorage`/`sessionStorage`/cookies written
  by site code; no "Cookie settings" link; a privacy page that doesn't
  mention analytics cookies or enquiry records.
- **R33** Contact data in public responses or prompts; marketing lists with
  people who didn't opt in; a pre-ticked opt-in; no retention or erase;
  automatic merges on shared phone numbers.
- **R34** No SEO baseline (or one retaken after changes); orphan pages,
  pages only reachable through menus or more than 3 clicks deep; "read
  more"/"click here" anchors; offering pages without contextual links in,
  articles that don't link the offering they support; links to redirected
  URLs; pages without their own primary keyword; a report without
  before/after numbers.
- **R35** An MCP service with its own database access or business rules; a tool
  for "any" query, URL or command; money moved without a person approving that
  exact action; routes nobody decided about; claiming a tool works without
  having run it.
- **R36** A second analytics script or visitor id of the site's own; funnels
  or stages written in code; an IP, user agent, personal detail or field
  value in a journey step; staff or bots counted; a lead form without a
  funnel; steps shown as event names or code keys instead of what was done.
- **R37** A generic admin on a branded site (kit default font, accent or
  sign-in page); hard-coded admin colours; admin pages styled one by one;
  an admin page that scrolls on a laptop instead of scrolling its list in its
  panel; empty side columns; a funnel sized by its numbers; an admin that
  scrolls sideways on a phone.

## §12 — Fill-in prompt

```
Integrate this frontend with dynamic-cms. Follow FRONTEND_INTEGRATION_PROMPT.md
exactly — every rule R1–R37, no exceptions. Read the whole file first.
Kit: dynamic-cms/frontend-kit.
Backend: <NEXT_PUBLIC_API_URL>   Site: <NEXT_PUBLIC_SITE_URL>
Do: <Autonomous mode | Input router for: <files>>
Take the visual baseline (visual.mjs --baseline) and the SEO baseline
(AUDIT_JSON=.gates/seo-baseline.json site-audit.mjs) in P0 before changing
anything. Finish only when
frontend-kit/acceptance/run-gates.mjs prints
"ALL GATES GREEN — 3 of 3 passes" (--pass 1 until green, fresh build,
--pass 2, write CMS_REPORT.md, --pass 3 --report). Never weaken a gate.
Then report, in this order:
  1. the last line of each pass and .gates/pass-2-rules.md, verbatim
  2. the §13 checklist from CMS_REPORT.md, one line per rule, with evidence
  3. Defaults taken
  4. Needs from the owner (launch blockers, FormSubmit activation)
```

## §13 — Final checklist (every rule, one more time)

Walk this list in P8 Pass 3, after the clean re-verification. Every line
must be true and carry evidence. Each line names the gate that proves it.

**`CMS_REPORT.md` format** (pass 3 checks it, line by line):

```
# CMS integration report
Pass 2 fingerprint: <the fingerprint pass 2 printed>

### Rules
- [x] **R1** <the rule> — evidence: kit-verbatim green (74 files); check-sections green
- [x] **R2** … — evidence: <gate line(s) from .gates/pass-2-rules.md>
… one line for EVERY rule R1–R37 …

§0.3 field notes: F1–F10 each ticked with evidence (e.g. F1: AI assist's "Site-wide, not counted" line lists header, footer, cookie banner; F3: panel load times; F7: app links set → footer QR + buttons)

§11: none found — searched for <how you searched for each anti-pattern>

### SEO audit
- before: <N> failures, <W> warnings (.gates/seo-baseline.json, <date>)
- after: <M> failures, <W2> warnings (.gates/pass-2-site-audit.json)
- fixed: <the main classes of fix>
- internal links: <P> pages, <L> links, <K> added; 0 must-fix

### Defaults taken
- …

### Needs from the owner
- …
```

**The rules**
- [ ] **R1** The kit is installed verbatim; only MANIFEST ADAPT files and the `cms.css` theme block changed. (run-gates kit-verbatim, `check:sections`)
- [ ] **R2** Every visible string in a CMS component is `<E.Text>`; images, lists and links use `E.Image` / `E.Item` + `E.Add` / `E.Link`; backgrounds use `bgImage()`. No modal-first editing. (`check:inline`, acceptance)
- [ ] **R3** Every edit saves as a draft; only Publish makes it live. (acceptance "public data unchanged before publish")
- [ ] **R4** Session cookie + CSRF only; no token in browser storage. (`check:inline`, acceptance "session cookie…")
- [ ] **R5** No prompt text in the frontend; prompts come from the backend and end with a FINAL CHECK. (`check:inline`, acceptance "FINAL CHECK")
- [ ] **R6** Every pasted AI/JSON reply goes through `ai/normalize/` or a server paste endpoint. (acceptance "AI paste normalised")
- [ ] **R7** The webhook route is installed, and visitors see a publish without a rebuild. (acceptance "visitor HTML updated")
- [ ] **R8** Visitors get zero CMS UI and no extra content fetches. (acceptance "visitor: no admin bar")
- [ ] **R9** Defaults are the original copy, verbatim; every page looks identical to the P0 baseline. (run-gates visual)
- [ ] **R10** No `dangerouslySetInnerHTML` for CMS/AI text. (`check:inline`)
- [ ] **R11** Images are uploaded, never typed as URLs: every rendered image field has an `<E.Image>`. (`check:inline`)
- [ ] **R12** No clarifying questions were needed; defaults are listed in the report; no business detail was invented. (run-gates report)
- [ ] **R13** Collections are decided and seeded; "＋ New …" appears only on their index pages; one-off pages are structure-locked. (acceptance "collections…", "structure is locked")
- [ ] **R14** New entries follow the template exactly, like their siblings. (acceptance "new entry follows the collection template exactly")
- [ ] **R15** Edit tools are hover-only, never cover content or sit under the header; the bar minimises. (acceptance "edit tools are hidden…", "admin bar minimises")
- [ ] **R16** The SEO panel opens on Ask AI with its prompt built and shows 18 checks; the whole-page assist shows coverage %, chips and 6 rules, live after Apply. (acceptance SEO + AI assist checks)
- [ ] **R17** The `--cms-*` theme variables are set to the site palette, at ≥4.5:1 contrast with white. (acceptance "admin panels meet WCAG AA contrast")
- [ ] **R18** Lists with editable fields are index-keyed; typing never loses focus. (`check:inline`, acceptance "typing keeps focus")
- [ ] **R19** `lib/cms.js` and `lib/cms-middleware.js` send `X-CMS-Frontend`; the secret never reaches the browser. (`check:inline`; acceptance shows no 429s)
- [ ] **R20** Every page works at 390px, 768px, 1024px, 1280px and 1920px: no horizontal scroll, no text under 11px, nothing cut off; admin panels fit a phone. (acceptance "responsive…", site-audit responsive checks)
- [ ] **R21** `site-audit.mjs` reports 0 failures: SEO on every page, links, one phone/email everywhere, default og:image, forms end to end. (site-audit)
- [ ] **R22** Launch readiness has no blockers, or every remaining blocker is listed under "Needs from the owner"; no high/critical dependency advisory. (`LAUNCH=1` site-audit, dashboard card, dependencies)
- [ ] **R23** Blocks, list items and CMS-page sections can be hidden; every `useCms` component returns `null` when `hidden`; hidden content is absent from visitor HTML after Publish. (`check:inline`, acceptance "Hide …")
- [ ] **R24** Every form uses `submitForm()`; leads are stored, emailed via FormSubmit to Settings → Form notifications (first settings card, test button works) and tracked. (`check:inline`, acceptance "emailed via FormSubmit…")
- [ ] **R25** All tracking IDs, data layer variables, consent default and custom code live in Settings → Tracking, and verification codes in Settings → Search engine verification; `<Analytics>` and the layout metadata render them; events go through `track()` only. (`check:inline`, acceptance "GTM container…", "page_view…", site-audit verification check)
- [ ] **R26** Every claim on the site is confirmed by the owner; none invented; placeholder social proof hidden; industry facts current. (launch-check "claims", site-audit `[claims]`)
- [ ] **R27** Brand and contact details come from settings only; only owner-approved channels appear; the notification address is never shown. (`check:inline`, site-audit contact checks)
- [ ] **R28** One complete page per real offering, each ≥600 words, linked from its index, home and footer, with its guide; retired URLs 301; article categories are the site's own topics in the blog collection and every article uses one. (site-audit collections + categories, acceptance, launch-check)
- [ ] **R29** One primary CTA wording site-wide; contact page has real content; keyword H1 first; no footer headings; pricing explained when it varies. (site-audit headings/contact page, review)
- [ ] **R30** Editing on moves nothing; tools float, never covered, inside the screen; the bar is one line at every width; every list has item tools and "+ Add". (`check:inline`, acceptance edit-mode checks)
- [ ] **R31** The plan was scanned, built from the business, complete (no `report.gaps`), approved, and every conversion passes Checks with every lead form tested; blocks render `{editButton}`, forms have `data-cms-form`. (`check:inline`, acceptance "tracking: …", site-audit, verify-tracking, launch-check)
- [ ] **R32** Consent Mode defaults first; non-Google tags only after consent, also inside the real Tag Manager container; banner + "Cookie settings"; no visitor storage without consent; the privacy page covers analytics and enquiry records. (`check:inline`, acceptance "consent: …", tracking-edge "consent: a tag inside the Tag Manager container…", site-audit)
- [ ] **R33** Contacts are admin-only, opt-in is unticked, only opted-in people reach ad lists, retention + export + erase work. (backend tests, `check:inline`, acceptance "contacts: …")
- [ ] **R34** The SEO baseline was taken in P0; every baseline failure is fixed; every page has its own primary keyword; no orphan, buried or menu-only page; offerings and articles link each other in context; anchors are descriptive; the report has before/after numbers. (seo-baseline, site-audit "links: …", launch-check, report)
- [ ] **R35** Staff connect Claude or ChatGPT as themselves; drafts and approvals hold; `mcp coverage` shows 0 undecided. (`mcp-access`)
- [ ] **R36** Journeys records a test visit's pages, reading time and clicks in order, each step in plain words (what was clicked, where it stopped), with nothing on the device without consent; admins aren't counted; every lead form has a funnel; every Journeys tab opens. (`tracking-edge` "journeys: …", `mcp-access`)
- [ ] **R37** The sign-in page, dashboard and Journeys use the site's font, accent and logo; every admin page fits a 1440×900 window and uses its width; the funnel keeps its shape; nothing scrolls sideways on a phone. (acceptance "admin look: …")

**Also checked by the gates**
- [ ] Exactly one `<h1>` in each page's HTML. (acceptance, site-audit)
- [ ] No critical accessibility violations for visitors. (acceptance, axe)
- [ ] No uncaught page errors. (acceptance)

**Setup**
- [ ] Root layout: `cms.css`, `AdminProvider`, `AdminBar`, `Analytics`; staff login link with `?next=`
- [ ] Every route: `generateMetadata` via `pageMetadata`, plus `<PageSeo>`
- [ ] Registry matches the backend (`check:sections` passes)
- [ ] Forms are definition-driven, with editable copy and a honeypot, and submit with `submitForm()`
- [ ] CMS pages and dynamic blog posts render through `DynamicPageAdmin`
- [ ] Sitemap and robots honour SEO flags; redirects run in middleware; `sitemap.extraPaths` seeded
- [ ] `SiteSettings.ai`, `collections`, `contact`, `seoDefaults.defaultOgImage` and `analytics` seeded; seed is idempotent
- [ ] Env: `REVALIDATE_SECRET` on both sides, `FRONTEND_REVALIDATE_URL`, CORS + CSRF trusted origins

---

## FINAL CHECK — read this last, before you say anything is finished

1. Did `run-gates.mjs` print **`ALL GATES GREEN — 3 of 3 passes`** in this
   session, on the code you are handing over? If not, you are not done:
   say exactly which pass and gate is red, and keep working.
2. Were the visual baseline and the SEO baseline taken in P0, before any
   change, and never retaken?
3. Did pass 2 run on a fresh build with no file changed after pass 1, and
   pass 3 with no file changed after pass 2?
4. Is every kit CORE file untouched (only ADAPT files and the `cms.css`
   theme block differ), and is every gate, check and `rules-map.json` exactly
   as shipped?
5. Does `CMS_REPORT.md` tick every rule R1–R37 with evidence, quote the
   pass-2 fingerprint, confirm the §11 sweep, give the SEO audit's
   before/after numbers, and list "Defaults taken" and "Needs from the
   owner" — with no invented business detail?
If any answer is no, go back to the pass it points to. Do not mention this
checklist in your report; just make every answer yes.
