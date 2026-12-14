""" "How can I help?" assistant: rules mode, reply checks, providers (all AI
models are mocked, nothing is downloaded or sent anywhere), settings, and the
model download."""

import hashlib
import json
import re
import stat
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from verdantmol_api.assistant import guide, local_model, prompt, providers, rules
from verdantmol_api.assistant.guide import SystemFacts
from verdantmol_api.main import build_app

REPO = Path(__file__).resolve().parents[2]
TRYPSIN = SystemFacts(protein_residues=223, ligands=["BEN"], n_frames=1000)
APO = SystemFacts(protein_residues=223, n_frames=500)
DNA = SystemFacts(nucleic_residues=24, water_residues=3000, ions=22, n_frames=200)


@pytest.fixture(autouse=True)
def private_config(tmp_path, monkeypatch):
    """Settings and models go to a temporary folder, never the user's own."""
    monkeypatch.setattr(providers, "CONFIG_FILE", tmp_path / "config" / "assistant.json")
    monkeypatch.setattr(local_model, "MODELS_DIR", tmp_path / "models")
    for env in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(env, raising=False)


def run_task(client, tool, params):
    task = client.post(f"/api/tasks/{tool}", json=params).json()["id"]
    for _ in range(200):
        state = client.get(f"/api/tasks/{task}").json()
        if state["state"] in ("succeeded", "failed"):
            return state
        time.sleep(0.05)
    raise AssertionError("task did not finish")


# ── The tool guide matches the app ─────────────────────────────────────


def test_guide_lists_every_analysis_tool_of_the_web_app():
    screen = (REPO / "web/src/screens/simulation/AnalysisScreen.tsx").read_text()
    # Every page id on the Analysis screen, minus the assistant itself and settings.
    web_ids = set(re.findall(r"id: '([a-z_]+)'", screen)) - {"assistant", "settings"}
    guide_ids = {g.id for g in guide.GUIDE if g.place == "analysis"}
    assert guide_ids == web_ids


def test_guide_needs_match_the_web_badges():
    screen = (REPO / "web/src/screens/simulation/AnalysisScreen.tsx").read_text()
    # The web's "water" badge stands for the guide's "water_ions" (water and ions).
    same = {"water": "water_ions"}
    for tool, need in re.findall(r"id: '([a-z_]+)',[^}]*?needs: '([a-z]+)'", screen):
        assert same.get(need, need) in guide.BY_ID[tool].needs, tool


def test_no_model_weights_in_the_repository():
    weights = [p for ext in ("*.gguf", "*.safetensors", "*.bin") for p in REPO.rglob(ext)]
    assert not [p for p in weights if ".venv" not in p.parts and "node_modules" not in p.parts]


# ── Rules mode ──────────────────────────────────────────────────────────


def tools(reply):
    return [s["tool"] for s in reply["suggestions"]]


def test_rules_match_keywords_and_respect_the_system():
    assert tools(rules.recommend("Which loops are flexible?", TRYPSIN)) == ["rmsf"]
    assert "prolif" in tools(rules.recommend("What does my ligand bind to?", TRYPSIN))
    apo = rules.recommend("What does my ligand bind to?", APO)
    assert "prolif" not in tools(apo) and "needs a ligand" in apo["answer"]
    assert tools(rules.recommend("convert my DCD to XTC", TRYPSIN)) == ["convert"]
    assert "rdf" in tools(rules.recommend("How is water arranged around the ions?", DNA))
    assert "rdf" not in tools(rules.recommend("How is water arranged around the ions?", TRYPSIN))


def test_every_rule_names_real_tools():
    for words, rule_tools, why in rules.RULES:
        assert words and why and set(rule_tools) <= set(guide.BY_ID), rule_tools
    assert set(rules.FIRST_LOOK) <= set(guide.BY_ID)


def test_rules_match_word_starts_only():
    # "ion" must not fire on "interaction", nor "ph" on "phosphate"
    assert "rdf" not in tools(rules.recommend("show the interactions", DNA))
    assert "pkatraj" not in tools(rules.recommend("phosphate backbone", TRYPSIN))
    assert "pkatraj" in tools(rules.recommend("does the pH matter here", TRYPSIN))


def test_rules_fall_back_to_a_first_look():
    reply = rules.recommend("hello", DNA)
    assert reply["suggestions"] and "rmsf" in tools(reply) and "dssp" not in tools(reply)
    assert len(reply["suggestions"]) <= rules.MAX_SUGGESTIONS


# ── Prompt and reply checks ─────────────────────────────────────────────


def test_prompt_is_short_and_marks_unavailable_tools():
    system, user = prompt.build("Is it stable?", APO)
    assert len(system) < 4000
    assert "prolif: Interaction Map · ProLIF" in system and "[not available: needs a ligand]" in system
    assert user.startswith("Loaded system: protein (223 residues), no ligand")
    assert "/" not in user  # no file paths are ever sent


