"""Read bounded server configuration without exposing credentials."""
import os


def bounded_integer(name: str, default: int, minimum: int, maximum: int) -> int:
    """Return a configured integer, rejecting invalid or unsafe values."""
    value = int(os.environ.get(name, str(default)))
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def settings() -> dict:
    """Read settings at request time so local environment changes are explicit."""
    return {
        "api_key": os.environ.get("OPENAI_API_KEY", "").strip(),
        "model": os.environ.get("OPENAI_MODEL", "").strip(),
        # Optional: a separate vision-capable model for photo search; defaults to OPENAI_MODEL.
        "vision_model": os.environ.get("OPENAI_VISION_MODEL", "").strip(),
        "timeout": bounded_integer("AGENT_TIMEOUT_SECONDS", 30, 1, 60),
    }
