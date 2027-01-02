# Upgrade Notes — Journeys in plain words, with towns (R36)

- Every step of a visit now reads as what the person did (`api/journey_words.py`): the words of every button, tab, switch or
  link clicked and its section, each question opened, each form field filled (label only) and the one they stopped at, where
  they left (last section, how far down). Each stage says what it means and which step got the visit there; the visits list
  has "What they did"; Live shows sentences. The AI tool `get_visit` returns the same text.
- The kit records clicks that are not calls to action, repeated clicks and each field filled for Journeys only
  (`trackJourney` in `lib/track.js`; events `ui_click`, `rage_click`, `form_field`) — never sent to Google/Meta. Take the
  kit's `lib/track.js`, `lib/trackCapture.js`, `lib/journey.js`, `lib/siteScan.js`, `components/admin/journeys/*`.
- Towns: `pip install maxminddb` (in requirements), migrate (`JourneySession.city`), then `manage.py geoip_update` at every
  server start (downloads DB-IP City Lite, ~120 MB, no account; refreshes after a month; keep `<BASE_DIR>/geoip` on a volume,
  or set GEOIP_DB_PATH; MAXMIND_LICENSE_KEY uses GeoLite2 instead). Journeys shows Towns / Regions / Countries; leads get the
  town too. Launch check: "Visits have no town".
- "Ready to act" on a page view now needs a booking/contact page (CMS-075); the "?" of a question survives cleaning (CMS-076).

# Upgrade Notes — The admin is part of the site (R37)

- **New rule R37** (spec §0, five places) with acceptance checks "admin look: …"; rules go to R1–R37.
- Take the kit's `app/cms.css` (keep your theme block), `components/admin/**`, `app/admin/**`, `components/cms/Drawer.jsx` and the other
  admin panels: every admin colour is now a token (`--cms-ink`, `--cms-muted`, `--cms-line`, `--cms-surface`, `--cms-canvas` …; defaults are the
  old look). New `components/admin/panels.jsx` (the panel system) and `components/admin/icons.jsx`.
