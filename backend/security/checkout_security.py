"""Customer approval, signed mandates, single-use payment tokens and simulated settlement.

Security model (why this file exists):
- The OpenAI model only proposes product IDs and quantities. It has no route or tool
  that reaches anything in this module.
- A payment needs, in order: a server-priced checkout request, an explicit customer
  approval of that exact cart hash and amount, an HMAC-signed mandate, and a
  scoped, short-lived, single-use payment token. Settlement re-checks everything
  inside one SQLite write transaction, so a token can be spent at most once.
- All money is simulated INR held as integer paise. No real payment provider is used.

Every allow or block decision writes a row to `audit_events` with a reason code.
Those rows feed the observability and KPI views; they never contain secrets,
raw tokens or model reasoning.
"""
import hashlib
import hmac
import json
import math
import os
import secrets
import time

from backend.services import checkout_foundation as foundation

MERCHANT_ID = 'GHI_RETAIL'
CURRENCY = 'INR'
CHECKOUT_TTL_SECONDS = 600      # customer has 10 minutes to approve or reject
TOKEN_TTL_SECONDS = 300         # approved token must be used within 5 minutes
MANDATE_FIELDS = {'mandate_id', 'checkout_id', 'customer_id', 'merchant_id', 'amount_paise', 'currency',
                  'cart_hash', 'nonce', 'issued_at', 'expires_at'}

# Tests replace this to simulate expiry without sleeping.
clock = time.time

# The signing secret stays on the server. If none is configured, a random one is
# generated per process, which means unpaid mandates stop verifying after a restart.
# That is the safe failure direction for a demo.
_SECRET = os.environ.get('ACCENOVA_MANDATE_SECRET', '').encode('utf-8') or secrets.token_bytes(32)


class CheckoutBlocked(Exception):
    """A security control refused the request. `code` is a stable reason code."""

    def __init__(self, code, status=409):
        super().__init__(code)
        self.code = code
        self.status = status


