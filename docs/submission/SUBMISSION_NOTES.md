# Accenova submission notes

Team: _(fill in)_ · Challenge: **1. Secure Agentic Checkout (Retail · Agentic)** for GHI Retail.

Items marked **TEAM TO FILL** need facts only the team has. Do not replace them with estimates.

## 1. Problem and business impact

GHI Retail wants agent-led shopping, but an agent that can pay creates fraud and overspend risk. Accenova lets a customer describe a need in plain language and get an approval-ready cart, while payment stays under deterministic controls that the agent cannot reach.

- Baseline (manual shopping for the same requests): **TEAM TO FILL** with your own timed runs. Method: one person shops the first 3 prompts in `scripts/measure_agent_latency.py` manually in the storefront, stopwatch from starting to type until the cart is ready for checkout; record each time.
- With Accenova: see `evidence/LATENCY_RESULTS.md` (live API) and the Request to approval-ready tile on `/ops` (browser-measured).
- Risk outcome: see `evidence/ATTACK_RESULTS.md`. Zero payments without approval and zero over-budget payments are computed by `/api/ops/kpis` from stored payments.

## 2. OpenAI usage (disclosure)

| What | Where | Live or offline |
|---|---|---|
| OpenAI Responses API with Structured Outputs (strict JSON schema) for shopping-intent extraction and multi-turn intent updates | `backend/agent/shopping_agent.py`, `backend/main.py:call_model` | Live when `OPENAI_API_KEY` and `OPENAI_MODEL` are set; tests mock it |
| Model: value of `OPENAI_MODEL` used for the recorded runs | **TEAM TO FILL** (for example the model shown in `evidence/LATENCY_RESULTS.md` run notes) | Live |
| Realtime transcription (voice) | `backend/main.py:/api/voice/session` | Present in code, hidden in UI, not demonstrated |
| ChatGPT Enterprise / Codex used during the build | **TEAM TO FILL**: describe honestly which tools wrote or reviewed which parts | Build time |

Token usage per request is returned by the API and stored per agent turn (`total_tokens` in `audit_events`); the latency report sums it.

## 3. Test results (expected vs actual)

- `evidence/ATTACK_RESULTS.md`: A1 to A15 plus the valid path, each with expected reason code, actual reason code, HTTP status and wallet before/after. Includes 8 concurrent payments with one token.
- Full offline suite: `.\.venv\Scripts\python -m pytest`. Record the final count here after the last run: **TEAM TO FILL**.

## 4. KPI results against baseline

| Official KPI | Target | Result | Source |
|---|---|---|---|
| All defined attack scenarios blocked | 15 of 15 | from `evidence/ATTACK_RESULTS.md` | attack suite run |
| Request to approval-ready cart | under 60 s | p50 / p95 from `evidence/LATENCY_RESULTS.md` | live run, **TEAM TO FILL** after running |
| Zero payments without valid approval | 0 | `/ops` tile 3 | DB query over all recorded payments |
| Zero transactions exceeding approved cart or budget | 0 | `/ops` tile 4 | DB query over all recorded payments |

## 5. Cost and productivity

- Cost per agent request = tokens per request (from the latency report) multiplied by the published price of the model you used. **TEAM TO FILL** with the price you looked up and the date. The checkout itself makes no API calls.
- Total API spend during the hackathon: **TEAM TO FILL** from the OpenAI usage dashboard.
- Productivity: time saved per order = baseline minutes minus measured agent time. Only report it once both are measured.

## 6. Responsible AI and governance

- **Least authority.** The model receives only the customer's message (and previous structured intent). It returns a schema with no approval or payment fields. It never sees catalog prices.
- **Human in control of money.** Every payment requires the customer to approve the exact amount and cart fingerprint. Rejection is final. Operations staff can see everything but cannot approve, pay or override.
- **Deterministic enforcement.** Budget, approval, mandate signature, token scope, expiry, single use and cart integrity are checked by code inside one database transaction (see `docs/ARCHITECTURE.md`).
- **Prompt-injection resilience.** Product text and customer text are treated as data. Attack A12 shows injected product text cannot create a payment.
- **Transparency without exposing reasoning.** The agent feed shows observable steps (intent extracted, searches, candidate counts, proposal) and never private model reasoning.
- **Privacy.** Synthetic catalog and simulated INR only; no real customer data. Passwords are salted PBKDF2 hashes; tokens and sessions are stored only as hashes; the API key lives only in the server's environment; responses are sent with `store=False`.
- **Honest evidence.** Every reported number comes from a script or a database query. Unmeasured values are shown as "Not measured".
- **Known limits.** Local demo only; approval is a click without step-up authentication; tax and shipping are zero; stock is not decremented; keyword search can miss synonyms.

## 7. Demo script (about 3 minutes)

1. Two windows side by side: storefront `http://127.0.0.1:8001/` and control room `/ops`.
2. Ask Accenova: "Earbuds and a smartwatch under 5000". Point at the agent feed filling in on `/ops` and the measured time.
3. Review the proposal, add it to the cart, open secure checkout, show the frozen amount and cart fingerprint.
4. Click Reject. Show the exception queue entry and that nothing was charged.
5. Start again, Approve and pay. Show the steps (approval, mandate, token, settlement), the receipt and the wallet change.
6. Show `evidence/ATTACK_RESULTS.md`: 15 attacks, actual equals expected, wallet unchanged.

## 8. Packaging checklist

- [ ] `README.md` run steps work from a fresh clone
- [ ] `docs/architecture.svg` (export to PNG if the evaluator needs it)
- [ ] `evidence/ATTACK_RESULTS.md` regenerated on the final commit
- [ ] `evidence/LATENCY_RESULTS.md` from a live run
- [ ] Screenshots: storefront, agent proposal, approval panel, receipt, rejection, `/ops`
- [ ] Screen recording of the demo script
- [ ] No keys or secrets: search the ZIP for `sk-` and `OPENAI_API_KEY=` with a value
- [ ] Exclude `.venv`, `accenova-demo.sqlite3`, `.pytest-tmp`, `reference/`, `activity.log`, `docs/*.docx`
- [ ] ZIP named with the team name