- In the theme block set `--cms-font` (the site's body font), `--cms-canvas`, `--cms-login-bg`, `--cms-login-ink`; in `lib/brand.js` add
  `SITE_LOGO` and `SITE_LOGO_ON_DARK` (ADAPT). Without them the admin keeps the neutral look and the "admin look" checks fail on a site with its own font.
- Journeys is rebuilt: cone funnel, trend, donut, ranked lists, takeaways (`takeaways` in `journeys/overview/`), fitted to the window on a laptop.
  The dashboard counts unread messages across every form (it used to read one form called "quote").
- Every admin page fits the window on a laptop and uses its full width: the dashboard is a fitted page, list pages
  (pages, blog, submissions, contacts, tracking, SEO, images, sitemap, redirects, settings) keep their header and
  scroll the list inside its panel with a sticky table header. Funnels are one tapering shape whatever the numbers
  (they used to turn into blocks on flat data); counts get whole-number chart ticks. New checks "admin look: every
  admin page fits a laptop window", "… use the window's width", "the funnel keeps a funnel shape"; tests `KitAdminLayoutTests`.

# Upgrade Notes — Fixes from a first full integration with Journeys (CMS-066 to CMS-072)

- Take the kit's `lib/track.js`, `lib/trackCapture.js` and `components/seo/VerifyHarness.jsx`. New `verificationRun()` in `lib/track.js`:
  a multi-step form shows its form step when it is true (spec §P4), because the checks reach the form by clicking links.
  A FAQ counts as opened only on a change from closed to open (CMS-068).
- Gates: the scroll-depth step scrolls instantly (CMS-069); the acceptance focus check works on macOS, and Journeys' section J finds its
  visit by its steps (CMS-071). `journeys/visits/?order=recent` lists the visits active most lately.
- Local SQLite: `transaction_mode: IMMEDIATE` (CMS-072). Copy it into a project's SQLite settings.
- Open, not yet fixed: CMS-066 (plans bind sections by database id), CMS-067 (root-level service pages are not offerings unless the plan names them).

# Upgrade Notes — The project's own user model; two gate fixes

- Journeys records a lead from the stored submission and builds funnels only for lead forms (CMS-064); the tracking library no longer takes review quotes for customer types (CMS-065). Take `api/`; no migration.
- `FRONTEND_REVALIDATE_URL` may list several webhooks separated by commas (CMS-063): a backend behind two domains refreshes both sites.
- `api/models.py`: `CustomUser` is swappable and every CMS key follows `settings.AUTH_USER_MODEL` (CMS-060). A project that keeps
  `auth.User` (or its own model) mounts the CMS without switching users; `api_customuser` is then never created. Projects that use
  `api.CustomUser` see no change (no new migration; `0001` only gains the `swappable` option).
- `site-audit.mjs` no longer stops when the CMS refuses connections (CMS-061); `check-inline` matches shared components by module path,
  not file name (CMS-062). `lib/blog.js` (ADAPT) falls back to the first of `ARTICLE_CATEGORIES` and no image instead of another site's.

# Upgrade Notes — Journeys: the whole customer journey (R36)

- **New rule R36** (spec §0, five places) and gate lines in `tracking-edge.mjs` section J; rules go to R1–R36.
- Migration `api/0016_journeys` (five new tables). Take `api/` (new `journeys.py`, `journey_views.py`, `tests_journeys.py`; changed
  `urls.py`, `models.py`, `contacts.py`, `contact_views.py`, `tracking_views.py`, `tracking_verify.py`, `launch_check.py`, `throttles.py`,
  `views.py`), `mcp_access/` (new `capabilities/journeys.py`, scopes `analytics:read` and `analytics:manage`) and the kit
  (new `lib/journey.js`, `app/admin/journeys/page.jsx`, `components/admin/journeys/*`; changed `lib/track.js`, `lib/trackCapture.js`,
  `components/cms/SiteTools.jsx`, `components/admin/AdminShell.jsx`, `components/admin/contacts/ContactsPanel.jsx`).
- Add the throttle rate `'journeys': os.getenv('THROTTLE_RATE_JOURNEYS', '120/minute')` to `DEFAULT_THROTTLE_RATES` (a fallback exists).
- **Behaviour change:** every visit is now recorded first-party (`journeys/collect/`). Without analytics consent nothing is stored on the
  device and the server keeps a key that changes daily; switch cookieless counting or Journeys off in Site tools → Journeys → Settings.
  Add the privacy sentence from LAUNCH_GUIDE.md §6. The tracking worker's nightly run purges old visits (13 months; steps 6 months).
- Refresh the tool list in every connected chat app (new tools); on a locked site tick them on `/mcp-admin/tools/`.
- The launch check names "Journeys has not recorded a visit yet", "No funnels yet" and "Journeys is switched off".
- `sync_kit.py` now lists `SetupCard.jsx`, `GtmGuide.jsx` and `AskAssistant.jsx` (CMS-059): a sync no longer deletes them, and kit-verbatim compares them.

# Upgrade Notes — Named system for browser checks

- In the project's GitHub workflows replace `ubuntu-latest` with a named system (CMS-057): `ubuntu-24.04` for jobs with a browser, also in a copy of `tracking-checks.github-workflow.yml`; for a job that
  rehearses a release, the same system as the server.

# Upgrade Notes — Unfilled placeholders in SEO text

- Take `api/launch_check.py`: the launch check names stored SEO text that still contains a `{placeholder}` (CMS-056). No migration.

# Upgrade Notes — Pages in more than one language

- `components/cms/AdminGates.jsx`: `<AdminBarGate hideOn={["/dashboard"]} />` keeps the bar away from the project's own dashboard (CMS-053). Without it nothing changes.
- Take `lib/cms-middleware.js`: a saved redirect to the same page no longer goes round for ever (CMS-054).
- New site file `lib/languages.js`; as delivered it changes nothing. Take `components/cms/useCms.jsx` and `CmsSection.jsx`. A site that had changed those two files moves its
  translations into `lib/languages.js` and takes the kit's files again.

# Upgrade Notes — A scene knows where the product stands

- Migration `api/0015_scene_place`: one empty column, `UploadedImage.product_place`. Take `mcp_access/`, `api/models.py` and `api/serializers.py`; refresh the tool list in connected apps (CMS-050).

# Upgrade Notes — Tags inside Tag Manager wait for consent

- Take `components/seo/Analytics.jsx`, `ConsentBanner.jsx`, `RawHtmlInjector.jsx`, `lib/consent.js` and `lib/consentRegions.js` together, and `api/launch_check.py` (CMS-049). No migration.
- **Behaviour change:** without marketing consent, `gtm.blocklist` holds every tag in the container that can run another company's code, and all custom templates. Google's own tags
  stay with Consent Mode. After "Accept all" the page loads once more. Pasted code waits for marketing consent; write `data-consent="necessary"` or `"analytics"` on an element
  that may run earlier, for example a chat widget the visitor needs.
- Then run `SITE_URL=<live site> node consent-tags.mjs`. The launch check warns until `verify-tracking.mjs` has looked at the live site.

# Upgrade Notes — A project's own launch checks

- New optional setting `LAUNCH_CHECKS = ['app.module.function']`: each function gets `add(id, level, label, detail, fix)` and adds its own blockers and warnings to the launch
  check. Use it for what only the project knows, such as "customers can pay, but no receipt can be sent" (CMS-044). Empty: nothing changes.
- Take `mcp_access/` again: migration `mcp_access.0005` only gives three columns a default in the database, so that the version before can still save the AI access settings after going back.

# Upgrade Notes — Texts that contradict the shop

- New optional setting `PRODUCT_FACTS = 'app.module.function'` (`api/product_facts.py`): which prices, discounts and delivery dates are true now. Launch check, `check_page`,
  `audit_site_seo` and the answer to `update_content_draft` then name texts that say something else. Empty: nothing changes.
- `manage.py cms_replace change.json [--by <staff> --apply | --undo]`: a correction prepared beforehand. It refuses when other words stand there now.
- `site_eyes` sends the words of a checked page along: release it together with the backend.

# Upgrade Notes — The person decides about their own picture

- Take `mcp_access/`, then **refresh the tool list in every connected app**. No migration.
- `save_chat_image` and `files.new_photo`: a picture the person supplied is saved when they ask; one the assistant made is compared first, and the
  assistant asks (CMS-032). Remove "do not use it if it differs" from your own picture tools; the decision is made on the approval page.
- `MCP_FILE_HOSTS` now **adds** to the built-in hosts instead of replacing them (CMS-035); `manage.py check` refuses rented storage as a whole domain.
- Run the project's whole test suite on the production database (CMS-033), and give no real recipient as a default in code (CMS-034).

# Upgrade Notes — Panels in the chat

- `MCP_PANELS=1` in the backend's environment (default off; no migration). Release the backend and `mcp_server` together: the panel page (`panel.html`) is in the service's image.
- Tools that change something now carry `visibility: ["model"]`: a panel cannot call them. Nothing else changes for apps without panels.

# Upgrade Notes — Brand facts and real product pictures

- Migration `api/0014_brand_facts` (one new table). **Brand facts:** staff or an assistant propose a sentence with its source; only a person approves it, on `/mcp-admin/brand/`
  or through an approval link. AI prompts and the tool `get_brand_facts` carry the approved ones only (R26). New tools: `get_brand_facts`, `propose_brand_facts`, `decide_brand_facts`.
- **`manage.py brand_facts <file> --by <superuser>`** loads what the owner has already decided. The kind "missing" keeps open questions open.
- **Picture folders:** the image category is the folder: `list_image_folders`, `move_images`, and `folder` in `list_images`.
- **`place_product_on_scene`** puts a cut-out product onto an empty scene. The product is only made smaller, never redrawn or enlarged. A cut-out needs a transparent background.

# Upgrade Notes — The look

- **New block `site-look`:** colours and fonts that the project lists in `lib/look.json`, and per block more or less space and a larger or smaller headline, for phones and for wider screens.
  New files: `api/look.py`, `lib/look.js`, `lib/look.json` (ADAPT), `components/cms/SiteLook.jsx`; put `<SiteLook />` in the root layout and set `SITE_LOOK` in Django to a copy of `look.json`.
  Without them nothing changes. New MCP tools: `get_design`, `change_design`. Drafts, preview, publishing and undo are those of every block.
- Update `site_eyes` too: a preview of the look shows the whole page.

# Upgrade Notes — See a draft before publishing

- **New tool `preview_draft`** (needs `cms:read`): before and after side by side on phone, tablet or desktop. Update together: `mcp_access/`, `site_eyes/` and the kit
  (`lib/preview.js` is new; `lib/api.js`, `components/cms/useCms.jsx`, `components/dynamic/DynamicPageAdmin.jsx` changed).
- **Joining spaces stay.** A headline built from pieces ("A Companion" + " for Every Day.") lost its space when a piece was edited. `mergeDefaults` keeps the space of the built-in
  text, also for text that is already saved.
- `read_page` and `get_content` answer `headlines`: a visible headline with all its fields. `get_content` can take a few seconds the first time.
- The consent page offers only permissions with at least one open tool. If you open the first tool of a permission later, connect the app again.
- Views called by tools see `https` and the port of `MCP_ISSUER_URL`, so picture addresses in answers are `https`.

# Upgrade Notes — New tools can stay closed

- Before that migration runs, name your project's own tools that exist already in the setting `MCP_TOOLS_BEFORE_THE_LIST`: those that are open stay open. Without it they are all closed.
- Migration `mcp_access/0004_only_listed_tools`. **If you had closed any tool** (`McpControl.disabled_tools`), the safe mode is switched on: your closed tools stay closed, the framework's
  other tools stay open, and all new tools **and all tools of your own project** are closed until a superuser ticks them on `/mcp-admin/tools/`. If you had closed nothing, nothing changes.
- **New:** `/mcp-admin/tools/`; `manage.py mcp lock` (keep what is open now, close whatever a release adds); `mcp status` names new closed tools. Recommended for every live site.
- In code ask `McpControl.load().allows(name)`; never read `disabled_tools` yourself.

# Upgrade Notes — Long jobs

- **Action needed:** take `mcp_access/` and `mcp_server/` together, run `migrate` (`mcp_access/0003_long_jobs`: two new tables and one new column), and run
  `manage.py mcp_worker` as a container of its own (`MCP_GUIDE.md`, "Long jobs"). Until then the tools say that nothing works on jobs; everything else works.
  Refresh the tool list in every connected app. No new permission.
- **More than 5 pages of search texts in one job need the approval page** (`start_large_job`; `many=` at a capability sets the number).
- **New:** `plan_job`, `start_job`, `start_large_job`, `get_job`, `cancel_job`; the ready jobs `check_pages`, `change_search_texts`, `several_calls`; `@jobs.ready_job` for your own;
  `@capability(…, alone=True)` for a tool that must never be a step; "Long jobs" with a Stop button on `/mcp-admin/`.
- `Context.caller` holds the connection a call was made for. `gateway.invoke` is unchanged for callers.

# Upgrade Notes — Pictures are sent the way ChatGPT can read

- **Action needed:** take `mcp_access/` and `mcp_server/` together; in your own tools write `picture=True` instead of `picture_as='beside'`. **Refresh the tool list in every
  connected app**: these tools no longer have an output schema. A script of yours that reads a picture tool finds the details as JSON in the text part.
- The picture tests (`MCP_PICTURE_TEST`, `manage.py mcp pictures`) and `picture_view.html` are gone: the question is answered (CMS-027).
- New: `files.new_photo(address)` for your own picture tools, and `Change(compare=…)` for a large side-by-side on the approval page (CMS-032).

# Upgrade Notes — Which app knows which tools

- **Action needed:** take `mcp_access/` and `mcp_server/` together. No migration.
- `manage.py mcp status` shows when each app last fetched the list of tools. After adding tools, follow "After adding or changing tools" in `MCP_GUIDE.md`.

# Upgrade Notes — Server copies follow the consent setting

- **Behaviour change** for sites with plan region "other": a form that arrives without consent details is no longer reported to Meta, TikTok or
  LinkedIn, unless Settings → Consent default is "granted". No migration.

# Upgrade Notes — Eyes: the assistant looks at the real pages

- **Action needed for the new tools:** run the new container `site_eyes/` and set `MCP_EYES_URL` and `MCP_EYES_TOKEN` (`MCP_GUIDE.md`, "Eyes"). Until then
  the four new tools say that it is not set up; everything else works as before. No migration, no new permission.
- **New:** `view_page` (a screenshot, and the same in words), `read_page` (visible words with their block and field), `check_page` (faults), `wait_for_words`.
- Tools that publish answer with `next`: the call that looks whether visitors see the change.
- `list_approval_requests`: waiting requests first, then those of the same app, so another app's finished ones no longer hide yours.

# Upgrade Notes — Pictures: facts as text, and a test of what chat apps really see

- **Action needed:** take the new `mcp_access/` and `mcp_server/` together (new file `picture_view.html`). No migration. In your own tools that
  return `Outcome(image=…)` add `picture=True` to `@capability` and `files.facts(data)` to the data.
- `view_image` also returns size, shape and main colours as text; every picture tool tells the assistant to say so when it cannot see the picture.

# Upgrade Notes — An AI knows what it can do right now, and how much the site has

- **Action needed:** take the new `mcp_access/`. No migration.
- `get_site_info` returns the true numbers: `content_blocks` (all), `content_blocks_edited`, `content_blocks_with_draft`, `designed_pages`,
  `cms_pages`, `articles` (was `blog_posts`). `list_pages` gives designed pages their title and the home page the address `/`.
- `get_content`, `get_page_sections` and `list_content` with `page` return `actions`: each tool that fits, whether it is possible now, the
  arguments, and why not. A project adds the same to its own tools with `mcp_access/actions.py` (`MCP_GUIDE.md`).

# Upgrade Notes — The SEO audit judges what visitors get

- `seo/analyze/`: scores rise where the site fills in share texts, share image or structured data by itself. Pages hidden from search no
  longer count; new fields `hidden_from_search`, `indexable`, `to_fix`. No migration.
- `list_content` finds a sentence as it is seen on the page, also when the design stores it in pieces, and names its fields.

# Upgrade Notes — ChatGPT and Claude can connect with their published documents

- **Action needed:** take the new `mcp_access/` (one new file, `clients.py`; no migration). Without it both apps are refused at sign-in with
  "Invalid client_id parameter value".
- **New:** `manage.py mcp apps` tells whether ChatGPT and Claude would be let in with what they publish today. Run it weekly.

# Upgrade Notes — AI access knows every block, also those nobody has edited

- **Action needed:** `migrate` (`api` 0013, a new table), take the kit's `AdminProvider.jsx`, then `MCP_GUIDE.md` step 6 (collect the words
  once, load them on release). Without step 6 a block becomes known when staff open its page.
