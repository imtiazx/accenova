# Accenova: secure agentic checkout for GHI Retail

Accenture x OpenAI Hackathon, Challenge 1: **Secure Agentic Checkout (Retail)**.

Accenova is a shopping agent inside a GHI Retail storefront. A customer describes what they want; OpenAI turns the request into structured intent; deterministic backend code searches a 250-product synthetic catalog, builds a cart within budget and asks the customer to approve the exact amount. Payment happens only after that approval, through a signed mandate and a scoped, single-use payment token. **The model proposes; the backend authorizes.**

All prices, ratings, stock and payments are synthetic. Money is simulated INR. Brand names are illustrative; no affiliation is implied.

## Three views, one demo

| View | URL | Who it is for |
|---|---|---|
| Customer storefront + Accenova agent | `http://127.0.0.1:8001/` | Shopper: browse, ask the agent, approve or reject payment |
| Accenova Lab | `http://127.0.0.1:8001/lab` | Judges and the team: run 21 real attacks on your own account (15 on the checkout, 5 through the Accenova chat) plus the valid path, see each actual request and the server's answer, KPIs for this session, your account or all users, replay any order by its code. `/ops` now redirects here |
| Evidence | `evidence/ATTACK_RESULTS.md`, `evidence/LATENCY_RESULTS.md` | Reviewers: expected versus actual results from real runs |

In `/lab`, pick **Lab + store, compact** or **expanded** to see the store and the Lab in one window. While an attack runs, the Accenova chat in the store shows "Lab attack" and the attack's real messages with a badge. Lab payments are saved as test orders: see them under Orders, Test orders, and press Reimburse to refund them to the wallet.

## Run it on Windows

Requires Python 3.12 or newer.

```powershell
cd C:\Accenova
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

**Easiest start (recommended for the demo):** one command asks for the key (hidden) and starts the server with the model and a $15 AI spending limit already set:

```powershell
cd C:\Accenova
powershell -ExecutionPolicy Bypass -File scripts\start_local.ps1
```

Options: `-Budget 15 -Model gpt-5.4-mini -Port 8001 -SpentBefore 0`. Settings typed into a PowerShell window last only for that window, which is why a new window showed "no limit"; the script sets them every time.

Or set your OpenAI key **only in this PowerShell window** (never in a file, chat or the frontend), then start the server:

```powershell
$env:OPENAI_API_KEY = Read-Host 'Paste OpenAI API key'
$env:OPENAI_MODEL = 'gpt-5.4-mini'
$env:OPENAI_BUDGET_USD = '15'   # optional: stop AI calls at $15 of spend
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/` for the home page: enter a name and a password of at least 5 characters and press Continue (a new name creates the account; it is the same step). You land in the store at `/shop`; the Lab is at `/lab`. Without a key the storefront, cart and secure checkout still work; only the agent returns a clear "not configured" message.

**Public demo for judges:** see [docs/DEPLOY.md](docs/DEPLOY.md) to put the app on a free HTTPS address on Render (`render.yaml`). Keys go only in Render's dashboard.

Optional settings are listed in `.env.example` (placeholders only; it is documentation, not loaded automatically). `ACCENOVA_MANDATE_SECRET` sets the mandate signing secret; if unset, a random one is generated at each start. `ACCENOVA_DB_PATH` points a rehearsal at a separate database. Photo search in the chat uses `OPENAI_MODEL` (it must accept images; GPT-5 mini models do) unless `OPENAI_VISION_MODEL` names another model.

## Tests and evidence

```powershell
.\.venv\Scripts\python -m pytest                              # all offline tests, no API calls
.\.venv\Scripts\python scripts\run_attack_suite.py            # A1-A15 attack suite -> evidence\ATTACK_RESULTS.md
.\.venv\Scripts\python scripts\audit_catalog.py             # catalog consistency check; fixes JSON + Excel, writes docs\CATALOG_AUDIT.md
.\.venv\Scripts\python scripts\build_catalog_guides.py      # regenerate docs\catalog\ after a catalog change
.\.venv\Scripts\python scripts\measure_agent_latency.py --runs 20   # live, billable -> evidence\LATENCY_RESULTS.md
- `scripts/eval_conversation_turns.py`: checks how the real model reads follow-ups (decline, goodbye, add, new request).
- `scripts/pad_product_photos.ps1`: pads new product screenshots to square catalog photos (`images/GHI-xx-xxx.jpg`).
- `frontend/js/showcase.js`: product page drag-to-turn and Spin for products with a photo.
- `backend/agent/vision.py`: photo search: checks an attached photo, asks the vision model what product it shows, and turns that into a normal catalog request.
- `backend/services/ai_budget.py`: dollar budget for the OpenAI key. Every chat, photo and voice call is priced from the token counts OpenAI reports (voice at its 90-second cap) and stored in the local database; at `OPENAI_BUDGET_USD` new AI calls stop with a clear message while the store, cart, checkout and Lab keep working. The Lab bar shows "AI spend $x of $y". It is the server's own estimate, not OpenAI's bill.
- `frontend/js/spend.js`: the spend analyser on the Orders page (spend per day, running total, spend by category by amount or items, hover details and a table view). It follows the Real and Test orders tabs and uses only the account's settled orders and the catalog's categories.
- `images/test_images/`: 10 real photos (laptop, steel bottle, split AC, TV, analog watch, neckband earphones, perfume, gaming mouse, steam iron, moisturizer) for trying photo search: open Accenova in the store, press the camera button and pick one. They are kept in the repository on purpose so anyone with the code can test. The TV is not sold in the catalog, so the expected answer is that we don't stock it; the neckband earphones get the closest kind we sell (wireless earbuds).
- `images/categories/`: the 10 category images (C01 to C10, in catalog category order). The store shows the web-sized copies in `images/categories/web/`, made by `scripts/make_category_images.ps1` (padded to the tile shape, scaled down evenly, originals untouched). Run it again after replacing an image.
```

The latency script needs the server running with a key. Reports are generated from actual runs; nothing in `evidence/` is typed by hand.

## How a purchase is protected

1. **Agent proposes.** `POST /api/agent/recommend` sends the message to the OpenAI Responses API with a strict JSON schema. The model returns intent only (items, quantity, brand, budget, preference). It never sees prices, stock or payment tools.
2. **Backend builds the cart.** Catalog search, ranking, stock and budget checks run in Python against `data/Accenova_products_v3.json`. Prices come only from the catalog, in integer paise.
3. **Checkout is frozen.** `POST /api/checkout/request` re-prices the server cart, hashes it (SHA-256 over canonical JSON) and stores a pending checkout bound to the customer, merchant, amount, currency and budget, valid 10 minutes.
4. **Customer approves.** `POST /api/checkout/{id}/approve` must carry the exact cart hash and amount the customer saw. The server re-checks the live cart and budget, then issues an **HMAC-SHA256 mandate** and a **single-use payment token** (only its hash is stored; valid 5 minutes). Rejection (`/reject`) is final.
5. **Settlement.** `POST /api/checkout/pay` runs in one SQLite write transaction: verify signature, mandate, identity, token (unused, unexpired, scoped to this merchant and amount), approval status, current cart hash, the per-order budget and balance; then consume the token, debit the wallet, record the receipt. Any failure rolls back and is logged with a reason code.

The agent has no route to steps 3 to 5. Support staff and the Lab see everything through the evidence log but have no override.

## Project layout

```
backend/
  main.py                       FastAPI app: routes, request guard, agent orchestration, static files
  agent/                        OpenAI intent schema and instructions (model output is untrusted)
  catalog/                      catalog loading, keyword search, ranking heuristics, model catalog map (guide.py)
  services/                     recommendations, shopping context, wallet and server cart
  services/attack_lab.py        Accenova Lab: live attack scenarios and the Lab's evidence feed
  security/checkout_security.py approvals, mandates, tokens, settlement, audit events, KPI queries
  security/prompt_guard.py      refuses Morse code and hidden text in chat before any model call
