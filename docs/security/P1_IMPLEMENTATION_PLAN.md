# P1 implementation plan — proposed for approval

This plan supplements `SECURITY_KPI_SPEC.md` and the P1 milestone instructions. It is a proposal, not evidence that a control or KPI has passed. Preserve A1–A15 and all four official KPIs. The full attack suite and scorecard remain later milestones.

## Gaps to address

- Existing browser cart, approval and wallet are previews; server sessions are not authenticated customers. Establish securely identified demo sessions and request protection before exposing financial operations.
- Persist a canonical cart, trusted customer-confirmed budget and cumulative spend for a defined budget scope. Check final payable amount, including explicit tax and shipping values, not just item subtotal. Decide the existing coupon treatment without silently changing shopping behavior.
- Persist explicit approve/reject decisions bound to the exact customer, session, merchant, cart version/hash, amount, currency and budget. Rejection ends that checkout; a changed binding requires fresh approval.
- Use canonical serialization, signed mandates, secure nonce and expiry, pre-token enforcement, scoped short-lived tokens stored by digest, and final enforcement. Prevent replay of approvals, mandates and tokens with durable constraints; the agent has no payment tool.
- Atomically revalidate mutable state, consume authorization, debit wallet, record budget spend, update inventory if supported and write linked receipt and audit evidence. Enforce uniqueness and rollback on failure. Record committed success only after commit.
- Use one structured audit schema with correlation identifiers, UTC timestamps, stage, decision, reason codes, durations and customer/test/offline source. Do not record secrets, bearer tokens or private model reasoning. Protect durable evidence and retain it independently of future reporting resets.
- Record backend-ready timing and prepare correlated frontend render acknowledgement using monotonic elapsed time. Record real stage durations and failures; no latency target is claimed until measured.
- Persist enough settlement-time evidence for payment-to-approval and cart/budget reconciliation, including cumulative spend and historical validity. Missing evidence is a failure, not a pass.

## Checkpoints

1. Repository hygiene and standards: partially complete; browser profile cleanup is manual. Preserve existing uncommitted work.
2. Persistent simulated wallet and canonical cart: use existing FastAPI and Python SQLite support; integer paise, customer/session isolation, trusted prices and stock, versioned cart, confirmed budget and cumulative-spend model. No debit endpoint or payment claim. Add isolated tests and documentation.
3. Explicit approval, signed mandates and scoped tokens: durable decision, rejection, scope, expiry, nonce, signatures and pre-token gate; tests for tampering, scope, identity, replay and rejection. No agent payment access.
4. Simulated checkout: final gate and atomic settlement, linked ledger and receipt; integrate existing storefront without unrelated redesign. Test concurrency, rollback, restart and changed price/stock.
5. P1 foundation validation: execute the milestone's minimum positive and negative tests with actual structured evidence, reason codes, state comparisons and measured durations. Keep the complete A1–A15 repeated attack suite for P2, alongside its separate rejection variant; do not mark unexecuted scenarios passed.

At each checkpoint document module behavior, Windows setup, tests, limitations and next step; review diffs and ask before committing or moving on.

## Official KPIs

1. All defined security attack scenarios blocked.
2. Shopping request to approval-ready cart under 60 seconds.
3. Zero payments without valid user approval.
4. Zero transactions exceeding approved cart or budget.

Initialize each result as Not measured. Later reporting must include sample counts, failures, untested cases and the measurement window. A backend-ready timestamp alone is not the rendered approval-ready endpoint.

## Acceptance and deferred work

P1 tests must cover valid checkout, rejection, missing approval, cart and price tampering, budget violation, invalid/expired mandate, replay, concurrent duplicate requests, insufficient balance, price/stock change, atomic rollback, restart persistence and storefront regression. Compare wallet, token, budget and ledger state before and after blocked attempts; check expected reason codes and audit evidence where applicable. Include cumulative split-payment and final total including tax/shipping in the design and targeted foundation tests. Test data must be isolated from demo data.

P2 completes all A1–A15 with required repetitions, attack variants, expected/actual reason codes, audit references and side-effect checks, distinguishing mocked from live model runs. P3–P5 cover KPI aggregation and Lab; P6 covers authorized reporting-window resets; P7 covers submission evidence. A 30-request latency benchmark, reconciliation scorecard and weighted scoring are not claimed as completed in P1. Weights remain unassigned until approved.

## Decisions before implementation

- Budget lifetime: proposal is one customer-confirmed shopping session, with cumulative successful spend charged against it; define when a new session or budget can be created without bypassing the prior limit.
- Pricing: preserve the existing coupon semantics, calculate it deterministically on the server in paise, and explicitly represent tax and shipping as zero only if that matches the approved prototype behavior.
- Identity: specify a local-only securely identified demo customer and server session, request protection and restart behavior before introducing a wallet endpoint; shared hosting requires a separate approved authentication and HTTPS design.
- Inventory: define whether catalog stock is a static demo availability check or persisted/decremented stock; do not imply reservations or settlement inventory updates if they do not exist.
