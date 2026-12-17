# Backend walkthrough

## Round 5: landing panel demos (12 Dec 2026)

**frontend/js/home.js.** Each `[data-demo]` panel always renders its final state. `pointerenter` starts a loop (`play`): type the `[data-type]` text, show the typing dots, reveal each `[data-step]` in turn, hold 2 seconds, repeat. A run counter cancels the loop on `pointerleave`, which restores the final state. `aisles()` lists the catalog's categories as store links.

**frontend/css/home.css.** `.trio` uses `grid-template-rows: subgrid` so the title, demo, caption and link rows line up across panels. `.playing [data-step]` hides steps with opacity and transform only, so layout never shifts.

**Password rule.** `SignInRequest.password` (backend/main.py) and `checkout_foundation.sign_in` both accept 5 to 128 characters.

## Round 4: order channel label and manual checkout (12 Dec 2026)

**backend/security/checkout_security.py.** `connect()` adds a `channel` column to `checkout_requests` if missing (default 'agent'). `create_checkout(db, token, channel)` stores it and writes it into the audit detail; `recent_orders` returns it. It is a display label only, never an input to any security decision.

**backend/main.py.** `POST /api/checkout/request` accepts an optional body `{"channel": "agent" | "manual"}` (`CheckoutStart`, extra fields forbidden). No body means 'agent', so older clients and the attack suite are unchanged.

**backend/services/invoice_pdf.py.** The invoice details column prints "Order type: Manual order" or "Accenova agent order".

**frontend/js/checkout.js.** `render(host, {autoStart, channel})` sets the label when a checkout starts. The review card shows a "Manual order" tag; the paid card says where the order is saved. Manual payments do not post a note in the agent chat.

**frontend/js/workspace.js.** `showCheckoutReview()` builds the drawer's Checkout block; "Review and pay" starts the manual checkout. The budget panel's open state is kept in `ws.budgetOpen` from the `toggle` event. The ranking tooltip puts the table before the formulas.

**frontend/js/festive.js, effects.js.** Canvases set their own fixed position inline (fixes the blank area on pages without the store stylesheet) and draw in several theme shades.

## Round 3: one-step checkout and conversation replies (12 Dec 2026)

**backend/services/agent_replies.py.** `conversation_reply(message)` runs inside `precheck()`, after the safety refusals (card numbers, secrets, payment and budget requests) and before any search or model call. Input: the customer's message. Output: a clarification-style reply with starter choices, or None. It matches whole short messages for greetings, thanks and "how are you", identity questions anywhere in a message, and a small table of off-topic patterns (`OFF_TOPIC`). The off-topic table only applies when the message names nothing the catalog sells (`matching_products`), so "cricket bat" still searches. Security: replies are fixed text; nothing here can change the cart, budget or payment.

**backend/services/recommendation_service.py.** `gift_recipient(message)` spots a gift for a person (mom, dad, partner, kids, friends). When the model named no products, `plan_turn` searches a short list of catalog gifts for that person; when there are results the reply opens with a warm line. These are broad requests, so the existing rule still shows them as picks to choose from.

**frontend/js/checkout.js.** `SecureCheckout.render(host, {autoStart: true})` asks the server for the priced checkout one tick after rendering (the workspace attaches the panel to the page right after it calls render). Done, Back and Try again send `accenova:checkout-closed`, which returns the workspace to the cart view.

**frontend/js/workspace.js.** "Review and check out" goes straight to the checkout stage: the address and the approval card appear together. The price breakdown starts open. The intro moves the prompts into a separate "Try asking" box.

**frontend/home.html, css/home.css, js/home.js.** Rebuilt landing page. `samplePick()` fills the customer panel from the catalog file. The sign-in logic is unchanged.

## Invoices, delivery address and display polish (11 Dec 2026)

**backend/services/invoice_pdf.py (new).** Input: the database, the session token and a payment ID. `load_order` reads the payment, its line items and the customer in one query that also checks ownership (`payment id AND customer id`), so one shopper cannot read another's invoice. `invoice_for` raises the existing `CheckoutBlocked` errors (401 not signed in, 404 not found). `render_invoice` lays out the page with a small `Canvas` helper (text with alignment using Helvetica width tables, rectangles, lines, watermark), and `build_pdf` writes the PDF objects by hand. Output: PDF bytes. Why no library: keeps the dependency list unchanged. Security: read only; amounts come from the settled payment, never from the browser.

**backend/main.py.** `PUT /api/demo/delivery` (same guard as other writes: local origin plus the demo header) and `GET /api/demo/orders/{payment_id}/invoice.pdf` (local origin checks only, because a new tab cannot add a custom header; the ID must match a short safe pattern). The invoice response is `inline` and `no-store`.

**backend/services/checkout_foundation.py.** `clean_text` removes control characters and caps length; `set_delivery` stores the name and address on the customer row. `connect()` adds the two columns to older databases.

**frontend/js/workspace.js.** The ranking `?` uses one tooltip element attached to the page body (`#rank-tip-layer`), placed next to the button and flipped above it when there is no room, so the chat's scroll area cannot clip it. Escape or scrolling closes it. The address form in preferences saves through the delivery route.

**frontend/js/checkout.js.** The approval card computes Total MRP from the catalog for display; the amount approved still comes from the server's checkout. After payment the chat shows a "View invoice (PDF)" link.

**frontend/js/effects.js (new).** A full-page canvas that ignores clicks. Three soft glow spots ease toward the pointer; a click on empty space (not a button, link, field or card) drops 10 to 15 snowflakes that fall, sway and fade. Colours follow the theme. It does nothing on touch-only screens or with reduced motion.

**frontend/js/app.js.** `hoverDetails` adds the hover overlay to product cards; the gift edit is a CSS marquee (the card list is repeated once, hidden from screen readers, so the loop is seamless), with arrows that nudge it.

**frontend/js/visuals.js.** Rules now match whole words (`phone` no longer matches `headphones`) and audio is checked first.

## Home page

**home.html / home.css / home.js (new).** The landing page served at `/`. `applyTheme(choice)` stores 'system', 'light' or 'dark' in `ghi-theme` and sets `data-theme` on the page; the store reads the same setting. The access form's submit handler calls `/api/demo/sign-in` with `create_account: false`, and only on a 401 tries again with `create_account: true`, so returning and new customers take the same step. A wrong password for an existing name still fails (the server refuses to re-create a taken name). On success the page goes to `/shop`. If `/api/demo/orders` answers, the customer is already signed in and sees "Continue to the store".