def test_schema_only_allows_usable_tools():
    enum = prompt.schema(APO)["properties"]["suggestions"]["items"]["properties"]["tool"]["enum"]
    assert "rmsd" in enum and "prolif" not in enum and "rdf" not in enum


def test_clean_drops_invented_unusable_and_duplicate_tools():
    reply = json.dumps(
        {
            "answer": "Try these.",
            "suggestions": [
                {"tool": "rmsd", "why": "drift"},
                {"tool": "rmsd", "why": "again"},
                {"tool": "free_energy", "why": "made up"},
                {"tool": "prolif", "why": "no ligand here"},
                {"tool": "rmsf", "why": "loops"},
            ],
        }
    )
    out = prompt.clean(f"Sure!\n```json\n{reply}\n```", APO)
    assert [s["tool"] for s in out["suggestions"]] == ["rmsd", "rmsf"]
    assert out["dropped"] == ["free_energy", "prolif"]


def test_clean_puts_names_in_place_of_ids():
    reply = json.dumps({"answer": "Use the rdf tool, then convert files.", "suggestions": []})
    assert prompt.clean(reply, DNA)["answer"] == "Use the Ion–Water RDF tool, then convert files."


def test_clean_rejects_non_json():
    with pytest.raises(prompt.BadReply):
        prompt.clean("I think you should run RMSD.", TRYPSIN)
    with pytest.raises(prompt.BadReply):
        prompt.clean('{"answer": "cut off', TRYPSIN)


# ── Providers (mocked) ──────────────────────────────────────────────────

GOOD = json.dumps({"answer": "Check stability first.", "suggestions": [{"tool": "rmsd", "why": "drift"}]})


def test_ask_rules_through_the_task_pool():
    client = TestClient(build_app())
    state = run_task(client, "assistant_ask", {"question": "is it stable", "facts": TRYPSIN.model_dump()})
    r = state["result"]
    assert state["state"] == "succeeded" and r["provider"] == "rules" and r["left_machine"] is False
    first = r["suggestions"][0]
    assert first["tool"] == "rmsd" and first["label"] == "RMSD" and first["in_summary"] is True
    assert first["where"] == "Simulation Analysis > Analysis"


def test_ask_local_model_is_held_to_the_schema(monkeypatch):
    seen = {}

    def fake_generate(system, user, schema):
        seen.update(system=system, user=user, schema=schema)
        return GOOD

    monkeypatch.setattr(local_model, "generate", fake_generate)
    r = providers.ask({"question": "stable?", "facts": APO.model_dump(), "provider": "local"})
    assert r["suggestions"][0]["tool"] == "rmsd" and r["left_machine"] is False
    assert "prolif" not in json.dumps(seen["schema"])


def test_local_model_reports_missing_runtime_or_model(monkeypatch):
    monkeypatch.setattr(local_model, "runtime_installed", lambda: False)
    with pytest.raises(RuntimeError, match="not installed"):
        local_model.generate("s", "u", {})
    monkeypatch.setattr(local_model, "runtime_installed", lambda: True)
    with pytest.raises(RuntimeError, match="not been downloaded"):
        local_model.generate("s", "u", {})


def test_local_model_crash_or_timeout_does_not_take_the_api_down(monkeypatch):
    import subprocess

    monkeypatch.setattr(local_model, "_check_ready", lambda: None)
    seen = {}

    def crashed(cmd, **kw):
        seen["job"] = json.loads(kw["input"])
        return subprocess.CompletedProcess(cmd, -6, "", "ggml: missing kernel")

    monkeypatch.setattr(local_model.subprocess, "run", crashed)
    with pytest.raises(RuntimeError, match="stopped unexpectedly .*missing kernel"):
        local_model.generate("sys", "user", {"type": "object"})
    assert seen["job"]["gpu"] is False and seen["job"]["user"] == "user"

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(local_model.subprocess, "run", slow)
    with pytest.raises(TimeoutError, match="took longer"):
        local_model.generate("sys", "user", {})


