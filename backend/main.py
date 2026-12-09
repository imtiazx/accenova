"""Local-only API and explicit static storefront routes."""
import asyncio
import secrets
from pathlib import Path

from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from openai import AsyncOpenAI, APIError, APITimeoutError, AuthenticationError, RateLimitError
from pydantic import BaseModel, Field

from backend.config import settings

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI()
sessions: dict[str, dict] = {}


class ChatRequest(BaseModel):
    """One short, independent connectivity-test message."""
    message: str = Field(min_length=1, max_length=2000)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": "local connectivity preview"}


@app.post("/api/chat")
async def chat(body: ChatRequest, response: Response, accenove_session: str | None = Cookie(default=None)) -> dict:
    """Send one bounded message; sessions hold only usage and request counts."""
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
    session = sessions[session_id]
    async with session["lock"]:
        # Reserve for the UTF-8 input, protocol overhead and maximum output.
        reserve = len(body.message.encode("utf-8")) + 256 + config["max_output_tokens"]
        if session["requests"] >= config["requests_per_session"] or session["tokens"] + reserve > config["tokens_per_session"]:
            raise HTTPException(429, "This session has reached its request or token limit.")
        session["requests"] += 1
        try:
            async with AsyncOpenAI(api_key=config["api_key"], timeout=config["timeout"], max_retries=0) as client:
                result = await client.responses.create(model=config["model"], input=body.message, max_output_tokens=config["max_output_tokens"], store=False)
        except AuthenticationError:
            raise HTTPException(503, "OpenAI credentials were rejected; check the server configuration.")
        except RateLimitError:
            raise HTTPException(503, "OpenAI rate limit or credits exhausted; check the server account.")
        except APITimeoutError:
            session["tokens"] = config["tokens_per_session"]
            raise HTTPException(504, "The OpenAI request timed out.")
        except APIError:
            session["tokens"] = config["tokens_per_session"]
            raise HTTPException(502, "The OpenAI service could not complete the request.")
        usage = result.usage
        if usage is None:
            session["tokens"] = config["tokens_per_session"]
            raise HTTPException(502, "Usage information was unavailable; this session is closed to further requests.")
        session["tokens"] += usage.total_tokens
        return {"message": result.output_text, "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "total_tokens": usage.total_tokens}}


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
