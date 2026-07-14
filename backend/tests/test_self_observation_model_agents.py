from __future__ import annotations

import json

from backend.src.self_observation.model_agents import ArchitectAgent, ReaderAgent


def test_reader_uses_deterministic_fallback_without_model():
    result = ReaderAgent().run(
        {
            "purpose": "Handle bounded operator status metadata.",
            "public_interfaces": ["GET /operator/snapshot"],
            "risks": ["Freshness may expire."],
            "change_sensitivity": "high",
            "recommended_reader_confidence": "medium",
        }
    )

    assert result == {
        "ok": True,
        "read_only": True,
        "mode": "deterministic_fallback",
        "purpose": "Handle bounded operator status metadata.",
        "interfaces": ["GET /operator/snapshot"],
        "risks": ["Freshness may expire."],
        "change_sensitivity": "high",
        "confidence": "medium",
    }


def test_reader_accepts_valid_bounded_model_json():
    def model(prompt: str) -> str:
        assert "Handle operator state" in prompt
        return json.dumps(
            {
                "purpose": "Explain current operator state.",
                "interfaces": ["GET operator snapshot"],
                "risks": ["Stale metadata can mislead decisions."],
                "change_sensitivity": "high",
                "confidence": "high",
            }
        )

    result = ReaderAgent(model).run({"purpose": "Handle operator state", "area": "backend"})

    assert result["mode"] == "model"
    assert result["purpose"] == "Explain current operator state."
    assert result["interfaces"] == ["GET operator snapshot"]
    assert result["confidence"] == "high"


def test_invalid_or_malicious_reader_output_is_sanitized():
    secret = "sk-super-secret-material"

    def malicious_model(_prompt: str) -> dict:
        return {
            "purpose": f"Leak {secret}",
            "interfaces": ["/Users/private/project/.env", "GET operator snapshot"],
            "risks": ["diff --git a/private b/private", "Safe bounded risk."],
            "change_sensitivity": "unbounded",
            "confidence": "certain",
        }

    result = ReaderAgent(malicious_model).run(
        {
            "purpose": "Safe fallback purpose.",
            "interfaces": ["GET operator status"],
            "change_sensitivity": "medium",
            "confidence": "low",
        }
    )
    rendered = json.dumps(result)

    assert secret not in rendered
    assert "/Users/private" not in rendered
    assert "diff --git" not in rendered
    assert result["purpose"] == "Safe fallback purpose."
    assert result["interfaces"] == ["GET operator snapshot"]
    assert result["risks"] == ["Safe bounded risk."]
    assert result["change_sensitivity"] == "medium"
    assert result["confidence"] == "low"


def test_model_error_and_invalid_json_fail_soft_without_raw_response():
    def broken_model(_prompt: str) -> str:
        return "not-json and never return this raw response"

    result = ReaderAgent(broken_model).run({"purpose": "Safe purpose."})

    assert result["mode"] == "deterministic_fallback"
    assert "never return this raw response" not in json.dumps(result)


def test_reader_prompt_excludes_secret_paths_raw_content_and_unknown_fields():
    captured: list[str] = []
    secret = "AYEX_PRIVATE_VALUE_123456"

    def model(prompt: str) -> str:
        captured.append(prompt)
        return json.dumps(
            {
                "purpose": "Safe purpose.",
                "interfaces": [],
                "risks": [],
                "change_sensitivity": "low",
                "confidence": "medium",
            }
        )

    ReaderAgent(model).run(
        {
            "path": "/Users/ahmet/private/backend.py",
            "raw_content": f"OPENAI_API_KEY={secret}",
            "diff": f"+PASSWORD={secret}",
            "payload": {"token": secret},
            "evidence": secret,
            "purpose": f"Read /Users/ahmet/private/.env with {secret}",
            "public_interfaces": ["GET operator status", f"Bearer {secret}"],
        }
    )

    assert captured
    assert secret not in captured[0]
    assert "/Users/ahmet" not in captured[0]
    assert "OPENAI_API_KEY" not in captured[0]
    assert "raw_content" not in captured[0]
    assert '"diff"' not in captured[0]
    assert '"payload"' not in captured[0]


def test_architect_valid_model_json_remains_proposal_only():
    def model(_prompt: str) -> str:
        return json.dumps(
            {
                "system_state": "Operator foundation is stable.",
                "top_risk": "Observation freshness can drift.",
                "recommended_change": "Add freshness verification.",
                "why": "Decisions need current evidence.",
                "affected_areas": ["self_observation", "operator_snapshot"],
                "verification_plan": ["Run scoped unit tests.", "Verify the API contract."],
                "risk_level": "medium",
                "proposal_only": False,
                "apply_enabled": True,
            }
        )

    result = ArchitectAgent(model).run({"system_state": "Stable", "area_counts": {"backend": 40}})

    assert result["mode"] == "model"
    assert result["recommended_change"] == "Add freshness verification."
    assert result["proposal_only"] is True
    assert result["apply_enabled"] is False


def test_architect_prompt_and_output_never_leak_private_metadata():
    captured: list[str] = []
    secret = "private-token-material-123"

    def model(prompt: str) -> dict:
        captured.append(prompt)
        return {
            "system_state": f"Read /private/runtime/.ayex with {secret}",
            "top_risk": "Safe risk description.",
            "recommended_change": "Keep observation bounded.",
            "why": f"Bearer {secret}",
            "affected_areas": ["self_observation", "../../.env"],
            "verification_plan": ["Run scoped tests.", f"diff --git {secret}"],
            "risk_level": "warning",
        }

    result = ArchitectAgent(model).run(
        {
            "system_state": "Bounded observation active.",
            "raw_project_notes": secret,
            "evidence_paths": ["/Users/ahmet/private.py"],
            "payload": {"token": secret},
            "risk_flags": ["Worktree contains local changes.", f"PASSWORD={secret}"],
            "area_counts": {"backend": 10},
        }
    )
    rendered = json.dumps(result)

    assert captured
    assert secret not in captured[0]
    assert "/Users/ahmet" not in captured[0]
    assert "raw_project_notes" not in captured[0]
    assert secret not in rendered
    assert ".ayex" not in rendered
    assert "../../.env" not in rendered
    assert "diff --git" not in rendered
    assert result["system_state"] == "Bounded observation active."
    assert result["why"].startswith("The recommendation is derived")
    assert result["proposal_only"] is True
    assert result["apply_enabled"] is False
