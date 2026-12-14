"""COMPLIANCE.md release check (issue 176): passes on the repository and catches each kind of problem."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "compliance_check.py"
spec = importlib.util.spec_from_file_location("compliance_check", TOOL)
compliance_check = importlib.util.module_from_spec(spec)
sys.modules["compliance_check"] = compliance_check
spec.loader.exec_module(compliance_check)
ROOT = compliance_check.ROOT


def test_the_repository_passes():
    assert compliance_check.problems(ROOT) == []
    assert compliance_check.main([]) == 0
    assert "tools/compliance_check.py" in (ROOT / "COMPLIANCE.md").read_text(encoding="utf-8")


@pytest.fixture()
def copy(tmp_path):
    needed = {name for name, _, _ in compliance_check.REQUIRED} | set(compliance_check.COPY_FILES)
    needed.add("contracts/master-profile.schema.json")
    for name in needed:
        if (ROOT / name).is_file():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, tmp_path / name)
    for path in (ROOT / "web").glob("*.js"):
        shutil.copy2(path, tmp_path / "web" / path.name)
    assert compliance_check.problems(tmp_path) == []
    return tmp_path


def _replace(root: Path, name: str, old: str, new: str) -> None:
    path = root / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "old", "expected"),
    [
        ("web/index.html", 'href="/legal.html?doc=privacy"', "footer link to the privacy policy"),
        ("web/index.html", ">Manage or cancel plan<", "online cancel button"),
        ("engine/jobbot/api.py", "if not body.consent:", "checkout refuses without renewal consent"),
        ("engine/jobbot/accounts.py", "if not (agreed and adult):", "server refuses sign-up without agreement"),
        ("engine/jobbot/billing.py", 'os.environ.get("JOBBOT_WE_APPLY_OPEN") == "1"', "We apply held by default"),
    ],
)
def test_a_missing_piece_fails(copy, name, old, expected):
    _replace(copy, name, old, "removed")
    found = compliance_check.problems(copy)
    assert any(expected in problem for problem in found), found


def test_a_banned_claim_fails(copy):
    _replace(copy, "README.md", "# Jobbot3000", "# Jobbot3000\n\nGuaranteed interviews, and your resume never leaves the machine!")
    found = compliance_check.banned_problems(copy)
    assert len(found) == 2 and all(problem.startswith("README.md:3:") for problem in found)


def test_a_new_sensitive_field_fails(copy):
    path = copy / "contracts" / "master-profile.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    schema["properties"]["identity"]["properties"]["date_of_birth"] = {"type": "string"}
    path.write_text(json.dumps(schema), encoding="utf-8")
    found = compliance_check.sensitive_field_problems(copy)
    assert len(found) == 1 and "'date_of_birth'" in found[0]
