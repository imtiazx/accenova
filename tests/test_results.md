# Automated test results

- Run started: 2026-12-18 13:36 IST (2026-12-18T08:06:47Z)
- Commit: `9cd4494` (working tree had uncommitted files: new evidence files and scripts/export_lab_evidence.py; no application code was changed)
- Environment: Python 3.13.14, pytest 8.3.5, Windows 11
- Command: `.\.venv\Scripts\python -m pytest -q --basetemp=<fresh folder outside the repo> --junitxml=<file>`
- **Result: `404 passed, 1 warning in 224.90s (0:03:44)`**
- Failures: none
- No test calls OpenAI: model responses are replaced by test doubles. GitHub Actions runs the same suite on every push
  (`.github/workflows/tests.yml`).
- Note: on Windows, a run that reuses the default `.pytest-tmp` folder can report setup errors when pytest cannot
  clean that folder. Those are not test failures; `--basetemp` pointing to a fresh folder avoids them.

## Per file

| Test file | Passed | Failed | Skipped | Time (s) |
|---|---|---|---|---|
| tests/test_ai_budget.py | 5 | 0 | 0 | 4.9 |
| tests/test_api.py | 7 | 0 | 0 | 3.0 |
| tests/test_attack_lab.py | 36 | 0 | 0 | 49.1 |
| tests/test_attacks.py | 23 | 0 | 0 | 26.9 |
| tests/test_catalog.py | 3 | 0 | 0 | 0.0 |
| tests/test_catalog_audit.py | 16 | 0 | 0 | 1.6 |
| tests/test_checkout_channel.py | 3 | 0 | 0 | 2.8 |
| tests/test_checkout_foundation.py | 11 | 0 | 0 | 10.4 |
| tests/test_config.py | 2 | 0 | 0 | 0.0 |
| tests/test_conversation_replies.py | 21 | 0 | 0 | 2.9 |
| tests/test_conversation_turns.py | 18 | 0 | 0 | 6.0 |
| tests/test_intent.py | 4 | 0 | 0 | 0.1 |
| tests/test_invoice_and_delivery.py | 3 | 0 | 0 | 3.3 |
| tests/test_ops.py | 4 | 0 | 0 | 4.7 |
| tests/test_photo_search.py | 22 | 0 | 0 | 25.5 |
| tests/test_product_photos.py | 2 | 0 | 0 | 0.3 |
| tests/test_prompt_guard.py | 7 | 0 | 0 | 1.0 |
| tests/test_public_deploy.py | 6 | 0 | 0 | 3.2 |
| tests/test_ranking_scenarios.py | 38 | 0 | 0 | 14.0 |
| tests/test_rec_119_206.py | 76 | 0 | 0 | 37.5 |
| tests/test_rec_budget_constraints.py | 52 | 0 | 0 | 14.4 |
| tests/test_recommendation.py | 13 | 0 | 0 | 2.9 |
| tests/test_recommendation_invariants.py | 22 | 0 | 0 | 2.2 |
| tests/test_shopping_session.py | 8 | 0 | 0 | 1.0 |
| tests/test_spend_analyser.py | 2 | 0 | 0 | 0.1 |
| **Total (25 files)** | **404** | **0** | **0** | |
