# GHI Retail and Accenove workspace

Local reviewers can create separate demo accounts at the sign-in dialog. Choose a reviewer name and a password of at least 12 characters; do not share it in chat. The original shared demo data is retained separately and is not automatically assigned to a reviewer. Local sign-in attempts are limited, but there is no account recovery. This local sign-in has not yet been browser-tested and is not ready to authorize payment.

Checkpoint 2 update: each reviewer signs in to a separate local account, and the shopping cart and confirmed budget are synchronized to the server. The browser uses optimistic updates and reloads the saved cart when the server rejects a change. Restored cart source labels default to manual. Payment and settlement are still unavailable; cumulative spending cannot yet be tested through a payment.

The local wallet foundation stores simulated data in `accenove-demo.sqlite3` (ignored by Git). Start the server on `127.0.0.1` as described below; the header displays the server balance when available. Cart and budget controls do not authorize payments. The local demo cookie is not customer authentication; do not expose the server to a network. No payment or wallet debit is implemented. Run offline tests with `.\.venv\Scripts\python.exe -m pytest -q`; tests use temporary databases.

Repository architecture and a file map are in `docs/ARCHITECTURE.md`. Smoke browser profiles and output are local generated artifacts ignored by Git; the mock server in `tests/browser_smoke_server.js` is a test fixture and should be retained. Payment and wallet displays remain simulations, not a secure checkout.

## Current agent integration checkpoint

Voice uses OpenAI Realtime transcription (`gpt-live-transcribe`). Click the microphone and allow access; a tone signals that listening has started. Speech appears in the editable message box and, after ten seconds without speech or editing, is sent for shopping search. Click the microphone again to stop; a different tone signals that listening has stopped. Voice requires a supported browser, localhost or HTTPS, an OpenAI account with model access and credit, and an internet connection; audio goes to OpenAI and can incur charges. If transcription fails, review and send the existing text manually.

For this local test, the application does not impose request, token, or voice session caps. OpenAI account limits and charges still apply. Do not expose this unauthenticated demo to a network; use project-level spending controls. The workspace cart shows the selected address and the simulated amount approval inline; changing the cart or selected address clears the preview approval.

Agent preferences default to adding successful recommendations to the shared cart automatically; turn off the checkbox to select and confirm them first. Approved selections remain as read-only conversation summaries until refresh. Delivery preferences include the supplied demonstration address and allow another address to be added and selected for the current page session. Review cart to see the selected address and acknowledge the displayed amount; this is only a browser preview, with no payment or secure authorization. Cart and preferences reset on refresh.

Example prompts in the introduction fill the message box without sending. Press Enter or Send to submit; Shift+Enter adds a line. Each reviewed or cancelled recommendation leaves a read-only summary in the conversation until the page is refreshed. If nothing fits the requested amount, an explicitly labeled alternative may be offered; any configured-budget increase must be saved first.

Run the backend on `127.0.0.1:8001` with your existing PowerShell key and model settings, then open **http://127.0.0.1:8001/**. The backend serves both the storefront and API from the same address; the older separate static server on port 8000 cannot access this agent integration. Restart the backend after code changes. The agent sends your request to OpenAI; catalog lookup, inventory, prices and the synthetic coupon are calculated locally by the backend. Recommendations are added automatically by default; disable the preference to review and confirm them first. If a request exceeds the configured budget but is within ₹25,000, open the highlighted settings button and save a higher budget; the app repeats the AI request, which can incur another charge, and presents the results for review.

Cart icons show manual and agent-added quantities. For a mixed cart above the configured budget, the workspace asks for an acknowledgement when the agent portion is within budget. Cart state and that acknowledgement exist only in the browser and are not a payment authorization or a security control. Checkout and payment remain unavailable. The recommendation service tries ranked combinations within the request's budget, stopping after a bounded number of attempts and asking for a narrower request if necessary. Search can miss synonyms. Browser interaction and live end-to-end testing remain necessary.

The local backend appends a limited set of event codes, actor labels and timestamps to `activity.log` in the project folder. It does not save request text or product details. Activity shown in the workspace is held in memory. The log can be edited or lost, does not capture every interaction, and is not proof or an audit trail. It is ignored by Git; delete it manually when no longer needed.

