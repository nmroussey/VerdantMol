""" "How can I help?" assistant: suggests which tools fit the user's goal.

GET  /api/assistant/settings     -> provider choice, masked keys, local model status
POST /api/assistant/settings     -> change provider / keys / addresses
POST /api/assistant/preview      -> the exact text an AI provider would receive
POST /api/assistant/cancel       -> stop a running model download
POST /api/assistant/delete_model -> remove the downloaded local model
POST /api/tasks/assistant_ask       starts one answer (background task)
POST /api/tasks/assistant_download  downloads the local model (reports progress)

The assistant only suggests; it never starts a tool itself.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from verdantmol_api.assistant import local_model, providers
from verdantmol_api.assistant.guide import SystemFacts
from verdantmol_api.background import POOL

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
POOL.add_tool("assistant_ask", providers.ask)
POOL.add_tool("assistant_download", local_model.download, reports_progress=True)


@router.get("/settings")
def get_settings() -> dict:
    """Current provider, masked API keys and the local model's status."""
    return providers.public_settings()


@router.post("/settings")
def set_settings(update: providers.SettingsUpdate) -> dict:
    """Save a settings change; a bad value comes back as a 400 with the reason."""
    try:
        providers.save_settings(update)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return providers.public_settings()


class PreviewBody(BaseModel):
    """The question and system facts the user is about to send."""

    question: str = ""
    facts: SystemFacts | None = None


@router.post("/preview")
def preview(body: PreviewBody) -> dict:
    """Show the exact text a provider would receive (question capped at 600 characters)."""
    return providers.what_is_sent(body.facts, body.question[:600])


@router.post("/cancel")
def cancel() -> dict:
    """Stop a local model download that is in progress."""
    local_model.cancel_download()
    return {"ok": True}


@router.post("/delete_model")
def delete_model() -> dict:
    """Remove the downloaded local model and return the updated settings."""
    local_model.delete_model()
    return providers.public_settings()
