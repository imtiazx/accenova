# GHI Retail and Accenove workspace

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

### Checkpoint A backend draft (not yet tested)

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