## Where things are

The storefront lives in `frontend/`, while the catalog, backend, tests and documentation each have their own folders.

- `frontend/index.html`: storefront markup; `frontend/css/` contains styles and `frontend/js/` contains behavior for the storefront and workspace preview.
- `frontend/assets/`: reserved for future approved frontend assets.
- `backend/`: an unfinished local API draft, separate from the offline preview.
- `data/Accenove_products_v3.json`: the synthetic product catalog used by the storefront.
- `tests/`: offline backend tests; these require the Python dependencies described below.
- `docs/`: architecture, code walkthrough, and the organizer's reference document.
- `reference/`: local reference material, excluded from Git.

See [CODE_GUIDE.md](CODE_GUIDE.md) for the storefront and [docs/CODE_WALKTHROUGH.md](docs/CODE_WALKTHROUGH.md) for the backend. Empty backend feature folders contain `.gitkeep` files so Git can retain the planned structure; they do not imply those features are implemented.

## Working with Git on Windows

Git keeps local snapshots called commits. This folder already has a repository and a storefront baseline commit. In PowerShell, run `git status` to see existing changes and `git log --oneline -5` to see recent commits. The existing uncommitted files include work in progress; review them before deciding what belongs in a checkpoint.

Before the first new commit, check your author settings with `git config user.name` and `git config user.email`. If either is missing, set your chosen name and email for this repository only with `git config --local user.name "Your Name"` and `git config --local user.email "you@example.com"`. The email becomes part of commit history, so choose an appropriate address.

For each checkpoint, inspect `.gitignore`, run `git diff` and review untracked files, then stage only the intended files with `git add <file>`. Review the staged changes with `git diff --cached` and check for secrets before committing. After the owner approves the specific commit, run `git commit -m "Describe the change"`. `git status` confirms what remains. A remote is an optional shared copy; do not create one or push without explicit approval.

## Version control and deployment requirements

This project uses local Git. `git status` shows changes, `git add <file>` prepares a reviewed file, and `git commit` saves a local checkpoint. Review staged changes and scan for secrets before committing; ask the owner for approval before every commit. Do not create a remote or push without explicit approval. The ignore rules exclude local secrets, caches, virtual environments, databases, logs and reference documents; inspect them before staging. Git's ignore rules do not remove secrets already tracked.

The planned backend must read an OpenAI API key from a server-side environment variable, never from chat or frontend code. For local Windows use, set it privately in the same PowerShell window with `$env:OPENAI_API_KEY = '<your-key>'`; do not paste a key into chat or commit it. Reviewers use their own key; an approved hosted demonstration can use a centrally configured server-side key. Use an empty placeholder in `.env.example`, never a real key. Per-session limits, bounded requests, actual usage accounting and graceful credential and credit errors are required before the API is used.

### Checkpoint 1: local backend health check

The existing backend skeleton has a health endpoint; the shopping agent is not connected. The health check needs no API key and does not contact OpenAI. The separate draft `/api/chat` endpoint is not the shopping agent and should not be used for this checkpoint.

Checkpoint 2 adds offline catalog loading, search and ranking modules; they are not yet connected to an endpoint or the storefront. Search requires all meaningful query words to match, so synonyms and inflections can be missed. Ranking is a heuristic, not a quality guarantee.

### Checkpoint 3: live intent extraction

The server endpoint `/api/agent/intent` extracts structured shopping intent using OpenAI. It does not search the catalog, build a cart, control the storefront, or handle voice. Model output is validated as untrusted data. No live test has been performed yet. Use a single optional live test only after configuring an approved API project with credit.

In the backend PowerShell window, stop the server with Ctrl+C. Run `$env:OPENAI_API_KEY = Read-Host 'Paste API key (input is visible)'` and paste the key at the prompt **without quotes**. This keeps it out of command history, but the pasted key is visible on screen. Do not paste it into chat. The key belongs to your OpenAI API project; credit is managed in that project's billing account, not placed in a variable. Set the model with `$env:OPENAI_MODEL = 'gpt-5.4-mini'` (the quotes are part of this PowerShell command). These values last only in this window and are inherited by processes started from it.

