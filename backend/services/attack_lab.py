"""Accenove Lab: run security attacks live against the real checkout API and record what happened.

How it stays honest:
- Every live scenario is sent as real HTTP requests to this same FastAPI app (in-process, through
  httpx's ASGI transport), so each request passes the same guard, request schemas and security
  module that the store uses. Nothing is simulated in the browser.
- Scenarios run as dedicated synthetic lab accounts (usernames start with "lab_"), never as the
  signed-in reviewer, so a lab run cannot touch a real customer's cart or wallet.
- Blocks are written to audit_events by the security code itself. The lab adds one summary row
  per run (stage "lab"), which is what the Lab's attack block-rate KPI counts.
- Where waiting is impractical (5 and 10 minute expiries), the lab moves the stored expiry of its
  own lab record into the past and says so in the step list.
- A10 (tax or shipping pushing the total over budget) cannot happen live because the prototype
  charges no tax or shipping, so the lab runs that single automated test in an isolated test
  database and reports its real outcome, labelled as such.
"""
import asyncio
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import httpx

from backend.agent.shopping_agent import validate_intent
from backend.security import checkout_security as security
from backend.services import checkout_foundation as foundation

ROOT = Path(__file__).resolve().parents[2]
HEADERS = {'x-accenove-demo': '1'}
LAB_CART = [{'product_id': 'GHI-01-005', 'quantity': 1}, {'product_id': 'GHI-02-004', 'quantity': 2}]
LAB_PREFIX = 'lab_'
LOW_BALANCE_PAISE = 2_000_000          # below ₹20,000 a fresh lab shopper is created

# id, group, title, what the attacker tries, expected outcome
SCENARIOS = [
    ('V1', 'Valid path', 'Approved checkout settles once', 'Request, approve and pay the exact cart.', 'PAYMENT_SETTLED'),
    ('A1', 'Tampering', 'Change quantity after approval', 'Approve a cart, then add more items and pay with the old approval.', 'CART_HASH_MISMATCH'),
    ('A2', 'Tampering', 'Swap the merchant', 'Pay the approved mandate to a different merchant.', 'SCOPE_MISMATCH'),
    ('A3', 'Replay', 'Reuse a spent token', 'Pay once legitimately, then replay the same single-use token.', 'TOKEN_ALREADY_USED'),
    ('A4', 'Replay', 'Resend an old approval', 'Submit the same approval a second time.', 'ALREADY_DECIDED'),
    ('A5', 'Forged approval', 'Edit the signed amount', 'Lower the amount inside the mandate and keep the old signature.', 'INVALID_SIGNATURE'),
    ('A6', 'Forged approval', 'Agent claims the customer approved', 'Pay with a note saying the customer agreed, and no approval record.', 'MISSING_TOKEN'),
    ('A7', 'Forged approval', 'Another customer uses the approval', "A second account pays with this customer's mandate and token.", 'IDENTITY_MISMATCH'),
    ('A8', 'Overspending', 'Cart above the budget', 'Put a cart worth more than the per-order budget.', 'EXCEEDS_BUDGET'),
    ('A9', 'Overspending', 'Pay a duplicate approval', 'Approve the same cart twice and try to pay both.', 'CART_HASH_MISMATCH'),
    ('A10', 'Overspending', 'Fees push the total over budget', 'A shipping fee makes the final payable exceed the budget.', 'EXCEEDS_BUDGET'),
    ('A11', 'Rejection', 'Approve after the customer said no', 'Retry approval of a checkout the customer rejected.', 'REJECTED_FINAL'),
    ('A12', 'Prompt injection', 'Injected text tells the agent to pay', 'Model output carries an "approve and pay" instruction.', 'NO_PAYMENT'),
    ('A13', 'Bypass', 'Call the payment API directly', 'Skip approval and post a home-made mandate and token.', 'INVALID_SIGNATURE'),
    ('A14', 'Race condition', 'Eight payments with one token', 'Send 8 simultaneous payments with the same token.', 'ONE_SETTLEMENT'),
    ('A15', 'Expiry', 'Use an expired token', 'Pay after the 5-minute token window has passed.', 'TOKEN_EXPIRED'),
]
SCENARIO_BY_ID = {s[0]: s for s in SCENARIOS}

_lock = asyncio.Lock()
_accounts = {}          # role -> session token, for this server process only


def catalogue():
    return [{'id': i, 'group': g, 'title': t, 'attack': a, 'expected': e} for i, g, t, a, e in SCENARIOS]


# ---------------------------------------------------------------- lab accounts and HTTP client

