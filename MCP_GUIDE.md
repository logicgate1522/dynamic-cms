# AI access (MCP): run the site from Claude or ChatGPT

Staff connect Claude or ChatGPT with their own account and work in a chat: read and change content, SEO, images and
forms, and use the project's own functions. The website stays in charge.

```
Claude / ChatGPT ──HTTPS──▶ mcp_server (FastMCP) ──private network──▶ Django (mcp_access) ──▶ the existing views
                              no database, no rules                    who, what, how often, approval, log
```

- **You can never do more in the chat than on the website.** Every tool runs the website's own view as the signed-in person.
- **Content changes are drafts** until published. **Sensitive actions** (refunds, prices, deletions, settings…) wait until a
  person approves exactly that action on a page of the website. An AI cannot approve.
- **Off switch:** `/mcp-admin/`, or `manage.py mcp off`. The website keeps working.
- **Open tools:** `/mcp-admin/tools/` (superuser). On a live site choose "stays closed until I tick it here", or run `manage.py mcp lock` once: then a release cannot open a tool by itself. It holds for the list, every call, approvals and every step of a long job.

---

## Connect (for staff)

Address: shown on `/mcp-admin/`, for example `https://mcp.example.com/mcp`.

**Claude** (web, Desktop, mobile)
1. Settings → Connectors → Add → Custom → Web. On Team and Enterprise an Owner does this once under *Organization settings → Connectors*.
2. Paste the address and continue. Sign-in method: OAuth, with *Claude's OAuth client (CIMD)*. No client ID or secret.
3. Click Connect, sign in with your **staff** account, untick what the assistant should not do, Connect.

**Claude Code:** `claude mcp add --transport http mysite https://mcp.example.com/mcp`, then `/mcp` → Authenticate.

**ChatGPT** (web). OpenAI lists custom servers with write actions for Business, Enterprise and Edu workspaces; an admin or owner adds them.
1. Plugins → + → Add custom MCP server. Enter the name and the address; authentication: OAuth.
2. Accept the notice, *Create as a plugin*, sign in with your staff account, Connect.
3. In a new chat type `@` and choose it.

