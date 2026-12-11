"""Local simulated wallet and catalog-priced cart; no payment operations."""
import hashlib
import json
import secrets
import hmac
import re
import time
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path

from backend.catalog.repository import CATALOG_PATH

INITIAL_BALANCE = 50_000_000  # 500,000 INR, in paise
DEFAULT_BUDGET = 2_500_000  # ₹25,000 per order for every new account
MAX_BUDGET = 20_000_000  # ₹2,00,000 in paise; the agent ceiling in recommendation_service matches it


class CartError(ValueError):
    """A cart or budget did not satisfy the foundation's validation rules."""


def connect(path):
    db = sqlite3.connect(str(path), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY, session_digest TEXT UNIQUE NOT NULL,
            balance_paise INTEGER NOT NULL CHECK(balance_paise >= 0),
            budget_paise INTEGER NOT NULL CHECK(budget_paise > 0),
            spent_paise INTEGER NOT NULL DEFAULT 0 CHECK(spent_paise >= 0),
            cart_version INTEGER NOT NULL DEFAULT 0,
            cart_json TEXT NOT NULL DEFAULT '[]'
        );
        CREATE TABLE IF NOT EXISTS demo_sessions (
            digest TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id)
        );
        CREATE TABLE IF NOT EXISTS reviewers (
            username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_hash BLOB NOT NULL,
            customer_id TEXT UNIQUE NOT NULL REFERENCES customers(id)
        );
        CREATE TABLE IF NOT EXISTS reviewer_sessions (
            digest TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reviewer_attempts (attempted_at INTEGER NOT NULL);
    """)
    # Shopping preference remembered per account: auto-add is on for new accounts (1).
    # Older databases get the column on first use; it is a convenience, never a security control.
    columns = {row['name'] for row in db.execute('PRAGMA table_info(customers)')}
    if 'auto_add' not in columns:
        db.execute('ALTER TABLE customers ADD COLUMN auto_add INTEGER NOT NULL DEFAULT 1 CHECK(auto_add IN (0, 1))')
        db.commit()
    # Delivery details belong to the account, so they follow the customer across sign-ins.
    for column in ('delivery_name', 'delivery_address'):
        if column not in columns:
            db.execute(f"ALTER TABLE customers ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
            db.commit()
    return db


def clean_text(value, limit):
    """One line of plain text: control characters removed, spaces collapsed, length capped."""
    text = re.sub(r'[\x00-\x1f\x7f]+', ' ', str(value or ''))
    return re.sub(r'\s+', ' ', text).strip()[:limit]


def set_delivery(db, token, name, address):
    """Save the account's delivery name and address. Display data only; never used for authorisation."""
    row = customer(db, token)
    if row is None:
        raise CartError('Demo session required')
    name, address = clean_text(name, 60), clean_text(address, 200)
    if not name or len(address) < 5:
        raise CartError('Name and address required')
    with db:
        db.execute('UPDATE customers SET delivery_name = ?, delivery_address = ? WHERE id = ?', (name, address, row['id']))
    return {'name': name, 'address': address}


def set_auto_add(db, token, enabled):
    """Remember the customer's auto-add choice so it survives signing out and in again."""
    row = customer(db, token)
    if row is None:
        raise CartError('Demo session required')
    with db:
        db.execute('UPDATE customers SET auto_add = ? WHERE id = ?', (1 if enabled else 0, row['id']))


def session_digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def customer(db, token):
    if not token or len(token) > 128:
        return None
    digest = session_digest(token)
    return db.execute('SELECT c.* FROM customers c JOIN reviewer_sessions s ON s.customer_id = c.id '
                      'JOIN reviewers r ON r.customer_id = c.id WHERE s.digest = ? AND s.expires_at > ?',
                      (digest, int(time.time()))).fetchone()


def reviewer_login(db, username, password, register=False):
    """Create or authenticate one local reviewer; never reuse the legacy demo wallet."""
    username = username.strip().lower()
    if not re.fullmatch(r'[a-z0-9_]{3,32}', username) or not 12 <= len(password) <= 128:
        raise CartError('Invalid reviewer credentials')
    row = db.execute('SELECT * FROM reviewers WHERE username = ?', (username,)).fetchone()
    if register:
        if row is not None:
            raise CartError('Reviewer unavailable')
        salt = secrets.token_bytes(16)
        derived = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 600_000)
        customer_id = secrets.token_urlsafe(24)
        token = secrets.token_urlsafe(32)
        with db:
            db.execute('INSERT INTO customers (id, session_digest, balance_paise, budget_paise) VALUES (?, ?, ?, ?)',
                       (customer_id, session_digest(secrets.token_urlsafe(32)), INITIAL_BALANCE, DEFAULT_BUDGET))
            db.execute('INSERT INTO reviewers VALUES (?, ?, ?, ?)', (username, salt, derived, customer_id))
            db.execute('INSERT INTO reviewer_sessions VALUES (?, ?, ?)', (session_digest(token), customer_id, int(time.time()) + 28800))
        return token
    if row is None:
        hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes(16), 600_000)
        raise CartError('Invalid reviewer credentials')
    derived = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), row['salt'], 600_000)
    if not hmac.compare_digest(derived, row['password_hash']):
        raise CartError('Invalid reviewer credentials')
    token = secrets.token_urlsafe(32)
    with db:
        db.execute('INSERT INTO reviewer_sessions VALUES (?, ?, ?)', (session_digest(token), row['customer_id'], int(time.time()) + 28800))
    return token


