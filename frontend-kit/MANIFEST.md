# frontend-kit — manifest

The Next.js (App Router) half of dynamic-cms. Copy `src/**` into the app's
`src/` (alias `@/` → `src/`). It needs only `next`, `react`, and Tailwind
(already in the app). The contract it implements is
`../FRONTEND_INTEGRATION_PROMPT.md`.

- **CORE** files are copied verbatim and never edited per site. If one needs
  to change, change it upstream (in the reference frontend), then re-sync.
- **ADAPT** files each have one site hook. Change only what is listed for them
  here.
- `lib/brand.js` is the only per-site constant.

## CORE

| Area | Files | What it does |
|---|---|---|
| Styles + theme | `app/cms.css` | The theme block at the top — five `--cms-*` colours (site palette, ≥4.5:1 with white, R17), `--cms-first-section-tools-top` (fixed header height + 8px, R15) and the admin's identity (`--cms-font`, `--cms-canvas`, `--cms-login-bg`, `--cms-login-ink`, R37) — is the only part you change. Add any of the `--site-*` colours listed under it (the CMS-built sections visitors see) to the same block to match the site. Also: editable outlines, hover-only edit tools. Import it in the root layout after `globals.css`. |
| Cache | `app/api/revalidate/route.js` | Verifies the backend's HMAC webhook and calls `revalidateTag` for `cms*` tags. |
| API | `lib/api.js` | Session + CSRF client: `apiFetch`, `apiRequest`, `getSession`, `login`, `logout`, `uploadImage`, `mediaUrl`, `getPath`/`setPath`, `mergeDefaults`. |
| Redirects | `lib/cms-middleware.js` (called by `proxy.js`, see ADAPT) | CMS redirects, matched from a list cached for a minute. Sends `X-CMS-Frontend` like `lib/cms.js`. |
| Server reads | `lib/cms.js` | Settings are cached for an hour; without the refresh webhook set `env: { CMS_SETTINGS_REVALIDATE: "60" }` in `next.config`. Tagged ISR reads (`getContent(s)`, `getSiteSettings`, `resolveSeo`, `getBlogPost(s)`, `getContentPage(s)`, `getPageSeoList`). |
| SEO | `lib/seo.js`, `components/seo/*` | `pageMetadata`, `metadataFromResolved`, `pageJsonLd`, `<PageSeo>`, `<JsonLd>`, `<Analytics>`. |
| Backgrounds | `lib/bgImage.js` | `bgImage(src)` — CSS background images through the Next image optimiser (AVIF/WebP, resized). |
| Binder | `components/cms/Binder.jsx`, `components/cms/withCmsProps.jsx` | In-place editing for everything a block shows: bound text (click and type over it), bound images (Replace image), image lists (strip below the stack: reorder, remove, add). Installed by `useCms`; `withCmsProps` makes a props-driven section a block. |
| Stable defaults | `lib/useStable.js` | `useStable(value)` keeps an object's identity while its content is unchanged — wrap `defaults` that are built from props (one block per article / product) before passing them to `useCms`. |
| Draft preview | `lib/preview.js` | `usePreview` — `useCms` and `DynamicPageAdmin` take a draft from a `cms:preview` event in that one browser. Used by MCP `preview_draft`. There is no preview address and no token; the site never serves a draft (R3). |
| Look | `lib/look.js`, `components/cms/SiteLook.jsx` | The colours, fonts, spacing and headline sizes staff chose (block `site-look`), as CSS. Nothing is printed while the look is the design's own. Mirrors `api/look.py`. |
| Visibility | `lib/visibility.js` | `_hidden` flag helpers (`isHidden`, `stripHidden`). `useCms` returns `hidden` and strips hidden items for visitors (R23). |
| Forms | `lib/forms.js` | `submitForm(name, payload, { honeypotField })` — the only submit path: stores in the CMS inbox (with the `_cms` tracking envelope: event id, consent, intent profile), emails Settings → Form notifications via FormSubmit.co with the interest summary, tracks `generate_lead` with the server-matched conversions and the same event id as the server copy (R24, R31). Duplicates aren't counted twice; verification runs send no email. `sendFormEmail` powers the Settings test button. Give every `<form>` `data-cms-form="<name>"`. |
| Tracking | `lib/track.js`, `lib/trackCapture.js`, `lib/intentProfile.js`, `components/seo/Analytics.jsx`, `components/seo/AnalyticsEvents.jsx` | Tags from Settings → Tracking (GTM, GA4, Ads, Meta, TikTok, LinkedIn, Clarity, Hotjar, data layer variables). `track(name, params)` is the only event API: it matches the approved plan's conversions (GET `tracking/config/`), sends each tool its own vocabulary (one Meta event per action carrying every conversion id; GA4 `cv_<id>`), and beacons conversion-level events to `events/`. Capture is automatic: page views, CTA clicks, section views, scroll depth, engaged service views, FAQ opens, form start/error/abandon, outbound links, downloads, contact clicks — attributed to the block via the hidden `{editButton}` marker (R25, R31). `<Analytics>` fetches the tracking config itself; render it inside `<AdminProvider>`, with `<HeadTags>` in `<head>` (Google tags and consent defaults) and `<GtmNoScript>` first in `<body>`. Shops call `trackEcommerce()` for view_item, add_to_cart, begin_checkout and purchase; `<WebVitals>` sends real-user speed. |
| Consent | `lib/consent.js`, `components/seo/ConsentBanner.jsx`, `components/seo/ConsentedTags.jsx` | Consent Mode v2 defaults by region, always opt-in for the EEA, UK and Switzerland (`lib/consentRegions.js`); non-Google tags load only with consent; editable banner (Accept / Reject equally prominent / Choose); `<CookieSettingsLink>` or `data-cms-consent-open` re-opens it; nothing stored on the device without consent (R32). Theme with `--consent-*` CSS variables. |
| Tracking admin | `app/admin/tracking/page.jsx`, `components/admin/tracking/*`, `lib/siteScan.js`, `components/seo/VerifyHarness.jsx` | Site tools → Tracking: Scan site, Build from library, Ask AI, diff, Approve; plan editor with "Pick on page"; tools ("use it for…"), connections, sync, GTM container; Checks (trigger → sent → received in hidden iframes, run history). `VerifyHarness` is inert unless a page is opened with a signed run token (R31). |
| SEO audit + internal links | `app/admin/seo/page.jsx`, `components/admin/InternalLinks.jsx`, `components/dynamic/EditableParagraphs.jsx` | Site tools → SEO: every page's score, then Internal links (R34): Scan site (`lib/siteScan.js`) → Must fix / Improve / Suggested links from `seo/links/` (`api/link_audit.py`). Body copy renders inline internal links `[anchor](/path)`. |
| Contacts | `app/admin/contacts/page.jsx`, `components/admin/contacts/ContactsPanel.jsx` | Site tools → Contacts: list and filters, contact detail (interests, stage, source, notes, status, export, erase, merge), groups with a rule builder and Meta sync, retention / pipeline / webhook settings, audit log (R33). |
| Journeys | `lib/journey.js`, `app/admin/journeys/page.jsx`, `components/admin/journeys/*` | The site's own record of every visit (R36): `lib/journey.js` is fed by `track()` and `trackCapture` (every event, plus each page's real reading time and scroll when it is left) and beacons `journeys/collect/`; it writes nothing on the device (with analytics consent it sends the profile's visitor id). Site tools → Journeys: overview vs the period before, stage ladder, funnels built from the business (editor, drop-offs, where people went instead, split by channel/device/…), page-to-page flow (SVG Sankey) and top paths, pages (reading time, exits, conversion lift), single visits step by step, live, settings. Charts are plain SVG (`charts.jsx`), no library. A contact's card shows their visits (consent only). |
| Admin look | `components/admin/panels.jsx`, `components/admin/icons.jsx`, `components/admin/AdminShell.jsx`, `app/admin/login/page.jsx`, `app/admin/page.jsx`, `app/cms.css` (admin tokens) | The admin is part of the site (R37): one panel system (KPI strip, panels, ranked lists, tables, takeaways, fitted pages) that reads only theme tokens (`--cms-font`, `--cms-canvas`, `--cms-surface`, `--cms-ink`, `--cms-text`, `--cms-muted`, `--cms-line`, `--cms-login-bg`, `--cms-login-ink` …); the sign-in page in the site's own look with its logo (`lib/brand.js` `SITE_LOGO`, `SITE_LOGO_ON_DARK`); a sidebar with the logo and grouped sections; a dashboard with visitors, conversions, unread messages across every form, the 30-day trend and funnel; every admin page fitted to the window on a laptop (`FitPage` / `FitRows` for dashboards, `cms-page` + `cms-page-fill` / `cms-split` for list pages, in `cms.css`) and full width; funnels drawn as one tapering shape. Set the identity tokens in the theme block, never per page. |
| Keywords | `lib/keywords.js` | Keyword matching, mirroring `api/keywords.py`. Used by the coverage badge. |
| SEO checks | `lib/seoChecks.js` | The 18 SEO rules (id, tab, field, fix), mirroring `api/prompts.py#seo_rule_checks`. Used by the SEO panel and the whole-page assist. |
| Admin state | `components/cms/AdminProvider.jsx` | Session, edit mode, editables registry, drafts, publish/discard (flushes pending saves first), panels. |
| Inline editing | `components/cms/useCms.jsx`, `components/cms/inline.jsx` | `useCms(name, defaults, options)` → `{data, hidden, setHidden, E, editButton}` (every caller does `if (hidden) return null`, R23), with draft autosave; `E.Text/Image/Item/Add/Link`. |
| Admin gates | `components/cms/AdminGates.jsx` | `<AdminBarGate />` and `<SeoPanelGate path>`: the admin bar and SEO panel are loaded lazily, only for signed-in staff, so no editing code ships to visitors (F4). `<AdminBarGate hideOn={["/dashboard"]} />` keeps the bar away from parts of the site that are not edited there, such as the project's own dashboard (test: `CMS_NO_BAR_PAGE=/dashboard`). |
| Number input | `components/cms/NumberInput.jsx` | Number field that keeps what is typed (`0.`, `0.7`) and clamps on blur (F2). Used by the block editor and the SEO panel's sitemap priority. |
| App links | `lib/appLinks.js`, `components/app/StoreBadges.jsx` | Settings → App download links (`appLinks`): `appLinksFrom`, `AppLinksProvider`, `useAppLinks`, `StoreBadges`, `StoreOr`, `withStoreLinks`, `StoreQrCodes` (footer QR). Needs `qrcode-generator` (F7). |
| Admin bar | `components/cms/AdminBar.jsx`, `SiteTools.jsx`, `Drawer.jsx` | Floating dock plus Site tools (it embeds the `/admin/*` pages). |
| Floating tools | `components/cms/floating.jsx` | The admin layer (end of `<body>`, immune to site zoom) and `useFloating` / `FloatingTools` / `usePopoverPosition`. Every edit tool, the admin bar, its menus and panels render here, so editing never moves, covers or crowds the page (R30). |
| Block editor | `components/cms/SectionEditor.jsx`, `FieldEditor.jsx` | All fields, AI assist, JSON, History. |
| Ask ChatGPT / Claude | `components/cms/AskAssistant.jsx` | Opens a chat in the connected app that knows the page or block (R35). Put `<AskAssistantButton about={…} />` on the project's own admin pages. |
| AI | `components/cms/ai.jsx`, `PageAssist.jsx`, `SeoEditPanel.jsx` | Prompt/paste UI. Every prompt comes from the backend; every paste goes through `ai/normalize`. The SEO panel opens on Ask AI; the whole-page assist builds on open and shows live coverage + SEO rules. |
| Articles | `components/cms/BlogPostEditor.jsx` | Create/edit a blog post. Its category list is the blog collection's `fields.category.options` from Settings (R28), never code; its primary keyword (needed to publish) is saved to `seo/blog/<slug>/` (R34). |
| Collections | `components/cms/CollectionPanel.jsx` | "＋ New <item>" on a collection's index page, entry settings / AI rewrite on its entries. Driven by `SiteSettings.collections`. |
| One-off pages | `components/cms/CreatePage.jsx` | Brief → prompt → paste form, used only by Dashboard → Pages. |
| SSR data | `components/cms/CmsSection.jsx`, `CmsDataProvider.jsx` | Server-fetches published blocks so visitors need no client fetch. `withBlocks(Page, names)` wraps a page. Hidden words are removed before the data reaches the page source. |
| Dynamic pages | `components/dynamic/*` (except DynamicContentPage) | Renderer, registry, section adapters (`sections.jsx`, `interactive.jsx`), admin wrapper, per-section tools. |
| Full admin | `app/admin/**`, `components/admin/*` | Dashboard, login, pages, blog, SEO, images, settings, sitemap, redirects, submissions, tracking, contacts. |

The section adapters (`components/dynamic/sections.jsx`, `interactive.jsx`)
are CORE: never edit them. They take the site's look from the `--site-*`
colours in `app/cms.css`; set those in its theme block.

## ADAPT

| File | Site hook | What to do |
|---|---|---|
| `lib/brand.js` | `SITE_NAME`, `SITE_LOGO`, `SITE_LOGO_ON_DARK` | Set the site name (or `NEXT_PUBLIC_SITE_NAME`) and the site's logo files for light and dark backgrounds (the sign-in page and sidebar, R37); `""` shows the name. |
| `lib/look.json` | The colours and fonts staff may change | Key, label, CSS variables, default (exactly the value in the CSS), what it is used for, on which colours its text must stay readable. A colour with `"css": []` is fixed and only a ground to measure against. Copy it to the backend (`SITE_LOOK`); a project test should compare both files. |
| `lib/languages.js` | Pages in more than one language | One language: leave it. Otherwise say which language a `[locale]` has and how a block's words are translated (its header explains the four exports). Each language then has its own editable copy of every block, `<block>-<language>`, which starts translated. |
| `app/admin.css` | Styles only `/admin` needs | Leave it empty, or load admin-only styles here so visitors never download them. |
| `proxy.js` | The site's own request rules (locale, sign-in, referral…) | Next allows one request hook per site. If the site has one already, keep it and call `middleware` from `@/lib/cms-middleware` in it: return its answer when it has a `location` header, otherwise continue. Next 15 and older: call the file `middleware.js` and the function `middleware`. Never have both. |
| `lib/blog.js` | `ARTICLE_CATEGORIES` (fallback only); `@/data/articles` (built-in articles shown when the CMS has none) | Set `ARTICLE_CATEGORIES` to the same topics as the blog collection's `fields.category.options` (R28: that Settings list is the one the editor uses; this is only its fallback). If there are no built-in articles, change the import to `const localArticles = [];`. |
| `components/cms/DraftPreview.jsx` | `@/components/blog/ArticleHero`, `ArticleBody`, `RelatedArticles` | Point these at the site's own article components (props: `article`; `RelatedArticles` also gets `articles`). If the site has no legacy article components, remove those three imports and replace the `if (found.article) { … }` block with `if (found.article) return found.dynamic ? <DynamicPageAdmin kind="blog" hostKey={found.key} /> : children;`. |
| `components/dynamic/DynamicContentPage.jsx` | `@/data/pages` (`BUILTIN_PAGES`, `builtinSections`) | These are pages that render from code before they exist in the CMS. With none, replace the import with `const BUILTIN_PAGES = {}; const builtinSections = () => [];`. |

## Scripts and tests

| File | Run | Gate |
|---|---|---|
| `scripts/check-inline.mjs` | `node scripts/check-inline.mjs src` | Fails on: literal copy in a `useCms` component (unless `cms-static`, R2); lists keyed by their own text (focus loss, R18); raw CSS `url(` (use `bgImage`); a `useCms` component without the `hidden` guard (R23); form submits outside `lib/forms.js` (R24); a list in a block's defaults without `E.Item` + `E.Add` (R30); `gtag`/`fbq`/`dataLayer.push` outside the kit's tracking modules (R25); a block without `{editButton}` and a `<form>` without `data-cms-form` (R31); visitor storage outside `lib/consent.js` / `lib/intentProfile.js` (R32); a pre-ticked `consent_marketing` (R33); `dangerouslySetInnerHTML` outside `JsonLd` (R10); the secret / `X-CMS-Frontend` in browser code or a `NEXT_PUBLIC_` variable (R19); AI prompt wording (R5); auth tokens in browser storage (R4). |
| `scripts/tracking-seed.mjs` | `node scripts/tracking-seed.mjs [--force]` | Installs the exported tracking plan (`scripts/tracking-seed.json`, from `manage.py tracking_export`) approved on an environment that has none; never overwrites the owner's plan. `cms:seed` runs it last. |
| `scripts/check-sections.mjs` | `node scripts/check-sections.mjs` (backend running) | Fails when `registry.js` differs from `ai/section-schema/`. |
| `acceptance/package.json` | `cd frontend-kit/acceptance && npm run setup` (once) | The gates' own dependencies (playwright, axe-core, chromium). Then `npm run acceptance`, `npm run audit`, `npm run audit:launch`, `npm run fresh-install` with the env vars from each script's header. |
| `acceptance/run-gates.mjs` | `node run-gates.mjs --frontend <path> --pass 1|2|3 [--report CMS_REPORT.md]` | **The definition of done.** Runs every gate against the production build, maps results to R1–R37 via `rules-map.json`, enforces the three passes (pass 2: same files as a green pass 1 on a fresh build; pass 3: same files + the report). Prints `ALL GATES GREEN — 3 of 3 passes`. Writes `<frontend>/.gates/`. |
| `acceptance/inline-coverage.mjs` | via run-gates | R2/R11: as an editor, every page's visible text and content images are editable in place (≥ 85% / ≥ 80%); lists what is not. |
| `acceptance/visual.mjs` | `--baseline` in P0, then via run-gates | R9: a code check, no browser (seconds). Every sitemap page's server-rendered words, headings, links and images are compared with the P0 baseline; named differences on failure. |
| `acceptance/rules-map.json` | — | Rule → gate lines that prove it. Never edit it to make a run pass. |
| `acceptance/tracking-edge.mjs` | See its header (needs an approved plan) | Edge-to-edge browser checks for R31–R33 and R36 (section J: a visit's steps and reading time in order, counted without consent with nothing on the device, admins left out, a funnel per lead form, every Journeys tab): page views on navigation/back/hash, events firing once, engaged-reading time, nav/outbound/download/contact clicks without personal data, FAQ open-only, form abandon, admins and the engagement switch, consent in every region (opt-in, opt-out, Global Privacy Control, Choose, version bump, Consent Mode updates, phone layout, WCAG), the profile reaching the enquiry, every Tracking panel tab and Contacts screen, admin on a phone. Restores everything. |
| `acceptance/verify-tracking.mjs` | `RUNNER_SECRET=<REVALIDATE_SECRET> node verify-tracking.mjs [--schedule]` | Headless tracking checks: runs every conversion's test in a real browser, records real network requests, reports to the CMS (R31). Schedule it with `acceptance/tracking-checks.github-workflow.yml` or cron. |
| `acceptance/site-audit.mjs` | See its header (`LAUNCH=1` before go-live) | Every page: SEO (titles, descriptions, canonical, OG, one H1, heading order, JSON-LD, alt), search verification `<meta>` for every code set in Settings, broken links, internal linking via `seo/links/analyze/` (R34: orphans, depth, contextual links, anchors, redirects; `AUDIT_JSON=.gates/seo-baseline.json` in P0 records the SEO baseline), one phone/email site-wide, placeholder text, forms end to end, plus the backend launch check. |
| `acceptance/fresh-install.mjs` | `NODE_MODULES=<a Next app>/node_modules node acceptance/fresh-install.mjs` | Kit self-containment: scaffolds an empty Next app, installs the kit verbatim, applies the ADAPT steps above, adds the spec's layout and a §3 section, then runs `check-inline` and `next build` (with the CMS unreachable). Run it whenever the kit changes. |
| `acceptance/acceptance.mjs` | See its header | End-to-end test: visitor isolation, session login, inline edit → draft → publish → webhook, AI paste normalisation, discard, typing keeps focus, SEO panel + whole-page assist, contrast, hover tools, CMS-page sections, collections, responsive, hide (block/item/section), FormSubmit email + inbox + lead event, GTM + data layer + page_view, admin pages, sign out. Cleans up after itself. |

## Refreshing the kit (maintainers)

The kit is a snapshot of a reference frontend that runs it in production:

```
python frontend-kit/sync_kit.py /path/to/reference-frontend
```

The sync copies exactly the files listed in `sync_kit.py`, writes a
placeholder `lib/brand.js`, and fails if the reference site's brand name
appears in a CORE file. Run the acceptance test against the reference site
before syncing.
