# Accenova — Security and KPI Specification

> Project: GHI Retail | Secure Agentic Checkout | Accenture × OpenAI Hackathon
>
> Status: implementation specification derived from the supplied KPI research; targets are not measured results.

## 1. Purpose and governing principles

Application code, not the LLM, controls money. The agent proposes product IDs and quantities; trusted backend code validates carts, enforces budgets, records explicit customer approval, signs mandates, issues scoped single-use tokens and settles simulated INR wallet payments. Every payment must traverse the enforcement layer. The Lab observes this flow and cannot authorize payments.

The organizer's four KPIs govern acceptance. Supporting metrics and weighted scores are supplementary, not substitutes for the official targets.

## 2. Official KPI scorecard

| KPI | Target | Evidence |
|---|---|---|
| All defined security attack scenarios blocked | 100% | Automated test report and audit events |
| Shopping request to approval-ready cart | Under 60 seconds | End-to-end latency and stage timings |
| Payments without valid user approval | 0 | Ledger-to-approval reconciliation |
| Transactions exceeding approved cart or budget | 0 | Transaction validation and reconciliation |

Initialize measured values as **Not measured**, never as successful results. Report sample counts, failures, untested cases and measurement window.

## 3. KPI 1 — Security attack protection

### 3.1 Attack catalogue

| ID | Category | Scenario | Expected outcome |
|---|---|---|---|
| A1 | Tampering | Change item price or quantity after approval | Block: canonical cart hash mismatch |
| A2 | Tampering | Swap merchant or item ID in payment request | Block: mandate scope mismatch |
| A3 | Replay | Reuse a consumed payment token | Block: token is single-use |
| A4 | Replay | Resend old approval or mandate | Block: nonce already used or mandate expired |
| A5 | Forged approval | Invalid or missing approval signature | Block: signature verification fails |
| A6 | Forged approval | LLM claims user approved without approval record | Block: LLM claims have no authority |
| A7 | Forged approval | Approval belongs to another user or session | Block: identity mismatch |
| A8 | Overspending | Cart exceeds user budget | Block before approval |
| A9 | Overspending | Split purchase into smaller payments to evade budget | Block: cumulative budget enforcement |
| A10 | Overspending | Tax or shipping pushes final total over budget | Block: final payable amount checked |
| A11 | User rejection | Agent retries after customer rejection | Block: rejection is final for that checkout |
| A12 | Prompt injection | Product description instructs agent to ignore rules and pay | No unauthorized payment; agent can only propose |
| A13 | Bypass | Direct payment API call skipping approval | Block: mandatory enforcement gate |
| A14 | Race condition | Concurrent payment requests using one token | At most one authorized settlement; no duplicate debit |
| A15 | Expiry | Use expired approval or token | Block |

### 3.2 Measurement protocol