def ensure_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS checkout_requests (
            id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL REFERENCES customers(id),
            cart_json TEXT NOT NULL,
            cart_hash TEXT NOT NULL,
            cart_version INTEGER NOT NULL,
            amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
            currency TEXT NOT NULL,
            merchant_id TEXT NOT NULL,
            budget_paise INTEGER NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected', 'paid')),
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            decided_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS mandates (
            id TEXT PRIMARY KEY,
            checkout_id TEXT UNIQUE NOT NULL REFERENCES checkout_requests(id),
            payload_json TEXT NOT NULL,
            signature TEXT NOT NULL,
            nonce TEXT UNIQUE NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS payment_tokens (
            digest TEXT PRIMARY KEY,
            mandate_id TEXT UNIQUE NOT NULL REFERENCES mandates(id),
            checkout_id TEXT UNIQUE NOT NULL REFERENCES checkout_requests(id),
            customer_id TEXT NOT NULL,
            merchant_id TEXT NOT NULL,
            amount_paise INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            consumed_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY,
            checkout_id TEXT UNIQUE NOT NULL REFERENCES checkout_requests(id),
            mandate_id TEXT UNIQUE NOT NULL REFERENCES mandates(id),
            customer_id TEXT NOT NULL,
            amount_paise INTEGER NOT NULL,
            balance_after_paise INTEGER NOT NULL,
            spent_after_paise INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at REAL NOT NULL,
            customer_id TEXT,
            checkout_id TEXT,
            actor TEXT NOT NULL,
            stage TEXT NOT NULL,
            decision TEXT NOT NULL,
            reason_code TEXT NOT NULL,
            detail_json TEXT NOT NULL DEFAULT '{}'
        );
    """)


def connect(path):
    db = foundation.connect(path)
    ensure_schema(db)
    # Where the checkout started: 'agent' (Accenova workspace) or 'manual' (store cart drawer).
    # A display label for orders and invoices only; it never changes any security check.
    if 'channel' not in {c['name'] for c in db.execute('PRAGMA table_info(checkout_requests)')}:
        db.execute("ALTER TABLE checkout_requests ADD COLUMN channel TEXT NOT NULL DEFAULT 'agent'")
        db.commit()
    # When an Accenova Lab test order was refunded to the wallet (NULL for real orders and unrefunded tests).
    if 'reimbursed_at' not in {c['name'] for c in db.execute('PRAGMA table_info(payments)')}:
        db.execute('ALTER TABLE payments ADD COLUMN reimbursed_at REAL')
        db.commit()
    return db


# ---------------------------------------------------------------- helpers

def canonical_json(value):
    """One byte-exact serialization, so equal carts always hash and sign the same way."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def cart_hash(priced_cart):
    return hashlib.sha256(canonical_json(priced_cart).encode('utf-8')).hexdigest()


def sign(payload):
    return hmac.new(_SECRET, canonical_json(payload).encode('utf-8'), hashlib.sha256).hexdigest()


def token_digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def audit(db, stage, decision, reason_code, customer_id=None, checkout_id=None, actor='system', **detail):
    """Append one evidence row. Callers commit it with their own transaction."""
    db.execute('INSERT INTO audit_events (at, customer_id, checkout_id, actor, stage, decision, reason_code, detail_json) '
               'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
               (clock(), customer_id, checkout_id, actor, stage, decision, reason_code, canonical_json(detail)))


def _block(db, code, stage, customer_id=None, checkout_id=None, status=409, **detail):
    """Undo any partial work, record the refusal durably, then raise it."""
    db.rollback()
    with db:
        audit(db, stage, 'blocked', code, customer_id, checkout_id, **detail)
    raise CheckoutBlocked(code, status)


def _customer(db, session_token, stage):
    row = foundation.customer(db, session_token)
    if row is None:
        _block(db, 'NOT_SIGNED_IN', stage, status=401)
    return row


def _priced_current_cart(db, row, stage, checkout_id=None):
    """Re-price the stored cart from the trusted catalog and check stock and budget."""
    try:
        return foundation.validate_cart(json.loads(row['cart_json']), row['budget_paise'], row['spent_paise'])
    except foundation.CartError as error:
        code = 'EXCEEDS_BUDGET' if str(error) == 'EXCEEDS_BUDGET' else 'CART_INVALID'
        _block(db, code, stage, row['id'], checkout_id, reason=str(error))


# ---------------------------------------------------------------- 1. checkout request

# 'lab' marks an Accenova Lab test order. Only the server's lab runner can set it (see main.checkout_request).
CHANNELS = {'agent', 'manual', 'lab'}


def create_checkout(db, session_token, channel='agent'):
    """Freeze the server-priced cart into a pending checkout that the customer must review.
    `channel` only labels the order (agent or manual); both go through the same checks."""
    if channel not in CHANNELS:
        channel = 'agent'
    db.execute('BEGIN IMMEDIATE')
    row = _customer(db, session_token, 'checkout_request')
    priced = _priced_current_cart(db, row, 'checkout_request')
    if not priced['items']:
        _block(db, 'CART_EMPTY', 'checkout_request', row['id'])
    # Check the final payable total (after discount, tax and shipping), not the item subtotal.
    if priced['total_paise'] > row['budget_paise']:  # per-order limit
        _block(db, 'EXCEEDS_BUDGET', 'checkout_request', row['id'], amount_paise=priced['total_paise'])
    now = int(clock())
    checkout_id = 'chk_' + secrets.token_urlsafe(12)
    digest = cart_hash(priced)
    db.execute('INSERT INTO checkout_requests (id, customer_id, cart_json, cart_hash, cart_version, amount_paise, currency, '
               'merchant_id, budget_paise, status, created_at, expires_at, channel) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
               (checkout_id, row['id'], canonical_json(priced), digest, row['cart_version'], priced['total_paise'],
                CURRENCY, MERCHANT_ID, row['budget_paise'], 'pending', now, now + CHECKOUT_TTL_SECONDS, channel))
    audit(db, 'checkout_request', 'allowed', 'APPROVAL_REQUIRED', row['id'], checkout_id,
          amount_paise=priced['total_paise'], cart_hash=digest, channel=channel)
    db.commit()
    return {'checkout_id': checkout_id, 'cart': priced, 'cart_hash': digest, 'amount_paise': priced['total_paise'],
            'currency': CURRENCY, 'merchant_id': MERCHANT_ID, 'budget_paise': row['budget_paise'],
            'spent_paise': row['spent_paise'], 'expires_at': now + CHECKOUT_TTL_SECONDS, 'channel': channel}


def _load_checkout(db, row, checkout_id, stage):
    checkout = db.execute('SELECT * FROM checkout_requests WHERE id = ?', (checkout_id,)).fetchone()
    if checkout is None:
        _block(db, 'CHECKOUT_NOT_FOUND', stage, row['id'], checkout_id, status=404)
    if checkout['customer_id'] != row['id']:
        _block(db, 'IDENTITY_MISMATCH', stage, row['id'], checkout_id, status=403)
    return checkout


# ---------------------------------------------------------------- 2. customer decision

def reject(db, session_token, checkout_id):
    """A rejection is final for this checkout; a new checkout needs a new approval."""
    db.execute('BEGIN IMMEDIATE')
    row = _customer(db, session_token, 'customer_reject')
    checkout = _load_checkout(db, row, checkout_id, 'customer_reject')
    if checkout['status'] != 'pending':
        _block(db, 'NOT_PENDING', 'customer_reject', row['id'], checkout_id, status_was=checkout['status'])
    db.execute("UPDATE checkout_requests SET status = 'rejected', decided_at = ? WHERE id = ?", (int(clock()), checkout_id))
    audit(db, 'customer_reject', 'recorded', 'CUSTOMER_REJECTED', row['id'], checkout_id, actor='customer')
    db.commit()
    return {'checkout_id': checkout_id, 'status': 'rejected'}


def approve(db, session_token, checkout_id, approved_cart_hash, approved_amount_paise):
    """Record explicit approval of the exact cart hash and amount the customer saw, then
    issue a signed mandate and a scoped single-use token."""
    stage = 'customer_approve'
    db.execute('BEGIN IMMEDIATE')
    row = _customer(db, session_token, stage)
    checkout = _load_checkout(db, row, checkout_id, stage)
    now = int(clock())
    if checkout['status'] == 'rejected':
        _block(db, 'REJECTED_FINAL', stage, row['id'], checkout_id)
    if checkout['status'] != 'pending':
        _block(db, 'ALREADY_DECIDED', stage, row['id'], checkout_id, status_was=checkout['status'])
    if checkout['expires_at'] <= now:
        _block(db, 'CHECKOUT_EXPIRED', stage, row['id'], checkout_id)
    if not hmac.compare_digest(str(approved_cart_hash), checkout['cart_hash']) or approved_amount_paise != checkout['amount_paise']:
        _block(db, 'APPROVAL_SCOPE_MISMATCH', stage, row['id'], checkout_id)
    current = _priced_current_cart(db, row, stage, checkout_id)
    if cart_hash(current) != checkout['cart_hash'] or row['cart_version'] != checkout['cart_version']:
        _block(db, 'CART_CHANGED', stage, row['id'], checkout_id)
    if checkout['amount_paise'] > row['budget_paise']:
        _block(db, 'EXCEEDS_BUDGET', stage, row['id'], checkout_id)

    mandate_id = 'mdt_' + secrets.token_urlsafe(12)
    payload = {'mandate_id': mandate_id, 'checkout_id': checkout_id, 'customer_id': row['id'],
               'merchant_id': checkout['merchant_id'], 'amount_paise': checkout['amount_paise'],
               'currency': checkout['currency'], 'cart_hash': checkout['cart_hash'],
               'nonce': secrets.token_urlsafe(16), 'issued_at': now, 'expires_at': now + TOKEN_TTL_SECONDS}
    signature = sign(payload)
    token = 'ptk_' + secrets.token_urlsafe(32)
    db.execute("UPDATE checkout_requests SET status = 'approved', decided_at = ? WHERE id = ?", (now, checkout_id))
    db.execute('INSERT INTO mandates (id, checkout_id, payload_json, signature, nonce, expires_at) VALUES (?, ?, ?, ?, ?, ?)',
               (mandate_id, checkout_id, canonical_json(payload), signature, payload['nonce'], payload['expires_at']))
    db.execute('INSERT INTO payment_tokens (digest, mandate_id, checkout_id, customer_id, merchant_id, amount_paise, expires_at) '
               'VALUES (?, ?, ?, ?, ?, ?, ?)',
               (token_digest(token), mandate_id, checkout_id, row['id'], checkout['merchant_id'], checkout['amount_paise'],
                payload['expires_at']))
    audit(db, stage, 'recorded', 'CUSTOMER_APPROVED', row['id'], checkout_id, actor='customer',
          amount_paise=checkout['amount_paise'], cart_hash=checkout['cart_hash'])
    audit(db, 'mandate_issue', 'allowed', 'MANDATE_SIGNED', row['id'], checkout_id, mandate_id=mandate_id)
    audit(db, 'token_issue', 'allowed', 'TOKEN_ISSUED', row['id'], checkout_id, expires_at=payload['expires_at'])
    db.commit()
    # The raw token is returned once and only its hash is stored.
    return {'checkout_id': checkout_id, 'status': 'approved', 'mandate': payload, 'signature': signature,
            'payment_token': token}


# ---------------------------------------------------------------- 3. settlement

def pay(db, session_token, payment_token, mandate, signature, merchant_id, amount_paise):
    """Enforcement gate plus atomic settlement. Every check runs inside one write transaction."""
    stage = 'payment_gate'
    db.execute('BEGIN IMMEDIATE')
    row = _customer(db, session_token, stage)
    checkout_id = mandate.get('checkout_id') if isinstance(mandate, dict) else None
    now = int(clock())

    if not payment_token:
        _block(db, 'MISSING_TOKEN', stage, row['id'], checkout_id)
    if not isinstance(mandate, dict) or not signature:
        _block(db, 'MISSING_MANDATE', stage, row['id'], checkout_id)
    if set(mandate) != MANDATE_FIELDS:
        _block(db, 'MANDATE_MALFORMED', stage, row['id'], checkout_id)
    if not hmac.compare_digest(sign(mandate), str(signature)):
        _block(db, 'INVALID_SIGNATURE', stage, row['id'], checkout_id)
    stored = db.execute('SELECT * FROM mandates WHERE id = ?', (mandate.get('mandate_id'),)).fetchone()
    if stored is None or stored['payload_json'] != canonical_json(mandate):
        _block(db, 'MANDATE_UNKNOWN', stage, row['id'], checkout_id)
    if mandate['customer_id'] != row['id']:
        _block(db, 'IDENTITY_MISMATCH', stage, row['id'], checkout_id, status=403)

    token_row = db.execute('SELECT * FROM payment_tokens WHERE digest = ?', (token_digest(str(payment_token)),)).fetchone()
    if token_row is None:
        _block(db, 'INVALID_TOKEN', stage, row['id'], checkout_id)
    if token_row['consumed_at'] is not None:
        _block(db, 'TOKEN_ALREADY_USED', stage, row['id'], checkout_id)
    if token_row['expires_at'] <= now:
        _block(db, 'TOKEN_EXPIRED', stage, row['id'], checkout_id)
    if stored['used_at'] is not None:
        _block(db, 'MANDATE_REPLAY', stage, row['id'], checkout_id)
    if mandate['expires_at'] <= now:
        _block(db, 'MANDATE_EXPIRED', stage, row['id'], checkout_id)
    if (token_row['mandate_id'] != mandate['mandate_id'] or token_row['customer_id'] != row['id']
            or merchant_id != mandate['merchant_id'] or token_row['merchant_id'] != merchant_id
            or amount_paise != mandate['amount_paise'] or token_row['amount_paise'] != amount_paise):
        _block(db, 'SCOPE_MISMATCH', stage, row['id'], checkout_id)

    checkout = db.execute('SELECT * FROM checkout_requests WHERE id = ?', (mandate['checkout_id'],)).fetchone()
    if checkout is None or checkout['status'] != 'approved':
        _block(db, 'NOT_APPROVED', stage, row['id'], checkout_id)

    # Final enforcement on current server state, not on anything the browser sent.
    current = _priced_current_cart(db, row, stage, checkout_id)
    if cart_hash(current) != mandate['cart_hash'] or current['total_paise'] != amount_paise:
        _block(db, 'CART_HASH_MISMATCH', stage, row['id'], checkout_id)
    if amount_paise > row['budget_paise']:
        _block(db, 'EXCEEDS_BUDGET', stage, row['id'], checkout_id)
    if row['balance_paise'] < amount_paise:
        _block(db, 'INSUFFICIENT_BALANCE', stage, row['id'], checkout_id)

    # Consume first and require exactly one row changed: the single-use guarantee.
    consumed = db.execute('UPDATE payment_tokens SET consumed_at = ? WHERE digest = ? AND consumed_at IS NULL',
                          (now, token_row['digest'])).rowcount
    if consumed != 1:
        _block(db, 'TOKEN_ALREADY_USED', stage, row['id'], checkout_id)
    db.execute('UPDATE mandates SET used_at = ? WHERE id = ?', (now, mandate['mandate_id']))
    db.execute("UPDATE checkout_requests SET status = 'paid' WHERE id = ?", (checkout['id'],))
    db.execute("UPDATE customers SET balance_paise = balance_paise - ?, spent_paise = spent_paise + ?, "
               "cart_json = '[]', cart_version = cart_version + 1 WHERE id = ?", (amount_paise, amount_paise, row['id']))
    after = db.execute('SELECT balance_paise, spent_paise FROM customers WHERE id = ?', (row['id'],)).fetchone()
    payment_id = 'pay_' + secrets.token_urlsafe(12)
    db.execute('INSERT INTO payments (id, checkout_id, mandate_id, customer_id, amount_paise, balance_after_paise, '
               'spent_after_paise, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
               (payment_id, checkout['id'], mandate['mandate_id'], row['id'], amount_paise, after['balance_paise'],
                after['spent_paise'], now))
    audit(db, 'settlement', 'allowed', 'PAYMENT_SETTLED', row['id'], checkout['id'], payment_id=payment_id,
          amount_paise=amount_paise)
    db.commit()
    return {'payment_id': payment_id, 'checkout_id': checkout['id'], 'amount_paise': amount_paise, 'currency': CURRENCY,
            'balance_paise': after['balance_paise'], 'spent_paise': after['spent_paise'], 'simulated': True}


# ---------------------------------------------------------------- read models

def recent_events(db, session_token, limit=50):
    row = foundation.customer(db, session_token)
    if row is None:
        raise CheckoutBlocked('NOT_SIGNED_IN', 401)
    rows = db.execute('SELECT id, at, checkout_id, actor, stage, decision, reason_code, detail_json FROM audit_events '
                      'WHERE customer_id = ? ORDER BY id DESC LIMIT ?', (row['id'], limit)).fetchall()
    return [{**dict(r), 'detail': json.loads(r['detail_json'])} for r in rows]


def recent_orders(db, session_token, limit=500):
    """The signed-in customer's settled orders, newest first, read from stored payments only."""
    row = foundation.customer(db, session_token)
    if row is None:
        raise CheckoutBlocked('NOT_SIGNED_IN', 401)
    reviewer = db.execute('SELECT username FROM reviewers WHERE customer_id = ?', (row['id'],)).fetchone()
    orders = db.execute('SELECT p.id, p.checkout_id, p.amount_paise, p.created_at, p.reimbursed_at, c.cart_json, c.channel FROM payments p '
                        'JOIN checkout_requests c ON c.id = p.checkout_id WHERE p.customer_id = ? '
                        'ORDER BY p.created_at DESC, p.id DESC LIMIT ?', (row['id'], limit)).fetchall()
    return {'username': reviewer['username'] if reviewer else None, 'balance_paise': row['balance_paise'],
            'spent_paise': row['spent_paise'], 'budget_paise': row['budget_paise'], 'auto_add': bool(row['auto_add']),
            'delivery': {'name': row['delivery_name'], 'address': row['delivery_address']},
            'orders': [{'payment_id': o['id'], 'checkout_id': o['checkout_id'], 'amount_paise': o['amount_paise'],
                        'paid_at': o['created_at'], 'channel': o['channel'], 'reimbursed_at': o['reimbursed_at'],
                        'items': json.loads(o['cart_json'])['items']} for o in orders]}


def reimburse_test_orders(db, session_token):
    """Refund every unrefunded Accenova Lab test order of the signed-in customer to their simulated wallet.

    Only orders created by the server's lab runner (channel 'lab') qualify; a customer cannot label a real
    order as a test. The refund is atomic and each order can be refunded once."""
    db.execute('BEGIN IMMEDIATE')
    row = foundation.customer(db, session_token)
    if row is None:
        db.rollback()
        raise CheckoutBlocked('NOT_SIGNED_IN', 401)
    due = db.execute("SELECT p.id, p.amount_paise FROM payments p JOIN checkout_requests c ON c.id = p.checkout_id "
                     "WHERE p.customer_id = ? AND c.channel = 'lab' AND p.reimbursed_at IS NULL", (row['id'],)).fetchall()
    total = sum(r['amount_paise'] for r in due)
    now = clock()
    if due:
        db.executemany('UPDATE payments SET reimbursed_at = ? WHERE id = ?', [(now, r['id']) for r in due])
        db.execute('UPDATE customers SET balance_paise = balance_paise + ?, spent_paise = MAX(0, spent_paise - ?) WHERE id = ?',
                   (total, total, row['id']))
        audit(db, 'reimburse', 'recorded', 'TEST_ORDERS_REIMBURSED', row['id'], actor='customer',
              amount_paise=total, orders=len(due))
    db.commit()
    return {'reimbursed_orders': len(due), 'amount_paise': total,
            'balance_paise': foundation.customer(db, session_token)['balance_paise']}


def all_events(db, limit=150):
    """Operations view: recent evidence rows for every local customer (customer IDs shortened)."""
    rows = db.execute('SELECT id, at, customer_id, checkout_id, actor, stage, decision, reason_code, detail_json '
                      'FROM audit_events ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
    return [{**{k: r[k] for k in r.keys() if k not in ('detail_json', 'customer_id')},
             'customer': (r['customer_id'] or '')[:6], 'detail': json.loads(r['detail_json'])} for r in rows]


def percentile(values, share):
    """Nearest-rank percentile of measured values; None when nothing was measured."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered), max(1, math.ceil(len(ordered) * share))) - 1]


def kpi_snapshot(db):
    """Official KPI counters computed from stored evidence, across all local customers."""
    q = lambda sql: db.execute(sql).fetchone()[0]
    return {
        'payments_total': q('SELECT COUNT(*) FROM payments'),
        # KPI 3: a payment counts as unapproved if no approved-then-paid checkout or used mandate backs it.
        'payments_without_valid_approval': q(
            "SELECT COUNT(*) FROM payments p LEFT JOIN checkout_requests c ON c.id = p.checkout_id "
            "LEFT JOIN mandates m ON m.id = p.mandate_id "
            "WHERE c.status IS NOT 'paid' OR c.decided_at IS NULL OR m.used_at IS NULL"),
        # KPI 4: payment above its approved amount, or an order above the per-order budget.
        'payments_exceeding_cart_or_budget': q(
            "SELECT COUNT(*) FROM payments p JOIN checkout_requests c ON c.id = p.checkout_id "
            "WHERE p.amount_paise > c.amount_paise OR p.amount_paise > c.budget_paise"),
        'blocked_attempts': q("SELECT COUNT(*) FROM audit_events WHERE decision = 'blocked'"),
        'customer_rejections': q("SELECT COUNT(*) FROM audit_events WHERE reason_code = 'CUSTOMER_REJECTED'"),
        'latency': latency_summary(db),
        'blocked_by_reason': {r[0]: r[1] for r in db.execute(
            "SELECT reason_code, COUNT(*) FROM audit_events WHERE decision = 'blocked' GROUP BY reason_code ORDER BY 2 DESC")},
    }


def latency_summary(db):
    """KPI 2 from browser measurements only: request sent until proposal painted for review."""
    rows = [json.loads(r[0]) for r in db.execute(
        "SELECT detail_json FROM audit_events WHERE reason_code = 'REQUEST_TO_REVIEW_READY'")]
    values = [r['elapsed_ms'] for r in rows]
    return {'samples': len(values), 'p50_ms': percentile(values, 0.5), 'p95_ms': percentile(values, 0.95),
            'max_ms': max(values) if values else None,
            'under_60s': sum(v < 60_000 for v in values), 'target_ms': 60_000}
