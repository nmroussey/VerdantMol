"""Who answers the question, and the settings that choose it.

Providers:
- "rules": keyword rules, no AI. Always available; nothing leaves the machine.
- "local": the downloaded Gemma model on this computer; nothing leaves the machine.
- "openai_compatible": any server that speaks the OpenAI chat API, e.g. Ollama
  or Docker Model Runner. Local when its address is on this computer.
- "anthropic": Claude, with the user's own API key. The question leaves the machine.
- "gemini": Google Gemini, with the user's own (free) API key. The question
  leaves the machine, and Google may use free-tier prompts to improve its products.

Settings (including API keys) are saved in the user's own config folder with
owner-only permissions, never in the repository, and keys are never logged or
sent back to the browser in full.
"""

import os
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from verdantmol_api.assistant import local_model, prompt, rules
from verdantmol_api.assistant.guide import BY_ID, PLACES, SystemFacts

CONFIG_FILE = Path(
    os.environ.get("VERDANTMOL_CONFIG", str(Path.home() / ".config" / "verdantmol" / "assistant.json"))
).expanduser()

PROVIDERS = ("rules", "local", "openai_compatible", "anthropic", "gemini")
HOSTED_TIMEOUT_S = 60.0


class Settings(BaseModel):
    """Saved assistant settings: the chosen provider and each provider's key and model."""

    provider: str = "rules"
    anthropic_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    gemini_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    openai_url: str = "http://localhost:11434/v1"
    openai_model: str = ""
    openai_key: str = ""


class SettingsUpdate(BaseModel):
    """What the browser may change. A key left as None keeps the saved one;
    an empty string removes it."""

    provider: str | None = None
    anthropic_key: str | None = Field(None, max_length=400)
    anthropic_model: str | None = Field(None, max_length=100)
    gemini_key: str | None = Field(None, max_length=400)
    gemini_model: str | None = Field(None, max_length=100)
    openai_url: str | None = Field(None, max_length=300)
    openai_model: str | None = Field(None, max_length=200)
    openai_key: str | None = Field(None, max_length=400)


