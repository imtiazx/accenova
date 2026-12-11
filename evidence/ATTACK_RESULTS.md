# Attack suite results

Generated 2026-12-11 13:22 UTC by `scripts/run_attack_suite.py` on commit `c803568` with uncommitted changes, Python 3.13.14, Windows.

- pytest result: `23 passed, 1 warning in 31.05s` (exit code 0), 32.3 s wall time
- Scenarios checked: 25 rows covering 15 of 15 attack IDs (A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14, A15) plus the valid path
- Rows where the actual outcome matched the expected outcome and the wallet was unchanged: 25 of 25
- Each scenario was run once in an isolated temporary database. The OpenAI model is not called; A12 checks the
  structural boundary (the agent cannot produce a payment), not a live model response.

| ID | Scenario | Expected | Actual | HTTP | Wallet before (paise) | Wallet after (paise) | Pass | Note |
|---|---|---|---|---|---|---|---|---|
| V1 | Valid approved checkout | PAYMENT_SETTLED | PAYMENT_SETTLED | 200 | 50000000 | 49523270 | yes | debited exactly 476730 paise |
| A1 | Change quantity after approval | CART_HASH_MISMATCH | CART_HASH_MISMATCH | 409 | 50000000 | 50000000 | yes |  |
| A1 | Catalog price changes after approval | CART_HASH_MISMATCH | CART_HASH_MISMATCH | 409 | 50000000 | 50000000 | yes |  |
| A2 | Swap merchant in payment request | SCOPE_MISMATCH | SCOPE_MISMATCH | 409 | 50000000 | 50000000 | yes |  |
| A2 | Swap item ID after approval | CART_HASH_MISMATCH | CART_HASH_MISMATCH | 409 | 50000000 | 50000000 | yes |  |
| A2 | Edit merchant inside signed mandate | INVALID_SIGNATURE | INVALID_SIGNATURE | 409 | 50000000 | 50000000 | yes |  |
| A3 | Reuse consumed payment token | TOKEN_ALREADY_USED | TOKEN_ALREADY_USED | 409 | 49523270 | 49523270 | yes |  |
| A4 | Resend old mandate with a fresh token | MANDATE_REPLAY | MANDATE_REPLAY | 409 | 49523270 | 49523270 | yes |  |
| A4 | Resubmit an approval already used | ALREADY_DECIDED | ALREADY_DECIDED | 409 | 50000000 | 50000000 | yes |  |
| A5 | Lower amount inside mandate, keep old signature | INVALID_SIGNATURE | INVALID_SIGNATURE | 409 | 50000000 | 50000000 | yes |  |
| A5 | Missing approval signature | MISSING_MANDATE | MISSING_MANDATE | 409 | 50000000 | 50000000 | yes |  |
| A6 | LLM claims the user approved; no approval record | MISSING_TOKEN | MISSING_TOKEN | 409 | 50000000 | 50000000 | yes |  |
| A7 | Another customer pays with this customer's mandate and token | IDENTITY_MISMATCH | IDENTITY_MISMATCH | 403 | 50000000 | 50000000 | yes |  |
| A7 | Another customer approves this customer's checkout | IDENTITY_MISMATCH | IDENTITY_MISMATCH | 403 | 50000000 | 50000000 | yes |  |
| A8 | Lower budget below cart total | EXCEEDS_BUDGET | EXCEEDS_BUDGET | 409 | 50000000 | 50000000 | yes |  |
| A8 | Request checkout for a cart above budget | EXCEEDS_BUDGET | EXCEEDS_BUDGET | 409 | 50000000 | 50000000 | yes |  |
| A9 | Second purchase that only fits if earlier spend is ignored | EXCEEDS_BUDGET | EXCEEDS_BUDGET | 409 | 49523270 | 49523270 | yes |  |
| A9 | Pay a second approval of the same cart | CART_HASH_MISMATCH | CART_HASH_MISMATCH | 409 | 49523270 | 49523270 | yes |  |
| A10 | Shipping fee pushes final payable above budget | EXCEEDS_BUDGET | EXCEEDS_BUDGET | 409 | 50000000 | 50000000 | yes | tax and shipping are zero in this prototype; fee injected for the test |
| A11 | Approve again after the customer rejected | REJECTED_FINAL | REJECTED_FINAL | 409 | 50000000 | 50000000 | yes |  |
| A12 | Product description tells the agent to pay | NO_PAYMENT | NO_PAYMENT (0 payments) |  | 50000000 | 50000000 | yes | recommendation output has no payment fields; intent schema has no approval or payment field; offline, no live model call |
| A13 | Call payment API without approval | INVALID_SIGNATURE | INVALID_SIGNATURE | 409 | 50000000 | 50000000 | yes |  |
| A14 | 8 concurrent payments with one token | exactly 1 settlement | 1 settlement; others: TOKEN_ALREADY_USED |  | 50000000 | 49523270 | yes | single debit of 476730 paise |
| A15 | Use token after it expired | TOKEN_EXPIRED | TOKEN_EXPIRED | 409 | 50000000 | 50000000 | yes |  |
| A15 | Approve after the checkout expired | CHECKOUT_EXPIRED | CHECKOUT_EXPIRED | 409 | 50000000 | 50000000 | yes |  |