frontend/
  index.html, js/app.js         storefront, cart, reviewer sign-in
  js/workspace.js               Accenova agent workspace
  js/checkout.js                secure checkout panel (approve / reject / receipt), latency reporting
  lab.html, js/lab.js           Accenova Lab: scoped KPIs, eight checkpoints, attacker console, replay room, split view with the store
  js/theme.js                   shared light / dark / device theme control
data/Accenova_products_v3.json  synthetic catalog (250 products, 10 categories)
scripts/                        attack suite, latency measurement, catalog audit and catalog guides
docs/catalog/                   one generated reference page per catalog category
tests/                          offline pytest suite (attacks, checkout, agent, catalog)
evidence/                       generated results
docs/                           architecture, security spec, walkthrough, submission notes
```

More detail: [architecture](docs/ARCHITECTURE.md), [security and KPI spec](docs/security/SECURITY_KPI_SPEC.md), [code walkthrough](docs/CODE_WALKTHROUGH.md), [progress log](PROGRESS.md), [submission notes](docs/submission/).

## Known limitations

- Local, single-machine demo. Reviewer accounts are local; the server must not be exposed to a network. Hosting needs HTTPS, real authentication and a managed secret.
- The approval click is a browser request on the customer's own session; a production system would add step-up authentication (for example a device passkey) before signing the mandate.
- Tax and shipping are zero in this prototype; the final payable total is still what is checked (attack A10 injects a fee to prove it).
- Catalog stock is checked but not decremented on purchase.
- Invoices are synthetic documents for the demo, not valid tax invoices. The rupee sign prints as "Rs." because the PDF uses built-in fonts.
- Keyword search can miss synonyms. Voice input exists in code but is hidden because it was not tested end to end.