def load_settings() -> Settings:
    """Saved settings, or the defaults when the file is missing or unreadable."""
    try:
        return Settings.model_validate_json(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return Settings()


def save_settings(update: SettingsUpdate) -> Settings:
    """Apply the fields that were sent, check them and write the settings file.

    Raises ValueError for an unknown provider or a malformed server address.
    """
    if update.provider is not None and update.provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{update.provider}'.")
    if update.openai_url:
        u = urlparse(update.openai_url.strip())
        if u.scheme not in ("http", "https") or not u.netloc:
            raise ValueError("The server address must start with http:// or https://.")
    current = load_settings().model_dump()
    for k, v in update.model_dump().items():
        if v is not None:
            current[k] = v.strip()
    settings = Settings(**current)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Create the file owner-only before writing, so a key is never world-readable.
    fd = os.open(CONFIG_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(settings.model_dump_json(indent=2))
    os.chmod(CONFIG_FILE, 0o600)
    return settings


def _key(saved: str, env: str) -> str:
    """The saved API key, else the one in the environment variable `env`."""
    return saved or os.environ.get(env, "")


def _masked(key: str) -> str | None:
    """Key shown as its last four characters ('set' when too short to show safely)."""
    return f"…{key[-4:]}" if len(key) >= 8 else ("set" if key else None)


def is_local_address(url: str) -> bool:
    """Whether a URL points at this machine."""
    host = (urlparse(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def leaves_machine(provider: str, s: Settings) -> bool:
    """Whether asking this provider sends the question off this computer."""
    if provider in ("rules", "local"):
        return False
    if provider == "openai_compatible":
        return not is_local_address(s.openai_url)
    return True


def public_settings() -> dict:
    """Settings for the browser: keys masked, plus what each provider needs."""
    s = load_settings()
    anthropic_key = _key(s.anthropic_key, "ANTHROPIC_API_KEY")
    gemini_key = _key(s.gemini_key, "GEMINI_API_KEY")
    return {
        "provider": s.provider,
        "anthropic": {"key": _masked(anthropic_key), "model": s.anthropic_model},
        "gemini": {"key": _masked(gemini_key), "model": s.gemini_model},
        "openai_compatible": {
            "url": s.openai_url,
            "model": s.openai_model,
            "key": _masked(s.openai_key),
            "local": is_local_address(s.openai_url),
        },
        "local": local_model.status(),
        "leaves_machine": {p: leaves_machine(p, s) for p in PROVIDERS},
        "config_file": str(CONFIG_FILE),
    }


# ── Hosted and OpenAI-compatible providers ──────────────────────────────


def _post(url: str, headers: dict, body: dict) -> dict:
    """POST JSON to a hosted provider and return its reply.

    Network failures, refused keys and rate limits become short
    messages the user can act on.
    """
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=HOSTED_TIMEOUT_S)
    except httpx.TimeoutException as e:
        raise TimeoutError(f"No answer within {HOSTED_TIMEOUT_S:.0f} s.") from e
    except httpx.HTTPError as e:
        raise RuntimeError(f"Could not reach {urlparse(url).netloc}: {type(e).__name__}.") from e
    if r.status_code in (401, 403):
        raise RuntimeError("The API key was refused. Check it in the assistant's settings.")
    if r.status_code == 429:
        raise RuntimeError("The provider says you've hit a rate or usage limit. Try again later.")
    if r.status_code >= 400:
        raise RuntimeError(f"The provider answered {r.status_code}.")
    return r.json()


def _anthropic(system: str, user: str, s: Settings) -> str:
    """Ask Claude through the Anthropic Messages API and return the reply text."""
    key = _key(s.anthropic_key, "ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("Add an Anthropic API key in the assistant's settings first.")
    data = _post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        {
            "model": s.anthropic_model,
            "max_tokens": 600,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
    )
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


def _gemini(system: str, user: str, s: Settings) -> str:
    """Ask Gemini through the generateContent API (JSON reply mode) and return the text."""
    key = _key(s.gemini_key, "GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Add a Gemini API key in the assistant's settings first.")
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent",
        {"x-goog-api-key": key, "content-type": "application/json"},
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        },
    )
    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts)


def _openai_compatible(system: str, user: str, s: Settings) -> str:
    """Ask an OpenAI-compatible server (Ollama, LM Studio and the like) and return the text."""
    if not s.openai_model:
        raise RuntimeError("Enter the model name your server uses (e.g. gemma4:e2b) in the settings first.")
    headers = {"content-type": "application/json"}
    if s.openai_key:
        headers["authorization"] = f"Bearer {s.openai_key}"
    data = _post(
        s.openai_url.rstrip("/") + "/chat/completions",
        headers,
        {
            "model": s.openai_model,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        },
    )
    return (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""


# ── One question ────────────────────────────────────────────────────────


class AskBody(BaseModel):
    """One question to the assistant, with the facts about the loaded system."""

    question: str = Field(..., min_length=1, max_length=prompt.MAX_QUESTION)
    facts: SystemFacts | None = None
    # Which provider to use for this question; defaults to the saved one.
    provider: str | None = None


PROVIDER_LABEL = {
    "rules": "Built-in rules (no AI)",
    "local": local_model.MODEL.name,
    "openai_compatible": "OpenAI-compatible server",
    "anthropic": "Claude (Anthropic API)",
    "gemini": "Gemini (Google API)",
}


def ask(params: dict) -> dict:
    """Background task "assistant_ask": answer one question.

    Returns:
        dict: answer, suggestions (each with tool, label, place, where, why,
        in_summary), provider, provider_label, left_machine, seconds, dropped.
    """
    body = AskBody.model_validate(params)
    s = load_settings()
    provider = body.provider or s.provider
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}'.")
    start = time.monotonic()
    if provider == "rules":
        out = rules.recommend(body.question, body.facts) | {"dropped": []}
    else:
        system, user = prompt.build(body.question, body.facts)
        if provider == "local":
            text = local_model.generate(system, user, prompt.schema(body.facts))
        elif provider == "anthropic":
            text = _anthropic(system, user, s)
        elif provider == "gemini":
            text = _gemini(system, user, s)
        else:
            text = _openai_compatible(system, user, s)
        out = prompt.clean(text, body.facts)

    from verdantmol_api.summary.catalog import ANALYSES

    in_summary = {a.id for a in ANALYSES}
    suggestions = [
        {
            **item,
            "label": BY_ID[item["tool"]].label,
            "place": BY_ID[item["tool"]].place,
            "where": PLACES[BY_ID[item["tool"]].place],
            "in_summary": item["tool"] in in_summary,
        }
        for item in out["suggestions"]
    ]
    return {
        "answer": out["answer"],
        "suggestions": suggestions,
        "dropped": out["dropped"],
        "provider": provider,
        "provider_label": PROVIDER_LABEL[provider],
        "left_machine": leaves_machine(provider, s),
        "seconds": round(time.monotonic() - start, 1),
    }


def what_is_sent(facts: SystemFacts | None, question: str = "") -> dict:
    """The exact text an AI provider receives, for the UI to show."""
    system, user = prompt.build(question or "<your question>", facts)
    return {"system": system, "user": user}
