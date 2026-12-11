"""Local-only API and explicit static storefront routes."""
import asyncio
import secrets
import json
import httpx
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Cookie, FastAPI, HTTPException, Response, Request
from fastapi.responses import FileResponse
from openai import AsyncOpenAI, APIError, APITimeoutError, AuthenticationError, RateLimitError
from pydantic import BaseModel, Field
from pydantic import ValidationError

from backend.config import settings
from backend.agent.shopping_agent import INSTRUCTIONS, CHAT_INSTRUCTIONS, response_format, validate_intent
from backend.services.recommendation_service import recommend, recommend_bundle
from backend.services.shopping_session import update_session, recommend_session
from backend.services import checkout_foundation as foundation
import re
import unicodedata
from contextlib import closing

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI()
sessions: dict[str, dict] = {}
CHECKOUT_DB = ROOT / 'accenove-demo.sqlite3'


class ChatRequest(BaseModel):
    """One short, independent connectivity-test message."""
    message: str = Field(min_length=1, max_length=2000)


class CartLine(BaseModel):
    product_id: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1, le=10000, strict=True)


class RecommendationRequest(ChatRequest):
    budget_inr: int = Field(ge=1, le=25000, strict=True)
    preference: str = "best_value"
    categories: list[str] = Field(default_factory=list, max_length=10)
    cart: list[CartLine] = Field(default_factory=list, max_length=100)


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
    password: str = Field(min_length=12, max_length=128)
    create_account: bool = False


def checkout_guard(request: Request):
    """Allow only same-origin local demo requests with an explicit custom header."""
    if request.headers.get('x-accenove-demo') != '1':
        raise HTTPException(403, 'Local demo request required')
    if request.url.hostname not in {'localhost', '127.0.0.1'}:
        raise HTTPException(403, 'Local demo only')
    if not request.client or request.client.host not in {'127.0.0.1', '::1', 'testclient'}:
        raise HTTPException(403, 'Local demo only')
    origin = request.headers.get('origin')
    if origin and origin != str(request.base_url).rstrip('/'):
        raise HTTPException(403, 'Origin mismatch')


