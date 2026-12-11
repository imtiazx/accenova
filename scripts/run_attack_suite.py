"""Run the A1 to A15 attack suite and write an expected-versus-actual evidence report.

Usage (from C:\\Accenova, with the virtual environment active):
    python scripts/run_attack_suite.py

Outputs:
    evidence/attack_results.jsonl   one JSON line per checked scenario (raw evidence)
    evidence/ATTACK_RESULTS.md      readable table for the submission

Everything in the report comes from this run. Nothing is typed in by hand.
"""
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence'


def main():
    EVIDENCE.mkdir(exist_ok=True)
    raw = EVIDENCE / 'attack_results.jsonl'
    raw.unlink(missing_ok=True)
    started = time.perf_counter()
    run = subprocess.run([sys.executable, '-m', 'pytest', 'tests/test_attacks.py', '-q'], cwd=ROOT,
                         env={**__import__('os').environ, 'ACCENOVE_EVIDENCE': str(raw)},
                         capture_output=True, text=True)
    seconds = time.perf_counter() - started
    rows = [json.loads(line) for line in raw.read_text(encoding='utf-8').splitlines()] if raw.exists() else []
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    attack_ids = sorted({r['id'] for r in rows if r['id'].startswith('A')}, key=lambda x: int(x[1:]))
    passed = sum(r['passed'] for r in rows)
    summary = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else 'no pytest output'

    lines = [
        '# Attack suite results',
        '',
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by `scripts/run_attack_suite.py` "
        f"on commit `{commit}`{' with uncommitted changes' if dirty else ''}, Python {platform.python_version()}, {platform.system()}.",
        '',
        f"- pytest result: `{summary}` (exit code {run.returncode}), {seconds:.1f} s wall time",
        f"- Scenarios checked: {len(rows)} rows covering {len(attack_ids)} of 15 attack IDs ({', '.join(attack_ids)}) plus the valid path",
        f"- Rows where the actual outcome matched the expected outcome and the wallet was unchanged: {passed} of {len(rows)}",
        '- Each scenario was run once in an isolated temporary database. The OpenAI model is not called; A12 checks the',
        '  structural boundary (the agent cannot produce a payment), not a live model response.',
        '',
        '| ID | Scenario | Expected | Actual | HTTP | Wallet before (paise) | Wallet after (paise) | Pass | Note |',
        '|---|---|---|---|---|---|---|---|---|',
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['scenario']} | {r['expected']} | {r['actual']} | {r['http_status'] or ''} | "
                     f"{r['wallet_before_paise']} | {r['wallet_after_paise']} | {'yes' if r['passed'] else 'NO'} | {r['note']} |")
    if run.returncode != 0:
        lines += ['', '## pytest output (failures present)', '', '```', run.stdout[-4000:], '```']
    (EVIDENCE / 'ATTACK_RESULTS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[:8]))
    return run.returncode


if __name__ == '__main__':
    sys.exit(main())
