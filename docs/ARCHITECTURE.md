# Current architecture and file map

Checkpoint 2 follow-up: one local demo customer persists across new browser cookies, and the storefront synchronizes cart and budget edits with the server. This is a shared local identity, not multi-user authentication. Checkout, durable settlement spend updates and payment security remain unimplemented; browser behavior still needs verification.

The local FastAPI application serves the HTML, CSS, JavaScript and synthetic V3 catalog. The browser maintains the storefront cart, preferences and approval preview in memory. The backend interprets shopping requests through OpenAI and uses local catalog search, ranking and recommendation services. Sessions and usage counts are held in the server process and reset on restart. The offline browser smoke fixture uses mock responses.

The wallet and server cart foundation use a local SQLite database. Local browser sessions share one demo customer; this is not customer authentication or payment-grade budget enforcement. There is no payment authorization, signed mandate, single-use token or settlement. Activity events are not a trustworthy payment audit. The demo is not suitable for public hosting. The application currently lacks local request, token and voice caps; live services may incur charges. Apply authentication, request protection, HTTPS and usage limits before shared deployment.

## File map

- `frontend/index.html`, `frontend/css/` and `frontend/js/`: storefront, workspace, themes, local cart and customer controls. `app.js` loads the catalog and `workspace.js` connects the agent experience.
- `data/Accenove_products_v3.json`: trusted synthetic catalog; product IDs, prices and stock originate here. The spreadsheet is its editable reference.
- `backend/main.py` and `backend/config.py`: FastAPI routes and server configuration.
- `backend/agent/`: structured model intent and validation; model output is untrusted.
- `backend/catalog/`: catalog loading, search and ranking. `backend/services/`: shopping-session and recommendation logic.
- `tests/`: offline Python tests and a mock browser smoke server. Test data must not affect a future demo wallet.
- `docs/CODE_WALKTHROUGH.md`, `README.md`, `PROGRESS.md` and `AGENTS.md`: implementation explanation, setup, verified status and permanent rules. Organizer and security documents are retained in `docs/`; `reference/` holds earlier reference material.
- Empty `.gitkeep` directories reserve possible backend modules; their existence does not mean those features are implemented.

## Proposed payment direction

Keep the existing stack. A future checkpoint should introduce a persistent backend-owned wallet and canonical cart, authenticated or securely identified demo sessions, customer-confirmed budgets, signed mandates and scoped single-use tokens. Settlement must revalidate the approved cart and perform the debit, token consumption and receipt in one database transaction. Use integer paise, the trusted catalog and simulated payments only. The treatment of the existing demo discount and stock persistence needs review before implementation. Do not deploy without an approved environment.