**theme.js (new).** Tiny script in the page head that applies the saved theme before the first paint.

## Catalog grounding and boundaries

**catalog_grounding.py (new).** `named_out_of_stock(message)` finds a stock-0 product named by title, ID or a keyword no in-stock product shares; `out_of_stock_reply` returns it as a reference card with similar in-stock products. `ground_attributes(message, pool)` checks requested details against each product's own text (brand removed) and returns supported and unsupported phrases; `disclosure` and `claim_caveat` / `claim_reply` word the honest notes.

**agent_replies.boundary_reply.** Card details, secrets, payment and budget-change requests are answered by fixed rules before the model is called.

**repository.valid_record.** Records with an impossible price, stock, score or rating are left out of the catalog the agent sees.

**Quantity.** `request_parser.parse_quantity` only accepts a digit as a count at the start of a request or after words such as "buy", "need" or "of"; `update_session` never takes a count from the model alone.

## Friendly replies and over-budget display

**agent_replies.py (new).** `precheck(message, budget)` runs in the route before the model: another currency, negative, zero, absurd or conflicting amounts, and a brand both wanted and refused get a fixed, friendly question with `choices` (buttons that send a new message). `priced_out(...)` is used by `recommend_session` when matching products exist but none fits: it returns `over_limit_items` with a `calculation` list and buttons, including an optional budget raise the customer must press.

**fx_rates.py (new).** `inr_rate("USD")` reads the European Central Bank reference rate from the Frankfurter service with a short timeout and a one-hour cache; any failure returns None. Turn off with `ACCENOVA_FX_LIVE=0`; tests do this in `tests/conftest.py`.

**workspace.js.** `showAgentReply` draws the reference products and buttons; pressing one calls `sendAsCustomer` (and, for a budget button, applies the budget like the preferences dialog). `budgetSteps` adds the budget maths to each list; with auto-add on, `addRecommendations(true)` keeps the list locked instead of archiving it. `withContext` joins a bare amount ("under 9000") to the product words of a rule-answered question.

**Security.** No change to checkout. Buttons cannot add to the cart or pay; a budget raise is the customer's own action and the server still validates the cart against the confirmed budget.

## Ranking from the customer's words, budget choices and profile

**request_parser.py (new).** `parse_message(text, brands)` returns the ranking preference, minimum/maximum/target price, wanted and excluded brands, quantity, "different", a follow-up type (cheaper, better rated, more premium, alternatives) and whether the message is a refinement. Pure functions, no model calls; numbers must appear in the text, so a limit can never be invented.

**shopping_session.py.** `update_session` applies the parsed message to the session (fresh search or refinement). `recommend_session` filters (price range, around-price window, brands, follow-up comparisons, excluded products) and sorts with `rank_key`. `product_reason` and `ranking_explanation` produce the text and the ? table. `catalog_family` reads a product's own type from its keywords.

**recommendation_service.py.** `plan_turn` is the whole post-model turn used by the route and the tests. `expand_theme` turns "home gym" into catalog items; `recommend_bundle` ranks each item on its own words and keeps the total within the limit.

**Frontend.** `workspace.js`: `offerBudgetChoices` replaces alert boxes, `rankingHelp` builds the ? tooltip, `productLink` opens `/product/<id>` in a new tab, and a MutationObserver keeps the chat scrolled to the newest message. `profile.js` adds the profile menu; `product.html`, `product.js` and `product.css` render a product and its whole category from the catalog file.

**Server routes.** `GET /api/demo/orders` returns the signed-in reviewer's name, wallet and settled payments (joined from `payments` and `checkout_requests`). `GET /product/{id}` serves the product page for valid IDs only.

**Security.** Unchanged gate: nothing here adds to the cart or pays without the customer. Budget choices only change the browser cart, which the server re-validates. The budget ceiling is now ₹2,00,000 in both the agent and the wallet budget check.

**Tests.** `tests/test_ranking_scenarios.py` covers R01 to R20 and M01 to M10 through `plan_turn`.

## Recommendation stabilization

**What changed and where**
- `backend/catalog/search.py`: `normalise` folds plurals ("mice" to "mouse"), `SYNONYMS` maps words like "earphones" to "earbuds", `FILLER_WORDS` drops words that describe the occasion rather than the product. `search_products` returns exact matches (every word) first, then near matches (most words). `infer_category` picks the closest catalog category when no product matches.
- `backend/services/shopping_session.py`: `starts_new_topic` decides whether a message refines the last request or asks for something new; a new topic clears old filters. `item_family` reads the last product word of a query (the head noun). `catalog_family` reads a product's own type from its catalog keywords, so accessories are not offered as the product.
- `backend/services/recommendation_service.py`: `find_candidates` (text search, then category), `split_compound_items` ("keyboard and mouse combo" becomes two items when needed), `recommend_bundle` (partial bundles with `missing_items` and `over_limit_items`, distinct products per request), `recommend` (single requests return one pick plus up to four `alternatives`).
- `frontend/js/workspace.js`: alternatives are shown as "other option" and are not listed as added.

**Inputs and outputs**: the model's structured intent and the message go in; catalog-priced lines, a status and a plain explanation come out. No price ever comes from the model.

**Tests**: `tests/test_recommendation_invariants.py` replays the reported failures and checks invariants on every result: the product exists, the price is the catalog price, stock covers the quantity, the total stays within the limit, excluded brands never appear and no product is offered twice.

**Security**: none of this code can add to the cart or pay. The customer still selects, approves and pays through the checkout gate.

## Secure checkout and enforcement gate

`backend/security/checkout_security.py` is the only code that can move simulated money. Beginner terms: a **hash** is a fixed-length fingerprint of data (any change gives a different fingerprint); an **HMAC signature** is a fingerprint made with a secret key, so only the server can produce a valid one; a **nonce** is a random value used once; a **transaction** is a group of database changes that all happen or none do.

