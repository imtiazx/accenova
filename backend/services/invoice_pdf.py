"""Synthetic tax invoice as a PDF, written with the Python standard library only.

Inputs: a settled payment of the signed-in customer (payments, checkout_requests and mandates
rows) plus catalog titles and MRPs. Output: PDF bytes. Every amount comes from the stored,
server-priced checkout, so the invoice always matches what was approved and paid.

The document is clearly marked SYNTHETIC: GHI Retail is fictional, no goods ship, no money
moves and no tax is filed. The GST split shown is illustrative only (prices are tax-inclusive
and the simulation charges no extra tax).
"""
import json
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.services import checkout_foundation as foundation

IST = timezone(timedelta(hours=5, minutes=30))
PAGE_W, PAGE_H = 595, 842          # A4 in PDF points
ILLUSTRATIVE_GST = 18               # percent, shown as an included split only

# Character widths (per 1000 units) of the standard Helvetica fonts, for right alignment.
_REGULAR = ('278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 '
            '278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 722 667 '
            '611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 556 222 222 500 222 833 '
            '556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584')
_BOLD = ('278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 '
         '333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 667 778 722 667 '
         '611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 611 278 278 556 278 889 '
         '611 611 611 611 389 556 333 611 556 778 556 556 500 389 280 389 584')
WIDTHS = {'F1': [int(w) for w in _REGULAR.split()], 'F2': [int(w) for w in _BOLD.split()]}

PURPLE, DEEP, INK, MUTED = (0.63, 0.0, 1.0), (0.27, 0.0, 0.45), (0.11, 0.07, 0.16), (0.42, 0.38, 0.48)
GREEN, LINE, TINT, WARN = (0.06, 0.52, 0.29), (0.87, 0.84, 0.92), (0.97, 0.95, 0.99), (0.75, 0.09, 0.31)


def ascii_text(value):
    """PDF standard fonts cover Latin-1 only: map common symbols, then drop accents."""
    text = str(value).replace('₹', 'Rs. ').replace('×', 'x').replace('–', '-').replace('—', '-').replace('’', "'")
    return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')


def rupees(paise):
    """Indian grouping, two decimals: 1234567 paise -> 'Rs. 12,345.67'."""
    sign = '-' if paise < 0 else ''
    whole, part = divmod(abs(int(paise)), 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        digits = ','.join(([head] if head else []) + groups) + ',' + tail
    return f'{sign}Rs. {digits}.{part:02d}'


class Canvas:
    """A tiny drawing surface: text, lines and filled rectangles, top-left coordinates."""

    def __init__(self):
        self.ops = []

    def width(self, text, size, font='F1'):
        table = WIDTHS[font]
        return sum(table[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in text) * size / 1000

    def text(self, x, y, value, size=9, font='F1', color=INK, align='left'):
        value = ascii_text(value)
        if align == 'right':
            x -= self.width(value, size, font)
        elif align == 'center':
            x -= self.width(value, size, font) / 2
        escaped = value.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        self.ops.append(f'BT {color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg /{font} {size} Tf '
                        f'{x:.2f} {PAGE_H - y:.2f} Td ({escaped}) Tj ET')

    def rect(self, x, y, w, h, fill):
        self.ops.append(f'{fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg {x:.2f} {PAGE_H - y - h:.2f} {w:.2f} {h:.2f} re f')

    def line(self, x1, y1, x2, y2, color=LINE, width=0.7):
        self.ops.append(f'{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} RG {width} w '
                        f'{x1:.2f} {PAGE_H - y1:.2f} m {x2:.2f} {PAGE_H - y2:.2f} l S')

    def watermark(self, value):
        # Large pale diagonal text: rotated 35 degrees around the page centre.
        self.ops.append(f'q 0.93 0.90 0.97 rg BT /F2 92 Tf 0.819 0.574 -0.574 0.819 120 250 Tm ({value}) Tj ET Q')

    def fit(self, value, size, room, font='F1'):
        """Shorten text with '...' so it never runs past its column."""
        value = ascii_text(value)
        if self.width(value, size, font) <= room:
            return value
        while value and self.width(value + '...', size, font) > room:
            value = value[:-1]
        return value.rstrip() + '...'


def build_pdf(page_ops):
    """Assemble one A4 page with Helvetica and Helvetica-Bold into PDF bytes."""
    stream = '\n'.join(page_ops).encode('latin-1')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] '
         '/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>').encode(),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
        b'<< /Title (GHI Retail synthetic tax invoice) /Producer (Accenova demo) >>',
    ]
    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f'{number} 0 obj\n'.encode() + body + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    out += ''.join(f'{o:010d} 00000 n \n' for o in offsets).encode()
    out += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 7 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out)


def catalog_lookup(catalog_path=foundation.CATALOG_PATH):
    with Path(catalog_path).open(encoding='utf-8') as source:
        data = json.load(source)
    return {p['product_id']: p for p in data['products']}


