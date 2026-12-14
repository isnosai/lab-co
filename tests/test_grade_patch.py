"""labco.grade: Claude judges must not receive `temperature` (CHANGELOG, judge transport)."""

import pytest

judge = pytest.importorskip("lab_core.evaluation.judge")


def test_patch_removes_temperature_for_claude_judges(monkeypatch):
    from labco import grade
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {"temperature": 0.0}  # the 1.4.0 bug
    grade.apply_patch()
    assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {}


def test_patch_leaves_agent_adapter_alone(monkeypatch):
    from lab_core.harness.adapters import anthropic as adapter
    from labco import grade
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    grade.apply_patch()
    assert adapter.temperature_body("claude-sonnet-4-6", 0.0) == {"temperature": 0.0}
