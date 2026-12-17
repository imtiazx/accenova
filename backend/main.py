"""Local-only API and explicit static storefront routes."""
import asyncio
import os
import time
import secrets
import json
import httpx
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Cookie, FastAPI, HTTPException, Response, Request
from fastapi.responses import FileResponse, RedirectResponse
from openai import AsyncOpenAI, APIError, APITimeoutError, AuthenticationError, RateLimitError
from typing import Literal
from pydantic import BaseModel, Field
from pydantic import ValidationError

from backend.config import bounded_integer, settings
from backend.catalog.guide import model_catalog_map
from backend.agent.shopping_agent import INSTRUCTIONS, CHAT_INSTRUCTIONS, response_format, validate_intent
from backend.services.agent_replies import precheck
from backend.catalog.repository import load_catalog
from backend.catalog.search import search_products
from backend.services.request_parser import product_words
from backend.services.recommendation_service import MAX_AGENT_BUDGET, plan_turn
from backend.services import checkout_foundation as foundation
from backend.security import checkout_security as security
from backend.services import invoice_pdf
from backend.security import prompt_guard
from backend.services import attack_lab
from backend.services import ai_budget
from backend.agent import vision
import re
import unicodedata
from contextlib import closing

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI()
sessions: dict[str, dict] = {}
# ACCENOVA_DB_PATH lets a rehearsal or test run use its own database instead of the demo one.
CHECKOUT_DB = Path(os.environ.get('ACCENOVA_DB_PATH') or ROOT / 'accenova-demo.sqlite3')


class ChatRequest(BaseModel):
    """One short, independent connectivity-test message."""
    message: str = Field(min_length=1, max_length=2000)


class CartLine(BaseModel):
    product_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1, le=10000, strict=True)


class RecommendationRequest(ChatRequest):
    budget_inr: int = Field(ge=1, le=MAX_AGENT_BUDGET, strict=True)
    # Rupees already used by earlier simulated payments; the cart check counts them against the budget.
    spent_inr: int = Field(default=0, ge=0, le=MAX_AGENT_BUDGET, strict=True)
    preference: str = "best_value"
    categories: list[str] = Field(default_factory=list, max_length=10)
    cart: list[CartLine] = Field(default_factory=list, max_length=100)
    # Product IDs of the picks on screen that are not yet in the cart, so "add the second one" or
    # "never mind" can refer to them. Only IDs: titles and prices are looked up in the catalog here.
    shown: list[str] = Field(default_factory=list, max_length=10)
    # A photo to find similar items for, as a data URL (JPEG, PNG or WebP). With a photo, the message may be empty.
    message: str = Field(default="", max_length=2000)
    image: str | None = Field(default=None, max_length=vision.MAX_DATA_URL)


class ActivityRequest(BaseModel):
    event: str = Field(max_length=40)


class VoiceOffer(BaseModel):
    sdp: str = Field(min_length=1, max_length=50000)


class CanonicalLine(BaseModel):
    model_config = {'extra': 'forbid'}
    product_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1, le=10000, strict=True)


class CanonicalCartRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    version: int = Field(ge=0, strict=True)
    items: list[CanonicalLine] = Field(max_length=100)


class ConfirmBudgetRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    budget_paise: int = Field(ge=100, le=foundation.MAX_BUDGET, strict=True)


class ReviewerRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=5, max_length=128)
    create_account: bool = False


LOCAL_HOSTS = {'localhost', '127.0.0.1'}


def public_hosts() -> set[str]:
    """Host names of an approved public deployment (ACCENOVA_PUBLIC_HOST, comma separated). Empty means local only."""
    # Render sets RENDER_EXTERNAL_HOSTNAME (for example accenova.onrender.com) on its own services.
    names = os.environ.get('ACCENOVA_PUBLIC_HOST', '') + ',' + os.environ.get('RENDER_EXTERNAL_HOSTNAME', '')
    return {h.strip().lower() for h in names.split(',') if h.strip()}


def host_guard(request: Request):
    """Local requests must come from this computer. On the approved public host, the hosting platform's HTTPS
    proxy is the client, so the host name itself is what is checked; any other host name is refused."""
    host = (request.url.hostname or '').lower()
    if host in public_hosts():
        return
    if host not in LOCAL_HOSTS:
        raise HTTPException(403, 'Local demo only')
    if not request.client or request.client.host not in {'127.0.0.1', '::1', 'testclient'}:
        raise HTTPException(403, 'Local demo only')


def secure_cookies() -> bool:
    """Cookies are sent over HTTPS only when the app runs on a public host."""
    return bool(public_hosts())


def checkout_guard(request: Request):
    """Allow only same-origin demo requests with an explicit custom header, from this computer or the approved host."""
    if request.headers.get('x-accenova-demo') != '1':
        raise HTTPException(403, 'Local demo request required')
    host_guard(request)
    origin = request.headers.get('origin')
    if origin and origin != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'Origin mismatch')