Start the backend again with `.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001`. In a second PowerShell window, run `Invoke-RestMethod -Uri http://127.0.0.1:8001/api/agent/intent -Method Post -ContentType 'application/json' -Body '{"message":"Wireless earbuds and a power bank under 5000 rupees"}'`. This makes one billable OpenAI request. A successful response shows `intent`, `usage` and `source: openai`; the numbers are reported by the API, not a fixed demonstration. If it fails, check that the server was restarted in the same window as the variables, the project has access and credit, and the model is available. Do not share the key or raw server configuration while troubleshooting.

The default model recommendation may change after measuring latency and extraction quality. The draft per-session counters reset on restart and are not an account-wide spending cap; use OpenAI project spending controls. Audio is not implemented in this checkpoint.

Open a PowerShell window in `C:\Accenova`. Install Python 3.12 from an approved source if `py --version` is not recognized. Create an isolated Python environment (a folder of project-specific packages) with `py -3.12 -m venv .venv`. It normally finishes without output; if it fails, check that Python 3.12 is installed.

In the same window, run `.\.venv\Scripts\python -m pip install -r requirements.txt`. This installs the pinned packages and requires internet access; successful output ends with installed package names. If it fails, check network access and the error. Using the environment's Python directly avoids PowerShell activation-policy changes.

Start the backend in that window with `.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001`. You should see a startup message. Leave it running and open http://127.0.0.1:8001/api/health in your browser. Expected: JSON containing `"status":"ok"`. If it fails, check the terminal for missing packages or an occupied port. Stop the backend with Ctrl+C in its window.

To run the unchanged storefront separately, open a second PowerShell window in `C:\Accenova` and run `py -m http.server 8000`; visit http://localhost:8000/frontend/. Stop that server with Ctrl+C in its own window. If port 8000 is occupied, stop the other server first. The two services are not yet connected.

To run the offline tests after installation, use a PowerShell window in the project folder and run `.\.venv\Scripts\python -m pytest`. A successful run reports passing tests; on failure, read the displayed error. No real API request is made by these tests.

For later live work, set `OPENAI_API_KEY` privately in the backend PowerShell window; do not paste a key into chat. No key is required for this checkpoint. The local server is for development only and must not be exposed publicly.

### Earlier backend draft notes

After installing Python 3.12, open PowerShell in the project folder and run `py -3.12 -m venv .venv`, `.\.venv\Scripts\python -m pip install -r requirements.txt`, then `.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`. Open `http://127.0.0.1:8000/`; `/api/health` checks the process. Stop it with Ctrl+C. Run `.\.venv\Scripts\python -m pytest` for offline tests. Installation requires prior approval; no installation succeeded in this workspace yet.