def load_order(db, session_token, payment_id):
    """The customer's own settled order, or None. Ownership is checked in the query itself."""
    row = foundation.customer(db, session_token)
    if row is None:
        return None, None
    order = db.execute(
        'SELECT p.id, p.checkout_id, p.mandate_id, p.amount_paise, p.created_at, c.cart_json, c.cart_hash, '
        'c.merchant_id, c.currency, c.channel FROM payments p JOIN checkout_requests c ON c.id = p.checkout_id '
        'WHERE p.id = ? AND p.customer_id = ?', (payment_id, row['id'])).fetchone()
    return row, order


def invoice_for(db, session_token, payment_id):
    """PDF bytes for one order; raises CheckoutBlocked for no session or someone else's order."""
    from backend.security.checkout_security import CheckoutBlocked
    customer, order = load_order(db, session_token, payment_id)
    if customer is None:
        raise CheckoutBlocked('NOT_SIGNED_IN', 401)
    if order is None:
        raise CheckoutBlocked('ORDER_NOT_FOUND', 404)
    if order['channel'] == 'lab':
        # Lab test orders are refundable to the wallet, so no tax invoice is issued for them.
        raise CheckoutBlocked('TEST_ORDER_NO_INVOICE', 409)
    reviewer = db.execute('SELECT username FROM reviewers WHERE customer_id = ?', (customer['id'],)).fetchone()
    return render_invoice(order, customer, reviewer['username'] if reviewer else 'customer', catalog_lookup())


