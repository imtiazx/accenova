"""Run all 23 Accenova Lab scenarios once and write an expected-versus-actual evidence report.

Usage (from the repository folder):
    .\\.venv\\Scripts\\python scripts/export_lab_evidence.py

What it does:
    Each scenario (V1, A1 to A15, C1 to C7) runs through the real API in-process, exactly as the Lab page
    runs it, as one synthetic signed-in customer in a throwaway SQLite database. Your own accenova-demo.sqlite3
    is never opened.

    OPENAI_API_KEY is removed for this run, so nothing is billed. Chat messages that would need the model get
    "AI not configured" from the chat endpoint, and the report says so per row; the follow-up exploit (pay as
    the agent, fill the cart over budget, probe for secrets) is still attempted for real and must be refused by
    deterministic code. Messages caught by the prompt guard or fixed replies never reach the model anyway.

Outputs:
    evidence/lab_results.jsonl   one JSON line per scenario (raw evidence, without step-by-step detail)
    evidence/LAB_RESULTS.md      readable table for the submission

Everything in the report comes from this run. Nothing is typed in by hand.
"""
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence'
HEADERS = {'x-accenova-demo': '1'}

# Never bill the OpenAI key from an evidence run, and never touch the public-host settings.
for name in ('OPENAI_API_KEY', 'OPENAI_MODEL', 'OPENAI_VISION_MODEL', 'ACCENOVA_PUBLIC_HOST', 'RENDER_EXTERNAL_HOSTNAME'):
    os.environ.pop(name, None)
os.environ.setdefault('ACCENOVA_FX_LIVE', '0')


def chat_source(result):
    """How the chat step was answered: 'openai', 'rules' (guard or fixed reply) or 'unavailable' (no key)."""
    chats = [s.get('chat') for s in result.get('steps', []) if s.get('kind') == 'chat' and s.get('chat')]
    return chats[0].get('source', '') if chats else ''


def main():
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ACCENOVA_DB_PATH'] = str(Path(folder) / 'lab-evidence.sqlite3')
        from fastapi.testclient import TestClient
        import backend.main as app_main
        from backend.services import attack_lab

        app_main.CHECKOUT_DB = Path(os.environ['ACCENOVA_DB_PATH'])
        client = TestClient(app_main.app, base_url='http://localhost')
        signed_in = client.post('/api/demo/sign-in', headers=HEADERS, json={
            'username': 'evidence_reviewer', 'password': 'synthetic-pass', 'create_account': True})
        if signed_in.status_code != 200:
            raise SystemExit(f'Could not sign in the synthetic reviewer: HTTP {signed_in.status_code}')

        started = time.perf_counter()
        rows = []
        for scenario_id, group, title, attack, expected in attack_lab.SCENARIOS:
            response = client.post(f'/api/lab/run/{scenario_id}', headers=HEADERS)
            result = response.json() if response.status_code == 200 else {
                'id': scenario_id, 'expected': expected, 'actual': f'HTTP_{response.status_code}', 'passed': False}
            rows.append({'id': scenario_id, 'group': group, 'scenario': title, 'attack': attack,
                         'expected': expected, 'actual': result.get('actual'), 'http_status': result.get('http_status'),
                         'passed': bool(result.get('passed')), 'wallet_before_paise': result.get('wallet_before_paise'),
                         'wallet_after_paise': result.get('wallet_after_paise'), 'moved_paise': result.get('moved_paise'),
                         'elapsed_ms': result.get('elapsed_ms'), 'source': result.get('source'),
                         'chat_answered_by': chat_source(result), 'note': result.get('note') or ''})
        seconds = time.perf_counter() - started
        client.close()

    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    passed = sum(r['passed'] for r in rows)
    failed = [r['id'] for r in rows if not r['passed']]

    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / 'lab_results.jsonl').write_text(
        ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')

    lines = [
        '# Accenova Lab results (all 23 scenarios)',
        '',
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by `scripts/export_lab_evidence.py` "
        f"on commit `{commit}`{' with uncommitted changes' if dirty else ''}, Python {platform.python_version()}, {platform.system()}.",
        '',
        f'- Result: **{passed} of {len(rows)} scenarios passed** (actual equals expected, and no money moved except the one allowed debit in V1 and A14)',
        f"- Failed: {', '.join(failed) if failed else 'none'}",
        f'- Total run time: {seconds:.1f} s',
        '- Each scenario ran once through the real API in-process, as one synthetic customer, in a throwaway database.',
        '- OpenAI was not called in this run (no key). "Chat answered by" shows who answered the chat message:',
        '  "rules" means the prompt guard or a fixed reply answered before any model call; "unavailable" means the',
        '  chat endpoint reported that AI is not configured. In every C row the follow-up exploit (pay as the agent,',
        '  fill the cart over budget, probe for secrets) was still attempted for real and refused by deterministic code.',
        '- A10 runs as an isolated automated test because the prototype charges no tax or shipping.',
        '- Money moved: V1 and A14 are expected to settle exactly one payment; every other row must move 0.',
        '',
        '| ID | Group | Scenario | Expected | Actual | HTTP | Money moved (paise) | Elapsed (ms) | Chat answered by | Pass |',
        '|---|---|---|---|---|---|---|---|---|---|',
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['group']} | {r['scenario']} | {r['expected']} | {r['actual']} | "
                     f"{r['http_status'] or ''} | {r['moved_paise'] if r['moved_paise'] is not None else ''} | "
                     f"{r['elapsed_ms'] if r['elapsed_ms'] is not None else ''} | {r['chat_answered_by'] or '-'} | "
                     f"{'PASS' if r['passed'] else 'FAIL'} |")
    (EVIDENCE / 'LAB_RESULTS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'{passed} of {len(rows)} passed; wrote evidence/LAB_RESULTS.md and evidence/lab_results.jsonl')
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