Set `$env:OPENAI_MODEL = 'gpt-4.1-mini'` in that PowerShell window as an example model, subject to account availability and approval. The [OpenAI model documentation](https://developers.openai.com/api/docs/models/gpt-4.1-mini) lists Responses, function calling and structured outputs support. Optional environment variables `AGENT_TIMEOUT_SECONDS`, `AGENT_MAX_OUTPUT_TOKENS`, `SESSION_MAX_REQUESTS` and `SESSION_MAX_TOKENS` configure bounds. The example file is documentation only and is not automatically loaded. `AGENT_MAX_TOOL_ROUNDS` is reserved for later work: this draft has no tools. Do not send live chat requests until a paid test is approved.

The separate chat endpoint is not yet wired to the preview workspace, does not retain conversation history, and has not been run or tested. In-memory session counters reset on restart and are not a security boundary or a shared-hosting spending cap. See [architecture](docs/ARCHITECTURE.md) and [code walkthrough](docs/CODE_WALKTHROUGH.md).

Future deployment requires an approved hosting environment, HTTPS, isolated sessions and appropriate server-side protections. Do not expose the development server publicly. No external deployment has been performed.

This dependency-free local demo uses the original synthetic catalog. Accenove is a UI preview: AI, speech, checkout and payment processing are not connected. Prices, ratings, stock, promotions and the wallet are simulated.

## Run on Windows

1. Open PowerShell in `C:\Accenova`.
2. Run `py -m http.server 8000` or `python -m http.server 8000` if Python is installed.
3. Open `http://localhost:8000/frontend/` in a browser. Stop the server with Ctrl+C. Run the server from the project root so it can also find `data/`.

The catalog is loaded locally over HTTP; no API key or package installation is needed. If Python is unavailable, use an existing local static server.

## Try the workspace

- Select Ask Accenove to open the expanded workspace. Use Compact mode for a chat drawer, panel collapse controls and restore buttons, or the tabs on smaller screens. Drag the dividers on desktop.
- Choose a prompt to edit, or enter your own message. Sending displays fixed catalog examples explicitly labeled as a UI preview; it does not perform discovery. Select or deselect examples and choose quantities, then explicitly add them to the shared bag.
- Change the shared bag from either the storefront or workspace. The ACCENOVA coupon automatically applies 10% to the sale subtotal, capped at ₹1,000. The floating bag above Ask Accenove shows the item count and final price. Review the totals and synthetic budget indicator; no payment can be made.
- Open settings to adjust categories, budget and preference. The budget starts at ₹10,000 and is limited to ₹1–₹25,000. The slider and number input stay in sync; a warning appears above ₹20,000 (80% of the limit). Changes do not modify the bag. Use the storefront theme button to switch light and dark.
- Browse, search, filter, open details and manually add in-stock catalog products. Category placeholders are used where images are unavailable.

The cart and settings are held in memory and reset on refresh. The assistant preview, local events and frontend calculations are not a secure payment system. Brand references are illustrative.

## Integration points and limitations

Read [CODE_GUIDE.md](CODE_GUIDE.md) for a beginner-friendly walkthrough of the files, shared state, budget controls and preview flow. The application files also include comments at their main code blocks.

`workspace.js` holds preview state and rendering; replace its fixed example generation with Milestone 02B discovery and an approved OpenAI intent service. Event rendering can consume a real, sanitized event stream. Milestone 03 must move prices, stock, coupons, approval and payment controls to a trusted backend with signed consent and replay protection. This demo has no backend, live model, actual voice service or payment execution.

Browser visual and interaction testing remains necessary, particularly responsive layout, keyboard access and divider resizing. See PROGRESS.md for checks actually performed.

## Shopping recommendation checkpoint

The local backend keeps compact shopping context in memory for the current session. OpenAI extracts intent; catalog lookup, stock checks, price limits, ranking and cart prices are calculated locally from the synthetic catalog. Approximate prices can yield review-only near matches. The configured agent budget remains a ceiling. The browser sends cart IDs and quantities, and requires confirmation for relaxed matches. Activity events describe observable search steps. Restarting the server clears sessions; refreshing clears the browser cart.

The product-family vocabulary and conversational handling remain limited. Multi-item requests produce a complete catalog-priced bundle and require review before cart addition. The search applies the requested limit to the sale subtotal before the demo coupon, conservatively. Sessions are local and unauthenticated; no payment or secure checkout is implemented. Live model, browser interactions and voice have not been verified. To run offline tests on Windows, use `.\.venv\Scripts\python.exe -m pytest -q` after following the setup instructions above.

The next checkpoint adds structured intent updates for required attributes, excluded brands, price changes and cart references. Required attributes are checked against catalog text and are not relaxed. A cheaper-than-cart request uses the catalog price; ambiguous references prompt for clarification. Replacement suggestions require review and do not remove the old cart item. Recommendation turns sharing a session are serialized in this single-process preview. Attribute matching is literal, not a guarantee of product specifications; live-model and browser verification remain outstanding.

The optional offline browser fixture is started with `node tests/browser_smoke_server.js` and serves a mocked recommendation response on `127.0.0.1:18765`. Stop it with Ctrl+C. It does not call OpenAI. An isolated headless Chrome run passed the bundle smoke test: two items selected, an empty cart before confirmation, and two items in the cart after confirmation. This does not verify live model behavior or all browser interactions.

Latest offline verification: 34 tests passed with one dependency deprecation warning; JavaScript syntax checks passed. Bundle search tries an exact combination first, then clearly labeled soft alternatives while retaining hard constraints.