Menus change. The sources: [Claude](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors),
[ChatGPT](https://help.openai.com/en/articles/12584461-developer-mode-apps-and-full-mcp-connectors-in-chatgpt-beta). Read on 27 December 2026.

**Try:** *"What can you do on my site?"* · *"Show me the home page hero and suggest a clearer heading. Save it as a draft."* ·
*"Publish it."* · *"Which pages have the weakest SEO?"* · *"Forward /old-page to /new-page."* (gives you an approval link)

**From the website:** *Ask ChatGPT / Claude* in the admin bar, in every block's panel and wherever the project places
`<AskAssistantButton about={[{ type: "product", id: 12, label: "Desk lamp" }]} />` opens a new chat with a first message that says which
page, block or item you are on. It appears for the app you have connected. The message travels in a web address, so it holds ids and
what you typed, never content or personal data. It is copied too: if the chat opens empty, paste it. ChatGPT may send it at once;
that is safe, because the message asks the assistant to look first and change nothing without a yes.

**Pictures:** *"Look at image 12 and describe it."* · *"Save this picture in the library."* A real ChatGPT read a product
picture and a page screenshot correctly (CMS-027). If it says that it sees no picture, let it
call the tool once more, then attach the photo to the chat yourself. ChatGPT can hand a picture from the chat to
`save_chat_image`. An app that cannot gives you an upload link (`create_image_upload_link`, up to 10 pictures, 30 minutes).

**If it does not work**

| You see | Do |
|---|---|
| "Staff only" | Sign in with an account that has staff rights. |
| A tool is missing | You unticked its permission, or the operator switched it off. Reconnect and tick it. |
| "The draft was changed by someone" | Ask the assistant to read it again. This protects a colleague's work. |
| "The address at which the chat app keeps this file is not on the server's list" | Use the upload link the assistant offers now. For next time: "A new file host" below. |
| "No block is called …" | That page was never opened in the editor. Open it once while signed in, or do step 6. |
| "The approval expired" | Ask for the action again. Approvals last 30 minutes. |
| It asks to sign in again | Normal after 30 days without use, or after *Disconnect all my assistants*. |

**A new file host.** Chat apps move their files without notice, and OpenAI publishes no list of hosts (looked for on 27 December 2026).
1. `manage.py mcp status` names each refused host, when, and which app sent it.
2. Is it the app's? Attach a picture yourself, ask for `save_chat_image`, and see the same host appear at that minute. A host that turned up in a call nobody made
   is a reason to look closer, not to add it: a tricked assistant could carry data out in an address.
3. Add the **exact** host to `MCP_FILE_HOSTS` (commas between; it adds to the built-in list) and recreate the Django container. Never a whole domain where anybody can rent
   space, such as `.blob.core.windows.net`, and no pattern of names: others can register a similar one. `manage.py check` refuses the known ones.

---

## Add it to a project

Everything below is Django. `mcp_access/` and `mcp_server/` are copied unchanged; what is specific to the project goes
into its own files. The CMS app (`api`) must be installed first, at any address (for example `/cms/api/`).

**1. Copy** `mcp_access/` next to the project's apps and `mcp_server/` to the repository root. Add to the requirements:
`django-oauth-toolkit==3.4.2`, `pydantic==2.14.4`.

**2. Settings**, at the very end of the settings module:

<!-- fresh-project: settings -->
```python
from mcp_access.conf import configure as configure_mcp

configure_mcp(
    globals(),
    project='Demo shop',
    # The project's own tools and permissions.
    capability_modules=['shop.mcp_tools'],
    extra_scopes={
        'products:read': 'See products and prices',
        'products:manage': 'Change prices (each change needs your approval)',
    },
)
```

Optional: `approver='path.to.function'` — `(user, approval) -> bool`, who may approve (default: the person who asked, or a
superuser); `login_check='path.to.function'` — `(user) -> str`, a reason to refuse a sign-in, or `''`;
`staff_cookies=('name',)` — for a project that keeps staff sessions in their own cookie, so the framework's tests can sign in.

**3. URLs**, at the site root, before the project's other routes:

<!-- fresh-project: urls -->
```python
path('', include('mcp_access.urls')),
```

If the project keeps staff sessions in their own cookie, `/oauth/` and `/mcp-admin/` must use that cookie.

**4. Tools for the project's own functions.** Call the views that exist; do not repeat their rules.

<!-- fresh-project: tools -->
```python
from mcp_access.registry import SENSITIVE, Args, capability
from mcp_access.results import Change, Outcome, Preview
from pydantic import Field

from . import views


@capability('list_products', scope='products:read', title='List products')
def list_products(ctx, args: Args):
    """All products with their current prices."""
    return ctx.call(views.products)


class NewPrice(Args):
    product_id: int = Field(ge=1)
    price: str = Field(pattern=r'^\d{1,6}\.\d{2}$', description='New price, e.g. 19.90')


def _preview(ctx, args):
    now = ctx.call(views.product, pk=args.product_id)
    return Preview(summary=f'Change the price of {now["name"]} to {args.price}.',
                   changes=[Change(field='price', before=now['price'], after=args.price)],
                   state=now)  # if any of this differs when it runs, the approval no longer counts


@capability('update_price', scope='products:manage', title='Change a price', risk=SENSITIVE, preview=_preview)
def update_price(ctx, args: NewPrice):
    """Change the price of one product."""
    after = ctx.call(views.product, method='POST', data={'price': args.price}, pk=args.product_id)
    return Outcome(data=after, resource=f'product:{args.product_id}')
```

| `risk` | Use it for | What happens |
|---|---|---|
| `READ` | Looking things up | Runs. Needs a `…:read` scope |
| `DRAFT` | Changes nobody outside sees yet | Runs |
| `WRITE` | Live changes that are easy to undo | Runs. Say how to undo it in `recovery` |
| `SENSITIVE` | Money, prices, deletions, messages to people, anything without history | A person approves the exact action first; it runs once |

- **Pictures:** return `Outcome(image=files.for_the_model(data))` to let the model see one. A tool that takes one from the chat uses a
  `files.ChatFile` field and `file_input='<field>'`. Keep that a `WRITE` into the library and let the sensitive tool take library ids: a
  chat file's address has expired by the time a person approves. In a preview, `Change(before={'pictures': [{'url', 'text'}]}, …)` shows
  the pictures themselves on the approval page. For pictures of a real thing add `compare={'question', 'now', 'new'}`: each new picture then stands large
  beside the present one, under your question.
- **AI-made product photos are not safe by themselves.** A real ChatGPT read a product photo correctly and then redrew the product's screen wrongly. The
  tools tell the assistant to edit the original file the user attaches, change only the surroundings, compare, list the differences and **ask** before
  saving (`files.new_photo`). That is guidance, and a person then compares before anything is shown; it is **not a technical guarantee**, and no text may
  say that the server checked the product.
- **The person overrules the assistant's eye.** A picture the person supplied or called approved is saved when they ask, with visible differences named in one
  sentence. Do not write "do not save it if it differs" into a tool: a real ChatGPT then refused a picture its owner had approved. The decision about
  what visitors see is made on the approval page.
- Must it not happen twice, and does it not need approval? Base the input on `OnceArgs`.
- Does the result hold text from customers? `untrusted=True`.
- **Find out what the view does with a field you leave out.** Many "save" views reset it. Then read the full row under a lock,
  change the named fields and send all of it back.
- **Preview by trying.** For a view that changes only the database: call it inside `transaction.atomic()`, read the result, then
  `transaction.set_rollback(True)`. The person sees exactly what will happen, and what the view refuses never reaches them. Never
  do this with a view that calls a payment provider or sends a message at once. When `ctx.locking` is true, lock the rows **before**
  the trial: undoing it also releases the locks it took, and someone could change the row before the real run.
- Put only what the decision depends on into `state`. A stock count in the state of a price change makes every sale cancel it.
- **Read what a view returns before exposing it.** Choose the fields (allow-list) where it holds bank or login data.
- Inside a `preview`, `ctx.locking` is true when the approved action runs: lock the rows you read (`select_for_update`).
- A `SENSITIVE` action runs in one database transaction. If it also calls an outside service (a payment provider), that call
  cannot be rolled back: use a view that is safe to repeat (its own idempotency key).

- **After a change to the live website, name the next look:** `**eyes.next_step(ctx, path, changes)` in the data (`mcp_access/eyes.py`). It is empty while the
  browser is not set up.
- **A picture is never the only answer.** `@capability(…, picture=True)` and the same facts as text: `files.facts(data)`. It then
  goes out as text + picture, without structured answer and output schema: proven in a real ChatGPT (CMS-027). With a structured answer beside it, ChatGPT gave only that.
- **Say what is possible now.** A tool that shows one thing (an order, a product) also returns
  `'actions': possible(ctx, Action(tool='cancel_order', arguments={…}, needs=['reason'], why_not=…), …)` from `mcp_access.actions`. The assistant
  then offers what works and explains what does not, instead of trying. `why_not` comes from the function the view itself refuses with: move the
  view's conditions into one function that returns the problem, and call it from the view, the preview and here. Never write the rule twice.
  Test it with `self.check_actions(actions, fill)`: it runs every action and fails when "possible" was refused or "closed" was accepted.

**5. Coverage.** `manage.py mcp coverage` compares the URL table with the tools. Give everything that stays without a tool a
reason in `mcp_project.json` (start from this repo's file). A route that accepts changes while its tools only read needs a line under
`partly` saying what stays with staff (mark views that only read with `@require_GET`). A test fails while something is undecided.

**6. Teach it the website's own words.** A block's first text is part of the design, so the server does not have it. The editor sends it
whenever staff open a page. To have all of it from the first minute, with the site running:
`CMS_USER=… CMS_PASSWORD=… node frontend-kit/acceptance/built-in-content.mjs`, then `manage.py builtin_content save builtin-content.json`.
Keep the file with the backend and run `manage.py builtin_content load builtin-content.json` on every release. Refresh it when the design changes.

**7. Migrate and test**

```bash
python manage.py migrate
python manage.py test mcp_access                  # plus the project's own tests: see mcp_access/tests/base.py
python3 -m venv mcp_server/.venv && mcp_server/.venv/bin/pip install -r mcp_server/requirements.txt
mcp_server/.venv/bin/python mcp_server/tests/e2e.py --django-python "$(which python)" --manage path/to/manage.py
python manage.py mcp apps                         # would ChatGPT and Claude be let in with what they publish today?
```

Learned on the first real connections, and true for every check you add:
- **Test as the real app, not only as a client of your own.** `mcp apps` uses the documents the apps publish. Before you say that connecting
  works, a person connects a real account once.
- **A check ends only the access it made itself** (`/oauth/revoke/`), never "disconnect me": that also cuts off the owner's own app.
- **An audit judges what visitors get,** defaults included, not what was typed in. An AI does everything an audit tells it to.
- **A text is searched as people see it,** also when the design stores it in pieces.

---

## Deploy

Before a release, run the project's **whole** test suite on the database that production uses. SQLite ignores row locks, so a lock that PostgreSQL refuses
stays green until a person presses Save on the live site (CMS-033).

Needs a web address with a certificate for the service (for example `mcp.example.com`), on port 443, reachable from the internet:
Claude and ChatGPT connect from their own servers.

1. Point the DNS name at the server; get the certificate.
2. Generate one secret. Put the same `MCP_SERVICE_TOKEN`, `MCP_PUBLIC_URL` and `MCP_ISSUER_URL` into Django's environment and into
   `mcp.env` (`mcp_server/deploy/mcp.env.example`). Never into the repository.
3. Compose: `mcp_server/deploy/docker-compose.mcp.yml`. Nginx: `mcp_server/deploy/nginx.conf.template`, **both parts**.
4. `migrate`, start the container, then set `MCP_ENABLED=1` and recreate the Django container (`docker compose up -d backend`; `restart`
   does not read the env file again). `manage.py check` refuses a weak secret or `http://`.
5. Check from outside:
   ```bash
   curl -s https://mcp.example.com/.well-known/oauth-protected-resource/mcp        # names both addresses
   curl -s https://api.example.com/.well-known/oauth-authorization-server | head -c 300
   curl -s -o /dev/null -w '%{http_code}\n' -X POST https://mcp.example.com/mcp     # 401
   curl -s -o /dev/null -w '%{http_code}\n' -X POST https://api.example.com/api/mcp/v1/introspect/   # 404
   ```
   On the server: `manage.py mcp apps` (it must reach the internet to read the apps' documents).

Roll back: `MCP_ENABLED=0` and stop the container. No other part of the site depends on it.

## Eyes: let the assistant look at your pages

`site_eyes/` is a small browser of its own. With it the assistant sees a page as a new visitor does, on a phone, tablet or desktop
(`view_page`), reads its words and knows the block and field of each (`read_page`), lists faults (`check_page`), and waits after publishing until
the new words are really there (`wait_for_words`). `preview_draft` shows a draft beside the page as it is, before anything is published, one device per call. The permission is `cms:read`, so nobody has to connect again; an app with a saved list of
tools has to refresh it. Without this service the five tools say that it is not set up.

1. Compose: `site_eyes/deploy/docker-compose.eyes.yml`. It gets a network of its own, shared with Django and **not** with the database, and no port.
2. `eyes.env` from `site_eyes/deploy/eyes.env.example`: the website's address, a new secret, and the paths that must stay closed: staff pages
   and **addresses that count something when they are read** (short links, referral links).
3. In Django's environment: `MCP_EYES_URL=http://eyes:8110` and `MCP_EYES_TOKEN=<the same secret>`. Recreate Django.
4. Ask the assistant: *"Look at the home page on a phone and tell me what you see."*

**How a draft is previewed.** Django sends the draft to `site_eyes`, which opens the public page as a visitor and hands the draft to the page's own components
(`cms:preview`, kit file `lib/preview.js`). The website never holds it, so there is no secret address that could leak. A page whose kit is older says so
instead of showing a wrong picture. Update the kit, `mcp_access` and `site_eyes` together.

**The look.** `get_design` and `change_design` change colours, fonts, spacing and headline sizes, as a draft of the block `site-look`. The project decides what may
be changed: `lib/look.json` in the frontend, and a copy for Django (`SITE_LOOK = BASE_DIR / 'site_look.json'`). Text that would become hard to read is refused. A colour
that a component writes out as a hex value does not follow the look: use the CSS variable there. Layout, new sections and animations stay with developers.

**What may be said.** `/mcp-admin/brand/` holds sentences about the business with their source. An assistant can propose, only a person approves, and an approved
sentence is never edited: a new wording replaces it after its own approval. Assistants read `get_brand_facts` before they write.

**Panels in the chat.** With `MCP_PANELS=1`, apps that support MCP Apps (ChatGPT, Claude) show some answers as a small page; all others get the same text as before.
Every action that needs approval comes with a card and a button to the approval page. A project gives its own reading tools a panel with `panel=` (`mcp_access/panels.py`):
a function from the tool's data to a `View`. A panel has no code of the project, loads nothing from any address, and its buttons can only put a sentence into the chat, run a
reading tool, or open a page of this server. It cannot approve. Test: `python mcp_server/tests/panel.py` (needs playwright). After switching it on, refresh the
connector in each app: the link between a tool and its panel is part of the tool list.

**Real product pictures.** Image generators redraw products. `place_product_on_scene` puts the real cut-out (transparent PNG or WebP) onto a scene without the product. A
project whose products are not in the image library can call `brand.placed()` with its own picture, as `place_product_on_scene` does. A scene can keep the place where a product
stands well in it (`update_image_details` with `product_place`); without it the answer calls its numbers a guess.

**Headlines in pieces.** `read_page` and `get_content` list every headline as visitors read it, with all the fields it is made of and words that are part of
the design (`headlines`). `get_content` looks at the page once per text for that. Changing one piece of a headline brings a warning.

A look takes one Django worker for up to 25 seconds, one look at a time. Have at least three workers. The site's pages must be reachable from the
container by their public address. Off again: remove `MCP_EYES_URL` and stop the container.

| It may | It never does |
|---|---|
| Open public pages of the one website in its settings, by path | Open another host, port or address, also not after a redirect; a web address, script or selector is no input at all |
| Read (GET, HEAD) | Send anything: forms, orders, tracking, beacons and sockets are stopped, so visits are not counted |
| Look as a new visitor, once | Keep cookies or anything else, agree to cookies, sign in |
| Use 25 seconds | Go on: a stuck page is ended with its browser |

Chromium's own sandbox is off, because it needs rights this container does not get; the container is the wall. It opens only your own website.
Tests with a hostile website: `python -m unittest discover -s site_eyes/tests` (needs `site_eyes/requirements.txt` and `playwright install chromium`).
On a test machine whose site has a private address: `EYES_PRIVATE_SITE=1`; with a certificate made there: `EYES_TEST_CA`, `EYES_TEST_SPKI`. Never on a
real server.

## Long jobs

Some work takes longer than one answer of a chat: checking 12 pages on two devices, or changing the search texts of 40 pages. The assistant plans it
(`plan_job`), shows the steps, and after a yes starts it (`start_job`). It then runs on the server, also while the chat is closed. `get_job` shows how far
it is, `cancel_job` ends it. The permission is `cms:read`, so nobody has to connect again; an app with a saved list of tools has to refresh it.

**Set up:** migrate, then run `manage.py mcp_worker` as a container of its own, with Django's image and environment (`mcp_server/deploy/docker-compose.mcp.yml`,
service `ai-worker`). No queue server: jobs are rows in the site's own database. Without the worker, `start_job` says that nothing is working on jobs and
`manage.py mcp status` shows it. Without a container: `manage.py mcp_worker --once` every minute from cron works off what is due.

| Ready job | What it does |
|---|---|
| `check_pages` | `check_page` on many pages and devices; the same fault on several pages is listed once |
| `change_search_texts` | Many `update_page_seo` in one go. SEO has no drafts, so **the plan is the draft**: present and new texts side by side, kept for a day. **More than 5 pages** start only with `start_large_job`: a person sees every old and new text on the approval page. The number stands at the tool (`@capability(…, many=5)`) and holds for every job that calls it |
| `several_calls` | The assistant's own fixed list of changes with existing tools. Pauses at the first that fails |

There is no job "SEO check": `audit_site_seo` already checks every page in one call, and the server has no AI that could write suggestions. The chat writes them.

| A job | How that is kept |
|---|---|
| can do no more than the connection that started it | Every step is a normal call through the gateway: permission, limits, approval, activity log. What the connection was given later does not count |
| ends when that access ends | Before every step: is AI access on, is the person still staff, is this very connection still there? If not, it stops for good and its open approval is withdrawn. Switching AI access on again revives nothing |
| never makes a call twice | The number of a call is saved before the call and is accepted once. After a crash the activity log says what became of it. If even that does not know, a read is repeated; a change **pauses the job and a person decides** |
| waits for approvals | The job stands still at that step. Rejected: it ends. Expired, or the data changed: it pauses and asks |
| can be stopped | In the chat, or `/mcp-admin/` → Long jobs → Stop. A call that is under way still finishes; nothing after it starts |
| stays small | 60 steps, 3 jobs at a time per person, 24 hours, a pause between steps. Finished jobs are deleted after 30 days |

**A ready job of your own**, in one of the project's capability modules:

```python
from mcp_access import jobs
from mcp_access.registry import Args

class Which(Args):
    product_ids: list[int]

@jobs.ready_job('recount_stock', title='Recount stock', carry_on=True)
def recount(ctx, args: Which):
    """Recounts the stock of many products. (The assistant reads this.)"""
    return [jobs.Call('recount_product', {'product_id': i}, f'Product {i}') for i in args.product_ids]
```

- The steps are fixed when it is planned. `carry_on=True` only when they do not need each other. `state` / `Call.state`: leave alone what somebody changed meanwhile.
- Of a read **nothing** is stored unless `keep` says what. Never keep personal data. Of a change only what changed and how to undo it is stored.
- A tool that must never be a step (it hands out a link, or ends something else): `@capability(…, alone=True)`. Picture and file tools are left out by themselves.
- The page browser looks at one page at a time, for everybody. Keep `pause` at 6 or more for jobs that use it, so the chat still gets its turn.

## Look after it

| When | What |
|---|---|
| Weekly (cron) | `manage.py mcp cleanup` removes expired tokens and activity older than a year (`--days`) |
| Weekly, and when connecting fails | `manage.py mcp apps`: the apps may change the documents they introduce themselves with |
| Someone leaves | Remove their staff rights: access ends at once. `manage.py mcp disconnect <username>` ends only the AI connections |
| Something looks wrong | `/mcp-admin/` → switch off. Then read *Latest activity* there, or `McpCall` in Django admin |
| Monthly | `pip-audit -r requirements.txt` and `pip-audit -r mcp_server/requirements.txt`; rebuild `site_eyes` with the newest Playwright (it brings the browser's security fixes); upgrade; run the tests above |
| Does an app really see pictures? | Ask it for something that only the picture shows and that you can check yourself (small print on a product photo, a word in a screenshot), and to answer "no picture" if it sees none. Compare, and look in the log whether it called the tool |
| Change the secret | New `MCP_SERVICE_TOKEN` in both places, recreate both containers (`up -d`, not `restart`). Connections survive |

### After adding or changing tools
Chat apps keep **their own copy** of the tool list. Our service cannot push a new one: each request stands alone, so it no longer claims that it can.
1. **ChatGPT** (a server you added yourself): chatgpt.com/plugins → open the plugin → **Refresh** → check that the new tools are in the list → start a **new chat**.
   In a workspace an admin does it, or switches on *Use dynamic tools*. **Claude:** settings of the connector; if the new tools are missing, a new chat.
2. **See that it arrived:** `manage.py mcp status` prints when each app last asked for the list and how many tools it got. No line newer than your release: it
   did not ask, so the person has to refresh. A line but no tool in the chat: the app kept its old copy; try a new chat first. Reconnecting is the last resort.
3. Refreshing keeps the connection. A **new permission** is different: only connecting again can add it, so prefer tools that fit an existing one.
4. Never change the meaning of an existing tool or argument: old copies stay in use for weeks. Adding an optional argument is safe.

Health: `/healthz` (running) and `/readyz` (reaches Django) on the container's own port.

## Security

| Risk | Answer |
|---|---|
| A stranger finds the address | Nothing works without a token, and only staff can get one (OAuth 2.1, PKCE S256) |
| A stolen token | Lives 15 minutes, is valid only for this address, stored only as a hash, and is checked with Django on every use |
| The MCP container is broken into | It has no database, no keys to act as someone, and one secret that alone runs nothing. It does see tokens that pass through while it is compromised: switch off, change the secret, disconnect everyone |
| The AI is tricked by text from a customer | Such results are marked untrusted; permissions, limits and approvals are enforced in Django, not by the AI |
| The AI changes its mind after approval | The stored action runs, not a new one; once; and not if the data changed |
| The browser is misused | It gets a path, never an address, and can reach only your website (tied to one checked internet address). It has no database, no session and one secret that only lets Django ask it to look |
| A long job goes on after someone lost access | It is tied to the connection that started it and asks again before every step |
| Repeated or lost requests | Each request is valid once; writes are never retried automatically |
| Uploads | Limited links for a person or a coding client. A picture from a chat is fetched only from that app's own file host (`MCP_FILE_HOSTS`): https, no redirects, 10 MB, and it must open as a picture. No other address is ever fetched |

What the assistant reads is sent to the AI provider the person uses. Give `forms:read` and other personal data only to staff who
may share it there.

**Limits:** SEO and settings have no draft step in the CMS, so SEO changes are live at once (with undo) and settings need approval.
Sections of CMS pages have no version history. Layouts of designed pages cannot be changed from a chat.