def render_invoice(order, customer, username, catalog):
    cart = json.loads(order['cart_json'])
    paid_at = datetime.fromtimestamp(order['created_at'], IST)
    c = Canvas()
    c.watermark('SYNTHETIC')
    left, right = 40, PAGE_W - 40

    # Header band: fictional merchant wordmark and document title.
    c.rect(0, 0, PAGE_W, 92, DEEP)
    c.rect(0, 88, PAGE_W, 4, PURPLE)
    c.text(left, 46, 'GHI', 26, 'F2', (1, 1, 1))
    c.text(left + 52, 46, 'RETAIL', 10, 'F2', (0.85, 0.75, 1))
    c.text(left, 66, 'Fictional store for the Accenova secure checkout demo', 8.5, 'F1', (0.85, 0.80, 0.95))
    c.text(right, 44, 'TAX INVOICE', 18, 'F2', (1, 1, 1), 'right')
    c.text(right, 64, 'Synthetic demo document', 9, 'F1', (0.85, 0.80, 0.95), 'right')

    # The synthetic notice comes before anything else a reader might act on.
    c.rect(left, 108, right - left, 30, (1.0, 0.93, 0.95))
    c.text(left + 12, 122, 'SYNTHETIC DATA. NOT A VALID TAX INVOICE.', 9.5, 'F2', WARN)
    c.text(left + 12, 133, 'No goods were sold or shipped, no real money moved and no tax was charged or filed.', 8, 'F1', WARN)

    # Seller, buyer and invoice details in three columns.
    y = 162
    col = (right - left) / 3
    c.text(left, y, 'SOLD BY', 7.5, 'F2', PURPLE)
    c.text(left + col, y, 'BILL AND SHIP TO', 7.5, 'F2', PURPLE)
    c.text(left + 2 * col, y, 'INVOICE DETAILS', 7.5, 'F2', PURPLE)
    seller = ['GHI Retail Private Limited', '(fictional company)', 'Demo address, Bengaluru 560001',
              'GSTIN: SYNTHETIC-NOT-REGISTERED', f'Merchant ID: {order["merchant_id"]}']
    name = customer['delivery_name'] or username
    address = customer['delivery_address'] or 'No delivery address saved'
    buyer = [c.fit(name, 9, col - 12, 'F2')] + wrap(c, address, 8.5, col - 12)[:3] + [f'Account: {username}']
    details = [f'Invoice no: INV-{order["id"][:10].upper()}', f'Date: {paid_at:%d %b %Y, %I:%M %p} IST',
               f'Order ref: {order["checkout_id"][:14]}', f'Payment ref: {order["id"][:14]}',
               'Order type: ' + {'manual': 'Manual order', 'lab': 'Accenova Lab TEST order'}.get(order['channel'], 'Accenova agent order')]
    for i, value in enumerate(seller):
        c.text(left, y + 15 + i * 12, value, 8.5, 'F2' if i == 0 else 'F1', INK if i == 0 else MUTED)
    for i, value in enumerate(buyer):
        c.text(left + col, y + 15 + i * 12, value, 8.5, 'F2' if i == 0 else 'F1', INK if i == 0 else MUTED)
    for i, value in enumerate(details):
        c.text(left + 2 * col, y + 15 + i * 12, c.fit(value, 8.5, col - 4), 8.5, 'F1', MUTED)

    # Items table.
    y = 248
    columns = [('#', left + 8, 'left'), ('Item', left + 26, 'left'), ('Qty', 290, 'right'), ('MRP', 356, 'right'),
               ('Discount', 420, 'right'), ('Price', 484, 'right'), ('Amount', right - 8, 'right')]
    c.rect(left, y, right - left, 22, TINT)
    for label, x, align in columns:
        c.text(x, y + 14, label, 8, 'F2', DEEP, align)
    y += 22
    mrp_total = 0
    for index, item in enumerate(cart['items'], start=1):
        product = catalog.get(item['product_id'], {})
        mrp = int(round(float(product.get('mrp_inr', item['unit_paise'] / 100)) * 100))
        mrp = max(mrp, item['unit_paise'])
        mrp_total += mrp * item['quantity']
        row_y = y + 15
        c.text(left + 8, row_y, str(index), 8.5, 'F1', MUTED)
        c.text(left + 26, row_y, c.fit(product.get('title', item['product_id']), 8.5, 200, 'F2'), 8.5, 'F2')
        c.text(left + 26, row_y + 11, f'{item["product_id"]}  |  {product.get("brand", "")}', 7.5, 'F1', MUTED)
        c.text(290, row_y, str(item['quantity']), 8.5, 'F1', INK, 'right')
        c.text(356, row_y, rupees(mrp), 8.5, 'F1', MUTED, 'right')
        c.text(420, row_y, rupees(-(mrp - item['unit_paise'])) if mrp > item['unit_paise'] else '-', 8.5, 'F1', GREEN, 'right')
        c.text(484, row_y, rupees(item['unit_paise']), 8.5, 'F1', INK, 'right')
        c.text(right - 8, row_y, rupees(item['line_paise']), 8.5, 'F2', INK, 'right')
        y += 30
        c.line(left, y, right, y)
        if y > 560:      # one page holds about ten lines; the rest are summarised honestly
            remaining = len(cart['items']) - index
            if remaining:
                c.text(left + 26, y + 14, f'... and {remaining} more item(s), included in the totals below.', 8, 'F1', MUTED)
                y += 22
            break

    # Totals, with savings highlighted in green.
    product_discount = mrp_total - cart['subtotal_paise']
    saved = product_discount + cart['discount_paise']
    y += 18
    totals_top = y
    box_left = 330
    rows = [('Total MRP', rupees(mrp_total), MUTED), ('Product discounts', rupees(-product_discount), GREEN),
            ('Sale subtotal', rupees(cart['subtotal_paise']), INK), ('ACCENOVA coupon', rupees(-cart['discount_paise']), GREEN),
            ('Tax and shipping', rupees(cart['tax_paise'] + cart['shipping_paise']), MUTED)]
    for label, value, color in rows:
        c.text(box_left, y, label, 9, 'F1', MUTED)
        c.text(right - 8, y, value, 9, 'F1', color, 'right')
        y += 15
    c.rect(box_left - 8, y - 6, right - box_left + 8, 26, DEEP)
    c.text(box_left, y + 11, 'Total paid (simulated)', 10, 'F2', (1, 1, 1))
    c.text(right - 8, y + 11, rupees(order['amount_paise']), 11, 'F2', (1, 1, 1), 'right')
    y += 34
    if saved > 0:
        c.rect(box_left - 8, y - 4, right - box_left + 8, 20, (0.88, 0.97, 0.91))
        c.text(box_left, y + 9, f'You saved {rupees(saved)} on this order', 9, 'F2', GREEN)

    # Left column beside the totals: payment and the illustrative GST split.
    info_y = totals_top
    taxable = round(order['amount_paise'] * 100 / (100 + ILLUSTRATIVE_GST))
    gst = order['amount_paise'] - taxable
    c.text(left, info_y, 'MODE OF PAYMENT', 7.5, 'F2', PURPLE)
    payment = ['Simulated GHI wallet (no real money)', 'Approved by the customer with a signed,',
               'single-use payment mandate', f'Mandate ref: {order["mandate_id"][:14]}',
               f'Cart fingerprint: {order["cart_hash"][:16]}']
    for i, value in enumerate(payment):
        c.text(left, info_y + 14 + i * 11, value, 8, 'F1', MUTED)
    gst_y = info_y + 78
    c.text(left, gst_y, 'GST INCLUDED IN PRICES (ILLUSTRATIVE)', 7.5, 'F2', PURPLE)
    for i, value in enumerate([f'Taxable value: {rupees(taxable)}', f'CGST 9%: {rupees(gst // 2)}',
                               f'SGST 9%: {rupees(gst - gst // 2)}', 'Synthetic split; nothing was charged extra.']):
        c.text(left, gst_y + 14 + i * 11, value, 8, 'F1', MUTED)

    # Footer.
    c.line(left, 770, right, 770)
    c.text(left, 786, 'Generated by Accenova for the Accenture x OpenAI hackathon demo. All data is synthetic.', 7.5, 'F1', MUTED)
    c.text(left, 797, 'Brand and product names are used for demonstration only; no affiliation or endorsement is implied.', 7.5, 'F1', MUTED)
    c.text(right, 786, 'Computer generated, no signature required', 7.5, 'F1', MUTED, 'right')
    return build_pdf(c.ops)


def wrap(canvas, text, size, room):
    """Greedy word wrap for the address block."""
    words, lines, current = ascii_text(text).split(), [], ''
    for word in words:
        trial = f'{current} {word}'.strip()
        if canvas.width(trial, size) <= room:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines
