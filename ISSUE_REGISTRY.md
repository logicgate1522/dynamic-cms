# Issue registry

Defects that were found once and must not come back. One entry each; the test is what keeps it closed.
Read this before auditing a project that uses the framework.

| ID | Problem | Root cause | Affected | Fix (framework) | Kept closed by | Status |
|---|---|---|---|---|---|---|
| CMS-001 | The first change to a block made by a seed or migration lost the original text for good | Revisions were saved after a change, so text that never came through the CMS had none | Every project with seeded content | The live text is saved as revision "original" before any overwrite (`ComponentDataView.keep_original`) | `OriginalContentIsKeptTests` | Verified |
| CMS-002 | The kit could not be installed on a Next 16 site that has its own `proxy.js`, so `run-gates` could never pass | Next allows one request hook; the kit shipped its redirects as that file | Next 16 projects with own request rules | Redirects moved to `lib/cms-middleware.js`; `proxy.js` is ADAPT (F14) | `kit-verbatim` gate; `fresh-install.mjs` builds on Next 16 | Verified in a blank site; a full `run-gates` on a real site is still to be run |
| CMS-003 | App links were stored on the visitor's device without consent (against R32) | A cache in `sessionStorage` | Projects that use app links | Kept in memory | `check:inline` inside `fresh-install.mjs` | Verified |
| CMS-004 | The blank-site test could not run on Next 16 | Turbopack refuses linked dependencies outside the project | The framework's own check | The test site is made next to `node_modules` | `fresh-install.mjs` | Verified |
| CMS-005 | The test suite took minutes and all processor cores | Production password hashing in every test | Every project | Fast hasher for tests only (`api/resource_profiles.py`) | `tests_resources.py` | Verified |
| CMS-006 | After approval, fields the person never saw were cleared (an offer lost its limits and dates) | The approval stored left-out fields as `null` | Any `SENSITIVE` tool with optional fields; found before release | Only fields that were sent are stored (`gateway._ask`) | `test_a_field_left_out_is_not_stored_as_cleared` | Verified |
| CMS-007 | An action that had become impossible was reported as wrong input, and the approval as "failed" | The second preview's refusal was not read as "the data changed" | Any `SENSITIVE` tool | It is void (`stale`) and says why | `test_an_action_that_became_impossible_is_void_not_an_input_error` | Verified |
| CMS-008 | The coverage table called a page covered when the AI could only read it | It matched views, not whether they accept changes | Every project | Such a route is undecided until `partly` explains it (`coverage.changes_data`) | `test_a_route_that_accepts_changes_is_not_covered_by_a_tool_that_only_reads` | Verified |
| CMS-009 | The framework's tests failed in a project with another CMS address or a separate staff cookie | Fixed addresses and cookie in the test helpers | Projects like that | `cms_url()`, `browse_as()`, `staff_cookies=` | The same tests pass in both projects | Verified |
| CMS-010 | Between the last check and the run of an approved action, someone else's edit could be overwritten | The trial run's rollback released the row locks (PostgreSQL) | Tools that preview by trying; found in review before release | Lock first, then try (rule in `MCP_GUIDE.md`) | `test_a_sale_during_a_price_change…`, `test_an_edit_cannot_slip_in…` in the first project that uses it (PostgreSQL) | Verified |

**Adding an entry:** fix the cause here, not only in the project where it showed; write the test first and see it fail; then
one line above. If the defect is a class of mistakes, add or sharpen a rule in `FRONTEND_INTEGRATION_PROMPT.md` too.
