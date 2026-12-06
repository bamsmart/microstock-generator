import json
import subprocess

from src.pipeline import stock_director as sd

SHEET = """HEADER
[D01] OVERLAY — golden bokeh
Batch Folder  : x_fx/raw/
Suggested File: x_ovl_01.jpg
PROMPT (COPY BELOW):
bokeh on black
NEGATIVE PROMPT / AVOID: text
----
"""


def test_opus_version_gate():
    assert sd._opus_version("claude-opus-5-5") == (5, 5)
    assert sd._opus_version("claude-opus-5-5[1m]") == (5, 5)
    assert sd._opus_version("claude-opus-4-8") < sd.MIN_OPUS_VERSION
    assert sd._opus_version("claude-sonnet-5-5") is None


def test_env_strips_api_billing(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    env = sd.subscription_env()
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDE_CODE_USE_BEDROCK" not in env


def test_validate_refined_locks_filenames():
    good = SHEET.replace("bokeh on black", "soft golden bokeh on pure black #000000")
    assert sd.validate_refined(SHEET, good) == []
    bad = SHEET.replace("x_ovl_01.jpg", "x_overlay_01.jpg")
    assert sd.validate_refined(SHEET, bad)
    missing = SHEET.replace("[D01]", "")
    assert sd.validate_refined(SHEET, missing)


def _fake_run(auth, result_payload):
    def run(cmd, **kw):
        assert "ANTHROPIC_API_KEY" not in kw.get("env", {})
        if cmd[1:3] == ["auth", "status"]:
            return subprocess.CompletedProcess(cmd, 0, json.dumps(auth), "")
        return subprocess.CompletedProcess(cmd, 0, json.dumps(result_payload), "")
    return run


def test_refuses_non_subscription_login(tmp_path, monkeypatch):
    f = tmp_path / "prompts_design_assets_x.txt"
    f.write_text(SHEET)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setattr(sd.subprocess, "run", _fake_run({"loggedIn": True, "authMethod": "api_key"}, {}))
    run = sd.run_director([f], claude_bin=__file__, log=lambda m: None)
    assert not run.ok and not run.results
    assert not sd.director_output_path(f).exists()


def test_writes_director_file_on_opus(tmp_path, monkeypatch):
    f = tmp_path / "prompts_design_assets_x.txt"
    f.write_text(SHEET)
    refined = SHEET.replace("bokeh on black", "golden bokeh on pure black") + "DIRECTOR NOTE : ok\n"
    payload = {"subtype": "success", "is_error": False, "result": refined,
               "modelUsage": {"claude-opus-5-5": {"outputTokens": 100}}}
    monkeypatch.setattr(sd.subprocess, "run", _fake_run({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}, payload))
    run = sd.run_director([f], claude_bin=__file__, log=lambda m: None)
    out = sd.director_output_path(f)
    assert run.ok and out.exists() and not f.exists() and "golden bokeh" in out.read_text()


def test_discards_non_opus_answer_and_stops(tmp_path, monkeypatch):
    f = tmp_path / "prompts_design_assets_x.txt"
    f.write_text(SHEET)
    payload = {"subtype": "success", "is_error": False, "result": SHEET,
               "modelUsage": {"claude-sonnet-5-5": {"outputTokens": 100}}}
    monkeypatch.setattr(sd.subprocess, "run", _fake_run({"loggedIn": True, "authMethod": "claude.ai"}, payload))
    run = sd.run_director([f, f], claude_bin=__file__, log=lambda m: None)
    assert not run.ok and len(run.results) == 1
    assert not sd.director_output_path(f).exists()


def test_accepts_video_flow_prompt_marker(tmp_path, monkeypatch):
    video_sheet = """HEADER
[V01] Flowing gold silk waves  [MOTION_BG]
Batch Folder    : silk_waves/raw/
Suggested File: silk_waves_01.mov  (<= 30 chars, .mov)
PROMPT (COPY TO GOOGLE FLOW):
Slow flowing gold silk waves on dark background
AVOID / EXCLUDE : text, flicker
----
"""
    f = tmp_path / "prompts_video_mov_x.txt"
    f.write_text(video_sheet)
    refined = video_sheet.replace("dark background", "deep charcoal studio background") + "DIRECTOR NOTE : cleaner contrast\n"
    payload = {"subtype": "success", "is_error": False, "result": refined,
               "modelUsage": {"claude-opus-5-5": {"outputTokens": 100}}}
    monkeypatch.setattr(sd.subprocess, "run", _fake_run({"loggedIn": True, "authMethod": "claude.ai"}, payload))
    run = sd.run_director([f], claude_bin=__file__, log=lambda m: None)
    out = sd.director_output_path(f)
    assert run.ok and out.exists() and not f.exists() and "deep charcoal" in out.read_text()