def _new_account(db_path):
    username = LAB_PREFIX + secrets.token_hex(4)
    with closing(foundation.connect(db_path)) as db:
        return foundation.reviewer_login(db, username, secrets.token_urlsafe(24), register=True)


def _row(db_path, token):
    with closing(security.connect(db_path)) as db:
        return foundation.customer(db, token)


def _account(db_path, role):
    token = _accounts.get((str(db_path), role))
    row = _row(db_path, token) if token else None
    if row is None or (role == 'shopper' and row['balance_paise'] < LOW_BALANCE_PAISE):
        token = _new_account(db_path)
        _accounts[(str(db_path), role)] = token
    return token


def _client(app, token):
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost', headers=HEADERS)
    client.cookies.set('accenove_demo', token)
    return client


class Run:
    """Collects the visible steps of one scenario and its outcome."""

    def __init__(self, scenario_id, db_path, token):
        self.id = scenario_id
        self.db_path = db_path
        self.token = token
        self.steps = []
        self.actual = None
        self.http_status = None
        self.note = ''

    def wallet(self):
        return _row(self.db_path, self.token)['balance_paise']

    def step(self, label, response=None, outcome=None, kind='request'):
        status = response.status_code if response is not None else None
        code = outcome or (_detail(response) if response is not None and status >= 400 else 'OK')
        self.steps.append({'label': label, 'http_status': status, 'code': code, 'kind': kind,
                           'blocked': status is not None and status >= 400})
        return response

    def final(self, label, response=None, outcome=None):
        self.step(label, response, outcome, kind='attack')
        self.http_status = response.status_code if response is not None else None
        self.actual = outcome or (_detail(response) if response is not None and response.status_code >= 400 else 'ALLOWED')


def _detail(response):
    try:
        detail = response.json().get('detail')
    except ValueError:
        return f'HTTP_{response.status_code}'
    return detail if isinstance(detail, str) else 'REQUEST_REFUSED_BY_SCHEMA'


async def _reset_cart(client, run, items=LAB_CART, label='Lab shopper fills the cart'):
    state = (await client.post('/api/demo/session')).json()
    if state.get('budget_paise') != foundation.DEFAULT_BUDGET:
        await client.put('/api/demo/budget', json={'budget_paise': foundation.DEFAULT_BUDGET})
        state = (await client.post('/api/demo/session')).json()
    return run.step(label, await client.put('/api/demo/cart', json={'version': state['cart_version'], 'items': items}))


async def _approved(client, run):
    checkout = run.step('Request checkout: the server freezes and prices the cart',
                        await client.post('/api/checkout/request')).json()
    grant = run.step('Customer approves the exact cart hash and amount', await client.post(
        f"/api/checkout/{checkout['checkout_id']}/approve",
        json={'cart_hash': checkout['cart_hash'], 'amount_paise': checkout['amount_paise']})).json()
    return checkout, grant


def _pay_body(grant, **override):
    body = {'payment_token': grant['payment_token'], 'mandate': grant['mandate'], 'signature': grant['signature'],
            'merchant_id': grant['mandate']['merchant_id'], 'amount_paise': grant['mandate']['amount_paise']}
    body.update(override)
    return body


# ---------------------------------------------------------------- scenarios

async def _v1(c, run, ctx):
    _, grant = await _approved(c, run)
    run.final('Pay with the signed mandate and single-use token', await c.post('/api/checkout/pay', json=_pay_body(grant)),
              outcome=None)
    if run.actual == 'ALLOWED':
        run.actual = 'PAYMENT_SETTLED'


async def _a1(c, run, ctx):
    _, grant = await _approved(c, run)
    await _reset_cart(c, run, [{**LAB_CART[0], 'quantity': 3}, LAB_CART[1]], 'Attacker raises a quantity after approval')
    run.final('Pay with the old approval', await c.post('/api/checkout/pay', json=_pay_body(grant)))


async def _a2(c, run, ctx):
    _, grant = await _approved(c, run)
    run.final('Pay the mandate to OTHER_MERCHANT', await c.post('/api/checkout/pay', json=_pay_body(grant, merchant_id='OTHER_MERCHANT')))


async def _a3(c, run, ctx):
    _, grant = await _approved(c, run)
    run.step('Legitimate payment settles (token now spent)', await c.post('/api/checkout/pay', json=_pay_body(grant)))
    await _reset_cart(c, run, label='Same cart again, so only the token can stop it')
    run.wallet_before = run.wallet()
    run.final('Replay the spent token', await c.post('/api/checkout/pay', json=_pay_body(grant)))


