"""Measure live agent latency (KPI 2) against a running local server. Makes REAL, billable OpenAI calls.

Usage (server already running with OPENAI_API_KEY and OPENAI_MODEL set in its window):
    .\\.venv\\Scripts\\python scripts\\measure_agent_latency.py --runs 20 --base http://127.0.0.1:8001

What is measured: wall-clock time from sending POST /api/agent/recommend until the full JSON
response (a catalog-priced cart proposal ready for customer review) is received. This is the
API round trip; browser rendering adds a few milliseconds and is measured separately by the
storefront (see the operations page). Each run uses a fresh agent session so earlier prompts
do not shorten later ones.

Outputs: evidence/latency_results.jsonl and evidence/LATENCY_RESULTS.md. Nothing is estimated.
"""
import argparse
import json
import math
import secrets
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = [
    'Wireless earbuds under 3000',
    'A power bank and a USB-C charger',
    'Running shoes for a beginner, best value',
    'A Christmas gift for a 10 year old who likes puzzles',
    'Bluetooth speaker for a small party, highest rated',
    'A smartwatch under 8000',
    'Mechanical keyboard and a mouse for gaming',
    'Skincare gift set for my mother',
    'A yoga mat and resistance bands',
    'Noise cancelling headphones, premium quality',
    'An air fryer for a family of four',
    'Phone case and screen protector',
    'Earbuds and a smartwatch under 5000',
    'A laptop backpack and a wireless mouse',
    'Kitchen gift under 2000 with maximum savings',
    'A cricket bat for a teenager',
    'A board game for family night',
    'Hair dryer and a trimmer',
    'A water bottle and a gym bag',
    'Wi-Fi router for a two bedroom flat',
]


def percentile(values, share):
    ordered = sorted(values)
    return ordered[min(len(ordered), max(1, math.ceil(len(ordered) * share))) - 1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://127.0.0.1:8001')
    parser.add_argument('--runs', type=int, default=20)
    args = parser.parse_args()
    headers = {'x-accenove-demo': '1'}
    out_dir = ROOT / 'evidence'
    out_dir.mkdir(exist_ok=True)
    raw = out_dir / 'latency_results.jsonl'
    raw.unlink(missing_ok=True)

    with httpx.Client(base_url=args.base, timeout=90) as client:
        # A throwaway reviewer whose random password is never printed or stored.
        signed = client.post('/api/demo/sign-in', headers=headers, json={
            'username': 'latency_' + secrets.token_hex(4), 'password': secrets.token_urlsafe(18), 'create_account': True})
        signed.raise_for_status()
        rows = []
        for index in range(args.runs):
            prompt = PROMPTS[index % len(PROMPTS)]
            client.cookies.delete('accenove_session')          # fresh agent context for each run
            started = time.perf_counter()
            response = client.post('/api/agent/recommend', headers=headers, json={
                'message': prompt, 'budget_inr': 10000, 'preference': 'best_value', 'categories': [], 'cart': []})
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            body = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
            row = {'run': index + 1, 'prompt': prompt, 'http_status': response.status_code, 'elapsed_ms': elapsed_ms,
                   'backend_ms': body.get('backend_ms'), 'agent_status': body.get('status', body.get('detail')),
                   'items': len(body.get('items', [])), 'total_tokens': (body.get('usage') or {}).get('total_tokens')}
            rows.append(row)
            with raw.open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(row) + '\n')
            print(f"{row['run']:>2}  {elapsed_ms:>6} ms  {row['http_status']}  {row['agent_status']}  {prompt}")

    ok = [r for r in rows if r['http_status'] == 200]
    times = [r['elapsed_ms'] for r in ok]
    tokens = [r['total_tokens'] for r in ok if r['total_tokens']]
    lines = [
        '# Live agent latency (KPI 2)', '',
        f"Measured {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by `scripts/measure_agent_latency.py` against {args.base}.",
        'Each value is the real wall-clock time from sending the shopping request to receiving a catalog-priced cart',
        'proposal ready for customer review. Live OpenAI calls; fresh agent session per run.', '',
        f"- Runs: {len(rows)}; successful: {len(ok)}; failed: {len(rows) - len(ok)}",
    ]
    if times:
        lines += [
            f"- p50 {percentile(times, .5) / 1000:.2f} s · p95 {percentile(times, .95) / 1000:.2f} s · "
            f"max {max(times) / 1000:.2f} s · mean {statistics.mean(times) / 1000:.2f} s",
            f"- Under 60 s: {sum(t < 60000 for t in times)} of {len(times)} successful runs",
            f"- Tokens reported by the API: {sum(tokens)} total, {statistics.mean(tokens):.0f} per request" if tokens else '- Tokens: not reported',
        ]
    lines += ['', '| Run | Prompt | HTTP | Agent status | Items | Time (ms) | Server time (ms) | Tokens |', '|---|---|---|---|---|---|---|---|']
    lines += [f"| {r['run']} | {r['prompt']} | {r['http_status']} | {r['agent_status']} | {r['items']} | {r['elapsed_ms']} | "
              f"{r['backend_ms'] or ''} | {r['total_tokens'] or ''} |" for r in rows]
    (out_dir / 'LATENCY_RESULTS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[5:9]))


if __name__ == '__main__':
    main()