- `list_content` also takes `page`; `update_content_draft` refuses a value of another kind (a group where the design has text).
- **The first publish of a block keeps the design's own text** as revision `original`, in the editor too.
- **Contacts:** names are found in fields like `fullName`; the site facts list a form's required consent tick.

# Upgrade Notes — Pictures through AI access, "Ask ChatGPT / Claude"

- **Action needed:** `migrate` (`mcp_access` 0002, one new column with a default).
- **New tools:** `view_image` (the model sees the picture) and `save_chat_image` (a picture from the chat into the library).
  `create_image_upload_link` takes up to 10 pictures. New setting `MCP_FILE_HOSTS` (default: ChatGPT's file host).
- **Nginx:** allow larger bodies under `/mcp-admin/upload/` (10 pictures; `mcp_server/deploy/nginx.conf.template`).
- **New button** in the admin bar and the block panel: *Ask ChatGPT / Claude* (`AskAssistant.jsx`, endpoint `ai/assistants/`). Copy the
  kit's `AdminBar.jsx`, `SectionEditor.jsx` and `AskAssistant.jsx`. Without `mcp_access` it says that AI access is off.
- **Approval page** shows pictures themselves, and `/mcp-admin/` explains how to connect.

# Upgrade Notes — Published text from the server, hidden text out of the page source

- **Action needed, every page with blocks:** name them, so the server sends the published words:
  `export default withBlocks(Page, ["pricing", "faq"]);` (from `components/cms/CmsSection.jsx`), and the shared ones (header, footer,
  cookie banner) in the root layout's `<CmsSection names>`. `site-audit` now fails a page whose browser fetches a block after loading,
  and names the block.
- **Take the new `CmsSection.jsx` and `lib/visibility.js`:** until now the words of a hidden block or list item, although not shown,
  were in the page source of pages using `<CmsSection>`.
- **Builds without a reachable CMS:** a block the server can't read is left to the browser, instead of showing the built-in words.

# Upgrade Notes — Kit alignment: section colours, tags in <head>, pasted tracking code

- **Action needed, root layout:** Google tags and consent defaults moved from `<Analytics>` to `<HeadTags>`. Add
  `<HeadTags analytics={settings.analytics} />` in `<head>` and `<GtmNoScript …/>` first in `<body>` (spec §2 P1), or Google tags
  stop. `check:inline` fails until it is there.
- **Action needed, admin styles:** `app/admin/layout.jsx` imports `app/admin.css`. Copy the empty file or keep your own.
- **Section colours** are variables (`--site-*` in `app/cms.css`). The defaults look the same as before. If you restyled
  `sections.jsx` or `interactive.jsx`, take the kit's files and set your colours in the theme block.
- **Consent:** visitors in the EEA, UK and Switzerland are always opt-in. With region "other" and Consent default "granted",
  visitors elsewhere no longer see the banner ("Cookie settings" still opens it). An empty Consent default still means denied.
- **Pasted tracking code:** a snippet in an ID box or in custom code becomes its ID on save, and snippets saved earlier count.
- **Tracking plan** without a region follows the business's country (none set: UK/EU rules).
- **New:** `trackEcommerce()`, `<WebVitals>`, GTM Preview works while signed in, `CMS_SETTINGS_REVALIDATE`.
- **AI access:** `mcp_project.json` has `partly` for routes the AI can only read; tests take `staff_cookies=`.

# Upgrade Notes — AI access (MCP), original text kept, one request hook

- **AI access (R35):** staff can run the site from Claude or ChatGPT. New app `mcp_access/`, new service `mcp_server/`, guide
  `MCP_GUIDE.md`. Off until `MCP_ENABLED=1`; nothing else changes until then. Existing sites: follow "Add it to a project".
- **Original text is kept:** the first change to a seeded block now saves the text it replaces as revision `original`
  (`api/views.py`, `api/draft_views.py`). No migration. Text lost earlier cannot be brought back by this.
- **Kit, Next 16:** `middleware.js` is now `lib/cms-middleware.js` (CORE) plus `proxy.js` (ADAPT, F14). Existing sites: move the file,
  add `proxy.js`, delete `middleware.js`.
- **Kit:** app links are no longer stored on the visitor's device (R32).
- **Section images:** `POST …/media/<slot>/` also takes JSON `{image_id}` for an image already in the library.
- **Dependencies:** Django 5.2.20, Pillow 13, sqlparse 0.6.1 (published advisories), typing_extensions 4.16; new:
  django-oauth-toolkit, pydantic.
- `ISSUE_REGISTRY.md` lists defects that must not come back.

# Upgrade Notes — Resource profiles (light on small laptops)

- **Cause of slow tests:** each test's `setUp` hashed passwords at production
  strength. Test runs now use a fast hasher; servers are unchanged and a test
  proves it. The suite needs one worker and seconds, not every core for minutes.
- **`RESOURCE_PROFILE`** = `local` (default) | `workstation` | `ci` sets test
  workers (`api/test_runner.py`) and gate browsers / page requests
  (`frontend-kit/acceptance/resources.mjs`). On `local`, a second test run
  waits for the first. `--parallel`, `AUDIT_WORKERS`, `INLINE_WORKERS` and
  `VISUAL_WORKERS` still win. No check was removed.
- **Existing sites:** copy `api/resource_profiles.py`, `api/test_runner.py`,
  `api/tests_resources.py`; add the `PASSWORD_HASHERS` / `TEST_RUNNER` lines
  from `backend/settings.py`; copy `.vscode/settings.json` (keeps
  dependencies and build output out of the editor's indexing).
- **Optional remote runs:** `.github/workflows/heavy-tests.yml`, manual start.

# Upgrade Notes — AI assist fits the page: shared blocks, length limits, migration tools

**What's new**
- **Whole-page AI assist is scoped to the page (R5).** A block that appears on
  more than one page — navbar, footer, site-wide CTA / banner / cookie text,
  or any component imported by two or more routes — declares
  `useCms(name, defaults, { shared: true })` (`excludeFromKeywordAudit` is the
  old name and still works). Shared blocks are never sent to the AI, never
  rewritten (Apply also ignores their ids) and never counted in the page's
  keyword percentage. `check:inline` now FAILS for a block that is named in a
  layout's `<CmsSection names>`, looks like site chrome, or lives in a
  component imported by several routes but lacks `shared: true`. Acceptance
  checks that no shared block reaches the prompt.
  - Existing sites: run `npm run check:inline` and add `shared: true` where
    it points. Copy the new kit files (`useCms.jsx`, `inline.jsx`,
    `PageAssist.jsx`, `ConsentBanner.jsx`, `scripts/check-inline.mjs`).
- **Copy fits the design (R5/R6).** New `api/copy_fit.py`: every prompt that
  writes copy now carries a LENGTH guide (sizes per kind of field) and a
  `LIMITS` object — maximum characters per field, shaped like the content
  (about +25% of the current text, capped by role: label, button, headline).
  On the way back in, `ai/normalize/` keeps the previous text of any field that
  outgrew its limit and adds a warning, so oversized AI copy never lands on
  the page. Applies to block, whole-page and single-section prompts.
- **`NEXT_PUBLIC_API_URL`** may end in `/api` (normalised in `lib/api.js` and
  `middleware.js`).
- **Migration tools** (`frontend-kit/tools/`): `cms-migrate-legacy.mjs` strips
  an old per-component editor (also `useXxxCmsSection` hooks, `*EditBar` /
  `AdminControls`, `--component` for files with several sections,
  `--name-expr` for one block per article/product, `--static` for display-only
  components) and `cms-convert.mjs` wires the copy to `<E.*>` (§3 recipe).
  New kit file `lib/useStable.js` (stable `defaults` built from props).

# Upgrade Notes — security: Django 5.2 LTS, patched dependencies, a dependencies gate

**What's new**
- **Backend on Django 5.2.18 LTS** (5.1 is out of security support), with
  DRF 3.18.3, django-filter 26.2 and django-cors-headers 4.9.0. Pillow
  12.3.0, urllib3 2.8.0, sqlparse 0.6.0, idna 3.20, python-dotenv 1.2.4
  and certifi are patched too. `pip-audit -r requirements.txt` reports no
  known vulnerabilities. No migrations are needed; all backend tests pass.
  Run `pip install -r requirements.txt` on every deployment.
- **New run-gates gate `dependencies`** (R22): `npm audit --omit=dev` must
  find no high or critical advisory in the site's production dependencies.
  Fix nested packages with npm `overrides`.
  - The reference site moved to Next 15.5.27, with overrides for sharp
    0.35.5 and postcss 8.5.29: 0 vulnerabilities.
  - Sites on Next ≤ 15.5.26 must upgrade.
- **Article editor:** a "Primary keyword" field, needed to publish, saved to
  `seo/blog/<slug>/`. Hand-made articles no longer fail R34's keyword check.
- `api/sitemaps.py`: timezone-aware date instead of the deprecated
  `datetime.utcnow()`.

# Upgrade Notes — R34 SEO audit + internal links; complete plans; one category list

**What's new**
- **R34 — audited before and after; every page properly linked.**
  - **P0 SEO baseline:** `AUDIT_JSON=<frontend>/.gates/seo-baseline.json node site-audit.mjs`
    on the untouched site. A new `seo-baseline` gate fails without it.
  - **Report:** `CMS_REPORT.md` needs a `### SEO audit` section. The report
    gate checks its `before:` / `after:` failure counts against the baseline
    and `.gates/pass-2-site-audit.json`, and needs an `internal links:` line.
  - **One link analyser, `api/link_audit.py`**, used by:
    - Site tools → SEO → **Internal links** (`seo/links/`, from the stored
      site scan);
    - site-audit (`seo/links/analyze/` on the production build);
    - the launch check (`internal-links`, `internal-links-unscanned`);
    - every AI prompt (`prompts.link_block`).
  - **What it fails:**
    - orphan or unreachable pages, and pages more than 3 clicks deep;
    - offering pages linked from fewer than 2 pages' content;
    - articles with no contextual link in;
    - an article ↔ offering pair with no link between them;
    - generic or empty anchors, links to redirected URLs, and internal
      nofollow.
  - **It also suggests links:** places where the copy already mentions
    another page's topic.
  - **Inline links in body copy:** `[anchor words](/path)` in a section's
    `content`. `ai/normalize` keeps them there (internal paths only) and
    strips them elsewhere; `EditableParagraphs` renders them.
  - `lib/siteScan.js` now also sends each page's internal links, H1 and main
    text. New kit file: `components/admin/InternalLinks.jsx`.
- **R31 — the plan must be complete.**
  - `tracking_plan.completeness` returns `report.gaps`. A plan has a gap
    when one of these isn't covered:
    - a lead form (needs a primary lead conversion);
    - an offering page (needs an intent);
    - a booking or contact page (needs a cta_click conversion);
    - a "who are you" form option (needs a segment).
  - site-audit fails on any gap. The panel shows them as "Not covered yet",
    and the launch check reports `tracking-incomplete`.
  - A full Checks run fails if it tested nothing or left a lead form
    unproven (`summary.missing`).
  - run-gates refuses to start without `CMS_USER`/`CMS_PASSWORD`.
- **R28 — article categories are the site's own, in one place.**
  - The list is the blog collection's `fields.category.options`.
    `BlogPostEditor` reads it, and is now CORE, not ADAPT.
  - The launch-check item `article-categories` fails site-audit when:
    - the list is missing;
    - it is the kit's "News / Guides / Updates";
    - a published article uses an unlisted category.
- **Gates can't silently lose evidence:** `IntegrationSpecTests` checks that
  every `{gate, check}` in `rules-map.json` is a line its gate script can
  print.
- **Library:** a "who are you" option shared by two forms maps one segment
  to both.
- **Visual capture v2:** `visual.mjs` now scrolls in 300px steps, pausing
  at each and at the very bottom, so scroll-revealed (in-view animated)
  content is always captured. v1 could capture the last cards of long phone
  pages still invisible, and then pass or fail by timing. Baselines record
  `capture.json`, and a v1 baseline is refused with a clear message: retake
  it on the P0 state.

# Upgrade Notes — run-gates: one definition of done, three enforced passes

**What's new**
- **`frontend-kit/acceptance/run-gates.mjs`** is the definition of done. It
  runs every gate against the production build:
  - kit-verbatim, check-inline, check-sections;
  - production-build (the served build id must match `.next/BUILD_ID`);
  - visual, acceptance, tracking-edge, verify-tracking, site-audit;
  - report.

  It maps every result to R1–R33 through `rules-map.json`, and enforces P8's
  three passes:
  - pass 2 needs a green pass 1 on identical files and a fresh build;
  - pass 3 needs a green pass 2 on identical files plus `CMS_REPORT.md`.
    The report must tick every rule with evidence, quote the pass-2
    fingerprint, confirm the §11 sweep, and list Defaults taken and Needs
    from the owner.

  It prints `ALL GATES GREEN — 3 of 3 passes`.
- **The "(review)" rules now have gates:**
  - R1 kit-verbatim: CORE files and gate scripts byte-identical; only the
    `cms.css` theme block may differ;
  - R9 `visual.mjs`: P0 baseline vs every later pass, 390/1280px,
    pixelmatch ≤0.5%;
  - R11 check-inline: every rendered image field has an `<E.Image>`;
  - R12 the report gate.
- **The spec** opens with a "READ THIS FIRST" block (five non-negotiables)
  and ends with a FINAL CHECK. The done-line appears at the top, in P8, §12,
  §13 and the FINAL CHECK. P0 now takes the visual baseline, and §13 gives
  the exact `CMS_REPORT.md` format. AGENTS.md, README and MANIFEST say the
  same.
- **`IntegrationSpecTests`** fails if:
  - a rule lacks `rules-map.json` evidence;
  - a mapped gate isn't run by run-gates;
  - a rule is proven by "review" only;
  - the done-line is missing from the first screen, §12 or the closing
    FINAL CHECK.

**Fixes found while running it**
- The tracking checker's test bookings hit the 5-a-minute form limit.
  Submissions with a valid, signed verification token now skip it; forged
  or expired tokens don't.
- The build id is read from the RSC payload, so revalidating (non-static)
  pages work too.
- `cms.css`: only the theme block may differ from the kit.

---

# Upgrade Notes — tracking edge-case pass

New gates: `api/tests_tracking_edge.py` (100 backend edge cases) and
`frontend-kit/acceptance/tracking-edge.mjs` (67 browser checks across every
tracking, consent and contacts use case). Bugs they found, all fixed:

**Correctness**
- A page that merely shows the enquiry form (About, FAQ, legal…) was typed
  "contact" and became a booking-click target. Specific page types now win;
  CTA targets are the pages that *are* the contact/booking page. The scanner
  follows the same rule.
- An unknown trigger condition (e.g. a typo'd `optoin`) was silently
  dropped, broadening a per-service conversion to every lead. It's now an
  error.

**Contacts**
- Erasing one person blocked everyone sharing their phone number for 30
  days. Tombstones now identify by email (phone only when there's no email).
- Group rules with "before/after <date>" crashed (naive vs aware dates).

**Capture**
- Reading with the mouse/wheel (no clicks) stopped the engaged-reading clock.
  `pointermove` and `wheel` now count as activity.
- The cookie banner could miss its first-load setup when tracking rendered
  later (Suspense). The banner configures consent itself, and late
  configuration notifies listeners.

**Endpoints**
- The headless runner endpoint shared the visitor throttle; it now uses
  `verify`.
- The panel's check frames were `visibility:hidden`, so section views never
  fired. They now render invisibly.
- **Panel race:** "Pick on page" added a conversion, then the panel's plan load
  overwrote it. Unsaved edits are now tracked synchronously, and a load never
  replaces them.

---

# Upgrade Notes — business-aware tracking, consent and contacts (R31–R33)

Implements TRACKING_IMPLEMENTATION_PLAN.md. New rules **R31** (tracking plan
from the business, automatic events, checks), **R32** (consent first) and
**R33** (privacy-safe contacts), each in its five places.

**Backend**
- Models and migrations `0011_tracking` and `0012_tracking_jobs`:
  - tracking: `TrackingScan`, `TrackingConnection`, `TrackingSyncItem`,
    `EventOutbox`, `TrackingDaily`, `VerificationRun` + `VerificationResult`,
    `TrackingAlert`, `TrackingJob`;
  - contacts and audit: `Contact`, `ContactEvent`, `ContactGroup`,
    `ErasureTombstone`, `ConsentLog`, `AdminAuditLog`;
  - `FormSubmission` gains `event_id`, `profile`, `consent`, `is_test`,
    location and `contact`.
- Modules:
  - `tracking_vocab` (event vocabulary + PII scrubber, served to the kit);
  - `site_facts` (DB + rendered-site scan);
  - `tracking_library` (base set, business packs, page-type rules, stage
    detectors);
  - `tracking_plan` (validation incl. dangling triggers and caps, runtime
    config, lead matching, values, diff, test compilation);
  - `tracking_leads`, `tracking_dispatch` + `tracking_adapters/` (Meta CAPI,
    GA4 MP, TikTok, LinkedIn, Google Ads, GTM; Google service-account JWT
    without client libraries);
  - `tracking_sync`, `tracking_verify`, `contacts`, `crypto`, `geo`.
- Endpoints: `tracking/*`, `ai/tracking-plan/*`, `events/`,
  `events/forget/` and `contacts/*` (spec §6.2). The public settings
  response no longer includes `analytics.plan` or `contacts`, and a settings
  save never overwrites them.
- `submitForm` envelope (`_cms`) popped before validation. Answers include
  `event_id`, matched `conversions`, `summary`, `intent`, `segment`. A
  same-email duplicate answers `duplicate: true`.
- Launch check: tracking plan missing / draft / stale / dangling, checks
  never run or failing, connections needing re-auth, missing
  `TRACKING_SECRET_KEY` (blocker), worker not running, quiet conversions.
- `consent_marketing` form field type: always optional, boolean.
- New dependency: `cryptography`. New settings: `TRACKING_SECRET_KEY`,
  `TRACKING_ALERT_EMAIL`/`WEBHOOK`, `TRACKING_INLINE_DELIVERY`,
  `TRUST_GEO_HEADERS`, `GEOIP_DB_PATH`, throttles `events`/`verify`. CORS
  allows `X-CMS-Verify`.
- Commands: `manage.py tracking_worker [--once]`,
  `manage.py tracking_rotate_key`.
- Tests: `api/tests_tracking.py` (64).

**Kit (CORE)**
- New `lib/consent.js`, `lib/intentProfile.js`, `lib/trackCapture.js` and
  `lib/siteScan.js`; `lib/track.js` rewritten.
- New `components/seo/{ConsentBanner,ConsentedTags,VerifyHarness}.jsx`.
- New admin screens: `app/admin/{tracking,contacts}` and
  `components/admin/{tracking,contacts}/*`. Site tools gains Tracking and
  Contacts tabs.
- `useCms`'s `{editButton}` renders a hidden block marker for visitors, and
  `E.Item` an item marker. CMS-page sections are wrapped in
  `[data-track-block]`.
- `<Analytics>` fetches `tracking/config/` itself. **Render it inside
  `<AdminProvider>`** (layout change in the spec).
- `AdminProvider` treats `?cms-verify` pages as a visitor.
- check-inline: every block renders `{editButton}`; forms that use
  `submitForm` have `data-cms-form`; no visitor storage outside the
  consent/profile modules; opt-in never pre-ticked.
- Acceptance:
  - `tracking:`, `consent:` and `contacts:` checks;
  - `verify-tracking.mjs` (headless checks) and a GitHub workflow template;
  - site-audit tracking/consent/contacts checks.

**Upgrading an existing site**
1. Sync the kit.
2. Move `<Analytics>` inside `<AdminProvider>`.
3. Make sure every block renders `{editButton}` first inside its root, and
   that every form has `data-cms-form`.
4. Give FAQ toggles `aria-expanded`.
5. Add `TRACKING_SECRET_KEY`, run migrations, start the worker.
6. In Site tools → Tracking: Scan → Build → Approve → Run checks.
7. Update the privacy page (LAUNCH_GUIDE.md §6).

---

# Upgrade Notes — launch guide, search verification, analytics warnings

- **New `LAUNCH_GUIDE.md`** (generic, owner-facing). It covers:
  - the domain and Site URL;
  - FormSubmit activation and alias;
  - Google Search Console (DNS or HTML tag, submit the sitemap);
  - Bing (import from Search Console);
  - GTM + GA4 setup for the kit's events (`page_view`, `generate_lead`,
    `contact_click`), with no double counting;
  - cookie consent.

  The P8 report and AGENTS point the owner to it. `IntegrationSpecTests`
  checks that it covers every launch warning.
- **Launch check:** new warnings:
  - `search-verification`: no Google or Bing code;
  - `analytics`: no tracking ID;
  - `consent`: tracking on, but the consent default is not chosen.
- **Settings API:** `verification` codes are validated. A pasted
  `<meta … content="…">` is reduced to its code (`normalize_site_settings`).
- **Settings page (kit):**
  - New "Search engine verification" card under Tracking. It has help for
    each engine, accepts the whole tag, and shows the sitemap URL to submit.
  - Generic defaults: `Organization`, `en_US`, no country, no theme colour.
  - More `organizationType` options.
- **site-audit (R25):** fails when a verification code set in Settings is
  missing from the home page `<head>`. Warns when none is set.
- **Acceptance:** `frontend-kit/acceptance/package.json`. Run
  `npm run setup` once in that folder to install playwright, axe-core and
  chromium, then use the npm scripts.
- **Spec:**
  - R25 now covers verification.
  - R22 mentions the warnings and the guide.
  - The `launch-check/` contract row lists the real fields (`label`, `fix`,
    `where`).

---

# Upgrade Notes — fresh-install test, keyword H1 check, touch check

- **New `frontend-kit/acceptance/fresh-install.mjs`.** It scaffolds a blank
  Next app, installs the kit verbatim, applies the MANIFEST ADAPT steps, adds
  the spec's layout and a §3 section, then runs `check-inline` and
  `next build` with the CMS unreachable. Run it after every kit change
  (AGENTS.md).
- **MANIFEST.** `DraftPreview` also imports `RelatedArticles`, and the
  "no legacy article components" adaptation is now spelled out.
- **site-audit (R29).** An H1 that shares no keyword with the page title
  fails. The brand phrase is ignored when comparing.
- **Acceptance.**
  - New check: tapping a block on a touch device shows its tools.
  - Scrolling is instant, so smooth-scroll sites can't skew the checks.
  - Keyword leftovers from killed runs are ignored when recording originals.
- The "new page" form's placeholders are generic.

---

# Upgrade Notes — R20 tightened: readable and nothing off-screen

- site-audit now also loads every page at `RESPONSIVE_WIDTHS` (default
  390,1024), after letting in-view animations finish. It fails visible text
  under 11px and text pushed past the screen edge.
- R20 now covers 1024px (laptops), and requires the following: no text under
  11px; fixed or absolute cards that scale (`clamp()`, `%`) and stay inside
  their container; decorative images never on top of copy.

---

# Upgrade Notes — R30: edit mode never changes, hides or crowds the page

- **New `components/cms/floating.jsx` (CORE).** One admin layer at the end of
  `<body>`. It cancels any zoom or scale the site applies to the page, sits
  above every site element and lets clicks through.
  - Every edit tool is now a floating tool there: block pill and Hide, item
    tools, "+ Add", 🔗, "Replace image", section toolbar/label/notices.
  - In the page each tool leaves only a hidden zero-size anchor, so turning
    editing on moves nothing.
  - Tools appear for the hovered, focused or tapped target, stay on screen,
    below the fixed header, clear of the admin bar and outside small targets,
    and re-attach if their target re-mounts.
- **Admin bar.** Always one line: actions that don't fit move into "More" and
  are never dropped. Menus render in the layer, clamped to the screen. The bar
  and drawers are unaffected by site zoom.
- **`check-inline`.** Every list in a block's defaults (and one level of
  nested lists) needs `E.Item` + `E.Add`, or a `cms-fixed-list: reason`
  comment.
- **Acceptance.**
  - New checks: no edit chrome in the layout; the header doesn't move when
    editing toggles; tools hidden until hovered; block tools never covered;
    bar one line at desktop, phone and 1920px; "More" fully on screen.
  - Hide steps hover first; menu items are found in the layer.
  - Cleanup restores every section on the dynamic page.
- Section toolbars carry `data-cms-section-tools="<id>"`.
- **Upgrading a site:** re-sync the kit. A site-specific carousel or overlay
  link must let the visible card take clicks while editing (see R30).

---

# Upgrade Notes — rules R26–R29: truthful claims, contact policy, services, structure

- **R26 Every claim is true.**
  - The launch check warns "Confirm these claims are true". It covers
    client counts, ratings, percentages, years of experience, "trusted by",
    "fixed fees" and credential words (certified, accredited, chartered) in
    published content,
    plus any visible testimonials.
  - site-audit flags the same in every rendered page (code defaults
    included). With `LAUNCH=1` these fail until `CLAIMS_CONFIRMED=1`.
  - The AI prompts' no-invention rule names these claim types explicitly.
- **R27 Brand and contact from one place.**
  - `check:inline` fails hard-coded `tel:`/`mailto:` links.
  - site-audit fails phones or emails that aren't in
    `SiteSettings.contact`, and fails if the form-notification address
    appears on a page.
- **R28 Services are real and complete.** site-audit fails a published
  content-collection entry that isn't linked from its index page, or that
  has fewer than `ENTRY_MIN_WORDS` (600) words.
- **R29 One primary action and keyword-led structure.** site-audit fails:
  - a first visible heading that isn't the H1
  - h1–h3 inside `<footer>`
  - a contact page with fewer than 120 words besides the form
- Organization JSON-LD resolves a site-relative `organization.logo` against `seoDefaults.siteUrl` (search engines need an absolute URL).
- acceptance: the hide-block probe ignores paths/URLs (a shared logo path is in header and footer).

---

# Upgrade Notes — richer service pages, automatic Service/FAQ schema

- Section adapters (pull with `sync_kit.py`):
  - `hero` gains an optional `eyebrow`, a second button
    (`secondary_text`/`secondary_href`) and an "at a glance" card
    (`highlights_title` + `highlights: [{label, value}]`).
  - `rich_text` puts the heading beside the text on large screens and takes an
    `eyebrow`.
  - `cta` gains a second button.
  - `features` lays out 3 or 6 items in rows of three.
  - Paragraph text renders lines starting with `- ` as a ticked list (still
    plain text; an intro line can share the paragraph).
- `SECTION_SCHEMA` lists the new optional fields, and adds an
  `optional_list` rule.
- `seo/resolve` adds FAQPage (from published `faq` sections) and Service (on
  `page_type: "service"` pages) automatically. Explicit PageSEO config still
  wins. Section edits now refresh the resolver cache.
- Fixed: deleting a page whose sections have image slots crashed in the
  revalidation signal.
- Acceptance and site-audit fill every field type a form can have
  (selects, checkbox/radio groups, date/time pickers that start as text).
  The focus check compares raw text, so CSS uppercase can't break it.

---

# Upgrade Notes — audits at every level

- Every phase P0–P8 ends with an **Exit check**. The next phase starts only
  when it passes.
- P8 verifies in three passes:
  1. fix until all five gates are green in one run (rerun all five after
     every fix);
  2. a clean re-verification with no code changes (rebuild, reseed, all
     gates); the reported output comes from this pass;
  3. a rule-by-rule audit against §13 with evidence, plus a sweep of §11.
- Four "review by hand" rules are now automatic in `check-inline.mjs`:
  - R4: no auth token in browser storage
  - R5: no AI prompt wording in the frontend
  - R10: no `dangerouslySetInnerHTML` outside `JsonLd`
  - R19: no secret or `X-CMS-Frontend` in browser code or a `NEXT_PUBLIC_`
    variable
- `IntegrationSpecTests` fails if any Exit check or pass is removed.

---

# Upgrade Notes — spec v3: every rule stated five times

- `FRONTEND_INTEGRATION_PROMPT.md` is restructured. "How to use this file"
  comes first, with a table of the five gates. Then come §0.1 (a rule index
  with each rule's gate and phase) and §0.2 (a card per rule with Must /
  Never / Proven by). Every §2 phase lists the rules it builds, §11 has one
  anti-pattern per rule, and §13 has one checklist line per rule, each
  ending in its gate.
- Lessons from real integrations are now explicit in the cards: the
  fixed-header offset for the first section's tools, h1 twins, contact
  details from one source, GTM double counting, FormSubmit activation, and
  never inventing business details.
- R1 now names exactly what may change: the MANIFEST ADAPT files, the
  `cms.css` theme block and the adapter classes. It used to say
  "4 ADAPT files"; there are 5.
- §12 fixes the report's shape: gate outputs, the ticked checklist, the
  defaults taken, and what the owner still needs to provide.
- `IntegrationSpecTests` enforces the structure: every copy of every rule,
  phase/index agreement, and current `R1–Rn` ranges in AGENTS, the READMEs
  and MANIFEST.

---

# Upgrade Notes — hide anything, FormSubmit emails, tracking from Site tools

**Hide blocks, list items and sections (R23)**
- A "Hide" chip sits beside every block's "All fields" pill; object list items
  get a hide button in their floating tools; CMS-page sections get "Hide" in
  their hover toolbar.
- Hiding stores `_hidden: true` as a draft and goes live on Publish. Admins see
  hidden things dimmed with "Hidden · Show".
- `useCms` returns `hidden` and strips hidden items for visitors
  (`lib/visibility.js`). **Upgrading a site:** add
  `if (hidden) return null;` to every component that calls `useCms`
  (`check-inline.mjs` now fails without it). Blocks that must always render
  pass `{ hideable: false }`.
- Launch check placeholder scan skips hidden content.

**Form emails via FormSubmit.co (R24)**
- New `SiteSettings.forms` (`notifyEmail`, `subjectPrefix`), edited in the
  first card of Site tools → Settings, with a "Send a test email" button
  (FormSubmit sends an activation link on first use; then you can use the
  alias it gives you).
- `lib/forms.js#submitForm` is the only submit path: stores in the inbox,
  emails real leads, tracks `generate_lead`. **Upgrading a site:** replace
  every form's fetch with `submitForm(name, payload, { honeypotField })`.
- Launch check: a lead address in Settings clears the email blockers; SMTP is
  only required when relying on `FORM_NOTIFICATION_EMAIL`. A plain address
  (not the alias) is a warning.

**Tracking from Site tools (R25)**
- Settings → Tracking & analytics: GTM, GA4, Google Ads (+ lead label), Meta
  Pixel, TikTok, LinkedIn (+ lead conversion), Clarity, Hotjar — validated
  server-side — plus data layer variables, consent-mode default, event
  toggles, "Don't track signed-in admins" and custom code.
- `lib/track.js#track` is the only event API; `page_view`, `generate_lead` and
  `contact_click` fire automatically (`components/seo/AnalyticsEvents.jsx`).
- `check-inline.mjs` fails direct `gtag`/`fbq`/`dataLayer.push` calls and raw
  form submits outside the kit helpers.

**Docs:** spec rules R23–R25 in §0, recipes, §4, §5.4, §6, §11 and §13;
AGENTS.md; the spec test now also fails stale rule ranges in AGENTS/README.

---

# Upgrade Notes — site audit and launch readiness

**SEO fixes**
- Titles never repeat the brand, and the brand is dropped when it would push a
  title past 60 characters (`apply_title_template`).
- The og-image check counts the site default.
- A deleted page's SEO record and sections are removed with it.

**Launch readiness**
- New `GET launch-check/`, shown as a dashboard card. Its blockers:
  - placeholder text
  - a localhost site URL
  - indexing off
  - lead forms that notify nobody, or email that isn't really sent
- Its warnings: debug mode, the webhook off, no default social image, weak
  page SEO.

**Other changes**
- Form submissions can now be deleted (`DELETE forms/<name>/submissions/<id>/`).
- New `frontend-kit/acceptance/site-audit.mjs`: per-page SEO, links,
  contact-detail consistency, placeholders and forms end to end; it fails the
  build gate with `LAUNCH=1`.
- Spec rules R21 (site audit) and R22 (launch blockers).
- The seed fills missing keys at any depth: default og image, article
  descriptions.

---

# Upgrade Notes — focus-safe editing, rate limits that fit editors

**Typing never loses focus**
- Lists keyed by their own text (`key={item.title}`) re-created the field on
  every keystroke. All of them are now index-keyed.
- `check-inline.mjs` fails on any text-derived key.
- The inline editor restores focus and the caret if an element is ever
  re-created anyway.
- The acceptance test types into list fields across an autosave and asserts
  the element is never replaced.

**List-item tools** (↑ ↓ ⧉ ✕) now float above the hovered item (portal), so
they never cover its text and can't be clipped.

**Rate limits** (`api/throttles.py`)
- Staff are exempt from the general limits, so fast inline editing no longer
  hits 429s.
- The site's server sends `X-CMS-Frontend: <REVALIDATE_SECRET>` (`lib/cms.js`,
  `middleware.js`), so page renders and redirects aren't limited as one
  anonymous visitor.
- Login and form-spam limits are unchanged.

**Moving forward**
- Re-sync the kit (now includes `middleware.js`).
- Make sure `REVALIDATE_SECRET` is set in the frontend's server env.
- Run `check:inline` and fix any reported keys.

---

# Upgrade Notes — Prometheus parity, collections, theming

A second pass against the Prometheus editor.

**SEO panel**
- Opens on **✦ Ask AI**, with the audit prompt already built.
- A score bar shows on every tab.
- 18 checks, each with a fix and a jump to its field (single list:
  `prompts.seo_rule_checks` ↔ `lib/seoChecks.js`).
- Per-tab issue counts and Auto-fill for empty fields.

**Whole-page AI assist**
- Builds its prompt on open.
- The KEYWORD COVERAGE card shows a %, a sentence and a ✓ chip per section,
  and stays live after Apply.
- OTHER SEO RULES lists 6 rules with ✓/✕.
- Covers CMS-page sections too.

**Prompts**
- Every prompt ends with a FINAL CHECK that repeats its hard rules (enforced
  by tests).

**Collections replace the on-site page builder**
- New `SiteSettings.collections`: pages that share one template and are
  listed on an index page.
- "＋ New <item>" appears only there, as a blank draft from the template
  (copying a sibling's fields and list lengths) or written with AI using a
  strict template prompt with a sibling as style reference.
- Entry settings: publish, title, URL (live renames add a 301), fields, an
  AI rewrite as drafts, and delete.
- One-off pages can no longer be restructured from the site. The full
  builder stays in Dashboard → Pages.

**Edit tools never cover the page**
- Block pills, item tools, link and add buttons, and image chips appear on
  hover only.
- The admin bar can be minimised.

**Theming**
- The admin UI reads five `--cms-*` CSS variables (`app/cms.css`).

## Inline editing everywhere (R2 made enforceable)

- **Why this changed:** R2 said "inline first", but nothing measured it. A site could pass every gate
  while most of its pages were popup-only ("All fields" panels for props-driven sections), had blank or
  dead regions, and images that could not be replaced on the spot. Logic Gate was exactly that: a sample of
  16% of visible text editable in place across 18 pages.
- **`components/cms/Binder.jsx` (installed by `useCms`, no per-component work):** for admins with editing
  on, every string a block shows that equals a text value in the block's data gets the E.Text outline and
  is edited in place (click, type, Enter) in an overlay drawn over the text; every image that is one of the
  block's image values gets "Replace image"; every list of images (carousel, 3D stack, gallery) gets a
  strip below it with ‹ › reorder, ✕ remove and "+ Add image" (multi-file). Page layout never changes (R30).
- **`withCmsProps` is now a kit file** and is no longer a popup shortcut: the binder edits its props in place.
- **New gate `inline-coverage`** (acceptance/inline-coverage.mjs, ~75 s, parallel): signed in, editing on,
  every sitemap page; fails below `INLINE_MIN_TEXT` (85) % of text or `INLINE_MIN_IMAGES` (80) % of content
  images, and lists the biggest dead strings with their section and the images without a Replace tool.
  Wired into run-gates and rules-map (R2, R11). `data-cms-static` marks decoration that is not content.
- Content that lives in a code file (a constants/data file read straight into JSX) is still dead to the
  editor: move it into block/collection data with the original wording as defaults.

## Form emails: the visitor's confirmation, and replies

- **`api/auto_reply.py`:** a form definition with `autoReply: { enabled: true, replyTo, fromName, subject?, intro?, steps?, closing?, signoff? }`
  sends the visitor a formal, personal "we have received your request" email (HTML + plain text) after a real
  submission. It reads like a letter: greeting by first name, the topic and the way you will reach them are
  worked out from their answers (WhatsApp / phone / email), anything missing drops out of the sentence instead of
  leaving a blank, their answers are read back, "what happens next", and a sign-off with the Settings contact lines.
  `Reply-To` is the team inbox, so the visitor can answer directly. Never sent for tests, spam or duplicates; sent in
  the background so a slow mail server never slows the form; a failure never fails the submission.
- **The team's notification email** now has `Reply-To` = the visitor, so replying from the inbox writes to them.
- **Needs SMTP on the server** (`EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`,
  `FORM_NOTIFICATION_EMAIL`). With Resend: host `smtp.resend.com`, port 587, user `resend`, password = the API key,
  From on a verified domain. Keep keys in the server's env file, never in the repo.

## Faster gates (same rules, same evidence)

- **`visual.mjs` is now a code check (capture v4): no browser, no screenshots, seconds.**
  It fetches every sitemap page as a visitor gets it and compares, with the P0 baseline,
  the visible words in reading order, the headings, every link target and every image
  (file + alt). A failing page names the first words / links / images that changed.
  It proves R9 ("the defaults are the original copy, verbatim; nothing dropped or
  reworded") and catches things pixels miss (a category shown as `a-b` instead of `a b`,
  a changed email, a lost link). It does not look at colours, spacing or fonts — keep the
  original classes when converting (the converters do) and look at the site once by eye.
  The staff entry points (`/admin…`) and `data-visual-ignore` regions are left out;
  `<head>` metadata is R34's job. Pages that R5/R20/R27/R29/R34 *require* to change
  (a staff link, a guide block, one contact address, one H1) get their baseline retaken
  from the converted site — list them in the report. `VISUAL_ONLY=/a/,/b/` iterates.
  The old pixel/layout modes were removed (a full run took 23–120 minutes and flaked on
  animation).
- **`site-audit.mjs` visits pages in parallel** (`AUDIT_WORKERS`, default 4; the SEO
  pass and the 390/1024px responsive pass): 14 minutes → about 3.5. It dismisses a
  cookie banner before the form checks.
- **`tracking-edge.mjs` / `acceptance.mjs`:** links to the form page match `/path`,
  `/path/` and `/path?…`; clicks use visible links; the list-focus and hide-item steps
  skip shared blocks; the hide-item check waits for the visitor page to settle; the
  consent step waits for the banner after a config change.
- **`Analytics` tolerates `analytics: null`** in the settings (a fresh install or a
  failed fetch) instead of crashing the layout.
- Don't kill a gate run midway: acceptance edits real content (nav label, hero text,
  page keyword, analytics ids) and restores it at the end. A killed run leaves the test
  edits behind.

## Moving forward

```bash
git pull
./venv/bin/python manage.py test api        # 172 pass, no migrations
```

Frontend:
- re-sync `frontend-kit/src` (new: `CollectionPanel.jsx`, `lib/seoChecks.js`;
  removed: `PageBuilder.jsx`)
- set the `--cms-*` variables
- add `collections` to your seed and run it (it now fills any missing
  top-level settings block)
- re-run `acceptance.mjs`

New endpoints:
- `collections/…` (see `FRONTEND_INTEGRATION_PROMPT.md` §6.2)
- `starters` in `ai/section-schema/`

---

# Upgrade Notes — inline editing + AI assist (`feat/inline-editing-ai-assist`)

This brings back what the Prometheus editor had and the first dynamic-cms
port lost:
- true click-and-type inline editing (no popups)
- draft → publish
- AI prompts written by the backend, with site context and SEO practice built in
- JSON/AI paste boxes that clean messy replies
- keyword coverage
- instant cache refresh

It also adds a frontend kit, a strict integration spec and an acceptance test,
so the next integration needs no extra instructions.

## Moving an existing clone forward

```bash
git pull
./venv/bin/pip install -r requirements.txt   # no new packages
./venv/bin/python manage.py migrate          # 0010: DynamicSection.draft_content (additive)
./venv/bin/python manage.py test api         # 161 pass
```

Then on the backend `.env`:
- `FRONTEND_REVALIDATE_URL=<site>/api/revalidate`
- `REVALIDATE_SECRET=<random>` (the same value in the frontend's env)
- the site origin in both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`
- in production: `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, and
  either the API on the same site as the frontend or `SESSION_COOKIE_SAMESITE=None`

## Breaking change for frontends

The browser now authenticates with a **session cookie + CSRF**
(`auth/login/` with `session: true`, `auth/csrf/`, `auth/session/`,
`auth/logout/`), not a token in `localStorage`. Token login still works for
scripts. Frontends built from the old prompt must install `frontend-kit/`
(see `FRONTEND_INTEGRATION_PROMPT.md` v2 and `frontend-kit/MANIFEST.md`).

## What changed

| Area | Change |
|---|---|
| Auth | Session + CSRF for the browser (`auth_views.py`; `CSRF_USE_SESSIONS`); login by email **or username**; real server-side logout; `SESSION_COOKIE_SAMESITE` override for cross-domain APIs. |
| Drafts | `DynamicSection.draft_content` (migration 0010); section `PATCH ?mode=draft`; `GET drafts/`, `POST drafts/publish/`, `POST drafts/discard/` (all or a scope), with revision snapshots on publish. Drafts are never served to visitors. |
| AI prompts | `prompts.py` is the single source of every prompt. It is built from `SiteSettings.data.ai` (`brandVoice`, `audience`, `location`, `pageKinds`, `extraRules`) plus shared SEO principles and exact JSON shapes. New endpoints: `ai/new-page-prompt/`, `ai/section-prompt/`, `ai/page-assist-prompt/` (whole page, with keyword audit), `ai/seo-prompt/` (with rule checks), `ai/keyword-prompt/`, `content|blog/<key>/build-prompt/` (create/edit, expand/override). `ai/dynamic-page-prompt/` is kept as an alias. |
| AI replies | `ai/normalize/` (`ai_normalize.py`) extracts JSON from prose and fences, unwraps markdown links (whole-value and inline) and `content` wrappers, refuses list shrinkage, and maps flat SEO keys to the nested shape. `content|blog/<key>/paste-to-edit/` applies a full-page reply to an existing page (`as_draft`). `paste-to-build` now seeds page SEO from the reply. |
| Sections | `content|blog/<key>/sections/add/` inserts one section at a position. |
| Keywords | `keywords.py` — coverage with stop words and contiguous phrase matching (mirrored in the kit's `lib/keywords.js`). |
| Cache | `revalidation.py`: post-commit signals send a debounced, HMAC-signed webhook with `cms:*` tags, and bump the resolver cache versions (SEO resolve and redirects stay fresh). |
| SEO | `seo/resolve/` (no path) resolves the home page (`seo/home/`). |
| Images | WebP optimisation on upload (`IMAGE_OPTIMIZE*`; the checksum stays on the original for dedupe); usage scanning across all content JSON (`image_usage.py`); `DELETE` returns 409 while in use (`?force=1`). |
| Sitemap | `sitemap.extraPaths` (static routes) and `sitemap.overrides`, validated in settings; `GET sitemap/report/` lists every URL and the reason for each exclusion. |
| Frontend kit | `frontend-kit/`: a Next.js App Router kit (inline primitives, floating admin bar, drafts, AI/JSON panels, SEO panel, page builder, site tools, `/admin`), `sync_kit.py`, `scripts/check-inline.mjs`, `scripts/check-sections.mjs`, `acceptance/acceptance.mjs`. |
| Docs | `FRONTEND_INTEGRATION_PROMPT.md` rewritten as a strict spec (R1–R12, phases, conversion recipe, contract). `AGENTS.md` + `CLAUDE.md` for coding agents. |

---

# Upgrade Notes — CMS + SEO upgrade (`cms-upgrade` branch)

Brings dynamic-cms to parity with (and past) the logic-gate-portfolio
reference: revisioned CMS content, a full SEO engine, server-side JSON-LD,
a generalised Dynamic Page / Section system, richer forms, images, and
redirects. Everything is additive — the original 38 tests and the existing
frontend contract still pass unchanged (now 114 tests).

## Moving an existing clone forward

```bash
git pull                       # or merge the cms-upgrade branch
pip install -r requirements.txt # no new packages; Python 3.12 recommended
python manage.py migrate        # applies 0002–0009, all additive & forward-only
python manage.py test api       # 110 pass
python manage.py check --deploy  # clean once prod env vars are set
```

No data reset. No applied migration was edited. Migration 0003 seeds 22
builtin `ComponentSchema` rows (reversible).

### New env vars (all optional, safe defaults)

`THROTTLE_RATE_LOGIN`, `THROTTLE_RATE_RESOLVE`, `SECURE_PROXY_SSL_HEADER`,
`MAX_IMAGE_BYTES`, `MAX_IMAGE_DIMENSION`, `ALLOW_SVG_UPLOAD`,
`SITEMAP_SOURCES`. See `.env.example`.

## What changed, by area

| Area | Change | Back-compat |
|---|---|---|
| Settings | `ScopedRateThrottle` added to defaults; `login`/`resolve` scopes; always-on `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy`; `URL_FORMAT_OVERRIDE=None` | login now uses `login` scope not `form_submit` |
| `ComponentData` | `+draft_data, status, schema_key, updated_by`; `ComponentRevision`, `ComponentSchema` | plain PATCH/GET byte-identical; `?mode=draft` opt-in |
| Endpoints | `home/schemas/`, `home/<name>/history/`, `publish/`, `revert/` | new |
| `SiteSettings` | canonical shape + PATCH validation; `settings/site/schema/organization/` | blob still free-form + deep-merged; only malformed canonical keys rejected |
| `PageSEO` | `SEOChangeHistory`; `seo/<path>/history/`, `revert/`; **`seo/resolve/<path>/`**; route-ordering fix (specific routes before greedy `<path:path>`) | existing GET/PATCH unchanged |
| SEO audit | `seo_analyzer.py`, `SEOAuditResult`, `seo/analyze/<path>/` + roll-up | new |
| Structured data | `schema_builders.py`, `assemble()`, `validate_schema()`, `seo/validate-schema/` | new |
| Sitemaps | `/robots.txt`, `/sitemap*.xml`, `SITEMAP_SOURCES` registry (project urls) | new |
| Dynamic pages | `ContentPage`, `DynamicSection` (generic FK), `SectionMedia`; `dynamic_pages.py`; `content/paste-to-build/`, `ai/section-schema/`, `ai/dynamic-page-prompt/`, `ai/copy-structure-prompt/`, section CRUD/reorder/media on `content/<path>/` **and** `blog/<slug>/`; publish guard | `BlogPost` kept intact; `+body_mode` (default `legacy`), slug now auto-generates when blank |
| Images | `UploadedImage +alt_text/title/caption/description/credit/license, width/height/file_size/mime_type/format, checksum, focal_x/y, usage`; dedupe; filters; `images/<id>/usage/`; magic-byte + SVG-gate validation | serializer adds `image_url` (absolute) + `duplicate`; existing fields unchanged |
| Forms | server-side validation from `home/form-<name>/`; 18 field types; `FormSubmission +is_spam/ip_hash/user_agent/referer`; `submissions/export/`, `submissions/<id>/` PATCH; configurable honeypot; 60s same-email dedupe; per-form notify override | forms with no definition behave as before (honeypot + persist + notify) |
| Redirects | `+status_code/is_active/hit_count/last_hit_at/notes/created_by/created_at`; `redirects/resolve/`, `redirects/io/`, `?broken=1` | `permanent` still honoured; `status_code` overrides it |

## Master checklist — status

**Backend — CMS:** [x] ComponentData upsert/deep-merge/race guard intact & tested ·
[x] ComponentRevision + history + revert · [x] ComponentSchema + 22 builtins + `home/schemas/` ·
[x] draft/publish + updated_by, back-compat verified · [x] optional schema validation (field-map 400, atomic)

**Backend — SiteSettings:** [x] canonical shape documented + validated · [x] locations / opening hours / geo ·
[x] analytics (GTM/GA4/Pixel/Clarity/Hotjar/LinkedIn) + custom head/body · [x] verification tags ·
[x] `settings/site/schema/organization/` · [x] injected-script fields admin-write, tested

**Backend — SEO engine:** [x] PageSEO canonical shape · [x] SEOChangeHistory + history + revert ·
[x] greedy-route ordering fixed + regression test · [x] `seo/resolve/<path>/` + precedence documented ·
[x] `seo_analyzer.py` technical/content/metadata/schema checks · [x] SEOAuditResult + `seo/analyze/` + roll-up ·
[x] robots.txt from settings · [x] sitemap.xml + index + content-source registry

**Backend — structured data:** [x] schema_builders (org/localbusiness, website+searchaction, breadcrumb,
article, faq, product, service, person, event/howto/video) · [x] `assemble()` + manual override ·
[x] `validate_schema()` + `seo/validate-schema/` · [x] `<` escaped on emit

**Backend — Dynamic Page / Sections:** [x] ContentPage (generic, page_type, body_mode, scheduled) ·
[x] DynamicSection (generic FK) + SectionMedia (slots, pending, required) · [x] SECTION_SCHEMA single source ·
[x] build_ai_prompt + `ai/dynamic-page-prompt/` + `ai/section-schema/` · [x] parse_and_validate (fences,
rejections, {section_index,message}, atomic) · [x] `content/paste-to-build/` · [x] section CRUD + reorder
(id-set validation) + media upload · [x] BlogPost kept intact + same subroutes · [x] publish guard ·
[x] video allowlist backend + prompt; plain-JSX rich text rule · [x] `ai/copy-structure-prompt/`

**Backend — images:** [x] alt/title/caption/description + credit/license · [x] width/height/size/mime/format
(Pillow-optional) · [x] checksum dedupe (returns existing + duplicate:true) · [x] usage refs + `images/<id>/usage/` ·
[x] SVG gated, magic-byte check, size cap · [x] `?category=&unused=1&missing_alt=1` · [x] absolute URLs

**Backend — forms:** [x] extended field types + per-field rules · [x] server-side validation ({errors:{field}} 400) ·
[x] honeypot + throttle + same-email dedupe · [~] file-upload fields — field *type* validated; the
recommended flow is upload via `POST images/` first then submit the returned URL as the field value
(same as the image contract), rather than multipart form posts · [x] submission metadata
(hashed IP, UA, referer, is_read, is_spam) · [x] per-form notify override; mail failure never fails submit ·
[x] submissions filters + CSV/JSON export + read/spam toggle

**Backend — redirects:** [x] status_code + is_active + hit_count + last_hit_at · [x] loop/self rejection intact ·
[x] `redirects/resolve/?path=` (cached) + hit tracking · [x] import/export CSV; `?broken=1`

**Backend — security & infra:** [x] explicit permission_classes on every view + URLconf iteration test ·
[x] DEFAULT_PERMISSION_CLASSES never AllowAny · [x] throttling active + scope-missing regression test ·
[x] pagination on all lists · [x] CORS/CSRF explicit; SECURE_* production-correct, env-gated ·
[x] upload validation (ext + magic bytes + size + SVG gate) · [x] no secrets in repo; .gitignore complete;
.env.example regenerated · [x] check --deploy clean; SECURITY_AUDIT.md

**Backend — quality:** [x] test count 110 (up from 38); suite green · [x] makemigrations --check clean;
one additive migration per phase · [x] existing 38 tests + frontend contract still pass ·
[x] README.md + api/README.md updated · [x] UPGRADE_NOTES.md

**FRONTEND_INTEGRATION_PROMPT.md:** [x] self-contained · [x] behaviour selector · [x] 10 autonomous phases ·
[x] input router (layout / page / component / form / blog) · [x] Paste to Build + Copy Structure ·
[x] Dynamic Page Builder panel wiring · [x] seo/resolve precedence hard rule · [x] SECTION_REGISTRY sync ·
[x] exhaustive SEO reference + per-page checklist · [x] Token-not-Bearer + isAdmin-in-useEffect ·
[x] no dangerouslySetInnerHTML rule + video allowlist · [x] preserve-design rule · [x] prompt template ·
[x] checklist embedded

## The one architectural invariant — unchanged

`home/<name>/`, `settings/site/`, `seo/<path>/` are still name/path-keyed and
upsert-safe: GET on an unknown key → `200 {}`, first PATCH creates, PATCH
deep-merges objects and replaces arrays. `blog/`, `redirects/`, `images/`,
`content/pages/`, sections, and submissions use normal id/slug REST. Every new
endpoint's shape is documented in `FRONTEND_INTEGRATION_PROMPT.md` §13.6.


## Site settings: setup %, one-go AI fill, tabs, one-click events
- **Setup card** (top of Site settings): a percent of the essentials every site should have (`api/settings_setup.py` `FIELDS`: business name/description/logo/contact, live URL, default title/description/share image, locale, schema type, Search Console, enquiry email, brand voice/audience/location, GTM or GA4 id, approved tracking plan). Optional things (extra pixels, custom code, social handles, opening hours) are never counted or nagged. Adding an always-needed setting = one entry in `FIELDS`.
- **Fill with AI**: `POST ai/settings-prompt/ {notes?}` builds ONE prompt with everything the site knows, the missing fields and, for each, the question to ask; the AI is told to ask the owner (numbered, ≤8) instead of guessing, then reply with one JSON block. `POST settings/setup/ {reply}` applies it: only assistant-fillable keys, each validated (email, https URL, tracking-ID shapes, length), owner-only items (logo, share image, verification) never written.
- **Tabs**: Your business · Search & sharing · Enquiries · Tracking · Advanced (the old single page rendered every stored key, including collections).
- **Tracking → "Set up & fire all events"** (`/admin/tracking/?run=all`): syncs every conversion to the connected tools, then runs every check once so each tool receives its events.


## Cascading collections (countries, services, …)
Index page + children = a collection, not a code array (R13 "Must (cascade)"). Adding one is "＋ New …" on the index: fill the facts (or paste the AI reply that fills them all), publish, and the page, map pin, index card, sitemap entry, schema and neighbour links follow. Verified on Logic Gate's `markets` collection: a published "Japan" entry went 404 → 200, appeared on the index, the sitemap and the map within seconds, without a rebuild.

## Send test events to GTM
`fireTestEvents()` (lib/track.js) fires every event and every approved conversion once into the data layer (and GA4 when loaded directly), flagged `cms_test`/`debug_mode`/internal traffic: no ad pixels, no Google Ads conversions, no server beacon, no visitor profile. Buttons: Settings → Tracking and Tracking → Tools ("Send test events to GTM": opens the site with `?cms-fire-events=1`, or fires in place from the tracking drawer). Works for signed-in admins even with "Don't track admins" on.