@app.post('/api/demo/session')
def demo_session(request: Request, response: Response, accenove_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        row = foundation.customer(db, accenove_demo)
        if not row:
            raise HTTPException(401, 'Reviewer sign-in required')
        try:
            cart = foundation.validate_cart(json.loads(row['cart_json']), row['budget_paise'], row['spent_paise'])
        except foundation.CartError:
            raise HTTPException(409, 'Stored cart requires review') from None
    return {'simulated': True, 'balance_paise': row['balance_paise'], 'budget_paise': row['budget_paise'],
            'spent_paise': row['spent_paise'], 'cart_version': row['cart_version'], 'cart': cart}


@app.post('/api/demo/sign-in')
def demo_sign_in(body: ReviewerRequest, request: Request, response: Response, accenove_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        if not foundation.reserve_reviewer_attempt(db):
            raise HTTPException(429, 'Too many attempts; try again later')
        try:
            token = foundation.reviewer_login(db, body.username, body.password, body.create_account)
        except (foundation.CartError, foundation.sqlite3.IntegrityError):
            raise HTTPException(401, 'Unable to sign in or create reviewer') from None
        if accenove_demo:
            with db:
                db.execute('DELETE FROM reviewer_sessions WHERE digest = ?', (foundation.session_digest(accenove_demo),))
    response.set_cookie('accenove_demo', token, httponly=True, samesite='strict', max_age=28800)
    return {'signed_in': True}


@app.post('/api/demo/sign-out')
def demo_sign_out(request: Request, response: Response, accenove_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        with db:
            if accenove_demo:
                db.execute('DELETE FROM reviewer_sessions WHERE digest = ?', (foundation.session_digest(accenove_demo),))
    response.delete_cookie('accenove_demo')
    return {'signed_out': True}


@app.put('/api/demo/cart')
def demo_cart(body: CanonicalCartRequest, request: Request, accenove_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        if not foundation.customer(db, accenove_demo):
            raise HTTPException(401, 'Demo session required')
        try:
            return foundation.replace_cart(db, accenove_demo, [line.model_dump() for line in body.items], body.version)
        except foundation.CartError as error:
            raise HTTPException(409, str(error)) from None


@app.put('/api/demo/budget')
def demo_budget(body: ConfirmBudgetRequest, request: Request, accenove_demo: str | None = Cookie(default=None)):
    checkout_guard(request)
    with closing(foundation.connect(CHECKOUT_DB)) as db:
        if not foundation.customer(db, accenove_demo):
            raise HTTPException(401, 'Demo session required')
        try:
            foundation.set_budget(db, accenove_demo, body.budget_paise)
        except foundation.CartError as error:
            raise HTTPException(409, str(error)) from None
        return {'budget_paise': body.budget_paise, 'cart_version': foundation.customer(db, accenove_demo)['cart_version']}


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
async def chat(body: ChatRequest, response: Response, accenove_session: str | None = Cookie(default=None)) -> dict:
    """Send one bounded message; sessions hold only usage and request counts."""
    return await call_model(body, response, accenove_session, intent=False)


@app.post("/api/agent/intent")
async def extract_intent(body: ChatRequest, response: Response, accenove_session: str | None = Cookie(default=None)) -> dict:
    """Extract intent only; does not search, recommend, or approve a cart."""
    return await call_model(body, response, accenove_session, intent=True)


@app.post("/api/agent/recommend")
async def recommend_route(body: RecommendationRequest, response: Response, accenove_session: str | None = Cookie(default=None)) -> dict:
    if body.preference not in {"best_value", "premium_quality", "highest_rated", "maximum_savings"}:
        raise HTTPException(422, "Unknown preference")
    session_id = accenove_session if accenove_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock(), "shopping_lock": asyncio.Lock()}
    session = sessions[session_id]
    lock = session.setdefault("shopping_lock", asyncio.Lock())
    async with lock:
        return await recommend_turn(body, response, session_id, session)


async def recommend_turn(body, response, session_id, session):
    """Keep model context and the resulting state update in the same session turn."""
    response.set_cookie("accenove_session", session_id, httponly=True, samesite="strict")
    result = await call_model(body, response, session_id, intent=True)
    state = update_session(session.get("shopping"), result["intent"], body.message, [line.model_dump() for line in body.cart])
    if session:
        session["shopping"] = state
    if len(result["intent"].get("requested_items", [])) > 1:
        recommendation = recommend_bundle(result["intent"], state, body.budget_inr, body.preference, body.categories)
    elif state.get("family"):
        recommendation = recommend_session(state, body.budget_inr, body.preference, body.categories)
    else:
        recommendation = recommend(result["intent"], body.budget_inr, body.preference, body.categories, _allow_alternative=False)
    for item in recommendation.get("items", []):
        item.setdefault("relaxed_constraints", [])
    state["last_recommendations"] = [item["product_id"] for item in recommendation.get("items", [])]
    recommendation["message"] = clean_agent_text(recommendation["message"])
    return {**recommendation, "intent": result["intent"], "usage": result["usage"], "source": "openai"}


async def call_model(body, response, accenove_session, intent):
    try:
        config = settings()
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.")
    if not config["api_key"] or not config["model"]:
        raise HTTPException(503, "OpenAI credentials or model are not configured on the server.")
    session_id = accenove_session if accenove_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock()}
    response.set_cookie("accenove_session", session_id, httponly=True, samesite="strict")
    response.shopping_session_id = session_id
    session = sessions[session_id]
    async with session["lock"]:
        session["requests"] += 1
        try:
            async with AsyncOpenAI(api_key=config["api_key"], timeout=config["timeout"], max_retries=0) as client:
                options = {"instructions": INSTRUCTIONS, "text": response_format()} if intent else {"instructions": CHAT_INSTRUCTIONS}
                model_input = body.message
                if intent and session.get("shopping"):
                    model_input = json.dumps({"previous_shopping_context": session["shopping"], "latest_message": body.message}, ensure_ascii=True)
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
        if intent:
            try:
                parsed = validate_intent(result.output_text)
            except (ValidationError, ValueError, TypeError):
                raise HTTPException(502, "OpenAI returned an invalid or incomplete shopping intent.")
            data = parsed.model_dump()
            if data["clarification_question"]:
                data["clarification_question"] = clean_agent_text(data["clarification_question"])
            return {"intent": data, "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens}, "source": "openai"}
        return {"message": clean_agent_text(result.output_text), "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens}}


def clean_agent_text(text):
    """Remove emoji and replace long dashes in model-generated customer text."""
    return "".join(c for c in text.replace(chr(0x2014), ",")
                   if unicodedata.category(c) not in {"So", "Sk", "Cf"}
                   and ord(c) not in {0xFE0E, 0xFE0F, 0x20E3})


@app.post("/api/voice/session")
async def voice_session(body: VoiceOffer, response: Response, accenove_session: str | None = Cookie(default=None)):
    """Create a bounded local transcription connection; the server key stays server-side."""
    try:
        config = settings()
    except ValueError:
        raise HTTPException(503, "Server configuration is invalid.")
    if not config["api_key"]:
        raise HTTPException(503, "OpenAI credentials are not configured on the server.")
    session_id = accenove_session if accenove_session in sessions else secrets.token_urlsafe(32)
    if session_id not in sessions:
        if len(sessions) >= 1000:
            raise HTTPException(503, "Local session capacity reached; restart the server.")
        sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock()}
    session = sessions[session_id]
    response.set_cookie("accenove_session", session_id, httponly=True, samesite="strict")
    async with session["lock"]:
        session["voice_requests"] = session.get("voice_requests", 0) + 1
        try:
            async with httpx.AsyncClient(timeout=config["timeout"]) as client:
                result = await client.post("https://api.openai.com/v1/realtime/calls", headers={"Authorization": f"Bearer {config['api_key']}"}, files={"sdp": (None, body.sdp), "session": (None, json.dumps({"type": "transcription", "audio": {"input": {"transcription": {"model": "gpt-live-transcribe"}, "turn_detection": None}}}), "application/json")})
            if result.status_code >= 400:
                raise HTTPException(502, "OpenAI could not start voice transcription. Check model access and account credits.")
            return {"sdp": result.text}
        except httpx.TimeoutException:
            raise HTTPException(504, "Voice connection timed out.")
        except httpx.RequestError:
            raise HTTPException(502, "Could not reach the OpenAI voice service.")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/frontend/{folder}/{filename}")
def frontend_file(folder: str, filename: str) -> FileResponse:
    """Serve only the four public stylesheets and scripts used by the page."""
    allowed = {
        "css": {"styles.css", "workspace.css"},
        "js": {"app.js", "workspace.js"},
    }
    if filename not in allowed.get(folder, set()):
        raise HTTPException(404, "Not found")
    return FileResponse(ROOT / "frontend" / folder / filename)


@app.get("/data/Accenove_products_v3.json")
def catalog() -> FileResponse:
    return FileResponse(ROOT / "data" / "Accenove_products_v3.json")