def test_ask_anthropic_sends_key_only_in_the_header(monkeypatch):
    providers.save_settings(
        providers.SettingsUpdate(provider="anthropic", anthropic_key="sk-ant-test-123456")
    )
    calls = []

    def fake_post(url, headers, body):
        calls.append((url, headers, body))
        return {"content": [{"type": "text", "text": GOOD}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    r = providers.ask({"question": "stable?", "facts": TRYPSIN.model_dump()})
    url, headers, body = calls[0]
    assert url == "https://api.anthropic.com/v1/messages" and headers["x-api-key"] == "sk-ant-test-123456"
    assert "sk-ant" not in json.dumps(body) and "sk-ant" not in json.dumps(r)
    assert r["left_machine"] is True and r["suggestions"][0]["tool"] == "rmsd"


def test_ask_gemini_and_openai_compatible(monkeypatch):
    def fake_post(url, headers, body):
        if "googleapis" in url:
            assert headers["x-goog-api-key"] == "gem-key-abcdef"
            return {"candidates": [{"content": {"parts": [{"text": GOOD}]}}]}
        assert url == "http://localhost:11434/v1/chat/completions" and body["model"] == "gemma4:e2b"
        return {"choices": [{"message": {"content": GOOD}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    providers.save_settings(providers.SettingsUpdate(gemini_key="gem-key-abcdef", openai_model="gemma4:e2b"))
    gem = providers.ask({"question": "q", "provider": "gemini"})
    oai = providers.ask({"question": "q", "provider": "openai_compatible"})
    assert gem["left_machine"] is True and oai["left_machine"] is False
    assert gem["suggestions"][0]["tool"] == oai["suggestions"][0]["tool"] == "rmsd"


def test_missing_keys_give_clear_errors():
    client = TestClient(build_app())
    state = run_task(client, "assistant_ask", {"question": "q", "provider": "anthropic"})
    assert state["state"] == "failed" and "API key" in state["error"]


# ── Settings ────────────────────────────────────────────────────────────


def test_settings_are_private_and_keys_masked():
    client = TestClient(build_app())
    r = client.post(
        "/api/assistant/settings", json={"provider": "gemini", "gemini_key": "AIza-secret-9876"}
    ).json()
    assert r["provider"] == "gemini" and r["gemini"]["key"] == "…9876"
    assert "secret" not in json.dumps(r)
    mode = stat.S_IMODE(providers.CONFIG_FILE.stat().st_mode)
    assert mode == 0o600
    # leaving a key out keeps it; an empty string removes it
    client.post("/api/assistant/settings", json={"provider": "rules"})
    assert providers.load_settings().gemini_key == "AIza-secret-9876"
    client.post("/api/assistant/settings", json={"gemini_key": ""})
    assert providers.load_settings().gemini_key == ""


def test_settings_reject_bad_values():
    client = TestClient(build_app())
    assert client.post("/api/assistant/settings", json={"provider": "magic"}).status_code == 400
    assert client.post("/api/assistant/settings", json={"openai_url": "file:///etc"}).status_code == 400


def test_openai_compatible_remote_address_counts_as_leaving():
    s = providers.Settings(openai_url="https://models.example.org/v1")
    assert providers.leaves_machine("openai_compatible", s)
    assert not providers.leaves_machine("openai_compatible", providers.Settings())


def test_preview_shows_exactly_what_is_sent():
    client = TestClient(build_app())
    r = client.post(
        "/api/assistant/preview", json={"question": "is it stable", "facts": APO.model_dump()}
    ).json()
    assert r["user"].endswith("Question: is it stable") and "Tools (id: name - purpose)" in r["system"]


# ── Model download ──────────────────────────────────────────────────────


def small_model(monkeypatch, payload: bytes):
    spec = local_model.ModelSpec(
        name="test", repo="x/y", revision="0" * 40, filename="tiny.gguf", size=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(), licence="Apache 2.0", licence_url="", card_url="",
    )  # fmt: skip
    monkeypatch.setattr(local_model, "MODEL", spec)


def test_download_checks_size_and_checksum(monkeypatch):
    payload = b"GGUF" + bytes(range(256)) * 10
    small_model(monkeypatch, payload)
    progress = []
    out = local_model.download({}, progress.append, fetch=lambda url: iter([payload[:1000], payload[1000:]]))
    assert out == {"installed": True, "already": False} and local_model.model_installed()
    assert progress[-1] == {"done": len(payload), "total": len(payload)}
    assert local_model.download({}, progress.append)["already"] is True


def test_download_with_wrong_checksum_leaves_nothing(monkeypatch):
    payload = b"GGUF" + b"\0" * 100
    small_model(monkeypatch, payload)
    with pytest.raises(RuntimeError, match="checksum"):
        local_model.download({}, lambda p: None, fetch=lambda url: iter([b"GGUF" + b"\1" * 100]))
    assert not list(local_model.MODELS_DIR.iterdir())


def test_download_can_be_cancelled(monkeypatch):
    payload = b"x" * 100
    small_model(monkeypatch, payload)

    def chunks(url):
        yield payload[:50]
        local_model.cancel_download()
        yield payload[50:]

    with pytest.raises(RuntimeError, match="cancelled"):
        local_model.download({}, lambda p: None, fetch=chunks)
    assert not local_model.model_installed() and not local_model._download_running.is_set()


def test_real_model_is_pinned():
    m = local_model.MODEL
    assert re.fullmatch(r"[0-9a-f]{40}", m.revision) and re.fullmatch(r"[0-9a-f]{64}", m.sha256)
    assert m.url.startswith("https://huggingface.co/") and m.licence == "Apache 2.0"


def test_guide_is_alphabetical_within_each_place():
    for place in dict.fromkeys(g.place for g in guide.GUIDE):
        labels = [g.label for g in guide.GUIDE if g.place == place]
        assert labels == sorted(labels, key=str.casefold), place