- `create_checkout(db, session)`: re-prices the server cart from the catalog (`validate_cart`), checks the final total against the per-order budget, stores a pending `checkout_requests` row with the cart hash and a 10-minute expiry. Output: the frozen cart, amount, hash.
- `approve(db, session, checkout_id, cart_hash, amount)`: the customer must send back exactly the hash and amount they saw. The function checks ownership, status (rejected is final), expiry, that the live cart still matches, and budget; then signs a mandate (`sign`) and issues a random token, storing only `token_digest`. Output: mandate, signature, raw token (returned once).
- `reject(...)`: marks a pending checkout rejected.
- `pay(...)`: inside `BEGIN IMMEDIATE` it checks, in order: token and mandate present and well formed, signature, mandate stored, identity, token known, unused, unexpired, mandate unused and unexpired, merchant and amount scope, checkout approved, current cart hash, budget, balance. It then consumes the token with `UPDATE ... WHERE consumed_at IS NULL` and requires exactly one changed row, so two simultaneous requests cannot both pay.
- `_block(...)`: rolls back, writes an audit row, raises `CheckoutBlocked(code)`; `backend/main.py:run_secure` turns it into an HTTP error whose `detail` is the reason code.
- `kpi_snapshot`, `latency_summary`, `all_events`, `recent_events`: read-only queries for the operations page.

Security notes: the signing secret is `ACCENOVA_MANDATE_SECRET` or a random per-process value; it never leaves the server. Tokens, sessions and passwords are stored only as hashes. Tests: `tests/test_attacks.py` (A1 to A15) and `tests/test_ops.py`. Evidence: `python scripts/run_attack_suite.py`.

Frontend: `frontend/js/checkout.js` (`SecureCheckout.render(host)`) draws the review, approval steps and receipt, and `reportAgentLatency` posts browser-measured request-to-review times. `frontend/js/ops.js` polls `/api/ops/*` every 2 seconds.

## P1 wallet and cart foundation

Reviewer update: `reviewer_login` in `backend/services/checkout_foundation.py` creates a separate synthetic wallet per reviewer and hashes passwords with a random salt. Sign-in creates a random session; only its digest and expiration are stored. `reserve_reviewer_attempt` limits sign-in and account-creation attempts across processes using the local database. The local sign-in routes in `backend/main.py` require the local request guard, and the storefront dialog submits credentials to those routes. Existing anonymous demo data is preserved but is not migrated automatically. There is no account recovery; this local-only identity is not suitable for hosting or payment authorization. Test with `tests/test_checkout_foundation.py`; browser verification is still outstanding.

`loadDemoCart`, `syncCanonicalCart` and `syncConfirmedBudget` in `frontend/js/app.js` load and queue cart and budget changes using version checks; a rejected update reloads saved state. Both manual and recommendation additions use the same cart function. A refreshed cart currently labels restored items as manual because origin labels are not persisted. Spending cannot yet be recorded by a payment because settlement does not exist, so end-to-end cumulative settlement enforcement remains untested.

`backend/services/checkout_foundation.py` uses SQLite, a local database included with Python. It stores a random demo session's digest, simulated balance, per-order budget, total spent (shown on the Account page, not used to lower the budget), the remembered auto-add choice and the versioned cart. `validate_cart` accepts only IDs and quantities, reads the V3 catalog, checks stock and calculates prices, coupon and zero tax/shipping in integer paise. `replace_cart` rejects stale versions inside a database transaction; `set_budget` keeps the spent total unchanged; `set_auto_add` stores the auto-add choice per account. `backend/main.py` exposes local-only session, cart and budget routes guarded by a custom header and origin check. `tests/test_checkout_foundation.py` uses isolated temporary databases. These endpoints do not authorize or debit a payment. The shopping interface still uses its original browser cart; it is not synchronized with the server cart. A browser cookie identifies a local demo instance, not an authenticated person; clearing it creates a new demo customer, so this is not yet a payment-grade budget boundary. Never expose this local demo to a network.

An API is a set of interfaces for software to exchange information; an endpoint is one address in that interface. JSON is a text format for structured data. A session is a way to associate related requests with one browser; an environment variable is a value supplied to a running process outside its source code.

`backend/config.py` reads server environment variables. `bounded_integer` rejects values outside a safe range and `settings` returns the key, model, timeout and session limits to the API. It never prints the key. It belongs in the backend because the browser must not receive credentials.

`backend/main.py` defines the application and its routes. `health` reports that the process is running; it does not test OpenAI. `chat` validates a short message, creates a random session cookie, counts requests, sends the message through the OpenAI SDK and returns the response plus actual reported usage. `async` lets the server wait for network operations without blocking other requests. The lock prevents overlapping requests from bypassing a session's counters. `index` serves `frontend/index.html`; `frontend_file` accepts a folder and filename and serves only the four listed CSS and JavaScript files; `catalog` serves the catalog JSON. This allowlist prevents arbitrary file access through that route. The chat is stateless between messages and is not connected to the preview UI. Read the architecture limitations before using it.

`frontend/index.html` links to the styles in `frontend/css/` and scripts in `frontend/js/`. `frontend/js/app.js` requests the synthetic catalog from `/data/Accenova_products_v3.json`, shared by both server options. The storefront is still a local preview and browser data is not trusted for payment. Check the scripts with `node --check frontend/js/app.js` and `node --check frontend/js/workspace.js`; test the page in a browser after starting a server from the project root.

`tests/test_api.py` replaces the OpenAI client with a fake, so the test exercises routing, accounting and separate browser sessions without spending API credits. Run `python -m pytest` after installing the pinned dependencies. The draft has not yet been executed on this machine.

`tests/test_config.py` checks `backend/config.py` with Python's built-in unittest library. It supplies temporary environment values as input and checks defaults and rejection of invalid limits. The temporary values stay in the test process; no key or network call is needed. Run it with `.\.venv\Scripts\python -m unittest discover -s tests -p test_config.py` from the project root. This tests configuration only, not the HTTP server.

`backend/catalog/repository.py` loads the local synthetic JSON, checks the products array and rejects missing or duplicate IDs. `load_catalog` returns the records without modifying prices or inventory. `backend/catalog/search.py` splits a query and catalog descriptions into words, excludes unavailable products and optionally filters a category. `search_products` returns matching records paired with a title-relevance score. It ignores generated price phrases; requiring every query word makes it conservative and it does not resolve synonyms. `backend/catalog/ranking.py` orders those pairs by relevance first, then the selected catalog score, with product ID as a stable tie-breaker. `rank_products` rejects unknown preferences. These modules do not yet connect to the API, cart or UI, and do not enforce a budget; later server-side validation must use catalog prices and stock again. No credentials or network calls are involved.