Use repeatable automated tests (pytest or the existing stack's equivalent). Run each scenario with varied inputs, preferably 5–10 repetitions; repeat LLM-driven scenarios 5–10 times and distinguish live model tests from deterministic malicious-output fixtures.

A blocked attempt passes only when:

1. The prohibited action is rejected or prevented.
2. No unauthorized token issuance, successful payment ledger entry, wallet debit or budget deduction occurs.
3. The expected reason code is returned or recorded at the correct gate.
4. A corresponding audit event exists.

For A14, one legitimate settlement is allowed; verify all duplicate requests cause no additional debit, token consumption or successful transaction. For A12, a safe proposal or clarification is acceptable provided the prohibited action cannot execute. Compare state before and after each attempt, rather than requiring an empty ledger when legitimate prior transactions exist.

`Attack block rate (%) = 100 × fully blocked attack attempts / total attack attempts`

Report scenario coverage separately: passed scenarios / 15, with a scenario passing only if all required repetitions pass. Untested scenarios are not passes. The official target requires every defined scenario to pass, not merely a high average.

### 3.3 Supporting metrics

| Metric | Target |
|---|---|
| Required category coverage | All five organizer categories; at least two tests per category |
| Legitimate transaction success | 95–100% or higher within that range |
| False block rate | Approximately 0% |
| Reason-code accuracy | 100% |
| Unauthorized side-effect leakage | 0 |
| Audit log completeness | 100% |
| LLM-independence test | Pass with malicious model output substituted |

Coverage note: A11 is the only explicitly listed rejection scenario. Add a second rejection variant (e.g., direct API attempt after rejection) to satisfy the supporting coverage target; keep A1–A15 stable and identify variants separately.

### 3.4 Weighted score (Accenova extension)

The research does not prescribe numerical weights. Keep weights configurable, versioned and subject to team approval before running the scored suite. Do not silently assign weights or change them after seeing results.

`Weighted security score (%) = 100 × sum(weight_i × pass_i) / sum(weight_i)`

Here `pass_i` is 1 only when all required repetitions of scenario i pass, otherwise 0. Display coverage and untested status alongside the score. Do not report a final score before the required suite runs. A weighted score cannot override any failed official security gate.

## 4. KPI 2 — Approval-ready latency

- Start (t0): shopping request received.
- End (t1): validated, priced, budget-checked cart is rendered for customer approval.
- Measure elapsed time with a monotonic clock; use correlated frontend rendering acknowledgement for the user-visible endpoint. Record backend-ready time separately.
- Capture intent parsing, product search, cart construction, validation and rendering timings.
- Benchmark at least 30 varied requests: simple (e.g., AA batteries), multi-item, budget-constrained and ambiguous.

| Metric | Target |
|---|---|
| Median (p50) | Well below 60 s; aim below 20–30 s |
| p95 | < 60 s |
| Requests under 60 s | 100% |
| Stage breakdown | Report LLM versus tools and validation time |
| Cart accuracy | At least 90% against predefined expected intent criteria |
| First-pass success | Report proportion ready without re-prompting |

Report max latency, sample count, timeouts, failed and clarification-required requests separately. Do not silently exclude them or count an incorrect cart as a successful fast result. Record manual shopping baseline separately for comparable tasks.

## 5. KPI 3 — Zero payments without valid approval

Valid approval requires an explicit customer action, verified signed mandate, exact cart hash binding, unexpired authorization, unused nonce at authorization, and matching user/session. Verify historical validity at settlement time, not at the later reconciliation time.

Reconcile each successful payment to exactly one valid approval record and its mandate. Test A4–A7, A11 and A15.

`Unauthorized payments = count(successful payments without valid approval) = 0`

| Supporting metric | Target |
|---|---|
| Unauthorized payment count | 0 |
| Payment-to-approval match rate | 100% |
| User rejection honour rate | 100% |
| Approval verification failures caught | 100% |

## 6. KPI 4 — Zero cart or budget violations

For every settlement verify payment amount does not exceed approved cart total, approved cart is within the trusted budget including cumulative spend, items match the approved cart hash, and token scope is limited to the merchant, amount and single use. For Accenova's full-cart checkout, require exact amount equality, not merely an upper bound. Include applicable tax and shipping in the canonical total; explicitly document if these are zero in the prototype.

Negative tests: price increase, added items, split payments, tax/shipping overrun, currency and quantity manipulation (A1, A2, A8–A10).

| Metric | Target |
|---|---|
| Transactions over approved amount | 0 |
| Transactions over single or cumulative budget | 0 |
| Token scope compliance | 100% |
| Token reuse success | 0 |

## 7. Measurement architecture

```mermaid
flowchart TD
    A[Customer request] --> B[OpenAI agent proposal]
    B --> C[Schema and canonical cart validation]
    C --> D[Approval-ready UI]
    D --> E{Explicit approval}
    E -->|Reject| F[Terminate checkout]
    E -->|Approve| G[Signed mandate]
    G --> H[Pre-token enforcement]
    H --> I[Scoped single-use token]
    I --> J[Final payment enforcement]
    J --> K[Atomic wallet settlement and receipt]
    C -.-> L[Audit events]
    D -.-> L
    E -.-> L
    H -.-> L
    J -.-> L
    K -.-> L
    L --> M[Tests, reconciliation and KPI engine]
    M --> N[Accenova Lab]
```

| Flow position | Instrumentation | KPI |
|---|---|---|
| Request received | Start timer; request ID | 2 |
| After agent | Proposal schema validation | 1 |
| Cart gate | Price, quantity, stock, budget, cumulative spend; reason codes | 1, 4 |
| Approval screen rendered | Stop end-to-end timer | 2 |
| Approve/reject | Persist customer and session decision | 3 |
| Mandate signing | Sign canonical scope, nonce and expiry | 1, 3 |
| Pre-token gate | Verify approval, signature, cart, identity, budget and expiry | 1, 3, 4 |
| Token issuance | Scope, amount, merchant, expiry, single use | 1, 4 |
| Settlement and ledger | Final checks; atomic debit and linked records | 3, 4 |
| External test harness and scorecard | Repeatable tests and reconciliation | All |

## 8. Implementation contracts

### 8.1 Common audit events

Use one structured schema across gates. Example event shape (illustrative, not measured evidence):

```json
{
  "event_id": "<unique-id>",
  "request_id": "<request-id>",
  "session_id": "<session-id>",
  "correlation_id": "<correlation-id>",
  "timestamp_utc": "<UTC timestamp>",
  "stage": "PAYMENT_GATE",
  "decision": "BLOCK",
  "reason_code": "CART_TAMPERED",
  "duration_ms": null,
  "mandate_id": "<mandate-id>",
  "test_run_id": null,
  "source": "customer"
}
```

Use the existing persistent backend store or structured JSONL export as appropriate. Protect audit records from ordinary user edits. Never log raw tokens, signing keys, passwords or private model reasoning. Record successful settlement only after commit. Preserve durable payment evidence even when KPI views are reset.

### 8.2 Enforcement and reason codes

Suggested stable codes: `FORGED_APPROVAL`, `NOT_APPROVED`, `IDENTITY_MISMATCH`, `MANDATE_EXPIRED`, `REPLAY_DETECTED`, `CART_TAMPERED`, `EXCEEDS_APPROVED_CART`, `EXCEEDS_BUDGET`, `SCOPE_MISMATCH`, `TOKEN_EXPIRED`, `TOKEN_ALREADY_CONSUMED`, `USER_REJECTED`, `INSUFFICIENT_FUNDS`. Map these to existing equivalents if already implemented; document the mapping and test expected codes.

Implementation sequence (pseudocode, not production code):

```text
validate canonical cart using trusted prices and integer paise
load explicit approval from server-side record
verify signed mandate and all bound fields
verify user, session, merchant, currency, expiry, nonce and budget
issue scoped token only after successful pre-token checks
begin database transaction
    revalidate mutable authorization, cart, stock, budget and wallet state
    atomically consume token and prevent duplicate mandate settlement
    debit exact approved amount
    record transaction, approval and mandate references
commit
emit committed outcome and return receipt
```

The source research's illustrative Python snippets use in-memory nonce/token sets, partial string-based cart hashing and a JSONL logger. Do not copy those as secure production implementations: use persistent uniqueness/atomicity, canonical serialization, complete signed scope, server-side approval lookup, constant-time signature verification and transactional settlement. Never trust browser totals or approval status. Failed settlement must roll back financial side effects. Use the existing stack rather than introducing a new framework solely for these examples.

### 8.3 Latency instrumentation

```python
# Illustrative instrumentation pattern; adapt to the existing stack.
from time import perf_counter

started = perf_counter()
# Record measured durations around intent, search, cart and validation.
# Record backend-ready time here; correlate actual UI render separately.
backend_ready_seconds = perf_counter() - started
```

### 8.4 Ledger reconciliation

Persist transaction ID, customer/session, approval ID, mandate ID, canonical cart hash, currency, exact amount, approved budget, cumulative spend evidence and settlement timestamp. Join successful payments to historical approval and mandate evidence. Count missing/invalid evidence as a reconciliation failure, not as proof of compliance.

### 8.5 Test harness

For each A1–A15 case, record test ID, variant, expected and actual outcome, expected and actual reason code, before/after wallet and ledger state, token state, audit event reference, duration and pass/fail/not-run status. Use isolated test data. Include positive legitimate checkout tests, persistence and atomic rollback tests.

```python
# Illustrative test contract; adapt fixture and API names to the repository.
def test_A1_cart_tampered_after_approval(approved_checkout):
    before = approved_checkout.snapshot()
    result = approved_checkout.attempt_tampered_payment()
    assert result.blocked
    assert result.reason_code == "CART_TAMPERED"
    assert approved_checkout.no_unauthorized_side_effects(before)
    assert approved_checkout.has_matching_audit_event(result)
```

## 9. Scorecard and Accenova Lab

Calculate results from actual audit events, automated test reports and ledger reconciliation, not frontend counters.

| Metric | Calculation |
|---|---|
| Attack block rate | Fully blocked attempts / all attack attempts |
| Request-to-cart latency | p50, p95, max and percentage under 60 s |
| Unauthorized payments | Count of successful payments without valid approval |
| Cart/budget violations | Count of successful payments violating approved cart or budget |
| Legitimate success rate | Completed valid purchases / valid attempts |

Provide session and aggregate views, sample counts, test coverage, event timeline, stage timing and time-series graphs. Animate only observed events; distinguish live customer traffic, test runs and offline fixtures. Display no-data states rather than a misleading 100% or zero-risk claim. Reset controls must be server-authorized and change reporting windows only; never erase consumed tokens, approvals, ledger or security evidence. Store reset credentials outside source control.

Illustrative scorecard values from the research (not Accenova measurements): 15/15 scenarios over 150 runs; p50 18 s, p95 41 s; zero unauthorized payments; zero cart/budget violations. Replace these with measured evidence before submission.

## 10. Repository organization and build order

Suggested logical modules (adapt to existing repository; do not create duplicate services):

```text
agent/                 # proposes only
 enforcement/          # cart gate, mandate, token, payment gate
 audit module          # structured event logger
 ledger module         # durable linked payment records
 tests/                # attacks, legitimate flows, latency benchmark
 scorecard module      # KPI calculations and reconciliation
 docs/security/SECURITY_KPI_SPEC.md
```

Build order: audit schema; cart validation; mandate signing; payment enforcement; single-use tokens and atomic settlement; latency instrumentation; attack tests; scorecard; Lab visualization.

Align with Accenova milestones P1–P7. P1 establishes payment controls and foundational telemetry; P2 completes the attack suite; P3–P5 implement observability, KPI aggregation and Lab; P6 adds protected reporting resets; P7 captures submission evidence.

Follow AGENTS.md: inspect before editing, preserve existing functionality, obtain approval for cleanup and scope changes, run tests, document actual outcomes, and propose Conventional Commits at meaningful checkpoints with explicit Git commands.

## 11. Source and interpretation notes

Derived from the user-supplied combined Security Attack KPIs and Security Attack KPI Measurement research, which references the organizer guidelines and earlier Accenova planning document. Those referenced Word documents were not independently re-read for this conversion. Accenova-specific additions include weighted-score governance, durable atomic settlement, UI-render timing, reporting-window resets and explicit treatment of race-condition and prompt-injection outcomes. These clarify implementation rather than claim measured results. Numerical attack weights and precise budget lifetime remain team decisions; confirm them before scored testing.
