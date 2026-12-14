"""The M3 Mac model steps match the settings the engine reads (issue 103)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_mac_steps_use_real_settings_and_commands():
    doc = (ROOT / "ops" / "MODEL_ON_MAC.md").read_text(encoding="utf-8")
    generate = (ROOT / "engine" / "jobbot" / "generate.py").read_text(encoding="utf-8")
    cli = (ROOT / "engine" / "jobbot" / "cli.py").read_text(encoding="utf-8")
    for name in ("JOBBOT_MODEL_API", "JOBBOT_OLLAMA_URL", "JOBBOT_ALLOW_REMOTE_OLLAMA", "JOBBOT_OLLAMA_MODEL", "JOBBOT_MODEL_TIMEOUT_SECONDS", "JOBBOT_MODEL_API_KEY"):
        assert name in doc
        assert name in generate
    assert '"model-check"' in cli
    assert "python -m jobbot model-check" in doc
    assert "JOBBOT_OLLAMA_URL=http://127.0.0.1:1234" in doc and "JOBBOT_MODEL_API=openai" in doc
    tests = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "engine" / "tests").glob("test_ollama_check.py"))
    assert "JOBBOT_LIVE_OLLAMA" in tests and "JOBBOT_LIVE_OLLAMA=1" in doc
    assert "MODEL_ON_MAC.md" in (ROOT / "engine" / "README.md").read_text(encoding="utf-8")