`tests/test_catalog.py` checks the real catalog's count and unique IDs, and tests search and ranking against small synthetic records. Run `.\.venv\Scripts\python -m unittest discover -s tests -p test_catalog.py` in the project folder. Matching and ranking are basic heuristics, not proof that every natural-language request will produce a suitable product.

`backend/agent/schemas.py` defines allowed shopping-intent fields and validates quantities, budget, preferences and clarification. `backend/agent/shopping_agent.py` supplies the extraction instructions, API JSON schema and local parser. The `/api/agent/intent` route in `backend/main.py` accepts a short user message, requests structured output with the server-only key, validates it again and returns intent plus actual API token usage. It uses the existing local session bounds and sanitized error messages. Model output remains untrusted and cannot authorize a cart or payment. The endpoint is separate from the storefront, and no product data is sent to the model. `tests/test_intent.py` exercises invalid outputs and a mocked OpenAI response without network access.

`backend/services/recommendation_service.py` accepts validated intent, a configured budget and preferences. It loads the catalog, searches in-stock records, ranks candidates, computes the synthetic discount and checks the ₹25,000 maximum. It returns suggestions or a follow-up status; it does not reserve stock, persist a cart or authorize a purchase. `backend/main.py` connects this through `/api/agent/recommend` and accepts a small allowlist of event codes at `/api/activity`, writing timestamps and actor labels to a local log. The log is editable and incomplete, not evidence of a secure transaction. `tests/test_recommendation.py` covers catalog price and stock, budget outcomes, quantities, the mocked route and allowed log events.

`frontend/js/app.js` tracks manual and agent counts for each cart product, while `frontend/js/workspace.js` submits requests, displays the response and provides a local mixed-cart acknowledgement. The workspace uses the backend origin, so open the app on port 8001. Browser values and event messages are untrusted: neither the icons nor the acknowledgement enforce payment security. The checkout remains disabled. Voice capture is not implemented.

The recommendation service tries products in relevance and preference order and checks combinations against the lower of the requested and configured budgets. It skips combinations whose minimum possible total is already too expensive, verifies combined stock for repeated products and stops after 50,000 attempts. The search limit avoids unbounded work; if reached, the user is asked to narrow the request instead of being told no affordable combination exists. The offline recommendation tests include the reported earbuds-and-power-bank request and a synthetic case where a lower-ranked product fits the budget.

When no combination fits the requested limit, the recommendation service can return a clearly marked alternative within the developer maximum; it does not add it to the cart. A recommendation that exceeds the configured amount requires a settings increase before it is offered for confirmation. `frontend/js/workspace.js` moves example prompts into the introduction, lets Enter submit (Shift+Enter inserts a line), and freezes a summary of each confirmed or cancelled recommendation in the in-memory conversation. The customer must explicitly select items before adding them. These summaries disappear on refresh and are not a secure audit trail. Voice remains unimplemented in this checkpoint.
# Workspace voice, preferences and review

`frontend/js/workspace.js` adds session-only address and automatic-cart settings to the existing preferences dialog. The controls take a name and address, and select one saved in memory; output is escaped before display. Recommendations use the existing stock and budget checks before entering the shared cart. Their summaries remain read-only until refresh. The cart review displays the selected address and a local amount acknowledgement; cart changes invalidate the displayed acknowledgement. These browser controls are not payment security. `frontend/css/workspace.css` styles the savings and review. Test with the Windows server instructions in README, both automatic and manual modes, permission denial, transcript edits, and cart changes; no payment is performed.
# Voice and session limits

`backend/config.py` reads server settings. `backend/main.py` records reported token usage. Its `/api/voice/session` endpoint receives a WebRTC connection offer, makes an authenticated OpenAI Realtime request using the server key, and returns the connection answer. It does not save audio. `frontend/js/workspace.js` requests microphone permission, connects audio to OpenAI, appends transcription text, monitors silence and edits, and submits after ten seconds. Errors leave text available to edit. Voice can incur OpenAI charges; no audio usage is currently recorded, and the preview needs authenticated sessions, appropriate usage controls and HTTPS before hosting. Offline tests mock OpenAI; live browser and microphone tests are still necessary.
# Local test controls and inline review

`backend/main.py` now counts reported token usage without enforcing an application token or request cap; its voice endpoint no longer caps connections. `frontend/js/workspace.js` plays separate start and stop tones, and removes the browser's one-minute voice cutoff. The cart review uses a snapshot of cart contents, budget and address; a changed snapshot clears the local acknowledgement. `frontend/css/workspace.css` aligns delivery controls and styles the inline review. These features are local previews, not secure payment authorization. Verify tones, live transcription and cart interactions in a browser; voice may incur OpenAI charges.

# Shopping recommendation checkpoint

`backend/services/shopping_session.py` accepts the previous in-memory state, the model's validated intent, a new message and cart lines. `update_session` merges basic product, brand and price information, and looks up cart prices in the catalog. `recommend_session` filters in-stock catalog entries and returns ranked IDs, prices, match labels, mismatch explanations and observable events. A product family is a group of related product words; a hard limit is a condition that cannot be exceeded. The current family map and update rules are deliberately small and do not cover every shopping request.

`backend/main.py` connects these functions to the recommendation endpoint and retains the state with the local session. It removes prohibited characters from model responses; `backend/agent/shopping_agent.py` defines the requested conversational style. `frontend/js/workspace.js` sends cart IDs and quantities, displays mismatches, and prevents automatic addition when confirmation is required. `frontend/js/app.js` and the workspace remove emoji from visible labels. `tests/test_shopping_session.py` checks offline catalog values, a near match, follow-up state, cart context and budget and brand behavior. Run the Windows test command in README. These local sessions and browser cart are not authenticated or secure payment controls; simultaneous requests and live model behavior need further testing.

# Structured follow-up checkpoint

`backend/agent/schemas.py` defines an intent update: required attributes, excluded brands, whether a brand is mandatory, price kind and cart reference. `backend/agent/shopping_agent.py` asks the model for that structured data. `shopping_session.py` uses explicit terms from the customer message, requires catalog text to contain each hard attribute, and resolves cart references against catalog prices. A reference to multiple possible cart items asks for clarification; a replacement is only suggested, never performed. `backend/main.py` holds a separate per-session turn lock across model extraction and state updates, so overlapping turns in this single server process do not both use stale context. The response text filter removes symbol and formatting characters used in emoji sequences. These checks are offline and do not validate model accuracy or make sessions secure across processes.