def reserve_reviewer_attempt(db, now=None):
    """Bound local sign-in and registration attempts across processes and restarts."""
    current = int(time.time()) if now is None else now
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('DELETE FROM reviewer_attempts WHERE attempted_at <= ?', (current - 60,))
        count = db.execute('SELECT COUNT(*) FROM reviewer_attempts').fetchone()[0]
        if count >= 10:
            db.rollback()
            return False
        db.execute('INSERT INTO reviewer_attempts VALUES (?)', (current,))
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def paise(value):
    try:
        amount = Decimal(str(value)) * 100
        if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
            raise ValueError
        return int(amount)
    except (InvalidOperation, ValueError, TypeError):
        raise CartError('Invalid catalog price') from None


def validate_cart(lines, budget_paise, spent_paise, catalog_path=CATALOG_PATH):
    """Resolve ID/quantity proposals using catalog prices and check final budget."""
    with Path(catalog_path).open(encoding='utf-8') as source:
        data = json.load(source, parse_float=Decimal)
    products = data.get('products') if isinstance(data, dict) else None
    if data.get('currency') != 'INR' or not isinstance(products, list):
        raise CartError('Invalid catalog')
    lookup = {}
    for item in products:
        product_id = item.get('product_id') if isinstance(item, dict) else None
        if not isinstance(product_id, str) or not product_id or product_id in lookup:
            raise CartError('Invalid catalog IDs')
        lookup[product_id] = item
    if not isinstance(lines, list) or len(lines) > 100:
        raise CartError('Invalid cart')
    subtotal = 0
    result = []
    seen = set()
    for line in lines:
        if not isinstance(line, dict) or set(line) != {'product_id', 'quantity'}:
            raise CartError('Only product IDs and quantities are accepted')
        product_id, quantity = line['product_id'], line['quantity']
        if not isinstance(product_id, str) or product_id in seen or product_id not in lookup:
            raise CartError('Invalid or duplicate product')
        if type(quantity) is not int or not 1 <= quantity <= 10000:
            raise CartError('Invalid quantity')
        item = lookup[product_id]
        stock = item.get('stock_quantity')
        if type(stock) is not int or stock < quantity:
            raise CartError('Insufficient stock')
        unit = paise(item.get('sale_price_inr'))
        subtotal += unit * quantity
        result.append({'product_id': product_id, 'quantity': quantity, 'unit_paise': unit, 'line_paise': unit * quantity})
        seen.add(product_id)
    # Existing coupon: 10% of subtotal, rounded to the nearest paise, capped at INR 1,000.
    discount = min(100_000, (subtotal + 5) // 10)
    total = subtotal - discount  # This demo currently has no tax or shipping charge.
    # The budget is a per-order limit: each cart and checkout must fit it on its own, so one
    # mistaken order can never take more than the limit. Earlier orders are recorded, not deducted.
    if total > budget_paise:
        raise CartError('EXCEEDS_BUDGET')
    return {'items': result, 'subtotal_paise': subtotal, 'discount_paise': discount,
            'tax_paise': 0, 'shipping_paise': 0, 'total_paise': total, 'currency': 'INR'}


def replace_cart(db, token, lines, expected_version, catalog_path=CATALOG_PATH):
    """Serialize cart edits and reject stale versions before saving validated lines."""
    db.execute('BEGIN IMMEDIATE')
    try:
        row = customer(db, token)
        if row is None:
            raise CartError('Unknown session')
        if row['cart_version'] != expected_version:
            raise CartError('STALE_CART')
        result = validate_cart(lines, row['budget_paise'], row['spent_paise'], catalog_path)
        db.execute('UPDATE customers SET cart_json = ?, cart_version = cart_version + 1 WHERE id = ?',
                   (json.dumps(lines, separators=(',', ':')), row['id']))
        db.commit()
        return {**result, 'version': expected_version + 1}
    except Exception:
        db.rollback()
        raise


def set_budget(db, token, budget_paise):
    """Customer confirmation changes the limit; spent funds are never reset."""
    if type(budget_paise) is not int or not 100 <= budget_paise <= MAX_BUDGET:
        raise CartError('Invalid budget')
    db.execute('BEGIN IMMEDIATE')
    try:
        row = customer(db, token)
        if row is None:
            raise CartError('Unknown session')
        validate_cart(json.loads(row['cart_json']), budget_paise, row['spent_paise'])
        db.execute('UPDATE customers SET budget_paise = ?, cart_version = cart_version + 1 WHERE id = ?',
                   (budget_paise, row['id']))
        db.commit()
    except Exception:
        db.rollback()
        raise
