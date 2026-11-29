import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from toolsmith import (  # noqa: E402
    CapabilityDenied,
    FlagsmithBackend,
    JsonlRecorder,
    RepeatedWriteGuardrail,
    Toolsmith,
)
from toolsmith.backends import OfflineBackend  # noqa: E402
from toolsmith.cli import main  # noqa: E402


def make_ts(policy=None):
    backend = OfflineBackend(
        {
            "agent_enabled": True,
            "agent_tool_write_access": True,
        },
        {
            "agent_tool_write_access": policy
            if policy is not None
            else {"max_amount": 50, "require_approval": False}
        },
    )
    return Toolsmith(backend), backend


def test_write_tool_runs_then_gets_revoked():
    ts, backend = make_ts()
    guard = RepeatedWriteGuardrail(threshold=2, clock=iter([0.0, 1.0, 2.0]).__next__)

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def refund(amount: float) -> str:
        return f"sent {amount}"

    with ts.as_user("beta-user", beta=True):
        assert refund(49) == "sent 49"
        assert refund(49) == "sent 49"
        assert backend.flags["agent_tool_write_access"] is False
        with pytest.raises(CapabilityDenied) as caught:
            refund(49)
        assert caught.value.decision.reason == "flag_off"


def test_read_tool_is_not_blocked_by_write_flag():
    ts, _backend = make_ts()
    ts.backend.flags["agent_tool_write_access"] = False

    @ts.tool(flag="agent_enabled")
    def lookup():
        return "found"

    with ts.as_user("free-user", beta=False):
        assert lookup() == "found"


def test_flag_value_policy_can_require_approval():
    ts, _backend = make_ts({"require_approval": True})

    @ts.tool(write=True, flag="agent_tool_write_access")
    def refund(amount: float):
        return "sent"

    with ts.as_user("beta-user", beta=True):
        with pytest.raises(CapabilityDenied) as caught:
            refund(49)
        assert caught.value.decision.reason == "approval_required"


def test_write_tool_denied_when_flag_has_no_policy():
    ts, _backend = make_ts({})

    @ts.tool(write=True, flag="agent_tool_write_access")
    def refund(amount: float):
        return "sent"

    with ts.as_user("beta-user", beta=True):
        with pytest.raises(CapabilityDenied) as caught:
            refund(49)
        assert caught.value.decision.reason == "policy_missing"


def test_flag_value_limit_is_enforced_before_the_tool_runs():
    ts, _backend = make_ts({"max_amount": 50})

    @ts.tool(write=True, flag="agent_tool_write_access")
    def refund(amount: float):
        return "sent"

    with ts.as_user("beta-user", beta=True):
        assert refund(49) == "sent"
        with pytest.raises(CapabilityDenied) as caught:
            refund(500)
        assert caught.value.decision.reason == "limit_exceeded"


def test_backend_failure_fails_closed():
    class Broken:
        def flag(self, user_id, traits, name):
            raise ConnectionError("no flagsmith")

        def policy(self, user_id, traits, name):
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


def test_flagsmith_is_the_default_backend(monkeypatch):
    monkeypatch.delenv("FLAGSMITH_SERVER_KEY", raising=False)
    with pytest.raises(RuntimeError, match="FLAGSMITH_SERVER_KEY"):
        Toolsmith()


def test_jsonl_recorder_and_replay(tmp_path):
    path = tmp_path / "audit.jsonl"
    recorder = JsonlRecorder(path)
    recorder.record("decision", "gateway", {"tool": "refund", "reason": "allowed"})
    recorder.record("revoke", "watcher", {"segment": "beta-testers"})
    assert [event["type"] for event in JsonlRecorder(path).read()] == ["decision", "revoke"]
    assert JsonlRecorder(path).read()[1]["id"] == 2


def test_revocation_failure_is_recorded_without_crashing():
    class FailingRevoke(OfflineBackend):
        def revoke(self, segment):
            raise RuntimeError("admin api down")

    backend = FailingRevoke(
        {"agent_enabled": True, "agent_tool_write_access": True},
        {"agent_tool_write_access": {"max_amount": 50}},
    )
    from toolsmith import MemoryRecorder

    recorder = MemoryRecorder()
    ts = Toolsmith(backend, recorder=recorder)
    guard = RepeatedWriteGuardrail(threshold=1)

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def refund(amount):
        return "sent"

    with ts.as_user("beta-user", beta=True):
        assert refund(49) == "sent"
    assert any(e["type"] == "revoke_failed" for e in recorder.events)


def test_restore_lets_writes_run_again():
    ts, backend = make_ts()
    guard = RepeatedWriteGuardrail(threshold=1)

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def refund(amount):
        return "sent"

    with ts.as_user("beta-user", beta=True):
        assert refund(49) == "sent"
        with pytest.raises(CapabilityDenied):
            refund(49)
    assert backend.restore()
    with ts.as_user("beta-user", beta=True):
        assert refund(49) == "sent"


def test_flag_value_policy_parses_json_and_ignores_garbage(monkeypatch):
    from toolsmith import FlagsmithBackend, FlagValue

    backend = FlagsmithBackend("http://localhost/api/v1/", "ser.test")
    monkeypatch.setattr(
        backend,
        "flag",
        lambda user, traits, name: FlagValue(True, '{"max_amount": 99}', "test"),
    )
    assert backend.policy("u", {}, "f") == {"max_amount": 99}
    monkeypatch.setattr(
        backend,
        "flag",
        lambda user, traits, name: FlagValue(True, "not json", "test"),
    )
    assert backend.policy("u", {}, "f") == {}


def test_cli_dry_run_check_prints_a_verdict(capsys):
    code = main(
        ["--dry-run", "check", "--tool", "issue_refund", "--trait", "beta=true"]
    )
    assert code == 0
    assert "issue_refund" in capsys.readouterr().out


def test_cli_demo_command_returns_zero(capsys):
    assert main(["demo"]) == 0
    assert "PASS  decision sequence" in capsys.readouterr().out


def test_mcp_demo_tool_reports_all_checks():
    from toolsmith import mcp as toolsmith_mcp

    result = toolsmith_mcp.demo()
    assert "PASS  decision sequence" in result
    assert result.endswith("exit=0")


def test_mcp_revoke_requires_confirmation():
    from toolsmith import mcp as toolsmith_mcp

    result = toolsmith_mcp.revoke("beta-testers")
    assert "confirm=true" in result
    assert "revoked" not in result


def test_mcp_server_builds_when_sdk_is_installed():
    pytest.importorskip("mcp")
    from toolsmith.mcp import build_server

    server = build_server()
    assert server is not None