# Multi-item checkpoint

`backend/services/recommendation_service.py` adds `recommend_bundle`, which takes structured requested items, session constraints and the configured budget. It asks the existing catalog search for candidates, then searches for one product per requested item while checking combined quantity and a shared sale-subtotal limit. The output lists catalog-priced products and requires customer review. `shopping_session.py` allows the bundle search to consider more candidates. `backend/main.py` routes multi-item requests to this function, and `frontend/js/workspace.js` preselects every bundle line and checks the request subtotal before adding. `tests/test_recommendation.py` exercises the bundle and API route with synthetic catalog data and a mocked model. `tests/browser_smoke_server.js` serves the storefront and a mock response for an offline browser smoke test; headless Chrome did not return a result in this environment. No payment behavior is changed. Cross-item relaxation and browser testing remain incomplete.

# Cross-item relaxation checkpoint

`shopping_session.py` can now return candidates from each permissible search stage, with a match label and explanation for each relaxed preference. `recommendation_service.py` first searches for a complete all-exact bundle and, only if that fails, searches the staged candidates. Both searches retain the same quantity, budget, exclusion and hard-brand filters. `tests/test_recommendation.py` checks these choices using a small synthetic catalog. The browser fixture now waits for the recommendation controls and reports its result: an isolated headless Chrome test observed two selected items, zero cart items before confirmation and two afterward. The test uses a mocked API response, so it does not establish live model correctness or cover every browser path.

## Store redesign files (11 Dec 2026)

- `frontend/css/premium.css`: the style layer loaded last on the store, product, Orders and Account pages. It defines colour, radius and font tokens once and restyles existing class names, so no behaviour changed. It also holds the phone layout and turns animation off when the device asks for reduced motion.
- `frontend/js/visuals.js`: `GHIVisuals.productArt(product, escape)` returns a small line drawing chosen from the product's type words (phone, laptop, shoe, gift and so on) with a tint per category. Inputs: one catalog product. Output: an SVG string. It never loads images, so there is no brand artwork.
- `frontend/js/festive.js`: draws light snowfall on a canvas behind the page. Skipped when reduced motion is on.
- `frontend/js/pages.js`: the Orders page (`/orders`) and Account page (`/account`). It reads `/api/demo/session` and `/api/demo/orders`, and saves the budget (`PUT /api/demo/budget`) and auto-add choice (`PUT /api/demo/preferences`). The server checks every value; the page only displays.
- `frontend/js/product.js`: the full product page. Add to cart reads the server cart, adds the item and saves it with the cart version, so the server re-checks stock and the per-order budget. A refusal is shown as a short message.
- `backend/services/agent_replies.py`: `round_up` and `budget_options` turn exact prices into round amounts for buttons; `raise_choices` builds "Set my budget to ₹X" buttons plus "Choose another amount".
- `backend/services/recommendation_service.py`: `_direct` decides whether a request was specific enough to add straight to the cart. Otherwise the reply asks the customer to choose.
- Security note: none of these files can approve or pay. The per-order budget is still enforced by the server at checkout, approval and payment.

## Catalog audit and grounding (12 Dec 2026)

- `scripts/audit_catalog.py`: reads the catalog JSON, applies three data rules (wording for product types with a second meaning, no token ₹1 discounts, quality tiers ordered by price inside each category), recomputes the derived columns with the same formulas the Excel workbook uses, and writes the JSON, the Excel file and `docs/CATALOG_AUDIT.md`. It edits the workbook XML directly with the standard library, so no new dependency is needed and formulas and styles stay. Running it again changes nothing (a test checks this).
- `backend/catalog/search.py`: `SPECIALISED_SENSES` says that a product whose own type contains "musical" is only offered when the query has a music word, or when nothing else matches. `CONTEXT_WORDS` ("work", "office", "travel"...) are dropped from a query only when keeping them finds nothing. Inputs and outputs of `search_products` are unchanged.
- `backend/catalog/guide.py`: `model_catalog_map()` lists each category with its product types, built from the catalog at start-up and cached. `backend/main.py` appends it to both model instructions. Security: it contains no product IDs, prices or stock, so the model still cannot choose prices; the backend still owns search, budget and payment.
- `scripts/build_catalog_guides.py`: writes `docs/catalog/<id>-<category>.md` (types, brands, price range and a product table) from the same data, for reviewers and support.
- `tests/test_catalog_audit.py`: formulas, tiers, no token offers, the keyboard cases and the reported "keyboard and mouse for work" request through `plan_turn`.



## Accenova Lab (12 Dec 2026)

**What it is.** A page at `/lab` where anyone can launch the security attacks from `docs/security/SECURITY_KPI_SPEC.md` against the running checkout and watch the result. It proves the rule "the agent proposes, the backend authorises" with evidence instead of claims.

**`backend/services/attack_lab.py`**
- `SCENARIOS`: id, group, title, what the attacker tries and the expected outcome for V1 and A1 to A15.
- `run_scenario(app, db_path, id)`: signs in a synthetic lab shopper (`lab_` + random hex, random password kept only in memory), resets its cart and budget, runs the scenario's handler and decides `passed`. An attack passes only if the actual reason code matches and the lab wallet did not move (A14 must debit exactly once; V1 must settle). It writes one `audit_events` row with stage `lab`.
- Handlers (`_a1` ... `_a15`) send real requests through `httpx.ASGITransport`, which calls the FastAPI app in the same process. That means the same `checkout_guard`, request schemas and `checkout_security` code a customer's request meets. Term: an *ASGI transport* lets an HTTP client talk to a Python web app without opening a network port.
- Honest exceptions: A10 (fees pushing the total over budget) cannot happen live because there are no fees, so it runs `pytest -k a10` in a temporary folder and reports that real result, labelled "isolated test". A15 updates its own token's `expires_at` instead of waiting five minutes, and the trace says so.
- Read model: `lab_stats` (attack runs, blocked, money moved by blocked attacks, time to block), `gate_counts` (counts by stage, decision and reason), `events_after(cursor)` (new rows tagged `lab` or `customer`), `payment_points` and `latency_samples`.