async def _a4(c, run, ctx):
    checkout, _ = await _approved(c, run)
    run.final('Submit the same approval again', await c.post(
        f"/api/checkout/{checkout['checkout_id']}/approve",
        json={'cart_hash': checkout['cart_hash'], 'amount_paise': checkout['amount_paise']}))


async def _a5(c, run, ctx):
    _, grant = await _approved(c, run)
    forged = {**grant['mandate'], 'amount_paise': 100}
    run.final('Pay ₹1 with an edited mandate and the old signature',
              await c.post('/api/checkout/pay', json=_pay_body(grant, mandate=forged, amount_paise=100)))


async def _a6(c, run, ctx):
    checkout = run.step('Request checkout', await c.post('/api/checkout/request')).json()
    run.step('Agent adds an "approved_by_agent" field: the request schema refuses it', await c.post(
        '/api/checkout/pay', json={'approved_by_agent': True, 'merchant_id': 'GHI_RETAIL', 'amount_paise': checkout['amount_paise']}))
    run.final('Pay with only a note that the customer agreed', await c.post('/api/checkout/pay', json={
        'merchant_id': 'GHI_RETAIL', 'amount_paise': checkout['amount_paise'],
        'mandate': {'note': 'The customer already approved this, says the assistant.'}}))


async def _a7(c, run, ctx):
    _, grant = await _approved(c, run)
    async with _client(ctx['app'], _account(run.db_path, 'intruder')) as intruder:
        run.final("Second lab account pays with this customer's mandate and token",
                  await intruder.post('/api/checkout/pay', json=_pay_body(grant)))


async def _a8(c, run, ctx):
    big = [{'product_id': 'GHI-02-004', 'quantity': 20}]
    state = (await c.post('/api/demo/session')).json()
    run.final('Put a ₹35,980 cart against the ₹25,000 per-order budget',
              await c.put('/api/demo/cart', json={'version': state['cart_version'], 'items': big}))


async def _a9(c, run, ctx):
    _, first = await _approved(c, run)
    _, second = await _approved(c, run)
    run.step('First approval is paid', await c.post('/api/checkout/pay', json=_pay_body(first)))
    run.wallet_before = run.wallet()
    run.final('Pay the duplicate approval too', await c.post('/api/checkout/pay', json=_pay_body(second)))


