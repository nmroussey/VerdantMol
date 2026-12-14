"""The prompt every AI provider gets, and the checks on what comes back.

The prompt is kept short: the tool list (with what each one needs), one line
about the loaded system, and the question. The reply must be JSON; anything
that names a tool outside the list, or one that doesn't fit the system, is
dropped before the browser sees it.
"""

import json
import re

from verdantmol_api.assistant.guide import BY_ID, GUIDE, SystemFacts, describe, missing

MAX_QUESTION = 600
MAX_SUGGESTIONS = 4
MAX_ANSWER = 700
MAX_WHY = 300

SYSTEM = """You help people use VerdantMol, a desktop app for setting up and analysing molecular \
dynamics simulations. Recommend which of its tools to use for the user's goal.
Rules:
- Only recommend tools from the list below, by their id. Never invent tools or features.
- Never recommend a tool marked "not available".
- Recommend 1 to 4 tools, most useful first, each with one short sentence on why.
- If the question is not about analysing or running simulations with these tools, say so in one \
sentence and recommend nothing.
- In "answer" and "why", call tools by their name (e.g. "Contact Map"), never by their id.
- Keep the answer under 80 words. Plain text, no markdown.
Reply with JSON only: {"answer": "...", "suggestions": [{"tool": "<id>", "why": "..."}]}

Tools (id: name - purpose):
"""


def tool_lines(facts: SystemFacts | None) -> str:
    """One line per tool for the prompt ('id: label - purpose'), marking unavailable ones."""
    lines = []
    for g in GUIDE:
        reason = missing(g, facts)
        tail = f" [not available: {reason}]" if reason else ""
        lines.append(f"{g.id}: {g.label} - {g.purpose}{tail}")
    return "\n".join(lines)


def build(question: str, facts: SystemFacts | None) -> tuple[str, str]:
    """(system prompt, user message) for one question."""
    return SYSTEM + tool_lines(facts), f"{describe(facts)}\nQuestion: {question.strip()}"


def usable_ids(facts: SystemFacts | None) -> list[str]:
    """Ids of the tools that can run on this system."""
    return [g.id for g in GUIDE if not missing(g, facts)]


def schema(facts: SystemFacts | None) -> dict:
    """JSON schema of a valid reply. Local models are held to it while they
    write (grammar-constrained decoding), so they can only name usable tools."""
    return {
        "type": "object",
        "properties": {
            "answer": {"type": "string"},
            "suggestions": {
                "type": "array",
                "maxItems": MAX_SUGGESTIONS,
                "items": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "enum": usable_ids(facts)},
                        "why": {"type": "string"},
                    },
                    "required": ["tool", "why"],
                },
            },
        },
        "required": ["answer", "suggestions"],
    }


class BadReply(ValueError):
    """The model's reply could not be read as the expected JSON."""


def _first_json_object(text: str) -> dict:
    # Hosted models sometimes wrap JSON in a ```json fence or add a sentence.
    """The first JSON object in a model's reply; BadReply if there is none."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start = text.find("{")
    if start < 0:
        raise BadReply("The assistant's reply had no JSON in it.")
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as e:
        raise BadReply("The assistant's reply was cut off or not valid JSON.") from e
    if not isinstance(obj, dict):
        raise BadReply("The assistant's reply was not a JSON object.")
    return obj


def _names_not_ids(text: str) -> str:
    """Small models sometimes write "the rdf tool": put the tool's name there."""
    return re.sub(
        r"\b([a-z_]+) tool\b",
        lambda m: f"{BY_ID[m.group(1)].label} tool" if m.group(1) in BY_ID else m.group(0),
        text,
    )


def clean(text: str, facts: SystemFacts | None) -> dict:
    """Parse a reply and keep only what can be trusted: known, usable tool ids,
    no duplicates, at most MAX_SUGGESTIONS, texts trimmed.

    Returns:
        dict: {"answer": str, "suggestions": [{"tool", "why"}], "dropped": [str]}
        where "dropped" lists ids the model named that were removed.
    """
    obj = _first_json_object(text)
    answer = _names_not_ids(str(obj.get("answer") or "").strip())[:MAX_ANSWER]
    raw = obj.get("suggestions") or []
    if not isinstance(raw, list):
        raw = []
    usable = set(usable_ids(facts))
    kept: list[dict] = []
    dropped: list[str] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        tool = str(item.get("tool") or "").strip()
        if tool not in BY_ID or tool not in usable:
            dropped.append(tool[:40])
            continue
        if any(k["tool"] == tool for k in kept) or len(kept) >= MAX_SUGGESTIONS:
            continue
        kept.append({"tool": tool, "why": _names_not_ids(str(item.get("why") or "").strip())[:MAX_WHY]})
    return {"answer": answer, "suggestions": kept, "dropped": dropped}
