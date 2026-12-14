"""One question at a time (issue 8). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def test_api_saves_the_profile_the_question_flow_builds(client):
    # Same shape web/app.js profileFromForm builds from the one-question-at-a-time answers.
    answers = {
        "schema_version": "1.0.0",
        "identity": {"full_name": "Ada Candidate"},
        "compensation": {"currency": "USD", "salary_floor_annual": 65000, "desired_pay_annual": 80000},
        "location": {"home_city": "Fort Pierce", "remote_ok": True, "relocate": False},
        "experience": [
            {
                "employer": "Harbor Prototypes",
                "titles": ["Machinist"],
                "bullets": ["Ran a CNC mill and read drawings."],
                "is_employer": True,
            }
        ],
        "education": [],
        "skills": [{"group": "Skills", "items": ["CNC milling", "Fusion 360"]}],
        "honesty": {
            "never_claim": [],
            "not_held": [],
            "needs_confirmation": [],
            "rules": ["Never invent experience, credentials, metrics, employers, dates, roles, or year counts."],
        },
    }
    saved = client.post("/api/v1/profiles", json={"profile": answers, "tier": "free"})
    assert saved.status_code == 200, saved.text
    stored = client.get(f"/api/v1/profiles/{saved.json()['id']}").json()["profile"]
    assert stored["skills"][0]["items"] == ["CNC milling", "Fusion 360"]
    assert stored["experience"][0]["employer"] == "Harbor Prototypes"