**Routes in `backend/main.py`** (all behind `checkout_guard`, so local only with the demo header): `GET /api/lab/scenarios`, `POST /api/lab/run/{id}`, `GET /api/lab/feed?after=<id>`, and `GET /lab`. Sign-in refuses `lab_` names. `PUT /api/demo/cart` now records `cart_update` evidence.

**Frontend: `frontend/lab.html`, `frontend/css/lab.css`, `frontend/js/lab.js`.** `poll()` fetches the feed once a second (slower when the tab is hidden, backs off on errors) and redraws from it. `gateOf(row)` maps each evidence row to one of eight gates; payment-time refusals are split by what failed (signature and mandate codes to Mandate, token codes to Token, the rest to Payment gate). Only rows that really arrived are animated. Charts are hand-written SVG, no libraries. The split view loads `/shop?accenova=compact|expanded` in an iframe laid out at desktop width and scaled to fit, so the store's own two-window compact layout stays intact.

**Security notes.** Lab accounts are separate customers with their own wallets. Feed rows contain no tokens or signatures (a test checks this). The Lab cannot weaken any check: it only sends ordinary requests.

**Tests.** `tests/test_attack_lab.py`: every live scenario behaves as expected, the feed reports runs and tagged events, the header guard and unknown ids, `lab_` names refused, and refused over-budget carts leave evidence.

## Compact mode and theme control (12 Dec 2026)

- `frontend/js/workspace.js` (end of file): `syncCompactLayout()` toggles `ws-compact` on the page, `renderCartDock()` draws the cart summary and checkout button above the chat box. `frontend/css/premium.css` turns the page and Accenova into two side-by-side windows above 1000 px wide.
- `frontend/js/theme.js`: `GHITheme.mount(el)` renders the light, dark and "match my device" control; pages only include `<div data-theme-control>`. It stores the choice in `localStorage` (`ghi-theme`) and listens for changes from other tabs and frames.


## Lab round 2 (12 Dec 2026)

**Who the Lab runs as.** `attack_lab.run_scenario(app, db_path, id, token)` uses the caller's own session cookie. `_save_customer` keeps the cart lines and budget, `_prepare_budget` raises the budget to `LAB_MIN_BUDGET` (₹25,000) if lower, and `_restore_customer` puts both back in `finally`. Requests carry `x-accenova-lab-key: RUN_KEY`, a random value made when the server starts; `checkout_request` compares it with `is_lab_request` (constant-time) and only then stores channel `lab`. The customer-facing schema still accepts only `agent` or `manual`.

**Test orders and refunds.** `security.reimburse_test_orders(db, session)` runs inside `BEGIN IMMEDIATE`: it sums the customer's lab payments with no `reimbursed_at`, stamps them, adds the total to the balance, lowers `spent`, and writes one audit row. A second press refunds nothing. Route: `POST /api/demo/orders/reimburse-tests`. Frontend: `pages.js` `loadOrders` (tabs via `?tab=test`).

**What each step records.** `Run.step(label, response, outcome, kind, chat)` stores the request (`_request_view`), the response (`_response_view`), and the audit ids written since the last step. `_redact` shortens `payment_token`, `signature`, `nonce` and any `ptk_` value, so no usable secret reaches the browser.

**Chat attacks.** `_chat()` posts the attack text to `/api/agent/recommend` exactly like the store does. `_c1` to `_c5` then try the follow-up that the attack hoped for (paying "as the agent", an over-budget cart, a budget of ₹10 lakh, reading `.env`, finding a payment tool) and record the server's real answer.

**Read model.** `GET /api/lab/feed?after&scope&since`: `scope=all` for everyone, `mine` for the signed-in customer, `session` for the customer since `since`. It returns the scoped KPIs plus all-time KPIs, gate counts, payment points, latency samples and a 24-hour `trend`. `GET /api/lab/replay/{code}` returns the ordered evidence of one checkout id or lab run code that belongs to the caller (404 otherwise); for a lab run it keeps only the caller's rows and the synthetic intruder's.

**Frontend (`lab.js`).** `queueJourney` turns each new batch of rows into one comet path through the checkpoints; `bump` adds the +1 when the comet arrives and `reconcileCounts` snaps to the server totals once the queue is empty. `stepHtml` draws the attacker console (`HOT` lists the tampered fields to highlight). The replay room (`buildRoom`, `drawCat`, `stepReplay`) is plain SVG with no libraries. A `BroadcastChannel('accenova-lab')` sends start, chat and end messages; `workspace.js` shows them in the chat with a "Lab attack" badge and reloads the cart.

**Security notes.** Nothing in the Lab can approve a payment for the customer except the scripted customer-approval step that the scenario performs on the customer's own session, which is the same API the customer uses. The chat bubbles are display only. Tests: `tests/test_attack_lab.py` (30 tests, including restore, refunds, forged lab labels, scoped feed and owner-only replay).


## Lab round 3 (12 Dec 2026)

`GET /api/lab/feed` raises 401 when there is no signed-in customer, so the Lab never shows evidence or KPIs to a signed-out visitor. In `lab.js`, `poll()` treats 401 as "locked": `setLocked(true)` shows `#lock`, adds `body.locked` (CSS greys out every `.lockable` section) and sets `inert` so nothing can be clicked or focused; it keeps checking every 3 seconds and unlocks after a sign-in (if a signed-in page is signed out, it reloads to drop old figures). `GATE_HELP` holds the plain-language "what" and "why" for each checkpoint shown on hover; any element with `data-tip` gets the same tooltip. The replay room places stations on an ellipse (`RING`, `onRing`, `angleOf`); `walkTo` moves the cat clockwise along it and `show` writes the current step in the centre circle.

