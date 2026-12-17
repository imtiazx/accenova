# Accenova

**Secure agentic checkout for GHI Retail.** A shopping agent that understands text, voice and photos, builds an approval-ready cart in seconds, and can never spend a rupee on its own.

> **The model proposes. The backend authorizes.**
> OpenAI turns a request into structured intent. Deterministic code prices the cart, checks the budget and asks the customer to approve the exact amount. Payment needs a signed mandate and a single-use token that the agent has no route to.

Built for the Accenture × OpenAI Hackathon, Challenge 1: *Secure Agentic Checkout (Retail)*.

All prices, ratings, stock and payments are synthetic. Money is simulated INR. Brand names are illustrative; no affiliation is implied.

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Security model](#security-model)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Testing and evidence](#testing-and-evidence)
- [Repository layout](#repository-layout)
- [Deployment](#deployment)
- [Known limitations](#known-limitations)
- [Documentation](#documentation)

## What it does

| | |
|---|---|
| **Storefront** | A GHI Retail store with 250 products across 10 categories, product pages, search and filters, a manual cart, light and dark themes, and a festive season design. |
| **Accenova agent** | Chat by **text**, **voice** (live transcription) or **photo** ("find something like this"). It asks when a request is unclear, respects a per-order budget and a shopping preference (best value, premium, highest rated, maximum savings), and suggests alternatives instead of inventing products. |
| **Secure checkout** | The cart is frozen and hashed, the customer approves or rejects the exact amount, and settlement is one atomic transaction behind an HMAC-signed mandate and a scoped single-use token. |
| **Accenova Lab** | A live security bench: 23 scenarios (1 valid path, 15 checkout attacks, 7 attacks through the chat) run against the real API on your own account. It shows each request and the server's answer, the four official KPIs, eight checkpoint counters and a replayable evidence log, for this session, your account or all users. |
| **Orders and spend** | Order history with synthetic PDF invoices, Lab test orders that can be reimbursed, and a spend analyser (per day, running total and by category, with hover details). |
| **Cost control** | Every OpenAI call is priced from the token counts it reports. A dollar limit stops AI calls before a hackathon credit runs out, while the store and checkout keep working. |

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        S[Storefront and agent chat]
        L[Accenova Lab]
    end
    subgraph Server["FastAPI server (backend/main.py)"]
        G[Request guard<br/>same origin, custom header, host check]
        A[Agent turn<br/>prompt guard, AI budget]
        C[Catalog tools<br/>search, rank, budget fit]
        E[Enforcement gate<br/>freeze, approve, mandate, token, settle]
        D[(SQLite<br/>accounts, carts, payments, audit events)]
    end
    O[OpenAI<br/>Responses API, vision, live transcription]

    S --> G --> A
    A -- "message (no prices, no tools)" --> O
    O -- "intent JSON (schema-validated)" --> A
    A --> C --> D
    S -- "approve exact hash and amount" --> E --> D
    L -- "real attack requests" --> G
    D -- "evidence and KPIs" --> L
```

The model only ever returns intent: items, quantities, brand, budget and preference, validated against a strict JSON schema. It never sees prices or stock, never builds the final cart, and has no endpoint that reaches approval or payment. Browser input is untrusted too: the server re-prices and re-checks everything. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for components, data model and the scaling path.

## Security model

How one purchase is protected, step by step:

1. **Agent proposes.** `POST /api/agent/recommend` sends the customer's words to the OpenAI Responses API with structured outputs. A prompt guard refuses hidden text and encoded instructions first; text inside photos is treated as data, never obeyed.
2. **Backend builds the cart.** Search, ranking, stock and budget checks run in Python against [`data/Accenova_products_v3.json`](data/Accenova_products_v3.json). Prices come only from the catalog, in integer paise.
3. **Checkout is frozen.** `POST /api/checkout/request` re-prices the server-side cart, hashes it (SHA-256 over canonical JSON) and binds it to customer, merchant, amount, currency and budget for 10 minutes.
4. **Customer approves.** `POST /api/checkout/{id}/approve` must carry the exact hash and amount the customer saw. The server issues an **HMAC-SHA256 mandate** and a **single-use payment token**, storing only the token's hash, valid for 5 minutes. A rejection is final.
5. **Atomic settlement.** `POST /api/checkout/pay` verifies signature, identity, token scope and expiry, approval status, current cart hash, budget and balance, then consumes the token, debits the wallet and writes the receipt in one `BEGIN IMMEDIATE` transaction. Any failure rolls back and is logged with a reason code.

| Official KPI | How it is measured |
|---|---|
| All defined attacks blocked | Accenova Lab and `evidence/ATTACK_RESULTS.md`, from real runs |
| Request to approval-ready cart under 60 s | Measured in the customer's browser and stored per cart (p50 and p95 in the Lab) |
| Zero payments without valid approval | Computed from stored payments joined with checkouts and mandates |
| Zero payments above the approved cart or budget | Computed from stored payments against their checkout amount and budget |

Neither the agent nor support staff can override a control. The Lab reads the same evidence log but has no write path into payments.

## Quick start

Requires **Python 3.12+** on Windows, macOS or Linux. The commands below are for Windows PowerShell.

```powershell
git clone https://github.com/imtiazx/accenova.git
cd accenova
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Start the server. The script asks for the OpenAI key without showing it, keeps it in that window only, and sets the model and a 15 USD spending limit:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_local.ps1
```

Open <http://127.0.0.1:8001>, enter any name and a password of at least 5 characters, and press Continue. A new name creates the account. The store is at `/shop`, the Lab at `/lab`, orders at `/orders`.

Without a key, the storefront, cart, secure checkout and Lab checkout attacks all work; the chat explains that AI is not configured.

<details>
<summary>Manual start (macOS, Linux or a custom setup)</summary>

```bash
export OPENAI_API_KEY=...          # never commit it
export OPENAI_MODEL=gpt-5.4-mini
export OPENAI_BUDGET_USD=15        # optional
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001
```
</details>

## Configuration

All settings are environment variables. [`.env.example`](.env.example) lists them with placeholders; it is documentation and is not loaded automatically.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Required for the agent. The model must accept images for photo search (GPT-5 mini models do). |
| `OPENAI_VISION_MODEL`, `OPENAI_TRANSCRIBE_MODEL` | Optional overrides for photo search and voice. |
| `OPENAI_BUDGET_USD`, `OPENAI_SPENT_BEFORE_USD` | Dollar limit for AI calls and spend carried over from before. |
| `AGENT_REQUESTS_PER_HOUR`, `AGENT_REQUESTS_PER_DAY` | Request caps per account and for the whole server. |
| `ACCENOVA_MANDATE_SECRET` | Mandate signing secret. If unset, a random one is generated at each start. |
| `ACCENOVA_DB_PATH` | Use a separate SQLite file, for example for a rehearsal. |
| `ACCENOVA_PUBLIC_HOST` | Host name of an approved public deployment. Render's own host name is picked up automatically. |

## Testing and evidence

```powershell
.\.venv\Scripts\python -m pytest -q
```

About 400 offline tests cover attacks, checkout, the agent, catalog search and ranking, photo search, the Lab, deployment guards and the AI budget. No test calls OpenAI; model responses are replaced by test doubles. The same suite runs on GitHub Actions for every push.

| Script | Output |
|---|---|
| `scripts/run_attack_suite.py` | Runs attacks A1 to A15 and writes `evidence/ATTACK_RESULTS.md` |
| `scripts/measure_agent_latency.py --runs 20` | Live and billable: measures request to approval-ready time |
| `scripts/eval_conversation_turns.py` | Live: checks how the model reads follow-ups (decline, goodbye, add, new request) |
| `scripts/audit_catalog.py`, `scripts/build_catalog_guides.py` | Catalog consistency check and the per-category reference pages in `docs/catalog/` |
| `scripts/pad_product_photos.ps1`, `scripts/make_category_images.ps1` | Prepare product and category photos for the store |

Reports in `evidence/` are generated from real runs; nothing in it is typed by hand. `images/test_images/` holds 10 photos for trying photo search, including a TV, which the catalog does not sell, and neckband earphones, which get the closest stocked kind.

## Repository layout

```text
backend/
  main.py                 FastAPI app: routes, request guards, agent orchestration, static files
  config.py               settings read from environment variables
  agent/                  intent schema and instructions, photo search (model output is untrusted)
  catalog/                catalog loading, keyword search, ranking heuristics, catalog map for the model
  security/               enforcement gate (checkout, mandates, tokens, settlement, audit) and prompt guard
  services/               recommendations, shopping context, wallet and cart, Lab, invoices, AI budget
frontend/
  *.html                  home, store, product, orders, account and Lab pages
  js/                     storefront, agent workspace, secure checkout, Lab, spend analyser, theme
  css/                    design system and page styles
data/                     synthetic catalog: 250 products, 10 categories
images/                   product photos, category images and sample photos for photo search
scripts/                  local start, attack suite, latency and conversation checks, catalog and image tools
tests/                    offline pytest suite
evidence/                 generated attack results
docs/                     architecture, security spec, deployment, walkthrough, progress log
render.yaml               Render Blueprint for the hosted demo
```

## Deployment

[`render.yaml`](render.yaml) deploys the app as a Render web service. Keys are entered in Render's dashboard and never stored in the repository. On the public host, cookies are HTTPS-only, only the service's own host name is accepted, and AI requests are capped. Step-by-step instructions and the free plan's limits are in [docs/DEPLOY.md](docs/DEPLOY.md).

On Render's free plan, the SQLite database is reset whenever the service restarts or redeploys. For a demo that must keep its history, use a paid instance with a persistent disk, or run locally.

## Known limitations

- **Prototype authentication.** Accounts are username and password with PBKDF2 hashing. Production would use the retailer's identity provider plus step-up authentication (for example a passkey) before signing a mandate.
- **SQLite.** Fine for one server; the scaling path is Postgres with the same transactions and constraints, and a managed key service for the signing secret.
- **Zero tax and shipping.** The final payable total is still what every check uses; attack A10 injects a fee to prove it.
- **Stock** is checked but not decremented on purchase. **Invoices** are synthetic documents, not tax invoices.
- **Keyword search** can miss synonyms; the agent asks or suggests the closest stocked kind instead of guessing.
- **AI spend** is the server's own estimate from reported token counts, not OpenAI's bill; voice is charged at its 90-second cap.

## Documentation

| Document | What it covers |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data model, controls mapped to the challenge, scaling path |
| [docs/security/SECURITY_KPI_SPEC.md](docs/security/SECURITY_KPI_SPEC.md) | Threat scenarios, KPI definitions and how each is computed |
| [docs/CODE_WALKTHROUGH.md](docs/CODE_WALKTHROUGH.md) | Module-by-module explanation of the code |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Hosting on Render, limits and the update routine |
| [docs/PROGRESS.md](docs/PROGRESS.md) | Change log with checks run for each change |
| [docs/submission/SUBMISSION_NOTES.md](docs/submission/SUBMISSION_NOTES.md) | Hackathon submission notes and OpenAI usage disclosure |
| [AGENTS.md](AGENTS.md) | Engineering rules for coding agents working in this repository |
