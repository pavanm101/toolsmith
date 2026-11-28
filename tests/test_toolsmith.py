import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from toolsmith import (  # noqa: E402
    CapabilityDenied,
    JsonlRecorder,
    RepeatedWriteGuardrail,
    Toolsmith,
)
from toolsmith.backends import StaticBackend  # noqa: E402
from toolsmith.cli import main  # noqa: E402


def make_ts(flags=None):
    backend = StaticBackend(
        flags
        or {
            "agent_enabled": True,
            "agent_tool_write_access": True,
            "agent_autonomy": "execute",
        }
    )
    return Toolsmith(backend), backend


def test_write_tool_runs_then_gets_revoked():
    ts, backend = make_ts()
    guard = RepeatedWriteGuardrail(threshold=2, clock=iter([0.0, 1.0, 2.0, 3.0]).__next__)

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def refund():
        return "sent"

    with ts.as_user("beta-user", beta=True):
        assert refund() == "sent"
        assert refund() == "sent"
        assert backend.flags["agent_tool_write_access"] is False
        with pytest.raises(CapabilityDenied) as caught:
            refund()
        assert caught.value.decision.reason == "flag_off"


def test_read_tool_is_not_blocked_by_write_flag():
    ts, _backend = make_ts({"agent_enabled": True, "agent_tool_write_access": False})

    @ts.tool(flag="agent_enabled")
    def lookup():
        return "found"

    with ts.as_user("free-user", beta=False):
        assert lookup() == "found"


def test_suggest_mode_requires_approval():
    ts, _backend = make_ts(
        {
            "agent_enabled": True,
            "agent_tool_write_access": True,
            "agent_autonomy": "suggest",
        }
    )

    @ts.tool(write=True, flag="agent_tool_write_access")
    def refund():
        return "sent"

    with ts.as_user("beta-user", beta=True):
        with pytest.raises(CapabilityDenied) as caught:
            refund()
        assert caught.value.decision.reason == "approval_required"


def test_backend_failure_fails_closed():
    class Broken:
        def flag(self, user_id, traits, name):
            raise ConnectionError("no flagsmith")

        def revoke(self, segment):
            return False

    ts = Toolsmith(Broken())

    @ts.tool(flag="agent_enabled")
    def lookup():
        return "should never run"

    with ts.as_user("beta-user", beta=True):
        with pytest.raises(CapabilityDenied) as caught:
            lookup()
        assert caught.value.decision.reason == "backend_error"


def test_calls_need_an_identity():
    ts, _backend = make_ts()

    @ts.tool(flag="agent_enabled")
    def lookup():
        return "found"

    with pytest.raises(RuntimeError):
        lookup()


def test_jsonl_recorder_and_replay(tmp_path):
    path = tmp_path / "audit.jsonl"
    recorder = JsonlRecorder(path)
    recorder.record("decision", "gateway", {"tool": "refund", "reason": "allowed"})
    recorder.record("revoke", "watcher", {"segment": "beta-testers"})
    assert [event["type"] for event in JsonlRecorder(path).read()] == ["decision", "revoke"]
    assert JsonlRecorder(path).read()[1]["id"] == 2


def test_cli_check_prints_a_verdict(capsys):
    code = main(
        ["--local", "check", "--tool", "issue_refund", "--trait", "beta=true"]
    )
    assert code == 0
    assert "issue_refund" in capsys.readouterr().out