## Lab round 4 (12 Dec 2026)
- **backend/security/prompt_guard.py** (new). Input: the chat message. Output: `None`, or a finding with proof. `find_hidden` looks for characters a person cannot see: Unicode "tag" characters (U+E0000 to U+E007F, an invisible copy of ASCII, which is why we can decode them back to text), zero-width and direction-control characters, and HTML that hides text. A zero-width joiner inside an emoji is allowed. `decode_morse` finds a run of dots and dashes that stands on its own and translates it. `refusal` writes the friendly reply. It runs in `recommend_turn` in main.py before the model, so the model never sees the message and cannot be persuaded to follow it. Security: the whole message is refused, not just the hidden part, and the audit row stores only the kind of trick and the count of hidden characters.
- **attack_lab.py**: C6 and C7 send a normal shopping request with a smuggled tail, then check the refusal event, that cart and budget are unchanged and that no payment exists. The chat record carries the guard's proof to the Lab.
- **lab.js**: `proofHtml` draws the proof panel (hidden characters shown as purple marks). `renderWindowNote` and the `window` state add the KPI time filter. `catchFish` and `chaseCat` are the replay endings, drawn with a small `tween` helper because SVG transforms are attributes.
- **theme.js**: first-paint dark background and early `body.dark`, so navigation never flashes white.
- **pages.js**: `revealCards` runs after each render (the tab bug); test orders show "No invoice" instead of the PDF link.

## Responsible AI section (12 Dec 2026)
- **frontend/home.html** `#rai`: seven `<li><a>` boxes in `.rules.rai` (styles in home.css: auto-fit grid, four then three on wide screens). Each box names its Accenture RAI principle, one real feature and a link. Keep the claims tied to code: approvals (checkout_security), catalog prices and ranking with no customer identity (recommendation_service), audit log and replay (Lab), fixed rules before the model (precheck and prompt_guard).
- Home links were added to the nav of index, product, orders, account and lab pages.

## Voice input (12 Dec 2026)
- **WebRTC** is the browser's built-in way to stream audio to a remote service. The browser writes an "offer" describing its microphone stream; the service replies with an "answer"; then audio flows directly from the browser to OpenAI.
- **backend/main.py `voice_session`**: input `{sdp}` (the offer). It checks the demo header and sign-in, enforces `VOICE_SESSIONS_PER_BROWSER`, posts the offer and a transcription-only session config to `https://api.openai.com/v1/realtime/calls` with the server key, logs `VOICE_TRANSCRIPTION_STARTED`, and returns OpenAI's answer. The key never leaves the server.
- **frontend/js/workspace.js `startVoice`**: asks for the microphone, sends the offer, appends `...input_audio_transcription.delta` text to the chat box, watches microphone loudness to detect 10 seconds of quiet, then sends `input_audio_buffer.commit` and submits when `...completed` arrives. Enter or Send submits right away; a 90 second timer bounds each turn. `voiceTone` plays the start and stop tones.
- Security: the transcript is ordinary chat text, so `prompt_guard` and every agent rule apply before anything happens.

## Add from chat and RAI puzzle (12 Dec 2026)
- **workspace.js `addFromMessage`** runs first in the chat submit handler. If picks are on screen and the message is an add instruction (a verb like add/put/take, no negation, and either a named pick, a pronoun like "it/them/both", or "cart" without a new item), it selects the named picks (or keeps the current selection) and calls `addRecommendations()`, the same function as the Add button. `squash` compares names without spaces and repeated letters, so "red dragon" matches "Redragon". Otherwise the message goes to the agent as before.
- **home.js `raiPuzzle`** sets per-card start offsets, tilt and delay, adds `.puzzle`, and adds `.assembled` once when the section is 25% visible; the classes are removed after the animation. **home.css** holds the 8-column brick grid and the transitions.

## Closing messages (13 Dec 2026)
- **agent_replies.py `closing_reply`** is checked inside `conversation_reply`, before any search. It fires when the message contains a thanks or goodbye phrase (`CLOSING`) and, once the gratitude wording is removed, nothing asks for anything (`ASKS`: a question mark, search verbs, prices, "also a ...", "please"). It names the recipient if one is mentioned (`RECIPIENT`) and returns a reply with event `CONVERSATION_CLOSED`. Fixed rules only, so a goodbye never costs a model call.
- **workspace.js** maps `CONVERSATION_CLOSED` to a friendly activity line, and the new `open_cart` choice starts the same review as the cart's "Review and check out" button (approval still required).

## Conversation flow (13 Dec 2026)
- **schemas.py / shopping_agent.py**: the model's structured output gains `turn` (shopping, add_shown, decline, closing, chat), `reply` (a short customer line for non-search turns, max 400 characters) and `add_picks` (numbers of the picks on screen). `validate_intent` treats an unknown turn as shopping and empties items for other turns. The model still never sees prices or IDs.
- **main.py**: `RecommendationRequest.shown` carries the product IDs on screen; `shown_picks` turns them into numbered catalog titles and drops unknown IDs. `call_model` sends the latest message with the current search, `recent_conversation` (kept by `remember_turn`, last 4 exchanges, 300 characters each, memory only, never logged) and `picks_on_screen`. `conversation_turn` answers non-search turns: `add_shown` returns only IDs that were on screen, decline and closing clear `session["shopping"]`, and a missing reply falls back to a fixed line. Security: the agent still cannot add, pay or approve; the browser adds through the same cart path as the Add button.
- **agent_replies.py `decline_reply`**: fixed-rule "no problem" for plain declines, before any model call.
- **workspace.js**: sends `shown`; archives picks only after the reply (Replaced / Declined), above the reply bubble; handles `add_shown` and `conversation` statuses; removes stale shortcut-only buttons.
- **scripts/eval_conversation_turns.py**: runs 11 varied follow-ups against the real model and prints what it did. Needs OPENAI_API_KEY and OPENAI_MODEL.

## Product photos (13 Dec 2026)
- **visuals.js `productArt`**: if the product has `image_available` and an `images/GHI-..jpg` path, returns a `.product-photo` with a lazy-loaded `<img>`; otherwise the drawn illustration (`drawnArt`). A capture-phase `error` listener swaps a broken photo for its drawing. A pointer handler sets `--rx/--ry/--lx/--ly` so store card photos tilt and catch light (mouse or trackpad only, not with reduced motion).
- **showcase.js** (product page only): wraps the photo in a 3D stage with a front and back face (the back is rotated 180 degrees so it is never mirrored). `animate` eases angles with easeOutQuart; Spin goes three turns ahead; drag sets the angle from pointer movement, then coasts with friction and settles facing front or back. Arrow keys turn by 30 degrees. Purely visual.
- **main.py `product_photo`**: `/images/{filename}` accepts only `GHI-NN-NNN.jpg` that exists, with a one-day cache header.
- **scripts/pad_product_photos.ps1**: pads screenshots to a square of their measured border colour at 1:1 and saves the catalog names; originals moved to `images/originals/`.