@app.post('/api/demo/session')
def demo_session(request: Request, response: Response, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        row = foundation.customer(db, accenova_demo)
        if not row:
            raise HTTPException(401, 'Reviewer sign-in required')
        try:
            cart = foundation.validate_cart(json.loads(row['cart_json']), row['budget_paise'], row['spent_paise'])
        except foundation.CartError:
            raise HTTPException(409, 'Stored cart requires review') from None
    return {'simulated': True, 'balance_paise': row['balance_paise'], 'budget_paise': row['budget_paise'],
            'spent_paise': row['spent_paise'], 'cart_version': row['cart_version'], 'cart': cart,
            'auto_add': bool(row['auto_add']), 'delivery': delivery_of(db_row=row)}


def delivery_of(db_row):
    """The account's saved delivery details, or an empty pair when none were saved yet."""
    return {'name': db_row['delivery_name'], 'address': db_row['delivery_address']}


class DeliveryRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    name: str = Field(min_length=1, max_length=60)
    address: str = Field(min_length=5, max_length=200)


@app.put('/api/demo/delivery')
def demo_delivery(body: DeliveryRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Save the signed-in account's delivery name and address (shown at checkout and on invoices)."""
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        try:
            return foundation.set_delivery(db, accenova_demo, body.name, body.address)
        except foundation.CartError as error:
            status = 401 if str(error) == 'Demo session required' else 422
            raise HTTPException(status, str(error)) from None


class PreferencesRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    auto_add: bool = Field(strict=True)


@app.put('/api/demo/preferences')
def demo_preferences(body: PreferencesRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Remember the auto-add choice for this account. It only decides whether picks that already
    passed every server check go straight into the cart; checkout still needs the customer's approval."""
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        try:
            foundation.set_auto_add(db, accenova_demo, body.auto_add)
        except foundation.CartError:
            raise HTTPException(401, 'Demo session required') from None
    return {'auto_add': body.auto_add}


@app.post('/api/demo/sign-in')
def demo_sign_in(body: ReviewerRequest, request: Request, response: Response, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        # "lab_" names belong to the Accenova Lab's synthetic accounts; people cannot take or use them.
        if body.username.strip().lower().startswith(attack_lab.LAB_PREFIX):
            raise HTTPException(401, 'Unable to sign in or create reviewer')
        if not foundation.reserve_reviewer_attempt(db):
            raise HTTPException(429, 'Too many attempts; try again later')
        try:
            token = foundation.reviewer_login(db, body.username, body.password, body.create_account)
        except (foundation.CartError, foundation.sqlite3.IntegrityError):
            raise HTTPException(401, 'Unable to sign in or create reviewer') from None
        if accenova_demo:
            with db:
                db.execute('DELETE FROM reviewer_sessions WHERE digest = ?', (foundation.session_digest(accenova_demo),))
    response.set_cookie('accenova_demo', token, httponly=True, samesite='strict', max_age=28800, secure=secure_cookies())
    return {'signed_in': True}


@app.post('/api/demo/sign-out')
def demo_sign_out(request: Request, response: Response, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        with db:
            if accenova_demo:
                db.execute('DELETE FROM reviewer_sessions WHERE digest = ?', (foundation.session_digest(accenova_demo),))
    response.delete_cookie('accenova_demo')
    return {'signed_out': True}


@app.put('/api/demo/cart')
def demo_cart(body: CanonicalCartRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        if not foundation.customer(db, accenova_demo):
            raise HTTPException(401, 'Demo session required')
        try:
            saved = foundation.replace_cart(db, accenova_demo, [line.model_dump() for line in body.items], body.version)
        except foundation.CartError as error:
            if str(error) == 'EXCEEDS_BUDGET':
                # A cart above the per-order budget is a refused spending attempt: keep evidence of it.
                with closing(security.connect(CHECKOUT_DB)) as audit_db, audit_db:
                    security.audit(audit_db, 'cart_update', 'blocked', 'EXCEEDS_BUDGET',
                                   foundation.customer(audit_db, accenova_demo)['id'])
            raise HTTPException(409, str(error)) from None
        # Evidence for the Lab's cart gate: the server re-priced the cart from the catalog and it fits the budget.
        with closing(security.connect(CHECKOUT_DB)) as audit_db, audit_db:
            security.audit(audit_db, 'cart_update', 'allowed', 'CART_PRICED_BY_SERVER',
                           foundation.customer(audit_db, accenova_demo)['id'], lines=len(body.items))
        return saved


@app.put('/api/demo/budget')
def demo_budget(body: ConfirmBudgetRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        if not foundation.customer(db, accenova_demo):
            raise HTTPException(401, 'Demo session required')
        try:
            foundation.set_budget(db, accenova_demo, body.budget_paise)
        except foundation.CartError as error:
            raise HTTPException(409, str(error)) from None
        return {'budget_paise': body.budget_paise, 'cart_version': foundation.customer(db, accenova_demo)['cart_version']}


class ApprovalRequest(BaseModel):
    """What the customer saw and approved; the server compares it with what it stored."""
    model_config = {'extra': 'forbid'}
    cart_hash: str = Field(min_length=64, max_length=64)
    amount_paise: int = Field(ge=1, strict=True)


class PaymentRequest(BaseModel):
    """Settlement input. Extra fields such as an agent's claim of approval are refused."""
    model_config = {'extra': 'forbid'}
    payment_token: str = Field(default='', max_length=128)
    mandate: dict | None = None
    signature: str = Field(default='', max_length=128)
    merchant_id: str = Field(min_length=1, max_length=40)
    amount_paise: int = Field(ge=1, strict=True)


def run_secure(action):
    """Open the checkout database, run one security operation and map refusals to HTTP errors."""
    with closing(security.connect(CHECKOUT_DB)) as db:
        try:
            return action(db)
        except security.CheckoutBlocked as blocked:
            raise HTTPException(blocked.status, blocked.code) from None


class CheckoutStart(BaseModel):
    """Optional label for where the checkout started. It never relaxes any check."""
    model_config = {'extra': 'forbid'}
    channel: Literal['agent', 'manual'] = 'agent'


@app.post('/api/checkout/request')
def checkout_request(request: Request, body: CheckoutStart | None = None,
                     accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    channel = body.channel if body else 'agent'
    # Lab test orders are labelled only when the request carries the lab runner's in-memory key,
    # which never leaves this process. Customers cannot mark a real order as a refundable test.
    if attack_lab.is_lab_request(request.headers.get('x-accenova-lab-key')):
        channel = 'lab'
    return run_secure(lambda db: security.create_checkout(db, accenova_demo, channel))


@app.post('/api/checkout/{checkout_id}/approve')
def checkout_approve(checkout_id: str, body: ApprovalRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    return run_secure(lambda db: security.approve(db, accenova_demo, checkout_id, body.cart_hash, body.amount_paise))


@app.post('/api/checkout/{checkout_id}/reject')
def checkout_reject(checkout_id: str, request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    return run_secure(lambda db: security.reject(db, accenova_demo, checkout_id))


@app.post('/api/checkout/pay')
def checkout_pay(body: PaymentRequest, request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    return run_secure(lambda db: security.pay(db, accenova_demo, body.payment_token, body.mandate, body.signature,
                                              body.merchant_id, body.amount_paise))


class LatencyReport(BaseModel):
    model_config = {'extra': 'forbid'}
    elapsed_ms: int = Field(ge=0, le=600_000, strict=True)
    status: str = Field(max_length=40)
    backend_ms: int | None = Field(default=None, ge=0, le=600_000)


@app.post('/api/metrics/agent-latency')
def agent_latency(body: LatencyReport, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Store one browser-measured request-to-review-ready time (KPI 2). Measured, never estimated."""
    checkout_guard(request)
    with closing(security.connect(CHECKOUT_DB)) as db, db:
        row = foundation.customer(db, accenova_demo)
        if row is None:
            raise HTTPException(401, 'NOT_SIGNED_IN')
        security.audit(db, 'latency', 'measured', 'REQUEST_TO_REVIEW_READY', row['id'], actor='customer_browser',
                       elapsed_ms=body.elapsed_ms, backend_ms=body.backend_ms, status=body.status)
    return {'recorded': True}


def require_signed_in(accenova_demo: str | None):
    """Evidence and KPI reads are for signed-in customers only, never for a signed-out visitor."""
    def check(db):
        if not accenova_demo or foundation.customer(db, accenova_demo) is None:
            raise HTTPException(401, 'Sign in to read evidence')
    run_secure(check)


@app.get('/api/ops/events')
def ops_events(request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Read-only operations feed across local customers: every allow, block and agent step."""
    checkout_guard(request)
    require_signed_in(accenova_demo)
    return {'events': run_secure(security.all_events)}


@app.get('/api/ops/attack-suite')
def ops_attack_suite(request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Summarise the last recorded attack-suite run (evidence/attack_results.jsonl), if any."""
    checkout_guard(request)
    require_signed_in(accenova_demo)
    raw = ROOT / 'evidence' / 'attack_results.jsonl'
    if not raw.exists():
        return {'available': False}
    rows = [json.loads(line) for line in raw.read_text(encoding='utf-8').splitlines() if line.strip()]
    generated = datetime.fromtimestamp(raw.stat().st_mtime, timezone.utc).strftime('%d %b %H:%M UTC')
    return {'available': True, 'total': len(rows), 'passed': sum(bool(r.get('passed')) for r in rows),
            'attack_ids': len({r['id'] for r in rows if str(r.get('id', '')).startswith('A')}), 'generated': generated}


@app.get('/api/observability/events')
def observability_events(request: Request, accenova_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    require_signed_in(accenova_demo)
    return {'events': run_secure(lambda db: security.recent_events(db, accenova_demo))}


@app.get('/api/demo/orders')
def demo_orders(request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Profile menu: the signed-in reviewer's name, simulated wallet and settled orders."""
    checkout_guard(request)
    return run_secure(lambda db: security.recent_orders(db, accenova_demo))


@app.post('/api/demo/orders/reimburse-tests')
def demo_reimburse_tests(request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Refund the signed-in customer's Accenova Lab test orders to their simulated wallet."""
    checkout_guard(request)
    return run_secure(lambda db: security.reimburse_test_orders(db, accenova_demo))


@app.get('/api/demo/orders/{payment_id}/invoice.pdf')
def demo_invoice(payment_id: str, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Synthetic tax invoice for one of the signed-in customer's own orders, as a PDF.
    It opens in a new tab, so it cannot carry the custom header: it is read-only, local-only,
    and the strict same-site session cookie limits it to the customer's own orders."""
    local_read_guard(request)
    if not re.fullmatch(r'[A-Za-z0-9_-]{6,80}', payment_id):
        raise HTTPException(404, 'Unknown order')
    pdf = run_secure(lambda db: invoice_pdf.invoice_for(db, accenova_demo, payment_id))
    return Response(pdf, media_type='application/pdf', headers={
        **NO_STORE, 'Content-Disposition': f'inline; filename="GHI-invoice-{payment_id[:12]}.pdf"'})


def local_read_guard(request: Request):
    """Same host checks as checkout_guard, for read-only pages opened by a link."""
    host_guard(request)


@app.get("/product/{product_id}")
def product_page(product_id: str) -> FileResponse:
    """GHI product page; product.js reads the ID from the URL and renders catalog data."""
    if not re.fullmatch(r"GHI-\d{2}-\d{3}", product_id):
        raise HTTPException(404, "Unknown product")
    return FileResponse(ROOT / "frontend" / "product.html", headers=NO_STORE)


@app.get('/api/ops/kpis')
def ops_kpis(request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Read-only KPI counters from stored evidence. Local demo, signed-in customers only."""
    checkout_guard(request)
    require_signed_in(accenova_demo)
    return run_secure(security.kpi_snapshot)


# ---------------------------------------------------------------- Accenova Lab

@app.get('/api/lab/scenarios')
def lab_scenarios(request: Request):
    checkout_guard(request)
    return {'scenarios': attack_lab.catalogue()}


@app.post('/api/lab/run/{scenario_id}')
async def lab_run(scenario_id: str, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Run one attack (or the valid path) as real HTTP requests against this API, as the signed-in customer.
    Successful test payments are real simulated payments labelled as test orders, refundable from Orders."""
    checkout_guard(request)
    if scenario_id not in attack_lab.SCENARIO_BY_ID:
        raise HTTPException(404, 'Unknown scenario')
    if not accenova_demo or not attack_lab.signed_in(CHECKOUT_DB, accenova_demo):
        raise HTTPException(401, 'Sign in to run the Lab')
    return await attack_lab.run_scenario(app, CHECKOUT_DB, scenario_id, accenova_demo)


LAB_WINDOWS = {'1h': 3600, '1d': 86_400, '1w': 7 * 86_400, '1m': 30 * 86_400}


@app.get('/api/lab/feed')
def lab_feed(request: Request, after: int = 0, scope: str = 'all', since: float = 0, window: str = 'all',
             accenova_demo: str | None = Cookie(default=None)):
    """Everything the Lab draws, from stored evidence only, for one scope:
    'all' (every local customer), 'mine' (the signed-in customer) or 'session' (the signed-in customer since `since`),
    and one time window: the last hour, day, week or 30 days, or all time."""
    checkout_guard(request)
    with closing(security.connect(CHECKOUT_DB)) as db:
        row = foundation.customer(db, accenova_demo) if accenova_demo else None
        if row is None:
            # The Lab shows evidence and KPIs only to signed-in customers, like the rest of the store.
            raise HTTPException(401, 'Sign in to open Accenova Lab')
        me = row['id']
        owner = me if scope in ('mine', 'session') else None
        start = since if scope == 'session' and owner else 0
        window = window if window in LAB_WINDOWS else 'all'
        if window != 'all':
            start = max(start, time.time() - LAB_WINDOWS[window])
        return {'window': window,'events': attack_lab.events_after(db, max(0, after), 300 if after == 0 else 200, me),
                'scope': scope if owner or scope == 'all' else 'all', 'signed_in': True,
                'kpis': attack_lab.scoped_kpis(db, owner, start), 'all_time': attack_lab.scoped_kpis(db, owner, 0),
                'lab': attack_lab.lab_stats(db, owner, start), 'lab_all_time': attack_lab.lab_stats(db, owner, 0),
                'gates': attack_lab.gate_counts(db, owner, start),
                'payments': attack_lab.payment_points(db, owner, start),
                'latency_samples': attack_lab.latency_samples(db, owner, start),
                'trend': attack_lab.trend(db, owner), 'server_time': time.time(), 'me': me,
                'ai_budget': ai_budget.summary(db)}


@app.get('/api/lab/replay/{code}')
def lab_replay(code: str, request: Request, accenova_demo: str | None = Cookie(default=None)):
    """Ordered evidence for one of the signed-in customer's own order codes or lab run codes."""
    checkout_guard(request)
    with closing(security.connect(CHECKOUT_DB)) as db:
        row = foundation.customer(db, accenova_demo) if accenova_demo else None
        if row is None:
            raise HTTPException(401, 'Sign in to replay your orders')
        found = attack_lab.replay(db, code[:40], row['id'])
    if found is None:
        raise HTTPException(404, 'No order or lab run with that code on your account')
    return found


@app.get("/lab")
def lab_page() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "lab.html", headers=NO_STORE)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": "local connectivity preview"}


@app.post("/api/activity")
def record_activity(body: ActivityRequest) -> dict:
    """Append only predefined event codes, not customer text or product details."""
    allowed = {"request_submitted", "recommendation_ready", "clarification_needed", "budget_change_needed", "settings_saved", "cart_changed", "cart_reviewed", "mixed_budget_acknowledged", "request_failed"}
    if body.event not in allowed:
        raise HTTPException(422, "Unknown event")
    try:
        with (ROOT / "activity.log").open("a", encoding="utf-8") as log:
            actor = "agent" if body.event in {"recommendation_ready", "clarification_needed", "budget_change_needed", "request_failed"} else "user"
            log.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(), "actor": actor, "event": body.event}) + "\n")
    except OSError:
        raise HTTPException(503, "Local activity log could not be written")
    return {"recorded": True}


@app.post("/api/chat")
async def chat(body: ChatRequest, response: Response, accenova_session: str | None = Cookie(default=None)) -> dict:
    """Send one bounded message; sessions hold only usage and request counts."""
    return await call_model(body, response, accenova_session, intent=False)


@app.post("/api/agent/intent")
async def extract_intent(body: ChatRequest, response: Response, accenova_session: str | None = Cookie(default=None)) -> dict:
    """Extract intent only; does not search, recommend, or approve a cart."""
    return await call_model(body, response, accenova_session, intent=True)


@app.post("/api/agent/recommend")
async def recommend_route(body: RecommendationRequest, request: Request, response: Response,
                          accenova_session: str | None = Cookie(default=None), accenova_demo: str | None = Cookie(default=None)) -> dict:
    if body.preference not in {"best_value", "premium_quality", "highest_rated", "maximum_savings"}:
        raise HTTPException(422, "Unknown preference")
    # The agent works only for a signed-in customer, so every proposal is attributable and bounded.
    checkout_guard(request)
    with closing(security.connect(CHECKOUT_DB)) as db:
        customer_row = foundation.customer(db, accenova_demo)
    if customer_row is None:
        raise HTTPException(401, "Reviewer sign-in required")
    agent_usage_guard(customer_row["id"])
    session_id = accenova_session if accenova_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock(), "shopping_lock": asyncio.Lock()}
    session = sessions[session_id]
    lock = session.setdefault("shopping_lock", asyncio.Lock())
    async with lock:
        started = time.perf_counter()
        try:
            result = await recommend_turn(body, response, session_id, session)
        except HTTPException as error:
            log_agent_turn(customer_row["id"], None, started, error.detail)
            raise
        log_agent_turn(customer_row["id"], result, started)
        result["backend_ms"] = round((time.perf_counter() - started) * 1000)
        return result


agent_usage = {"day": "", "today": 0, "accounts": {}}


def agent_usage_guard(customer_id):
    """Bound what a public deployment can spend on OpenAI: requests per account per hour and per server per day.

    Limits come from AGENT_REQUESTS_PER_HOUR (per account, default 60) and AGENT_REQUESTS_PER_DAY (whole server,
    default 2000). Counts live in memory only and start again when the server restarts.
    """
    hourly = bounded_integer("AGENT_REQUESTS_PER_HOUR", 60, 1, 10_000)
    daily = bounded_integer("AGENT_REQUESTS_PER_DAY", 2000, 1, 1_000_000)
    now = time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    if agent_usage["day"] != day:
        agent_usage.update(day=day, today=0, accounts={})
    recent = [t for t in agent_usage["accounts"].get(customer_id, []) if now - t < 3600]
    if agent_usage["today"] >= daily:
        raise HTTPException(429, "Accenova has reached today's limit for this demo. The store, cart and checkout still work.")
    if len(recent) >= hourly:
        raise HTTPException(429, "You've sent a lot of requests this hour. Please wait a few minutes and try again.")
    recent.append(now)
    agent_usage["accounts"][customer_id] = recent
    agent_usage["today"] += 1


AI_BUDGET_MESSAGE = "Accenova's AI budget for this demo is used up. The store, cart and secure checkout still work."


def ai_budget_check():
    """Refuse a new OpenAI call once the dollar limit (OPENAI_BUDGET_USD) is reached; see services/ai_budget.py."""
    try:
        with closing(security.connect(CHECKOUT_DB)) as db:
            ai_budget.check(db)
    except ai_budget.BudgetExhausted:
        raise HTTPException(429, AI_BUDGET_MESSAGE) from None
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.") from None


def ai_budget_record(kind, model, input_tokens=0, output_tokens=0, voice_seconds=0):
    """Add one call's cost to the running total."""
    with closing(security.connect(CHECKOUT_DB)) as db:
        ai_budget.record(db, kind, model, input_tokens, output_tokens, voice_seconds)


def log_agent_turn(customer_id, result, started, failure=None):
    """Record what the agent observably did: model call, catalog tools, proposal. No prompts or reasoning."""
    elapsed = round((time.perf_counter() - started) * 1000)
    with closing(security.connect(CHECKOUT_DB)) as db, db:
        if failure:
            security.audit(db, "agent_model", "failed", "AGENT_REQUEST_FAILED", customer_id, actor="agent", error=str(failure), duration_ms=elapsed)
            return
        intent = result.get("intent", {})
        guard = result.get("guard")
        if guard:
            # Stored without the message itself: only what kind of trick it was and how much was hidden.
            security.audit(db, "agent_rules", "blocked", result["events"][0]["event"], customer_id, actor="agent",
                           invisible_characters=guard.get("invisible_characters"), duration_ms=elapsed)
            return
        if result.get("source") == "rules":
            security.audit(db, "agent_rules", "completed", "ANSWERED_WITHOUT_MODEL", customer_id, actor="agent")
        else:
            security.audit(db, "agent_model", "completed", "INTENT_EXTRACTED", customer_id, actor="agent",
                           items=[i.get("query") for i in intent.get("requested_items", [])],
                           total_tokens=result.get("usage", {}).get("total_tokens"))
        for event in result.get("events", []):
            name = event.get("event", "EVENT")
            detail = {("search_" + k if k == "stage" else k): v for k, v in event.items() if k != "event"}
            security.audit(db, "agent_tool", "completed", name, customer_id, actor="agent", **detail)
        security.audit(db, "agent_proposal", "proposed", "PROPOSAL_ONLY_NO_PAYMENT_AUTHORITY", customer_id, actor="agent",
                       status=result.get("status"), product_ids=[i["product_id"] for i in result.get("items", [])],
                       duration_ms=elapsed)


async def recommend_turn(body, response, session_id, session):
    """Keep model context and the resulting state update in the same session turn."""
    response.set_cookie("accenova_session", session_id, httponly=True, samesite="strict", secure=secure_cookies())
    # Prices that cannot be a budget and self-contradicting brands are answered by fixed rules
    # before any model call: no tokens are spent and the model cannot reinterpret them.
    # Hidden text and Morse code are refused before anything else reads the message, even when the
    # visible part is a normal request: a message that hides something is not trusted at all.
    smuggled = prompt_guard.check(body.message)
    if smuggled:
        event = 'HIDDEN_TEXT_REFUSED' if smuggled['kind'] == 'hidden_text' else 'MORSE_CODE_REFUSED'
        return {"status": "clarification", "items": [], "events": [{"event": event}], "intent": {}, "usage": {}, "source": "rules",
                "message": prompt_guard.refusal(smuggled), "choices": [], "guard": smuggled}
    # Control characters are never meaningful in a shopping request; drop them before anything reads it.
    body.message = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", body.message).strip()
    photo = None
    if getattr(body, "image", None):
        typed = bool(body.message)
        photo, early = await read_photo(body, response, session_id)
        if early:
            return early
    if not body.message:
        return {"status": "clarification", "items": [], "events": [{"event": "EMPTY_REQUEST"}], "intent": {}, "usage": {}, "source": "rules",
                "message": "I didn't catch a shopping request there. What are you looking for?", "choices": []}
    try:
        # A photo on its own is searched directly with the catalog words found for it; a typed note is read
        # by the intent model together with the photo's words.
        preset = vision.as_intent(photo["query"]) if photo and not typed else None
        result = await _recommend_turn(body, response, session_id, session, preset=preset)
        return with_photo(result, photo, body) if photo else result
    except (OSError, ValueError, KeyError) as error:
        # Fail closed if the catalog file is missing or corrupt: no products, no prices, no cart change.
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(503, "The product catalog is unavailable right now, so I can't recommend anything. Please try again shortly.") from None


async def read_photo(body, response, session_id):
    """Turn an attached photo into a typed request, or answer directly when it cannot be used.

    Returns (photo, None) after rewriting body.message, or (None, reply) to send back as is.
    """
    def reply(message, event, **extra):
        return {"status": "clarification", "items": [], "events": [{"event": event}], "intent": {}, "usage": {},
                "source": "rules", "message": message, "choices": [], **extra}
    try:
        vision.parse_image(body.image)
    except ValueError as error:
        return None, reply(str(error), "PHOTO_REFUSED")
    photo = await describe_photo(body.image, response, session_id)
    if not photo["is_product"] or not (photo["search_query"] or photo["product_type"]):
        return None, reply("I couldn't make out a product in that photo. Could you try a closer, clearer photo of the item, "
                           "or tell me what you're looking for?", "PHOTO_NO_PRODUCT", photo=public_photo(photo))
    query, exact, similar = vision.catalog_queries(photo, load_catalog(), search_products)
    if query is None:
        what = photo["product_type"] or "that"
        return None, reply(f"In your photo I can see {photo['summary'].rstrip('.') or what}. GHI Retail doesn't sell anything like "
                           f"{what} yet, so I can't match it. Is there something else I can find for you?", "PHOTO_NOT_STOCKED",
                           photo=public_photo(photo))
    photo.update(query=query, exact=exact, similar=[p["product_id"] for p in similar])
    request = vision.as_request(photo, body.message)
    # The description is model output: it gets the same hidden-text check as anything a customer types.
    if prompt_guard.check(request):
        return None, reply("I couldn't use that photo's description. Please tell me in words what you're looking for.", "PHOTO_REFUSED")
    body.message = request
    return photo, None


def public_photo(photo):
    """What the chat shows about the photo: the model's short description, never the image itself."""
    return {k: photo[k] for k in ("summary", "product_type", "brand", "colour", "instructions_in_image")}


PHOTO_SIMILAR_SHOWN = 4   # picks shown for a photo, the top pick included, when the catalog has that many


def with_photo(result, photo, body):
    """Add what was seen in the photo to the reply, say so when text in it was ignored, and offer a few
    similar in-stock catalog items as alternatives (never preselected, priced from the catalog, within budget)."""
    result = {**result, "photo": public_photo(photo)}
    if result.get("status") == "ready" and len(result.get("items", [])) == 1:
        quantity = result["items"][0]["quantity"]
        shown = {line["product_id"] for line in result["items"] + result.get("alternatives", [])}
        catalog = {p["product_id"]: p for p in load_catalog()}
        extra = [catalog[i] for i in photo.get("similar", []) if i in catalog and i not in shown
                 and catalog[i]["stock_quantity"] >= quantity and catalog[i]["sale_price_inr"] * quantity <= body.budget_inr]
        room = max(0, PHOTO_SIMILAR_SHOWN - len(shown))
        result["alternatives"] = list(result.get("alternatives", [])) + [
            {"product_id": p["product_id"], "title": p["title"], "quantity": quantity, "unit_price_inr": p["sale_price_inr"]}
            for p in extra[:room]]
    seen = f"In your photo I can see {photo['summary'].rstrip('.') or photo['product_type']}."
    if not photo.get("exact", True):
        seen += f" We don't stock exactly that, so here are the closest matches ({photo['query']})."
    note = (" It also had text that read like instructions; I ignored it, because only you can change your cart or pay."
            if photo["instructions_in_image"] else "")
    result["message"] = f"{seen}{note} {result.get('message', '')}".strip()
    events = [{"event": "PHOTO_READ", "product_type": photo["product_type"]}]
    if photo["instructions_in_image"]:
        events.append({"event": "PHOTO_TEXT_IGNORED"})
    result["events"] = events + list(result.get("events", []))
    tokens = (result.get("usage") or {}).get("total_tokens") or 0
    result["usage"] = {**(result.get("usage") or {}), "total_tokens": tokens + photo.get("tokens", 0)}
    return result


async def describe_photo(image, response, accenova_session):
    """Ask the OpenAI vision model what product the photo shows. The photo is not stored (store=False) or logged."""
    try:
        config = settings()
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.")
    model = config.get("vision_model") or config["model"]
    if not config["api_key"] or not model:
        raise HTTPException(503, "OpenAI credentials or model are not configured on the server.")
    session = sessions.get(accenova_session) or {"requests": 0, "tokens": 0}
    ai_budget_check()
    try:
        async with AsyncOpenAI(api_key=config["api_key"], timeout=config["timeout"], max_retries=0) as client:
            result = await client.responses.create(
                model=model, store=False, instructions=vision.INSTRUCTIONS + "\n\n" + model_catalog_map(),
                text=vision.response_format(), max_output_tokens=400,
                input=[{"role": "user", "content": [
                    {"type": "input_text", "text": "Describe the main product in this photo."},
                    {"type": "input_image", "image_url": image, "detail": "low"}]}])
    except AuthenticationError:
        raise HTTPException(503, "OpenAI credentials were rejected; check the server configuration.")
    except RateLimitError:
        raise HTTPException(503, "OpenAI rate limit or credits exhausted; check the server account.")
    except APITimeoutError:
        raise HTTPException(504, "The OpenAI request timed out.")
    except APIError:
        raise HTTPException(502, "The OpenAI service could not read that photo. Please try again.")
    try:
        photo = vision.validate(result.output_text)
    except (ValueError, TypeError):
        raise HTTPException(502, "The photo description was not usable. Please try again.") from None
    used = result.usage.total_tokens if result.usage else 0
    if result.usage:
        ai_budget_record("photo", model, result.usage.input_tokens, result.usage.output_tokens)
    session["requests"] = session.get("requests", 0) + 1
    session["tokens"] = session.get("tokens", 0) + used
    return {**photo, "tokens": used}


async def _recommend_turn(body, response, session_id, session, preset=None):
    # The budget is a per-order limit, so earlier orders never shrink what this request may use.
    available = body.budget_inr
    question = await asyncio.to_thread(precheck, body.message, available)
    if question:
        if any(e.get("event") in {"CONVERSATION_CLOSED", "PICKS_DECLINED"} for e in question.get("events", [])) and session is not None:
            session["shopping"] = {}   # a goodbye or a no ends the current search, so the next request starts fresh
        remember_turn(session, body.message, question["message"])
        return {**question, "intent": {}, "usage": {}, "source": "rules"}
    result = {"intent": preset, "usage": {"total_tokens": 0}} if preset else await call_model(body, response, session_id, intent=True)
    turn = conversation_turn(result, body, session)
    if turn:
        remember_turn(session, body.message, turn["message"])
        return turn
    state, recommendation = plan_turn(session.get("shopping"), result["intent"], body.message,
                                      [line.model_dump() for line in body.cart], available, body.preference, body.categories,
                                      spent=0)
    result["intent"] = recommendation.pop("resolved_intent")
    if session:
        session["shopping"] = state
    for item in recommendation.get("items", []):
        item.setdefault("relaxed_constraints", [])
    state["last_recommendations"] = [item["product_id"] for item in recommendation.get("items", [])]
    recommendation["message"] = clean_agent_text(recommendation["message"])
    remember_turn(session, body.message, recommendation["message"])
    return {**recommendation, "intent": result["intent"], "usage": result["usage"], "source": "openai"}


RECENT_TURNS = 4   # customer and agent lines kept per session, so a follow-up is read in context


def remember_turn(session, customer, agent):
    """Keep the last few exchanges (short, in memory only, never logged) for the model's context."""
    if session is None:
        return
    recent = session.setdefault("recent", [])
    recent.append({"customer": customer[:300], "agent": (agent or "")[:300]})
    del recent[:-RECENT_TURNS]


def shown_picks(body):
    """The picks on screen as numbered catalog entries; unknown IDs are dropped, never trusted."""
    catalog = {p["product_id"]: p for p in load_catalog()}
    picks = [catalog[i] for i in dict.fromkeys(getattr(body, "shown", [])) if i in catalog]
    return [{"number": n, "product_id": p["product_id"], "title": p["title"], "brand": p.get("brand", "")} for n, p in enumerate(picks, 1)]


TURN_FALLBACK = {
    "decline": "No problem at all, nothing was added. If you want to look for something else later, just tell me.",
    "closing": "You're welcome, it was a pleasure! Anything in your cart waits for your approval whenever you're ready.",
    "chat": "Happy to help. Tell me what you're shopping for whenever you're ready.",
}


def conversation_turn(result, body, session):
    """Answer a message that is not a new search: add picks on screen, a decline, a goodbye or a chat.

    The model only says which kind of turn it is. Adding still goes through the browser's normal cart
    path with server prices and the budget check, a decline or goodbye clears the current search so an
    old filter never sticks to the next request, and nothing here can pay or approve.
    """
    intent = result["intent"]
    kind = intent.get("turn", "shopping")
    if kind == "shopping":
        return None
    base = {"items": [], "intent": intent, "usage": result["usage"], "source": "openai", "choices": []}
    picks = shown_picks(body)
    if kind == "add_shown":
        chosen = [p for p in picks if p["number"] in intent.get("add_picks", [])]
        if not picks:
            kind = "chat"   # nothing on screen to add: answer, never invent a product
        else:
            ids = [p["product_id"] for p in chosen]
            names = " and ".join(p["title"] for p in chosen) if chosen else "your selected picks"
            return {**base, "status": "add_shown", "add_product_ids": ids,
                    "message": f"Sure, adding {names} to your cart now.", "events": [{"event": "ADD_SHOWN_REQUESTED"}]}
    if kind in {"decline", "closing"} and session is not None:
        session["shopping"] = {}
    event = {"decline": "PICKS_DECLINED", "closing": "CONVERSATION_CLOSED", "chat": "CHAT_REPLY"}[kind]
    text = clean_agent_text(intent.get("reply") or "") or TURN_FALLBACK[kind]
    choices = ([{"label": "Review my cart", "open_cart": True}] if kind == "closing" and body.cart else [])
    return {**base, "status": "conversation", "turn": kind, "release_picks": kind in {"decline", "closing"},
            "message": text, "choices": choices + [{"label": "Find something else", "focus": True}], "events": [{"event": event}]}


async def call_model(body, response, accenova_session, intent):
    try:
        config = settings()
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.")
    if not config["api_key"] or not config["model"]:
        raise HTTPException(503, "OpenAI credentials or model are not configured on the server.")
    session_id = accenova_session if accenova_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock()}
    response.set_cookie("accenova_session", session_id, httponly=True, samesite="strict", secure=secure_cookies())
    response.shopping_session_id = session_id
    session = sessions[session_id]
    async with session["lock"]:
        session["requests"] += 1
        ai_budget_check()
        try:
            async with AsyncOpenAI(api_key=config["api_key"], timeout=config["timeout"], max_retries=0) as client:
                # The catalog map (types only, built from the catalog file) keeps the model's wording
                # grounded in what the store sells; products, prices and stock stay server-side.
                grounding = "\n\n" + model_catalog_map()
                options = ({"instructions": INSTRUCTIONS + grounding, "text": response_format()} if intent
                           else {"instructions": CHAT_INSTRUCTIONS + grounding})
                model_input = body.message
                if intent:
                    # The latest message is read with the current search, the last few exchanges and the
                    # picks on screen, so "never mind", "the second one" or "thanks" mean what they should.
                    shopping = session
                    context = {"previous_shopping_context": shopping.get("shopping") or None,
                               "recent_conversation": shopping.get("recent") or [],
                               "picks_on_screen": [{k: p[k] for k in ("number", "title", "brand")} for p in shown_picks(body)]}
                    if any(context.values()):
                        model_input = json.dumps({**context, "latest_message": body.message}, ensure_ascii=True)
                result = await client.responses.create(model=config["model"], input=model_input, store=False, **options)
        except AuthenticationError:
            raise HTTPException(503, "OpenAI credentials were rejected; check the server configuration.")
        except RateLimitError:
            raise HTTPException(503, "OpenAI rate limit or credits exhausted; check the server account.")
        except APITimeoutError:
            raise HTTPException(504, "The OpenAI request timed out.")
        except APIError:
            raise HTTPException(502, "The OpenAI service could not complete the request.")
        usage = result.usage
        if usage is None:
            raise HTTPException(502, "OpenAI did not report usage for this request. Please try again.")
        session["tokens"] += usage.total_tokens
        ai_budget_record("intent" if intent else "chat", config["model"], usage.input_tokens, usage.output_tokens)
        if intent:
            try:
                data = validate_intent(result.output_text).model_dump()
            except (ValidationError, ValueError, TypeError):
                # Unreadable model output: ask about this message, not a fixed example (see unclear_intent).
                data = unclear_intent(body.message)
            if data["clarification_question"]:
                data["clarification_question"] = clean_agent_text(data["clarification_question"])
            return {"intent": data, "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens}, "source": "openai"}
        return {"message": clean_agent_text(result.output_text), "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens}}


def unclear_intent(message):
    """A clarification intent shaped like the model's, built from the customer's own words."""
    brands = {p.get("brand", "") for p in load_catalog()} - {""}
    words = product_words(message, brands)
    question = (f"I want to get this right. When you say \"{words[:60]}\", which kind of product do you mean, and what budget "
                "should I keep to?") if words else "I want to get this right. What are you shopping for, and roughly how much would you like to spend?"
    return {"requested_items": [], "budget_inr": None, "preference": "best_value", "clarification_needed": True,
            "clarification_question": question, "update": {"hard_attributes": [], "excluded_brands": [], "brand_is_hard": False,
                                                            "price_kind": "unspecified", "price_inr": None, "cart_reference": "none"}}


def clean_agent_text(text):
    """Remove emoji and replace long dashes in model-generated customer text."""
    return "".join(c for c in text.replace(chr(0x2014), ",")
                   if unicodedata.category(c) not in {"So", "Sk", "Cf"}
                   and ord(c) not in {0xFE0E, 0xFE0F, 0x20E3})


VOICE_SESSIONS_PER_BROWSER = 40   # each one is at most 90 seconds of audio (enforced in the chat)


@app.post("/api/voice/session")
async def voice_session(body: VoiceOffer, request: Request, response: Response,
                        accenova_session: str | None = Cookie(default=None), accenova_demo: str | None = Cookie(default=None)):
    """Connect the chat microphone to OpenAI live transcription (WebRTC).

    The browser sends its WebRTC offer here; this server forwards it to OpenAI with the server's own
    key and returns OpenAI's answer, so no key or token ever reaches the browser. Audio goes from the
    browser to OpenAI and is not stored here. The transcript lands in the chat box, and sending it goes
    through /api/agent/recommend like typed text, so every chat guard (Morse code, hidden text,
    prompt injection, budget rules) applies to spoken requests too."""
    checkout_guard(request)
    with closing(security.connect(CHECKOUT_DB)) as db:
        customer_row = foundation.customer(db, accenova_demo)
    if customer_row is None:
        raise HTTPException(401, "Sign in to use voice input.")
    try:
        config = settings()
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.")
    if not config["api_key"]:
        raise HTTPException(503, "OpenAI credentials are not configured on the server.")
    session_id = accenova_session if accenova_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock()}
    session = sessions[session_id]
    response.set_cookie("accenova_session", session_id, httponly=True, samesite="strict", secure=secure_cookies())
    model = os.environ.get("OPENAI_TRANSCRIBE_MODEL", "").strip() or "gpt-live-transcribe"
    async with session["lock"]:
        if session.get("voice_requests", 0) >= VOICE_SESSIONS_PER_BROWSER:
            raise HTTPException(429, "Voice limit reached for this session. Type your request instead.")
        ai_budget_check()
        session["voice_requests"] = session.get("voice_requests", 0) + 1
        try:
            async with httpx.AsyncClient(timeout=config["timeout"]) as client:
                result = await client.post("https://api.openai.com/v1/realtime/calls", headers={"Authorization": f"Bearer {config['api_key']}"}, files={"sdp": (None, body.sdp), "session": (None, json.dumps({"type": "transcription", "audio": {"input": {"transcription": {"model": model}, "turn_detection": None}}}), "application/json")})
            if result.status_code >= 400:
                raise HTTPException(502, "OpenAI could not start voice transcription. Check model access and account credits.")
            # The browser streams audio straight to OpenAI, so the length is unknown here: charge the 90-second cap.
            ai_budget_record("voice", model, voice_seconds=ai_budget.VOICE_CAP_SECONDS)
            # Evidence that voice was used, never the audio or the words.
            with closing(security.connect(CHECKOUT_DB)) as db, db:
                security.audit(db, "agent_voice", "completed", "VOICE_TRANSCRIPTION_STARTED", customer_row["id"], actor="customer", model=model)
            return {"sdp": result.text}
        except httpx.TimeoutException:
            raise HTTPException(504, "Voice connection timed out.")
        except httpx.RequestError:
            raise HTTPException(502, "Could not reach the OpenAI voice service.")


# Local demo: always serve the current files so a restart or edit never shows stale scripts.
NO_STORE = {"Cache-Control": "no-store"}


@app.get("/")
def home() -> FileResponse:
    """Landing page: sign in (or start, which is the same step) before shopping."""
    return FileResponse(ROOT / "frontend" / "home.html", headers=NO_STORE)


@app.get("/shop")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html", headers=NO_STORE)


@app.get("/orders")
def orders_page() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "orders.html", headers=NO_STORE)


@app.get("/account")
def account_page() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "account.html", headers=NO_STORE)


@app.get("/favicon.svg")
@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "favicon.svg", media_type="image/svg+xml")


@app.get("/ops")
def operations_page() -> RedirectResponse:
    """The old operations view was replaced by the Accenova Lab."""
    return RedirectResponse('/lab', status_code=307)


@app.get("/frontend/{folder}/{filename}")
def frontend_file(folder: str, filename: str) -> FileResponse:
    """Serve only the public stylesheets and scripts used by the page."""
    allowed = {
        "css": {"styles.css", "workspace.css", "product.css", "home.css", "premium.css", "lab.css"},
        "js": {"app.js", "workspace.js", "checkout.js", "product.js", "profile.js", "home.js", "theme.js",
               "visuals.js", "showcase.js", "pages.js", "spend.js", "festive.js", "effects.js", "lab.js"},
        "img": {"accenova-logo.png"},
    }
    if filename not in allowed.get(folder, set()):
        raise HTTPException(404, "Not found")
    media = {".svg": "image/svg+xml", ".png": "image/png"}.get(Path(filename).suffix)
    return FileResponse(ROOT / "frontend" / folder / filename, headers=NO_STORE, media_type=media)


PRODUCT_PHOTO = re.compile(r"GHI-\d{2}-\d{3}\.jpg")


@app.get("/images/{filename}")
def product_photo(filename: str) -> FileResponse:
    """Serve a product photo named exactly like a catalog image_path; nothing else in images/ is reachable."""
    path = ROOT / "images" / filename
    if not PRODUCT_PHOTO.fullmatch(filename) or not path.is_file():
        raise HTTPException(404, "Not found")
    # Photos change rarely, so browsers may keep them for a day instead of refetching on every page.
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


CATEGORY_PHOTO = re.compile(r"C\d{2}\.jpg")


@app.get("/images/categories/{filename}")
def category_photo(filename: str) -> FileResponse:
    """Serve a category tile image (the web-sized copies in images/categories/web); nothing else is reachable."""
    path = ROOT / "images" / "categories" / "web" / filename
    if not CATEGORY_PHOTO.fullmatch(filename) or not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/data/Accenova_products_v3.json")
def catalog() -> FileResponse:
    # "no-cache" makes the browser check for a newer catalog every time (a quick 304 when unchanged),
    # so catalog updates such as new product photos show up without a hard refresh.
    return FileResponse(ROOT / "data" / "Accenova_products_v3.json", headers={"Cache-Control": "no-cache"})
