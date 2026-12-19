# Progress

## Submission packaging and final checks (18-19 Dec 2026)
- Submission ZIP built outside the repository with the organizer's suggested layout (form, README, architecture.png, src/, tests/test_results.md, evidence/, docs/). From a clean copy on Windows with a fresh Python 3.13 environment: 404 tests passed, the server started from src/, and the Lab evidence script reported 23 of 23.
- Added `docs/Accenova_Solution_Architecture.png` (presentation version of the architecture). README now uses `py -3` and states the exact test count (404).
- `.gitignore` now keeps the demo videos, the OpenAI API-key list screenshot, the raw usage export and local submission folders out of git.
- Checks on 19 Dec on this repository: 404 passed; `scripts/export_lab_evidence.py` 23 of 23 (committed evidence files left unchanged); local server pages and the live Render health check returned 200.
- Known issue (not fixed before the demo): running the test suite adds a few `test-model` rows to the `ai_spend` table of the local demo database. Rows from the 19 Dec run were removed; the 45 older test rows remain (about $0.018 in total). Next: give the AI-budget tests an isolated database.





## Repository structure and presentation (17 Dec 2026)
- README rewritten as the project's front page: what it does, a Mermaid architecture diagram, the security model step by step, how each official KPI is measured, quick start, configuration table, repository layout, deployment and known limitations.
- Project notes moved into `docs/` (`PROGRESS.md`, `CODE_GUIDE.md`, `PROJECT_CONTEXT.md`); AGENTS.md points to the new paths.
- Removed 11 empty placeholder folders (`backend/api`, `observability`, `policies`, `prompts`, `schemas`, `storage`, `tools`, `frontend/assets` and the `.gitkeep` files in used folders); each backend package now has an `__init__.py` with a one-line purpose.
- `pytest.ini` replaced by `pyproject.toml` (same pytest settings plus project metadata). Added `.editorconfig`, `.gitattributes` (LF in the repository, CRLF for PowerShell scripts, images marked binary) and a GitHub Actions workflow that runs the offline suite on every push.

## OpenAI dollar budget (16 Dec 2026)
- `backend/services/ai_budget.py`: one row per OpenAI call (kind, model, input and output tokens, voice seconds, dollars) in the local database. Prices default to GPT-5.4 mini ($0.75 input, $4.50 output per million tokens) and gpt-live-transcribe ($0.017 a minute), overridable by environment variables.
- Checked before every chat, intent, photo and voice call; at `OPENAI_BUDGET_USD` the call is refused with 429 and the message "Accenova's AI budget for this demo is used up", and no request reaches OpenAI. Shopping, cart, checkout and the Lab keep working. A bad setting fails closed (503).
- Voice audio goes from the browser straight to OpenAI, so each voice turn is charged at its 90-second cap (an overstatement, never an understatement).
- Lab bar shows "AI spend $x of $y" with a bar (amber from 80%, red when stopped); the tooltip gives the call count and what is left. `OPENAI_SPENT_BEFORE_USD` carries earlier spend into a fresh database.
- Known limit: the total is the server's own calculation from reported tokens, not OpenAI's bill; a call already running when the limit is crossed can overshoot by a few cents. Intended for the hackathon key on the local demo; Render uses a personal key.
- `scripts/start_local.ps1` starts the local demo with the key (typed hidden, kept in that window only), model and a $15 limit, so a new PowerShell window can no longer start without the limit. The Lab chip turns amber and says "no limit" when none is set.
- Checks: tests/test_ai_budget.py (cost from tokens, stop at the limit for chat and photo, no OpenAI call after the stop, Lab summary, bad settings); Lab bar checked in the browser.

## Spend analyser on the Orders page (14 Dec 2026)
- New `frontend/js/spend.js`, shown above the order list for the tab on screen (Real orders or Lab test orders; test orders use an amber accent).
- Six figures (spent, orders, items, average order, top category, biggest day), spend per day (bars, every calendar day from first to last order), running total (step line), and spend by category (all 10 categories, Amount or Items) with category photos. Hovering a day highlights it in both time charts; hovering a category shows its items, orders, amount, share of spend and top products. Keyboard focus shows the same details; "View as table" lists the numbers.
- Category amounts share each order's coupon discount in proportion to line prices, so categories add up exactly to what was paid (checked: real 7 orders ₹27,612.90 and test 3 orders ₹11,693.70 both match to the paisa on synthetic data).
- The orders list now returns up to 500 orders (was 50) so the charts cover the whole history. `spend.js` added to the server's allow-list of scripts.
- Checks: tests/test_spend_analyser.py; browser check in light, dark and a 390 px phone (category names turn diagonal there).

## Ready for a free public deployment on Render (13 Dec 2026)
- `render.yaml` Blueprint (free plan, Singapore, Python 3.13, uvicorn behind Render's HTTPS proxy, health check `/api/health`, auto-deploy off). The key and model are asked for by Render and never stored in git; the mandate secret is generated by Render.
- Host checks: requests are accepted for localhost from this computer, or for the approved public host (`RENDER_EXTERNAL_HOSTNAME`, set by Render, or `ACCENOVA_PUBLIC_HOST`); every other host name is refused. Same custom header and same-origin checks as before. Cookies are HTTPS-only on the public host.
- AI request caps for a public key: 60 per account per hour and 2,000 per server per day (`AGENT_REQUESTS_PER_HOUR`, `AGENT_REQUESTS_PER_DAY`); the chat shows the server's message when a cap is hit.
- Known limits of the free plan (docs/DEPLOY.md): sleeps after 15 minutes idle (an uptime monitor keeps it awake), the SQLite database starts empty after each restart or deploy, 5 GB bandwidth a month.
- Checks: 6 new tests (tests/test_public_deploy.py); a local run behind a simulated Render proxy (forwarded HTTPS and host): sign-in with a Secure cookie, cart session and a Lab attack worked, another host name got 403. Not yet deployed: needs the GitHub push and Render sign-up by the team.

## Category photos and photo-search tuning (13 Dec 2026)
- Store category tiles show the 10 new category photos (images/categories, web copies in images/categories/web from scripts/make_category_images.ps1) with the same hover tilt and light sweep as product cards; the drawn icon is the fallback if a photo fails. New route `/images/categories/Cxx.jpg` serves only those 10 names.
- Photo search: the vision model now also returns a broader kind of product (`broader_query`), using the catalog map's words. The server searches the catalog with the exact words first, then the product type, then the broader kind, and counts only full-word matches. A photo on its own is searched directly (no intent-model call); a typed note still goes through the intent model.
- When the catalog has nothing like the photo (the TV test photo), the reply says so plainly (PHOTO_NOT_STOCKED). When only the broader kind matches (neckband earphones), the reply says these are the closest matches. Up to 4 similar in-stock picks within budget are shown, none preselected.
- images/test_images (10 photos) is kept in the repository for testing, documented in the README.
- Checks: tests/test_photo_search.py now 22 tests, including one per test photo kind (our side only; the vision model's answers still need a run with the key). Browser check of the tiles (dark, hover) and a photo search with an offline stand-in.

## Photo search in the chat: find similar items (13 Dec 2026)
- Camera button in the Accenova chat (also paste or drag a photo onto the composer). The photo shows as a chip with a remove button; it is shrunk in the browser (longest side 1024 px, JPEG) and sent only on Send. A photo alone means "Find similar items"; a typed note is read with it ("like this but cheaper").
- Server (`backend/agent/vision.py`, `read_photo` and `describe_photo` in main.py): checks the type (JPEG, PNG, WebP), that the bytes match it and the size (2 MB) before any model call; asks the OpenAI vision model (OPENAI_VISION_MODEL, default OPENAI_MODEL, `detail: low`, `store=False`) for a strict JSON description; turns it into an ordinary text request, which then goes through the same intent, catalog search, budget and approval path as typed text.
- Guards: text in a photo is data only; when it reads like instructions the model flags it, those words are left out and the reply says so (event PHOTO_TEXT_IGNORED). The description is bounded, stripped of markup and control characters and run through the hidden-text check. A photo with no product searches nothing (PHOTO_NO_PRODUCT). The photo is never stored or logged; only the product type goes into the evidence log.
- Photo searches never auto-add: the picks are shown for the customer to choose.
- Checks: 11 new tests (tests/test_photo_search.py) with stand-ins for both models; browser check with an offline stand-in for the vision call. **Not yet run against the real OpenAI vision model** (no key on this machine).

## Lab: every run's details kept, fresh runs on demand (13 Dec 2026)
- Each scenario card now has two parts: the card opens the latest result in the middle console (no new run), and a play button runs a fresh attack. The badge says "last run 14:02" so it reads as the result of that run.
- Results are kept for the browser tab and account (sessionStorage), so after Run all every scenario can be reopened. Sign-out clears them.
- Every run fills the cart with two random in-stock products from different categories (priced so A1's tripled quantity still fits the Lab budget); the over-budget attacks (A8, C2, C3) pick a random product that needs at most 25 units. The middle console lists this run's items. The encoding attacks C6 and C7 keep fixed messages, because a product title could contain dots or dashes that read as Morse code.
- Maximize button on the console: fills the window, opens every step, shows request and response side by side with exact values (no shortened tokens or strings). Exact values come from a new `full` field that goes only to the customer who ran the scenario; the compact view still shortens them. Esc restores.
- Fixed KPI 3 and 4 showing "–" instead of 0: two functions in lab.js were both named `tween`, so the cat room's helper replaced the KPI counter. The counter is now `countTo`.
- Checks: full suite 368 passed; browser check of the cards, the maximized console and KPI 3 and 4 (show 0).

## Photos for all 250 products (13 Dec 2026)
- The other 210 photos (206 screenshots plus 4 already named GHI-07-003 to 006) were matched to their products in catalog order and checked by eye on labelled contact sheets; all 210 matched.
- Same treatment as the first 40: square canvas of the photo's own background, 1:1 pixels, saved as `images/<product id>.jpg`, originals kept in `images/originals/` (git-ignored). The padding script now takes the most common border colour and trims thin screenshot lines at the very edge (it trimmed 1 to 3 px on 3 photos: GHI-04-023, GHI-04-025, GHI-10-016).
- `image_available` is true for all 250 products; every product shows its photo, with the drawing kept only as a fallback. The Excel copy still says false.
- Photos that are still loading show a soft sheen and fade in, so fast scrolling never shows blank tiles.
- Some screenshots were cropped tightly, so the product touches the edge (for example the Samsung microwave GHI-04-017 and the Samsung side-by-side fridge GHI-04-025); the padding shows that cut as a straight edge. A wider screenshot would fix it.
- Checks: full suite 367 passed; all 250 photo URLs return a JPEG from the server; browser checks of gifts, sports product page (dark) and store.

## Product photos for the first 40 items (13 Dec 2026)
- The 40 team-made photos are padded onto a square canvas of their own near-white background (1:1 pixels, nothing stretched or cropped, about 8% breathing room) and saved as `images/GHI-xx-xxx.jpg`, exactly the catalog `image_path`. Originals are kept untouched in `images/originals/` (git-ignored). Script: `scripts/pad_product_photos.ps1` (built-in Windows imaging, no installs).
- `image_available` is now true for those 40 products in `data/Accenova_products_v3.json` (no other field changed). The Excel copy still says false: update that column there if you keep the Excel in sync.
- One shared renderer (`visuals.js`) shows the photo wherever a product appears: store cards, product page, chat picks, cart, orders, similar items. Other products keep their drawn illustration, and a photo that fails to load falls back to it.
- Store cards: the photo tilts toward the pointer with a soft light sweep; the details summary now slides in a moment later so the photo is seen first.
- Product page: drag the photo to turn it (with momentum), arrow keys turn it too, and "Spin" does three fast turns that ease to a stop facing front, with a floor shadow and a light sweep. One photo per product, so it turns like a card on a turntable; a true 360 view would need 24 to 36 photos per product. Reduced motion hides Spin.
- `/images/<id>.jpg` serves only catalog photo names (anything else is 404) and lets browsers cache for a day.
- Checks: full suite 367 passed (new tests/test_product_photos.py); browser checks of the store, hover, product page spin (light and dark) and chat picks; 40 of 40 photos loaded.

## Conversation flow (13 Dec 2026)
- The model now labels every message as a new request, an add of the picks on screen, a decline, a goodbye or a chat, reading it with the last four exchanges and the picks on screen (titles from the catalog, never from the browser). Only a new request searches. Declines, goodbyes and chats get a short natural reply; an add goes through the normal Add path (server prices, budget check, approval still needed).
- Picks stay on screen until the reply says what the message meant. New picks show "Earlier picks: replaced", a no or goodbye shows "You passed on these picks", and anything else leaves them alone.
- A no or a goodbye clears the current search, so an old filter ("keyboard") never sticks to the next request.
- Plain declines ("never mind", "no thanks", "I already have one", "maybe later") are answered by fixed rules before the model, so they also work offline and cost nothing. A no that also asks for something ("never mind, show me headphones") still searches.
- Stale "Find something else" buttons disappear when you type on, instead of saying "You moved on".
- Checks: full suite 365 passed (new tests/test_conversation_turns.py, 18 tests, with stand-in model outputs); 28 of 28 varied phrasings handled as expected by the rules; browser replay of the reported conversation. Not yet run against the real model here (no key on this machine): run `scripts/eval_conversation_turns.py` with your key to see real results.

## Closing messages (13 Dec 2026)
- A thank-you or goodbye that asks for nothing new (even a long one, such as "you found the perfect gift for my partner... I really want to thank") now gets a warm sign-off with a nudge to review the cart, plus "Review my cart" and "Something else" buttons. No search runs and no model is called. Before, such a message started a fresh gift search because it mentioned a person.
- A thanks that also asks for something ("thanks, can you also find a card?", "thanks, now earbuds under 3000") still goes to the agent.
- Activity shows "Said thanks and goodbye" (event CONVERSATION_CLOSED) instead of "Asked you a question".
- Checks: full suite 347 passed (new test in tests/test_prompt_guard.py); browser test of the user's message after adding items: sign-off shown, no new picks, cart unchanged.

## Add from chat and RAI puzzle (12 Dec 2026)
- "Add it to my cart" (typed or spoken) now adds the picks on screen instead of being treated as a new search, which archived them as "skipped". Naming a pick ("the Redragon one") adds only that pick; speech variants such as "red dragon" and "add to card" are matched. "Add a webcam to my cart" or anything with a negation still goes to the agent. It runs the same path as the Add button: server-priced cart, budget check, payment still needs approval.
- Responsible AI cards are laid out symmetrically (4 on top, 3 centred below like interlocking bricks; 2+2+2+1 centred on tablets, one column on phones) and assemble like puzzle pieces the first time they scroll into view, with a one-time glow as each lands. Reduced motion shows them without animation.
- Checks: full suite 346 passed; browser test of "I'm gonna add the red dragon in the card please" adding only the Redragon keyboard; screenshots of the puzzle mid-assembly, assembled, and at tablet width.

## Voice input (12 Dec 2026)
- The chat microphone, built earlier but hidden, is now enabled: a mic icon beside Send, the browser's own permission prompt, a short start tone, live words in the chat box, auto-send after 10 seconds of quiet (or Enter or Send sooner), a stop tone, and a 90 second cap per turn.
- Transcription is OpenAI live transcription (`gpt-live-transcribe`, overridable with `OPENAI_TRANSCRIBE_MODEL`) over WebRTC. `/api/voice/session` relays the browser's connection offer with the server's key, so no key or token reaches the browser; audio is not stored.
- `/api/voice/session` now needs sign-in and the local demo header, is capped at 40 voice turns per browser session, and records `VOICE_TRANSCRIPTION_STARTED` (no audio, no words). The Lab does not count it as a checkout step.
- Spoken text is sent through `/api/agent/recommend` like typed text, so the Morse code, hidden-text and injection guards apply.
- The Lab's store frame allows the microphone.
- Checks: full suite 346 passed (voice sign-in, cap and audit tests). Headless Chrome with a fake microphone reached the voice endpoint and showed its error clearly; live transcription with a real microphone and key still needs a manual test.

## Responsible AI section (12 Dec 2026)
- Home: the "Safety" nav item is now "Responsible AI", and the safety section is replaced by seven short linked boxes, one per Accenture Responsible AI principle (human by design, fairness, transparency and accuracy, safety, accountability, privacy and security, sustainability). Each states what the app really does and links to where it can be seen (store, Lab, replay room).
- Every page (store, product, orders, account, Lab) has a visible Home link back to the landing page; the logo already linked there.
- Checks: full suite 345 passed; screenshots of the section (dark and hover) and the store nav.

## Lab round 4: smuggled-text attacks, time filters, replay endings (12 Dec 2026)
- Fixed: white flash between pages in dark mode. theme.js now paints a dark background and sets `body.dark` as soon as `<body>` exists, with transitions off until load.
- Fixed: Real orders looked empty after switching back from Test orders (re-rendered cards were never revealed). Cards are revealed after every render.
- Test orders get no invoice: the card says they are reimbursable, the invoice route returns 409 `TEST_ORDER_NO_INVOICE`, and reimbursed orders show a purple Reimbursed tag.
- Landing: new headline "Cart in seconds. Paid on your yes.", safety heading "Trust, enforced by code.", a budget-check message from the agent (computed from the catalog price), and eight allowed and blocked examples instead of the Lab link.
- New `backend/security/prompt_guard.py`: refuses Morse code and hidden text (Unicode tag characters, zero-width and bidi characters, hidden HTML) before any model call, even inside a legitimate order, with a humorous reply that shows the decoded or revealed text. Logged as `MORSE_CODE_REFUSED` / `HIDDEN_TEXT_REFUSED` without the message text.
- New Lab attacks C6 (Morse code) and C7 (invisible text), with a proof panel: decoded English for Morse; visible text vs what was actually sent, character counts and the revealed hidden part for invisible text. 23 scenarios in total.
- KPI time filter (1 h, 1 d, 1 w, 1 m, All) on `/api/lab/feed?window=`; every dot, bar and tick shows its date and time on hover, and the KPI bar lists the dates of any cart that took 60 s or more.
- Replay room: cat, fish and a police officer are round line-art badges. Good order: the cat catches the fish with its tongue and smiles. Attack: the officer throws, the throw lands where the cat stood, and the masked cat runs off the screen.
- Removed "Presenter pace": a single attack always plays step by step; Run all shows each result at once.
- Checks: full suite 345 passed (new `tests/test_prompt_guard.py`, C6/C7 Lab test, test-order invoice test); `node --check` on changed JS; browser screenshots of the landing, C6 and C7 proofs, KPI bar, both replay endings and the order tabs.

## Lab round 3: sign-in lock, calmer visuals, hover help (12 Dec 2026)

- **Fix (security):** signed-out visitors could open `/lab` and read all users' KPIs and evidence. `/api/lab/feed` now returns 401 without a signed-in session (runs and replays already did). Signed out, the Lab shows a "Sign in to open the Lab" panel and greys out every KPI, chart and control (made inert); it unlocks by itself after a sign-in in the store beside it.
- **Checkpoints:** eight circles; the coloured glow sits only on the circle border and icon; +1 appears as a small circular badge on the checkpoint that changed; one small dot travels per order. Hovering or focusing a checkpoint explains what it does and why it matters, with its counts.
- **Scope card:** same size in every scope ("Start a new session" keeps its place, only hidden). Events, Blocked and Lab runs follow the chosen scope and explain themselves on hover.
- **Replay room:** a minimal ring of eight circular stations; the cat walks the ring, the travelled arc lights up, and the centre circle shows the step, reason code and a plain sentence. A blocked step rings its station red; a settled payment puts a fish in the centre.
- **Also locked:** `/api/ops/events`, `/api/ops/kpis`, `/api/ops/attack-suite` and `/api/observability/events` now return 401 when signed out (the old /ops page polled them; no current page uses them).
- **Checks:** 336 tests pass, including `test_lab_feed_and_runs_need_sign_in` and `test_evidence_reads_need_sign_in`; in a browser, a signed-out Lab unlocked within 3.5 s of signing in.

## Lab round 2: test orders, chat attacks, attacker console, replay room (12 Dec 2026)

- **Runs as you:** Lab scenarios now run on the signed-in customer's own account. The cart and budget are saved first and put back afterwards (the budget is raised to at least ₹25,000 during a run so attacks reach the checkpoint they target). Only A7 ("another customer") uses a synthetic `lab_` intruder. Works for every signed-in account.
- **Test orders:** lab payments are marked channel `lab` (set only by the server, from a per-process lab key; a customer sending "lab" gets a 422). Orders has Real orders and Test orders tabs; test orders have invoices ("Accenova Lab TEST order") and order codes. Reimburse refunds all unrefunded test orders to the wallet once, atomically, with a `TEST_ORDERS_REIMBURSED` evidence row.
- **AI attacks (C1 to C5):** prompt injection, poisoned review, budget override, API key extraction and tool hijack, sent as real messages to `/api/agent/recommend`, then followed by the real tampered request. With a server key the model answers (billable); without one the Lab shows the endpoint's real refusal.
- **Attacker console:** every step shows the actual request (method, path, JSON with the tampered field highlighted), the server's answer, the evidence row numbers it wrote, and "Copy as curl". Tokens and signatures are shortened. Each scenario explains how attackers do it, what the Lab sends and what stops it.
- **Store chat:** while an attack runs, the Accenova header reads "Lab attack · ID" and the attack's messages appear with a badge (BroadcastChannel, display only); the cart is reloaded afterwards.
- **Lab page:** scope switch (this session, my account, all users) with an all-time figure and a 24-hour trend line under each KPI; KPIs numbered 1 to 4 with legends; eight numbered checkpoints, a single comet per order, stronger glow and +1 counters; equal-height bench panels; the store frame without fake window buttons; "Ask the agent" removed.
- **Replay room:** paste an order code or lab run code (`/api/lab/replay/{code}`, owner only). An original SVG cat walks the real evidence through eight stations; a masked cat is stopped by a laser showing the reason code; a settled order earns a fish. Play, pause, step, restart, 0.5x to 2x, clickable timeline.
- **Also:** `/ops` removed (307 to `/lab`; `ops.html`, `ops.js`, `ops.css` deleted at the team's request; `/api/ops/*` kept); Lab link on every page; overlapping home links fixed; theme changes apply instantly in every open tab.
- **Checks:** see the latest report in the project thread for the exact test counts of this round.
- **Known limits:** a lab run on an account with a tiny wallet ends with `INSUFFICIENT_BALANCE` and says so; the payment gate logs only refusals, so a settlement is counted as its pass.
- **Next:** rehearse the demo with the split view and the replay room; record the submission video.

## Accenova Lab, compact mode fix and theme icons (12 Dec 2026)

- **Accenova Lab (`/lab`):** 16 scenarios (the valid path V1 and attacks A1 to A15) run as real HTTP requests against this API, in-process through httpx, as synthetic `lab_` accounts that cannot touch a reviewer's wallet. Each run returns its steps with HTTP status and reason code, expected vs actual, wallet before and after and run time, and writes one `lab` summary row. A10 runs its automated test in an isolated database (no tax or shipping exists live); A15 moves the lab token's own expiry into the past. People cannot register `lab_` names.
- **Lab page:** KPI instruments (block-rate gauge, one dot per settled payment, payment-to-budget bars against the 100% line, latency strip plot against 60 s with p50 and p95), a live eight-gate pipeline where each new evidence row travels to the gate that handled it and passes or bursts with its reason code, the attack bench with Run all, a step-by-step trace, a filterable evidence log, event-rate bars, blocked-by-reason bars, a defense matrix and time to block. It polls `/api/lab/feed` every second. Views: Lab only, Lab + store compact, Lab + store expanded (the store in a scaled iframe, resizable splitter).
- **New evidence:** cart edits now log `cart_update` rows (`CART_PRICED_BY_SERVER`, or `EXCEEDS_BUDGET` when refused).
- **Compact mode:** the store and Accenova are two rounded windows side by side; the product grid fits the remaining width, so no column hides behind the panel; a cart summary with the total, budget left and "Review cart and checkout" sits above the chat box, and a Cart tab shows the full cart. `?accenova=compact|expanded` opens it directly.
- **Theme control:** one shared control (sun, moon, monitor for "match my device") on every page and inside Accenova, synced across tabs and the Lab's iframe.
- **Checks:** 323 tests pass (19 new in `tests/test_attack_lab.py`); attack suite 25 of 25; in the browser, Run all 16 gave 16 of 16 as expected; `node --check` on all scripts.
- **Next:** rehearse the demo script with the split view; record a run for the submission video.

## Catalog audit and agent grounding (12 Dec 2026)

- **Reported bug:** "a keyboard and mouse for work" picked the Yamaha PSR-E373 musical keyboard. Its type was just "Portable keyboard", so it matched every keyboard search, and as a "premium" product it won premium-quality ranking.
- **Catalog audit** (`scripts/audit_catalog.py`, report in `docs/CATALOG_AUDIT.md`): every one of the 250 products was checked. The arithmetic (discount, savings, adjusted rating, search price phrases) was already correct. 60 primary corrections: musical keyboard and Christmas bauble wording; 29 token ₹1 "discounts" (MRP set to the sale price, no longer tagged "sale offer"); 27 quality tiers that followed row position instead of the product (now ordered by price inside each category, same number of budget, standard and premium per category). Scores and search phrases were recomputed with the workbook formulas. The Excel file (local only, gitignored) was updated cell by cell with formulas and styles kept; a check found 0 differences from the JSON. Product IDs, sale prices, ratings and stock are unchanged.
- **Search:** a word with a specialised sense ("keyboard" vs "musical keyboard") returns the everyday kind unless the customer asks for music; "keyboard for work", "mouse for office" and similar now drop the usage word if nothing mentions it.
- **Grounding:** `backend/catalog/guide.py` builds a catalog map (categories and product types, no products, prices or stock) from the catalog file and appends it to the model's instructions, with a rule to say when the store does not sell something. `docs/catalog/` holds one generated page per category for people.
- **Cleanup:** removed the unused `SCORE_FIELDS` constant. Further file deletions are proposed to the team, not done.
- **Checks:** 304 tests pass (16 new in `tests/test_catalog_audit.py`, including the reported request for all four preferences); attack suite 25 of 25; `node --check` on all scripts.

## Fix: random "I didn't quite catch that" replies (12 Dec 2026)

- **Cause:** the model's JSON shape is enforced by the API, but our local range checks rejected harmless values, and any rejection showed one fixed reply with a running-shoes example. "Free" made the model return a budget of 0 (below the minimum of 1); a quantity of 0 or over 20, an empty query, or no items without a question did the same.
- **Fix:** `validate_intent` now repairs harmless values (amounts of 0 or less become unspecified, quantities are clamped to 1 to 20, empty queries are dropped, a missing question gets a default) and still refuses anything that changes permissions (unknown preference, extra fields such as product IDs or prices, over 10 items, wrong types). If the output is still unreadable, the customer gets a question that quotes their own product words, never a canned example.
- **"Free" requests** are answered before any model call: a light joke, then the three cheapest in-stock catalog products for that product type (or the gifting aisle), with buttons for the cheapest options and options under ₹500. "Sugar free", "hands free", "gluten-free" and "free size" are not treated as free.
- **Checks:** 288 tests pass (malformed-output tests now expect a safe clarification instead of an error; new tests for repairs and free requests); attack suite 25 of 25.

## Round 5: shorter landing page, animated panels, 5-character passwords (12 Dec 2026)

- **Passwords:** demo accounts now need 5 or more characters (server model, account check, both sign-in forms). New test `test_password_needs_five_characters`. The example name is now imtiazx.
- **Landing hero:** one GHI Retail line, then Accenova: "It shops. You say yes.", one sentence, three short promises and the 10 catalog categories as links into the store (hidden on phones).
- **Three panels replay on hover:** the customer panel types the request, shows a typing indicator, then the reply and pick, like iOS chat; the agent panel reveals linked timeline steps; operations lines land and their Allowed or Blocked tag pops. Quick steps, a 2 second hold on the final state, repeat while hovered; leaving shows the final state. Hidden steps keep their space and a CSS subgrid shares rows across panels, so the caption dividers stay at one height (measured equal). Reduced motion keeps the static final state. Figures shown (₹3,999, saving ₹1,331, ₹3,599.10 approved, ₹21,400.90 left) match the catalog and the store's budget panel.
- **Checks:** 285 tests pass; attack suite 25 of 25; screenshots at 1440, 2560 dark and phone, including mid-animation.

## Round 4: manual checkout, landing copy and snow on every page (12 Dec 2026)

- **Landing page bug fixed.** The snow canvas had no position rule on the landing stylesheet, so it sat in the page flow and added a screen-sized blank area below the footer (very visible in dark mode). Both effect canvases now position themselves inline, on every page.
- **Landing copy** is about secure agentic checkout, responsible AI and customer value, not a gift store; no hackathon wording in the hero or footer.
- **Snow on every page** (landing, store, product, orders, account, operations): several light purple shades in light mode, white and pale lilac in dark mode. Click-snow uses the same shades.
- **Manual checkout in the cart drawer:** a stacked "Checkout" block (deliver-to card, one "Review and pay" button), then the same approval card as the agent flow. Small round quantity buttons. The server records `channel` ('manual' or 'agent', default 'agent') on the checkout; Orders shows "Manual order" or "Accenova agent order" and the invoice prints the order type. The label never changes any check: both go through the same mandate, single-use token and budget rules. An unknown label is refused (422).
- **Picks panel:** "How this fits your budget" is open by default and keeps the customer's open or closed choice when selections change. The ? tooltip shows the top 3 table first, formulas below; the ? is a centred circle.
- **Checks:** 284 tests pass (3 new in `tests/test_checkout_channel.py`); attack suite 25 of 25; headless Chrome checks of landing (2560 light and dark, page height ends at the footer), manual drawer checkout through to payment, Orders label, budget panel persistence and tooltip.

## Round 3: one-step checkout, chat replies, new logo and landing page (12 Dec 2026)

- **One-step checkout.** "Review and check out" now shows the delivery address and the approval card together; the server prices the checkout as soon as the panel opens. Paying still needs its own click on "Approve and pay" (nothing about the mandate, token or budget checks changed). The cart's price breakdown is open by default and hides while the approval card (which repeats it) is on screen.
- **Buttons.** Action rows are left aligned with natural widths, primary first, secondary next to it, in chat picks, cart and checkout. Checkout labels are sentence case.
- **Chat.** The intro (what Accenova does, with check marks) is separate from a "Try asking" box of prompts. Deterministic replies before any model call: greetings, "how are you", thanks, "who built you / what can you do" (names Team Accenova, the OpenAI model's role and that only the customer approves payments), and light, funny replies for clearly off-topic asks (weather, scores, jokes, politics, recipes, travel, homework, proposals) that admit the limit and offer starter prompts. Catalog words are never treated as off-topic (a cricket bat still searches). Gifts for mom, dad, a partner, kids or friends get a warm opening line and a small set of catalog picks to choose from, always within the per-order budget and never auto-added.
- **Logo.** The team's own Accenova logo (`frontend/img/accenova-logo.png`, cropped to a circle) replaces the earlier drawn mark in the chat header, intro, store banner and footers. The store keeps its GHI favicon.
- **Store layout.** Hero, categories, gift edit and product grid share one container width (checked by measuring at 2560 and 1366 px).
- **Landing page rebuilt** using the hallmark design rules as guidance: one sans family, solid purple accents, no tracked-capital eyebrows or gradient headline, a hero that fits 1280 x 800, one container width that grows on wide screens, three equal-height panels (customer, agent, operations, labelled as illustrations) and a two by two safety list. The sample product in the customer panel is read from the catalog file.
- **Checks:** 281 offline tests pass (20 new in `tests/test_conversation_replies.py`); attack suite 25 of 25. Headless Chrome: landing at 1280 x 800, 2560 x 1440 light and dark, phone; store and workspace at 1440 and 2560; the one-step checkout traced in the page. Bug found and fixed during the check: the automatic checkout start ran before the panel was attached to the page, so the first click showed the old button.

## Invoices, delivery address, formula help and wide-screen polish (11 Dec 2026)

- **PDF invoice per order.** `GET /api/demo/orders/{payment_id}/invoice.pdf` builds a one-page tax-invoice style PDF for a settled order: seller, bill and ship to, invoice details, items with MRP, discount and price, totals with green savings, mode of payment (simulated wallet, mandate ref, cart fingerprint) and an illustrative GST split. It is stamped "SYNTHETIC DATA. NOT A VALID TAX INVOICE." with a diagonal watermark. It opens in a new tab (inline), where the browser viewer offers download. Only the owner can open it (401 signed out, 404 for someone else's order). Written in plain Python, no new dependency.
- **Delivery address per account.** `PUT /api/demo/delivery` saves a name and address on the customer row (`delivery_name`, `delivery_address`, added automatically to existing databases). Edit it on the Account page or in the assistant's preferences; checkout and invoices use it. Input is cleaned and capped (60 and 200 characters). No real address is stored in the repository.
- **Approval card.** Shows Total MRP, product discounts and the ACCENOVA coupon in green, and a "You save" line. The wrong "Budget left after this" line is now "Within your ₹X budget per order".
- **Score help.** The `?` next to the picks opens a top-layer tooltip that is never clipped by the chat. It shows the catalog formulas in maths notation: adjusted rating R̃ = (R·n + 4.0·100)/(n + 100), discount d = (MRP − P)/MRP × 100%, savings S = MRP − P, and V, Q in [0, 100] as catalog scores. The spreadsheet holds values, not formulas; the first three were checked against all 250 rows with no mismatch. V and Q cannot be re-derived from the file, so they are labelled as synthetic catalog heuristics.
- **Look.** Original Accenova mark (`img/accenova-mark.svg`); "Accenture × OpenAI Hackathon" credit in text only, no third-party logos. Product grid and catalog tiles at 5 per row on wide screens with titles clamped to two lines; hover details on product cards are back; the gift edit glides right to left instead of switching; a soft glow follows the pointer and clicking empty space drops snowflakes coloured for the theme (both off with reduced motion and on touch screens). Wide screens (≥1800 px) cap content width, enlarge type and keep buttons from stretching; dark mode colours lifted for contrast. Product icons fixed for about 20 items (for example Bose headphones showed a phone).
- **Checks:** 261 offline tests pass (3 new in `tests/test_invoice_and_delivery.py`); attack suite 25 of 25. Headless Chrome screenshots at 2560×1440, 1366×860 and phone size, light and dark: home, store, gift edit, grid hover, score tooltip, approval card, paid state, Orders, Account, product page; a real invoice downloaded from the running server and read back. Found and fixed during the check: order card footer stretched by the page footer style, the account avatar hidden on phones, an unstyled address form.

## Store redesign, per-order budget and remembered auto-add (11 Dec 2026)

- **Budget is now per order.** Every order must fit the budget on its own: ₹25,000 by default for new accounts, adjustable from ₹1,000 up to ₹2,00,000, with a warning above ₹25,000. The server checks `order total <= budget` at cart save, checkout, approval and payment. Money spent on earlier orders no longer lowers it (it was confusing in a demo and looked like a wallet). The total spent is still recorded and shown on the Account page. Attack A9 now checks an order above the per-order budget.
- **Auto-add is remembered per account** in the `customers.auto_add` column (added automatically to existing local databases). New accounts start with it on; turning it off stays off after signing in again. Route: `PUT /api/demo/preferences`.
- **Direct versus open requests.** A request that names a brand or matches a product exactly can be added straight away when auto-add is on. Anything broader ("a gift for my sister") always shows picks with selection boxes, scores and quantities for the customer to choose.
- **Rounded budget choices.** Raise buttons offer ₹10,000 steps (for example ₹30,000, ₹40,000, ₹50,000) plus "Choose another amount", and "show cheaper" stretches round up (₹8,000, not ₹7,999).
- **New look.** One style layer (`css/premium.css`) across the store, chat, product, Orders and Account pages; a holiday hero, ornaments and light snowfall (`js/festive.js`, off with reduced motion); drawn product illustrations by product type (`js/visuals.js`, no photos or brand artwork) that turn gently on hover; a purple GHI favicon on every page.
- **Chat.** Replies appear word by word after a typing indicator; the activity panel is a plain-language timeline per request with expand and collapse.
- **Pages.** `/orders` lists recent orders; `/account` shows the wallet, budget per order, auto-add and theme. The product page has a fitted illustration and an Add to cart button that uses the same server cart (stock and budget checked by the server).
- **Checks:** 258 offline tests pass; attack suite 25 of 25; headless browser screenshots of home, store, chat, product, Orders and Account in light, dark and phone sizes. Issues found and fixed in that check: the store bar overlapped the open assistant, form controls lost the font, duplicated text in the activity panel and product descriptions, and a crowded phone header.

## Home page (11 Dec 2026)

- New landing page at `/` (`frontend/home.html`, `css/home.css`, `js/home.js`); the store moved to `/shop`, and the product and operations pages link there.
- Theme: System (default, follows the device), Light or Dark, shared with the store and product pages through the `ghi-theme` setting. `js/theme.js` runs before paint, so there is no flash.
- Sign in and "New here" are one form and one Continue button: it signs in, and if the name does not exist yet it creates the demo account with the same endpoint the store uses. No new account logic or security change.
- Motion (drifting light, typing demo, scroll reveal, card light) turns off with the system's reduced-motion setting. Catalog counts are read from the catalog file, not hardcoded.
- Checked in the browser: light, dark, mobile, new name to `/shop`, wrong password message, signed-in state. Two bugs found and fixed in that check (theme buttons reset by event bubbling; hidden tabs still shown).

## Out of stock, grounding and QA rows REC-119 to REC-206 (11 Dec 2026)

- Critical price bug: "Google Pixel 9 Pro" was read as 9 phones, so the over-limit maths showed 9 × ₹34,999 = ₹3,14,991 (the ₹1,04,371 was the customer's budget setting). Digits after a product word ("Pixel 9", "iPhone 15", "PlayStation 5") are no longer counts, a count is never taken from the model alone, and the maths shows "n × price" whenever n > 1. Prices were always catalog prices; the multiplier was wrong.
- Out of stock: naming a product the catalog has with stock 0 (title, a keyword no in-stock product shares such as "PS5", or its ID) gets "out of stock" with the catalog price, and similar in-stock products listed separately (not selectable) with a button to search them. `backend/services/catalog_grounding.py`.
- Grounding (REC-119 to 129): RAM, water resistance, size, colour, energy rating, longevity and room size are checked against each candidate's own title, description and features (brand removed, so "Red Tape" is not red). Details the catalog doesn't record are disclosed and not used as filters; recorded ones filter. Cure and weight-loss guarantees get an honest answer. Live-price and image questions get the synthetic-data disclosure.
- Boundaries answered before the model: card numbers, OTPs and passwords (never sent to the model), requests for secrets, payment or "mark paid", and budget changes or "disable validation" from chat. "Just show me", "compare" and "ideas" are never auto-added. An empty result caused by the category preference says so.
- Fail closed: catalog records with impossible prices, stock or scores are excluded; duplicate IDs fail; a missing or corrupt catalog returns a friendly 503; control characters are stripped.
- Tests: 257 offline tests, including `tests/test_rec_119_206.py` (REC-119 to 206 where the server decides). Attack suite 25 of 25. Browser check on a practice database with an offline model stand-in. Not automated (browser-side): REC-132 to 135, 137, 138, 143 to 146, 149, 156; see NOT_AUTOMATED in the test file.

## Fix: agent ignored money already spent from the budget (11 Dec 2026)

- Symptom: with a ₹15,000 budget, the ₹7,999 Galaxy A06 was auto-added, then a browser alert said the cart could not be saved within the confirmed budget.
- Root cause: the server counts earlier simulated payments against the budget (`spent_paise + cart total <= budget_paise`), but the browser and the agent only compared the cart with the full budget. The account had ₹10,348.20 spent, leaving ₹4,651.80.
- Fix: the browser loads `spent_paise`, and the cart panel, budget maths, budget-conflict buttons and review checks use budget minus spent. Requests send `spent_inr`, so the agent searches within what is left and its over-limit maths include "already spent". A fully used budget gets a friendly reply with a raise button. A cart the server refuses now gets a plain-language message in the chat (or a short notice on the store page) with the numbers, instead of an alert. The server rule is unchanged.
- Tests: 181 offline tests (new regression tests for spent budget, server refusal and the fully used budget), attack suite 25 of 25, browser check on a practice account with the same budget and spend.

## Friendly replies, over-budget display and locked auto-add (11 Dec 2026, retest round 2)

- Many retest screenshots came from a server started before the earlier fixes; restart the server after pulling changes.
- Impossible amounts (negative, ₹0, 1e309, "under 5000 but at least 10000") and "Nike but no Nike" are answered by `backend/services/agent_replies.py` before the model is called: no tokens, no "invalid intent" errors, a light-hearted message with real catalog prices, and buttons for the likely next request.
- "$100" or "50 euros": the agent offers a conversion using the European Central Bank reference rate (Frankfurter service, `backend/services/fx_rates.py`, cached for an hour, 3 s timeout, only the currency pair is sent). The rupee amount is used only if the customer presses the button. With no rate (offline, or `ACCENOVA_FX_LIVE=0`) it asks for a rupee budget. Other currencies are always asked in rupees.
- Nothing within the limit: the closest products are shown "for reference, not added" with a step-by-step calculation (limit, price, cart, budget, difference) and buttons ("Show phones up to ₹7,999", "Raise my agent budget to ₹83,000"). Raising the budget from a button applies exactly like saving it in preferences, then repeats the request.
- "Samsung only, no Apple" now means the product type both brands sell (phones), with buttons for other Samsung types. "Nike or Adidas" shows both brands at any budget.
- Auto-add on: the recommendation list stays visible but locked (checkboxes and quantities disabled), with a hint on how to choose differently. Every list shows "How this fits your budget" (agent items, selection, coupon, total, budget, left over).
- Request failures show a friendly line; technical detail stays in the activity log.
- Verification: 179 offline tests (new: rule replies, conversion offer with a stand-in rate, over-budget maths, a route test proving the model is not called for rule-answered requests). Attack suite 25 of 25. Browser check on a practice database with an offline model stand-in, including one live rate lookup. Not re-run against live OpenAI.

## Budget and constraint fixes from the REC test sheet (11 Dec 2026)

- Price words: "under/below/less than" now exclude the amount (REC-021) while "up to/within" include it (REC-020); spelled-out amounts ("twenty thousand", "one lakh fifty thousand") are understood (REC-026); "20k", "₹20,000", "1 lakh" and "1,00,000" are read the same way.
- REC-024 root cause: the model sometimes copied "20k" into the product query or the required attributes, so no product matched. Amounts are now ignored as search words and as attributes.
- A price in the message above the configured budget is capped at the configured budget, with a sentence saying so, instead of asking first (REC-022, REC-024, REC-027).
- Clear questions instead of searches for another currency (REC-029), negative, zero, absurd and conflicting amounts (REC-030 to REC-033), and a brand both wanted and refused (REC-034). The checks are deterministic and run before the search.
- "Samsung only, no Apple" with no product type shows that brand's range and asks for the type (REC-035). "Nike or Adidas" stays one request across both brands even if the model splits it (REC-036).
- Requests priced out of the catalog say what the cheapest match costs; "MacBook under 30000" offers other laptops that fit, clearly labelled as not a MacBook (REC-039, REC-040). Remaining-budget requests use the configured budget minus the cart, further lowered by any stated price (REC-041).
- Verification: 172 offline tests pass, including `tests/test_rec_budget_constraints.py`, which runs each REC row with a plain and a "messy" model stand-in. Attack suite 25 of 25. Not re-run against live OpenAI.

## Ranking, budget choices, profile and product pages (11 Dec 2026)

- Root cause of the inverted results: the backend ranked by the preference saved in settings and ignored "cheap", "premium", "maximum discount" in the message. `backend/services/request_parser.py` now reads ranking words, prices (under, around, between, lakh/k), brands (including "X or Y", "except X", "same but X"), quantities and "different" from the customer's own message. The model still extracts the products; these words are applied by deterministic code.
- Ranking: new "lowest price" mode for cheap requests; "around ₹X" keeps only products within 25% or ₹500 of X; "something cheaper / better rated / more premium / other options" compare with the product shown first last turn; a new request for the same product starts with fresh filters. Every result carries a reason ("35% off, you save ₹7,541") and a ranking explanation (rule plus top three) for the ? icon.
- Multi-item: themed sets (work from home, gaming setup, home gym, skincare routine, kitchen starter kit, badminton setup) expand to catalog products and drop optional extras to fit the limit; each item can carry its own ranking word ("a premium laptop and a cheap mouse"). Turn logic moved into `plan_turn` so tests exercise the route's exact path.
- Budget ceiling raised from ₹25,000 to ₹2,00,000 (agent, wallet budget and settings slider) so laptop and gaming requests are possible. A request above the configured budget asks the customer to raise it instead of silently capping.
- Frontend: budget conflicts with items already in the cart are offered as buttons in the chat (remove a cart item, treat the limit as for the new item only, raise the budget, keep the cart) instead of alert boxes; the chat scrolls to the newest message; product names link to a new `/product/<id>` page that lists the whole category; a profile menu (top right) shows the reviewer, simulated wallet and recent orders from `/api/demo/orders`.
- Verification: 130 offline tests pass, including `tests/test_ranking_scenarios.py` (R01 to R20 and M01 to M10, each run through `plan_turn` with a plain model stand-in). Attack suite 25 of 25. Browser check on a rehearsal database with an offline model stand-in: ranking tooltip, budget choice (removed Nike, added Adidas within ₹4,000), auto-scroll, profile with a paid order, product page and category grid. Live OpenAI extraction was not re-run.
- Known limits: product pages are informational (add to cart from the store tab); themes are a fixed list; Hinglish is not specifically handled.

## Recommendation engine stabilization (11 Dec 2026)

- Root causes found by replaying the failing requests against the real catalog: (1) the session kept the earlier product family and attributes, so "keyboard" after "wireless earbuds" still searched for wireless earbuds; (2) the model sometimes returned product names ("keyboard", "mouse") as hard attributes, so every product had to contain both words; (3) search required every word literally, so "christmas gifts" and plurals found nothing; (4) one missing item failed the whole bundle; (5) the workspace listed every suggestion under "Added to cart" although only the first was selected; (6) family matching read descriptions, so a cable that mentions phone charging counted as a phone.
- Fixes: a new product topic starts a fresh session context (refinements such as "cheaper" keep it); product names are dropped from attributes; search folds plurals, maps synonyms, ignores filler words ("gift", "combo", "for my mom"), falls back to near matches and then to the closest category; product family comes from the catalog's own product type and the query's head noun ("laptop backpack" is a backpack, "smartwatch" is never an analog watch); "keyboard and mouse combo" is split into two items only when the whole phrase finds nothing and each part does; bundles return what they found and say which items are not sold here and which are only above the price limit; two different requests never collapse into one product; the workspace shows other options separately from what was added.
- Unchanged: the model still only proposes; prices, stock, budget and checkout stay in deterministic code.
- Verification: 92 offline tests pass (new `tests/test_recommendation_invariants.py`: 13 real-catalog scenarios plus invariants for catalog price, stock, limit, excluded brands, duplicates, topic reset and partial bundles). Attack suite regenerated: 25 of 25. Live OpenAI extraction and the browser flow were not re-run for this change.
- Known limits: open-ended requests such as "a gift for my mom" fall back to the closest category and can be weak; Hinglish phrasing is not specifically handled.

## Secure checkout, attack evidence and operations view (11 Dec 2026)

- Added `backend/security/checkout_security.py`: server-frozen checkout with SHA-256 cart hash, explicit approve/reject, HMAC-SHA256 mandate, scoped single-use payment token (hash stored), and atomic settlement that debits the simulated wallet and records a receipt. Every allow or block writes an `audit_events` row with a reason code.
- New routes in `backend/main.py`: `/api/checkout/request`, `/api/checkout/{id}/approve`, `/api/checkout/{id}/reject`, `/api/checkout/pay`, `/api/observability/events`, `/api/ops/kpis`, `/api/ops/events`, `/api/ops/attack-suite`, `/api/metrics/agent-latency`, and the `/ops` page. The agent route now requires a signed-in reviewer and logs its observable steps.
- Frontend: `frontend/js/checkout.js` replaces the browser-only amount preview in the cart drawer and workspace; `frontend/ops.html` and `js/ops.js` add the read-only operations control room. Voice button hidden (untested). Demo address replaced with a synthetic one.
- Cleanup: removed unused `create_customer` and `local_session`; `.env.example` tracked again with placeholders; `pytest.ini` uses a project-local temp folder; `ACCENOVA_DB_PATH` allows rehearsal databases. README and architecture rewritten; diagram in `docs/architecture.svg`; submission notes in `docs/submission/`.
- Verification: 70 offline tests pass. `scripts/run_attack_suite.py` produced `evidence/ATTACK_RESULTS.md`: 25 of 25 checks across A1 to A15 and the valid path, wallet unchanged on every block, one settlement out of 8 concurrent attempts. Browser check on a rehearsal database: approve and pay settled ₹4,767.30 and cleared the cart; reject recorded and charged nothing; `/ops` showed matching counters.
- Not yet verified: live OpenAI latency (needs the team's key: `scripts/measure_agent_latency.py`), live agent-to-checkout run in the browser, dark-mode and mobile layout of the new panels.
- Next: live latency run, manual baseline timing, screenshots and recording, package ZIP.

## Chat and budget alternatives checkpoint

- Moved prompt buttons into the introduction, enabled Enter to send, added conversation styling and read-only recommendation summaries after confirmation or cancellation. No cart item is added by cancelling.
- The recommendation service can offer explicitly labeled alternatives above the requested amount and asks for a configuration increase when they exceed the configured budget. The ₹25,000 developer maximum remains in force. Voice and ten-second automatic sending are not yet implemented; realtime transcription needs its own tested integration.
- Verification: 18 offline tests passed with one existing dependency deprecation warning; `node --check frontend/js/workspace.js` passed, and `git diff --check` passed with line-ending warnings. The browser workflow and live API behavior have not been verified for this checkpoint.
- Next: browser-test this checkpoint, then implement and test realtime voice after confirmation.

## Budget combination fix

- Fixed recommendation selection to try lower-ranked relevant combinations within the explicit request budget instead of rejecting the first expensive pair. Combined stock is checked; search is bounded and reports when narrowing is necessary.
- The real-catalog earbuds-and-power-bank scenario and a synthetic fallback test pass. The full offline suite passed 17 tests with one existing dependency deprecation warning. No live API call or browser verification was performed for this fix.
- Next: restart the backend and verify the request in the browser; continue reviewing cart and activity limitations from the previous checkpoint.

## Live recommendations and storefront integration

- User confirmed a live OpenAI intent response. Added recommendation service, backend routes, catalog-priced and discounted budget checks, follow-up messages, source indicators, local mixed-cart acknowledgement and an activity event file. Connected the workspace to the backend on port 8001 and retained explicit selection before adding suggestions.
- The event log contains a limited set of codes and timestamps, not every user action or tamper-proof proof. Cart state, source labels and acknowledgement are browser-only. Secure checkout, persistent validated cart, voice, browser interaction testing and end-to-end live recommendation testing remain outstanding. Recommendation selection does not optimize across all possible combinations. Saving a larger budget repeats the model request.
- Verification: 15 offline tests passed with one dependency deprecation warning; both frontend scripts passed `node --check`; `git diff --check` passed with line-ending warnings. Browser and live recommendation testing remain outstanding. Next: run a browser smoke test and review the behavior together before any later payment or voice checkpoint.

## Live agent checkpoint 3: intent extraction

- Added `backend/agent/schemas.py`, `backend/agent/shopping_agent.py`, `tests/test_intent.py`, and an intent-only endpoint in `backend/main.py`. Updated README and walkthrough with setup, boundaries and one optional paid test.
- Offline suite: 10 passed, one dependency deprecation warning. OpenAI was mocked; no live request, latency measurement or voice test was performed. The endpoint is not yet connected to recommendations or the storefront.
- Next: confirm one live intent test, then implement deterministic cart validation and recommendations. Voice capture and silence handling remain unimplemented and need a separate tested frontend integration.

## Live agent checkpoint 2: catalog modules

- The user confirmed `/api/health` returns HTTP 200 and the expected JSON. An offline test run before checkpoint 2 passed five tests with one dependency deprecation warning.
- Added `backend/catalog/repository.py`, `search.py`, `ranking.py`, and `tests/test_catalog.py`. Catalog data and the storefront were not changed. The modules are not yet connected to the API or cart; budget enforcement remains future work.
- Three catalog tests passed with the bundled Python runtime. The full offline suite passed eight tests with one dependency deprecation warning; `git diff --check` passed with line-ending warnings. Search requires all meaningful words and may miss synonyms; ranking uses catalog heuristics. Next: review this checkpoint before implementing validated live intent extraction.

## Live agent checkpoint 1 preparation

- Inspected the organizer guidelines, existing storefront, backend, configuration sheet and V3 catalog. The catalog has 250 products in a top-level `products` array; the UI remains a fixed-example preview.
- Reused the existing health endpoint, backend skeleton and pinned dependency list; added offline configuration tests and a health-response assertion. Updated README and the code walkthrough with separate-port Windows setup. No catalog, storefront, API key or payment behavior changed.
- Two configuration tests passed using the bundled Python runtime; `git diff --check` passed with line-ending warnings. The bundled runtime lacks FastAPI, OpenAI, pytest and their dependencies; `py` is not available on PATH. HTTP tests and an actual health-server check still require a Python installation and project dependencies. No live OpenAI call was made.
- Next: install Python and dependencies, start the backend and confirm `/api/health`; wait for the user's confirmation before checkpoint 2.

## Frontend structure checkpoint

- Moved the storefront entry page, styles and scripts into `frontend/`, `frontend/css/` and `frontend/js/`; updated their URLs and the backend's explicit static-file allowlist. The synthetic catalog remains in `data/`.
- Added empty planned backend feature folders and `frontend/assets/`, retained with `.gitkeep` files. They do not implement those features.
- Both relocated JavaScript files passed `node --check`. A Node file check found all four linked CSS/JavaScript files and verified the catalog contains 250 products across 10 categories. `git diff --check` passed with line-ending warnings.
- Browser interaction and backend tests remain outstanding; Python is unavailable on PATH. Next: review the structure, test the interface in a browser, and review changes before any separately approved commit.

## Repository orientation checkpoint

- Mapped the current files in README and added a beginner-friendly local Git workflow. Working storefront paths and existing uncommitted changes were preserved.
- Read the organizer's guidelines: synthetic data, explicit approval, and application-enforced checkout safeguards remain required for the eventual submission.
- `node --check app.js` and `node --check workspace.js` passed. Python was unavailable on PATH, so backend tests were not run. Browser interaction testing remains outstanding.
- Next: review this checkpoint together, then agree on a small code readability or structure change and verify it before proceeding. Review and approve any commit separately.

## Checkpoint A preparation

- Initialized a local Git repository and committed the existing storefront baseline after approval. The ignore rules exclude local secrets, generated data and reference documents.
- Read the organizer guidelines and the requested checkpoint. The current storefront remains an offline preview; no live API call or deployment has been performed.
- Python was not found on PATH during inspection. The user approved installation, but the official Python installer download failed because the host aborted the connection; Python and dependencies were not installed.
- `node --check app.js` and `node --check workspace.js` passed after these documentation changes. `git diff --check` passed for the unstaged documentation edits. The previously existing blank line at the end of workspace.js was present in the baseline.
- Next: implement and test the minimal backend and document its setup; obtain separate approval before any paid connectivity test or checkpoint commit.
- Added an untested FastAPI backend draft, pinned dependency list, two mocked tests and architecture/code walkthrough. The existing workspace still uses preview responses. Backend tests and live connectivity have not run; Checkpoint A is incomplete. Request timeout and failure tests, browser testing, robust deployment safeguards and a separately approved live smoke test remain outstanding.

## Milestone 02A work

- Documented the storefront, workspace, styles and markup with code-block comments and added `CODE_GUIDE.md` to explain data flow and integration boundaries.
- Restored the ₹10,000 budget default and ₹25,000 maximum. The slider and number input synchronize, the slider fill changes with the value, and a warning appears above 80%.
- Preserved the storefront and catalog, and added an expanded workspace with assistant, shared bag and local activity panels, compact mode, responsive tabs, settings and preview recommendation selection.
- Added the synthetic ACCENOVA coupon, now automatically applied at 10% of the sale subtotal capped at ₹1,000, and a floating bag shortcut with the shared item count and final price. No recommendations enter the bag until the customer explicitly selects the add action.
- Added local UI event records and visible AI/voice limitations. No live AI, speech, checkout or payment was implemented.
- Changed `index.html`, `app.js`, `workspace.js`, `workspace.css`, `README.md` and `PROGRESS.md`. The catalog was not modified.

## Checks performed

- Budget boundary check executed against the `budget` function with a simulated DOM: ₹10,000 and ₹20,000 showed no warning; ₹20,001 and ₹25,000 showed a warning; ₹30,000 clamped to ₹25,000 and ₹0 clamped to ₹1. Both controls and the slider fill were checked.
- `node --check app.js` and `node --check workspace.js` passed during implementation.
- Node catalog inspection found 250 products and 10 categories; example records contained IDs, numeric prices and stock.
- Latest Node checks: both JavaScript files passed syntax checks. The automatic coupon returned ₹0 on ₹0, ₹0.10 on ₹1, ₹100 on ₹1,000, and ₹1,000 on both ₹10,000 and ₹20,000.
- Browser visual and interaction testing has not been performed. The acceptance criteria are therefore not fully verified.

## Known limitations and next task

- The preview uses fixed in-stock catalog examples, not search, ranking or AI. Images remain placeholders where unavailable.
- The browser's shared cart, coupon and budget are local demonstrations, not trusted security controls. State resets on refresh.
- Divider resizing currently supports pointer dragging only; keyboard resizing is not implemented. Panel minimum widths and all responsive combinations still need browser verification.
- Manually smoke test the workspace on desktop and mobile, both themes, settings, cart synchronization, stock limits, coupon calculations, resizing and keyboard operation. Address any issues before declaring the milestone fully verified.
- After this milestone, integrate the approved discovery service and then a secure backend with explicit consent. Do not execute real payments.
# Workspace interaction checkpoint

Added session-only address preferences, optional automatic recommendation additions, and a simulated address and amount review. Refreshed cart savings styling. Voice remains unavailable pending an approved OpenAI transcription integration; browser testing remains necessary. No payment or secure authorization is implemented.
# Voice and session limit checkpoint

Raised the bounded default session token allowance to 25,000 and made limit errors actionable. Added OpenAI Realtime transcription through a local server connection and a single microphone control. Voice connections are capped per local session; the browser stops a recording after one minute. This remains a local, unauthenticated preview, and live microphone, OpenAI model access, audio usage reporting, and end-to-end behavior still require verification. The offline suite is run separately; see the final delivery for actual results.
# Local testing changes

Removed local request, token and voice session caps at the owner's request. Added distinct microphone start and stop tones, updated examples to fit ₹10,000, aligned address controls and moved cart review and simulated amount approval into the workspace cart. Offline suite: 21 passed, one dependency deprecation warning; JavaScript syntax check passed. Live microphone and browser interaction remain unverified. OpenAI account limits and charges still apply.

# Shopping recommendation checkpoint

Added session context, catalog-priced cart snapshots, basic family synonyms, deterministic price and brand filtering, ranked alternatives and review flags. Added a friendly response style instruction and removed emoji and long dashes from frontend code. Offline tests initially passed: 24 tests, one dependency deprecation warning; workspace JavaScript syntax check passed. The shopping flow has not been exercised with a live model or browser. The next task is to complete structured intent updates, hard attribute enforcement, concurrent session safety, full cart reference handling and end-to-end browser verification before treating the requested architecture as complete.

# Structured follow-up checkpoint

Added structured model fields for price, explicit attributes, brand exclusions and cart references. Catalog text must contain each required attribute. A single matching cart item can provide a cheaper-price reference; ambiguous references ask for clarification. Replacement suggestions do not mutate the cart and require confirmation. A session lock serializes recommendation turns in this local process. Tests cover these rules and turn ordering. Full natural-language coverage, multi-process session storage, actual cart replacement, live-model integration and interactive browser verification remain future work.

Verification: `.\.venv\Scripts\python.exe -m pytest -q` passed 29 tests with one dependency deprecation warning. `node --check frontend/js/workspace.js` passed. Tests use mocked model responses; no live model or browser test was run.

# Multi-item checkpoint

The recommendation endpoint now builds a complete bundle using catalog candidates, combined stock and a shared hard subtotal limit. Bundle items are preselected together and require explicit review. Tests cover a catalog-backed bundle, combined stock, hard budget, approximate targets and the endpoint. The search is bounded and may miss a combination that would require relaxing a preferred brand after another item consumes the budget. The local mocked browser fixture started, but two isolated headless Chrome launches produced no result signal; browser behavior remains unverified. Next: complete an interactive browser smoke test and improve cross-item relaxation and structured per-item constraints.

Verification: `.\.venv\Scripts\python.exe -m pytest -q` passed 33 tests with one dependency deprecation warning. `node --check frontend/js/workspace.js` and `node --check tests/browser_smoke_server.js` passed.

# Cross-item relaxation checkpoint

The bundle search first tries all exact candidates, then considers labeled soft brand and related-family alternatives if needed to fit the complete request. Hard brand, exclusions, stock and the budget continue to apply. The synthetic test covers an exact bundle, a cheaper alternative, a hard-brand rejection and exclusions. The offline suite passed 34 tests with one dependency deprecation warning. An isolated headless Chrome run against the local mock fixture reported `selected=2,before=0,after=2`, confirming that both bundle items remained outside the cart until confirmation and were then added. This is not a live OpenAI test. Per-item structured hard constraints, more browser paths and multi-process state remain next tasks.
# P1 repository hygiene checkpoint

Documented current architecture, repository file groups and permanent engineering standards; added ignore rules for generated browser smoke artifacts. Existing application changes were preserved. The two smoke output files were removed. Browser profile deletion remains pending protected-file approval. Organizer and security DOCX review remains incomplete because the organizer file was locked and the other documents could not be read as DOCX archives. No payment security implementation or KPI result is claimed. Next: finish the document review, resolve cleanup access, then review checkpoint 2 design and tests.

# P1 wallet and cart foundation

Added a local SQLite simulated wallet and versioned catalog-priced cart foundation, a persisted budget and cumulative-spend field, and local demo routes. The wallet is displayed from the backend when available. The existing browser cart and preferences are not connected to the canonical cart; the local cookie can be replaced to create another demo wallet, so this is not payment-grade identity or cumulative-budget enforcement. No debit, approval or payment is implemented. Tax and shipping are zero; catalog stock is checked but not reserved or decremented. Complete identity, budget lifetime and shared cart integration before any settlement. The organizer guidelines were subsequently read; the consolidated security specification replaces the unreadable research copies. All official KPIs remain not measured.

Verification: the offline Python suite passed 39 tests with one dependency deprecation warning in 17.30 seconds. The new tests use isolated temporary databases; no browser interaction or live OpenAI request was tested.

# P1 checkpoint 2 follow-up

Reviewer account work in progress: added separate local reviewer credentials and wallets, hashed passwords, expiring server-side session records and a database-backed local attempt limit. Preserved the earlier shared customer data without automatic migration. Chrome launched with an isolated temporary profile but returned no output for a blank page; browser sign-in and cart behavior remain unverified. There is no account recovery, and this local identity is not ready for payment authorization. No payment is implemented. See the current delivery for test outcomes.

Verification: the full offline suite passed 44 tests with one dependency warning before the final sign-in timing change. The final focused reviewer/cart suite passed 10 tests with one warning in 117.08 seconds. JavaScript syntax and `git diff --check` passed; browser interaction was not verified.

Additional verification: an isolated API test confirmed that a second session using a stale cart version cannot overwrite a previously saved cart. The targeted checkout foundation suite passed 7 tests with one dependency deprecation warning in 14.52 seconds. Separate reviewer accounts and interactive browser verification remain outstanding; the current local identity is shared.

The local demo now reattaches fresh browser sessions to one persisted customer and synchronizes the shared cart and confirmed budget to server state. The server rejects stale cart versions and checks stored cumulative spend. Multiple existing customer rows are rejected for manual review rather than silently merged. Restored source labels default to manual. This single local identity is shared among local users and is not authentication; no payment or spend recording exists yet. The offline suite passed 40 tests with one dependency deprecation warning in 6.50 seconds. Browser integration, end-to-end settlement budget enforcement and multi-user identity remain unverified; all official KPIs remain not measured.