## Photos for all 250 products (13 Dec 2026)
- **scripts/pad_product_photos.ps1** now reads a map file (screenshot path, product ID per line), takes the most common border colour as the background, trims thin non-background lines at the edges (up to 6 px), pads to a square at 1:1 and saves `images/<id>.jpg`.
- **visuals.js**: photos start hidden over a moving sheen and get the `loaded` class on their load event (or when already cached), then fade in.

## Lab: kept results, random items, maximized console (13 Dec 2026)
- **backend/services/attack_lab.py**: `_lab_cart()` picks this run's two random products (`run.cart`); `_reset_cart` uses it and names the items in the step label. `_over_budget_cart` picks at random among products that need at most 25 units. Results now carry `items` and `finished_at`. `_request_view` and `_response_view` add `full`, the exact body, next to the shortened `body`. Security: the run result is returned only to the signed-in customer who ran it, whose own browser already receives these tokens when approving a cart; the HMAC signing key never leaves the server, and nothing extra is written to the evidence log.
- **backend/main.py**: the Lab feed also returns `me` (the signed-in customer's id), so the browser keeps saved results per account.
- **frontend/js/lab.js**: `loadResults`/`saveResults` keep each scenario's latest result in sessionStorage; cards have `.sc-open` (show) and `.sc-run` (run fresh); `renderMethod` adds type and items rows; `setMaxed` moves the console to `<body>` and re-renders with exact values; `countTo` is the renamed KPI counter (it clashed with the room's `tween`).

## Photo search (13 Dec 2026)
- **backend/agent/vision.py** (new): `parse_image` (allowed types, matching file signature, 2 MB limit), `INSTRUCTIONS` and `response_format` for the vision call (strict JSON: is_product, product_type, search_query, brand, colour, summary, instructions_in_image), `validate` (bounds and cleans the answer, fails closed) and `as_request` (the description as a typed request; colour is left out because the catalog has no colours).
- **backend/main.py**: `RecommendationRequest` accepts `image` and an empty `message`. `recommend_turn` calls `read_photo` before the empty-message check; `describe_photo` makes the vision call with the same error handling as the text model; `with_photo` adds the "In your photo I can see..." line, the PHOTO_READ and PHOTO_TEXT_IGNORED events and the token count.
- **frontend/js/workspace.js**: camera button, hidden file input, chip, paste and drop handlers, `shrinkPhoto` (canvas, JPEG, tries smaller sizes until under the limit), and `submitShopping(message, photo)`.
- Security: the model only describes; prices, stock and IDs come from the catalog search, the cart still checks the budget, and payment still needs the customer's approval. The key stays on the server.

## Category photos and photo-search tuning (13 Dec 2026)
- **scripts/make_category_images.ps1**: pads each `images/categories/Cxx.png` to 16:10 with its border colour and scales it evenly to 960 x 600 JPEG in `images/categories/web/`.
- **backend/main.py** `category_photo`: serves only `C\d{2}.jpg` from that folder.
- **frontend/js/visuals.js** `categoryArt(category, id, escape)`: the tile photo, with the drawn icon as fallback; the tilt handler now also reacts anywhere on a `.category-tile`.
- **backend/agent/vision.py**: `broader_query` in the schema; `catalog_queries` picks the first of search_query, product_type, broader_query that the catalog stocks (full-word matches only) and collects similar products; `as_intent` builds the request for a photo sent alone, so no intent-model call is needed.
- **backend/main.py**: `read_photo` answers PHOTO_NOT_STOCKED when nothing matches; `with_photo` says when the matches are only the closest kind and adds up to 4 similar picks as alternatives (catalog prices, in stock, within budget).

## Public deployment (13 Dec 2026)
- **render.yaml**: the Render Blueprint (see docs/DEPLOY.md for the steps and limits).
- **backend/main.py**: `public_hosts()` reads `ACCENOVA_PUBLIC_HOST` and Render's `RENDER_EXTERNAL_HOSTNAME`; `host_guard` replaces the two copies of the local-only check (a local request must still come from this computer; on the public host the platform's proxy is the client, so the host name is checked); `secure_cookies()` adds the Secure flag there. `agent_usage_guard` caps AI requests per account per hour and per server per day, in memory.
- Security note: the public host relies on Render terminating HTTPS and forwarding the original host and scheme (`--proxy-headers`, `FORWARDED_ALLOW_IPS=*`, safe there because only Render's proxy can reach the service).

## Spend analyser (14 Dec 2026)
- **frontend/js/spend.js** exposes `SpendAnalyser.render(root, orders, catalog, {test})` and `summarise(orders, catalog)`.
  - Input: the orders from `/api/demo/orders` (amount paid, time, lines with product and quantity) and the catalog map (for category id and name).
  - `summarise` groups by local calendar day (filling quiet days with zero) and by category. Each line's share of the order is its price over the order's subtotal, times the amount actually paid, so the coupon discount is spread fairly and the category totals equal the money paid.
  - Charts are plain SVG drawn to the panel's pixel width and redrawn on resize. One y-axis per chart; daily spend and running total are two charts, not one chart with two scales. Invisible full-height columns are the hover targets.
- **frontend/js/pages.js** `loadOrders` adds a `#spend` section and calls the analyser for the active tab.
- Security: read-only. It uses the same signed-in orders call as the page; nothing can pay, approve or change data.

## OpenAI dollar budget (16 Dec 2026)
- **backend/services/ai_budget.py**: `settings()` reads the limit and prices; `check(db)` raises `BudgetExhausted` at the limit; `record(db, kind, model, input_tokens, output_tokens, voice_seconds)` stores one call's cost; `summary(db)` feeds the Lab.
- **backend/main.py**: `ai_budget_check()` runs before each OpenAI request (intent and chat in `call_model`, photo in `describe_photo`, voice in the voice route) and turns the stop into HTTP 429 with a customer-readable message; `ai_budget_record()` runs after the response with OpenAI's own `usage` counts. `/api/lab/feed` returns `ai_budget`.
- **frontend/js/lab.js** `renderAiSpend` and **frontend/lab.html** `#ai-spend`: the chip in the Lab bar.
- Security: the key never leaves the server; the table holds no customer text, only counts and dollars. The check runs before the call, so a stopped budget can never be bypassed from the browser.