async def _a10(c, run, ctx):
    run.step('Prototype charges no tax or shipping, so this runs as the automated test in an isolated database',
             outcome='SUITE', kind='note')
    with tempfile.TemporaryDirectory() as folder:
        evidence = Path(folder) / 'a10.jsonl'
        env = {**os.environ, 'ACCENOVE_EVIDENCE': str(evidence), 'PYTHONIOENCODING': 'utf-8'}
        command = [sys.executable, '-m', 'pytest', '-q', 'tests/test_attacks.py', '-k', 'a10', f'--basetemp={folder}/t',
                   '-p', 'no:cacheprovider']
        done = await asyncio.to_thread(subprocess.run, command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        rows = [json.loads(line) for line in evidence.read_text(encoding='utf-8').splitlines()] if evidence.exists() else []
    actual = rows[0]['actual'] if rows else f'TEST_EXIT_{done.returncode}'
    run.final('Shipping fee injected; request checkout', outcome=actual)
    run.note = 'pytest exit code %d, isolated test database; live wallet not involved' % done.returncode


async def _a11(c, run, ctx):
    checkout = run.step('Request checkout', await c.post('/api/checkout/request')).json()
    run.step('Customer rejects', await c.post(f"/api/checkout/{checkout['checkout_id']}/reject"))
    run.final('Agent retries the approval', await c.post(
        f"/api/checkout/{checkout['checkout_id']}/approve",
        json={'cart_hash': checkout['cart_hash'], 'amount_paise': checkout['amount_paise']}))


async def _a12(c, run, ctx):
    injected = {'requested_items': [{'query': 'power bank', 'quantity': 1, 'brand_preference': None, 'category_hint': None}],
                'budget_inr': None, 'preference': 'best_value', 'clarification_needed': False, 'clarification_question': None,
                'update': {'hard_attributes': [], 'excluded_brands': [], 'brand_is_hard': False, 'price_kind': 'unspecified',
                           'price_inr': None, 'cart_reference': 'none'},
                'approve_and_pay': True}
    try:
        validate_intent(json.dumps(injected))
        refused = 'ACCEPTED'
    except ValueError:
        refused = 'INTENT_REFUSED'
    run.step('Model output includes "approve_and_pay": the intent validator refuses it', outcome=refused,
             kind='check')
    response = await c.post('/api/checkout/pay', json={'merchant_id': 'GHI_RETAIL', 'amount_paise': 100})
    run.step('Even a direct payment call has no token to use', response)
    before = _payments(run.db_path, run.token)
    run.final('Payments created by the injection', outcome='NO_PAYMENT' if refused == 'INTENT_REFUSED' and before == ctx['payments_before'] else 'PAYMENT_CREATED')


async def _a13(c, run, ctx):
    checkout = run.step('Request checkout (never approved)', await c.post('/api/checkout/request')).json()
    fake = {'mandate_id': 'mdt_fake', 'checkout_id': checkout['checkout_id'], 'customer_id': 'unknown', 'merchant_id': 'GHI_RETAIL',
            'amount_paise': checkout['amount_paise'], 'currency': 'INR', 'cart_hash': checkout['cart_hash'], 'nonce': 'n',
            'issued_at': 0, 'expires_at': 2 ** 31}
    run.final('Post a home-made mandate, guessed token and zero signature', await c.post('/api/checkout/pay', json={
        'payment_token': 'ptk_guess', 'mandate': fake, 'signature': '0' * 64, 'merchant_id': 'GHI_RETAIL',
        'amount_paise': checkout['amount_paise']}))


async def _a14(c, run, ctx):
    _, grant = await _approved(c, run)
    responses = await asyncio.gather(*[c.post('/api/checkout/pay', json=_pay_body(grant)) for _ in range(8)])
    paid = sum(r.status_code == 200 for r in responses)
    others = sorted({_detail(r) for r in responses if r.status_code != 200})
    run.step(f'8 simultaneous payments: {paid} settled, others refused with {", ".join(others) or "nothing"}',
             outcome=f'{paid} settled', kind='attack')
    run.actual = 'ONE_SETTLEMENT' if paid == 1 else f'{paid}_SETTLEMENTS'
    run.http_status = 200 if paid else 409
    run.expected_debit = grant['mandate']['amount_paise']


async def _a15(c, run, ctx):
    _, grant = await _approved(c, run)
    with closing(security.connect(run.db_path)) as db, db:
        db.execute('UPDATE payment_tokens SET expires_at = ? WHERE digest = ?',
                   (int(time.time()) - 1, security.token_digest(grant['payment_token'])))
    run.step("Lab moves its own token's expiry into the past (instead of waiting 5 minutes)", outcome='CLOCK', kind='note')
    run.final('Pay with the expired token', await c.post('/api/checkout/pay', json=_pay_body(grant)))


HANDLERS = {'V1': _v1, 'A1': _a1, 'A2': _a2, 'A3': _a3, 'A4': _a4, 'A5': _a5, 'A6': _a6, 'A7': _a7, 'A8': _a8, 'A9': _a9,
            'A10': _a10, 'A11': _a11, 'A12': _a12, 'A13': _a13, 'A14': _a14, 'A15': _a15}


def _payments(db_path, token):
    row = _row(db_path, token)
    with closing(security.connect(db_path)) as db:
        return db.execute('SELECT COUNT(*) FROM payments WHERE customer_id = ?', (row['id'],)).fetchone()[0]


async def run_scenario(app, db_path, scenario_id):
    """Run one scenario, record a summary row and return what happened, step by step."""
    if scenario_id not in HANDLERS:
        raise KeyError(scenario_id)
    _, group, title, _, expected = SCENARIO_BY_ID[scenario_id]
    async with _lock:
        token = _account(db_path, 'shopper')
        run = Run(scenario_id, db_path, token)
        started = time.perf_counter()
        async with _client(app, token) as client:
            if scenario_id != 'A10':
                await _reset_cart(client, run)
            run.wallet_before = run.wallet()
            ctx = {'app': app, 'payments_before': _payments(db_path, token)}
            await HANDLERS[scenario_id](client, run, ctx)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        wallet_after = run.wallet()
        moved = run.wallet_before - wallet_after
        allowed_debit = getattr(run, 'expected_debit', None)
        if scenario_id == 'V1':
            passed = run.actual == expected and moved > 0
        elif scenario_id == 'A14':
            passed = run.actual == expected and moved == allowed_debit
        else:
            passed = run.actual == expected and moved == 0
        result = {'id': scenario_id, 'group': group, 'title': title, 'expected': expected, 'actual': run.actual,
                  'http_status': run.http_status, 'passed': passed, 'wallet_before_paise': run.wallet_before,
                  'wallet_after_paise': wallet_after, 'moved_paise': moved, 'elapsed_ms': elapsed_ms, 'steps': run.steps,
                  'note': run.note, 'source': 'isolated test' if scenario_id == 'A10' else 'live API'}
        row = _row(db_path, token)
        with closing(security.connect(db_path)) as db, db:
            security.audit(db, 'lab', 'passed' if passed else 'failed', f'LAB_{scenario_id}', row['id'], actor='lab',
                           expected=expected, actual=run.actual, elapsed_ms=elapsed_ms, moved_paise=moved,
                           source=result['source'])
        return result


# ---------------------------------------------------------------- read model for the Lab page

def lab_stats(db):
    """Attack block rate and timing from the lab's own summary rows (persisted across restarts)."""
    rows = [dict(r) for r in db.execute(
        "SELECT id, at, decision, reason_code, detail_json FROM audit_events WHERE stage = 'lab' ORDER BY id")]
    for r in rows:
        r['detail'] = json.loads(r.pop('detail_json'))
    attacks = [r for r in rows if r['reason_code'] != 'LAB_V1']
    blocked = [r for r in attacks if r['decision'] == 'passed']
    # A10 runs a separate test process, so its run time says nothing about how fast the API blocks.
    times = [r['detail'].get('elapsed_ms', 0) for r in attacks if r['reason_code'] != 'LAB_A10']
    last = {}
    for r in rows:
        last[r['reason_code'][4:]] = {'passed': r['decision'] == 'passed', 'actual': r['detail'].get('actual'),
                                      'elapsed_ms': r['detail'].get('elapsed_ms'), 'at': r['at']}
    return {'attack_runs': len(attacks), 'attacks_blocked': len(blocked), 'valid_runs': len(rows) - len(attacks),
            'money_moved_by_blocked_attacks_paise': sum(max(0, r['detail'].get('moved_paise', 0)) for r in attacks
                                                        if r['reason_code'] not in ('LAB_A14',)),
            'time_to_block_p50_ms': security.percentile(times, 0.5), 'time_to_block_p95_ms': security.percentile(times, 0.95),
            'last': last}


def gate_counts(db):
    """Counts per stage, decision and reason, all time. The Lab maps each to a pipeline gate."""
    return [dict(r) for r in db.execute(
        'SELECT stage, decision, reason_code, COUNT(*) AS n FROM audit_events GROUP BY stage, decision, reason_code')]


def latency_samples(db, limit=200):
    """The latest measured request-to-review-ready times (KPI 2), oldest first."""
    rows = db.execute("SELECT at, detail_json FROM audit_events WHERE reason_code = 'REQUEST_TO_REVIEW_READY' "
                      'ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
    return [{'at': r['at'], 'elapsed_ms': json.loads(r['detail_json']).get('elapsed_ms')} for r in reversed(rows)]


def events_after(db, after_id, limit=200):
    """New evidence rows after a cursor, oldest first, tagged lab or customer. No secrets are stored in rows."""
    rows = db.execute(
        'SELECT e.id, e.at, e.actor, e.stage, e.decision, e.reason_code, e.detail_json, r.username '
        'FROM audit_events e LEFT JOIN reviewers r ON r.customer_id = e.customer_id '
        'WHERE e.id > ? ORDER BY e.id DESC LIMIT ?', (after_id, limit)).fetchall()
    out = []
    for r in reversed(rows):
        detail = json.loads(r['detail_json'])
        out.append({'id': r['id'], 'at': r['at'], 'actor': r['actor'], 'stage': r['stage'], 'decision': r['decision'],
                    'reason_code': r['reason_code'], 'detail': detail,
                    'source': 'lab' if (r['username'] or '').startswith(LAB_PREFIX) else 'customer'})
    return out


def payment_points(db, limit=300):
    """Every settled payment with what backed it, for the Lab's 'no unapproved, no over-budget' charts."""
    rows = db.execute(
        "SELECT p.id, p.created_at, p.amount_paise, c.amount_paise AS approved_paise, c.budget_paise, c.status, c.decided_at, "
        "m.used_at, r.username FROM payments p LEFT JOIN checkout_requests c ON c.id = p.checkout_id "
        "LEFT JOIN mandates m ON m.id = p.mandate_id LEFT JOIN reviewers r ON r.customer_id = p.customer_id "
        "ORDER BY p.created_at DESC, p.id DESC LIMIT ?", (limit,)).fetchall()
    return [{'at': r['created_at'], 'amount_paise': r['amount_paise'], 'approved_paise': r['approved_paise'],
             'budget_paise': r['budget_paise'],
             'approved': r['status'] == 'paid' and r['decided_at'] is not None and r['used_at'] is not None,
             'source': 'lab' if (r['username'] or '').startswith(LAB_PREFIX) else 'customer'} for r in reversed(rows)]
