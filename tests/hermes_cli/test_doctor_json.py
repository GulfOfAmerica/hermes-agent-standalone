"""Tests for hermes doctor --json structured diagnostics and secret redaction."""

from __future__ import annotations

import json
from types import SimpleNamespace

from hermes_cli.doctor import run_doctor
from hermes_cli.doctor_json import collect_doctor_summary, emit_doctor_json, redact_config_dict


def test_redact_config_dict_masks_sensitive_keys_and_values():
    raw = {
        "model": "gpt-5.4",
        "api_key": "sk-super-secret-12345",
        "nested": {
            "slack_webhook": "https://hooks.slack.com/services/AAA/BBB",
            "bot_token": "xoxb-secret-token",
            "safe_setting": "enabled",
        },
        "items": ["sk-inline-secret", "normal-value"],
    }
    redacted = redact_config_dict(raw)
    assert redacted["model"] == "gpt-5.4"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["slack_webhook"] == "[REDACTED]"
    assert redacted["nested"]["bot_token"] == "[REDACTED]"
    assert redacted["nested"]["safe_setting"] == "enabled"
    assert redacted["items"] == ["[REDACTED]", "normal-value"]
    serialized = json.dumps(redacted)
    assert "sk-super-secret-12345" not in serialized
    assert "xoxb-secret-token" not in serialized
    assert "sk-inline-secret" not in serialized


def test_collect_doctor_summary_valid_config_and_secret_safety(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-secret-99999")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    (tmp_path / "config.yaml").write_text(
        "model: claude-sonnet-4\nprovider: anthropic\napi_key: sk-cfg-secret-77777\n",
        encoding="utf-8",
    )

    summary = collect_doctor_summary()
    assert summary["paths"]["config_exists"] is True
    assert summary["env_keys_configured"]["OPENAI_API_KEY"] is True
    assert summary["env_keys_configured"]["ANTHROPIC_API_KEY"] is False
    assert summary["config"]["model"] == "claude-sonnet-4"
    assert summary["config"]["api_key"] == "[REDACTED]"

    serialized = json.dumps(summary)
    assert "sk-env-secret-99999" not in serialized
    assert "sk-cfg-secret-77777" not in serialized


def test_collect_doctor_summary_invalid_config_reports_issue(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text("- not-a-mapping\n", encoding="utf-8")

    summary = collect_doctor_summary()
    assert summary["ok"] is False
    assert summary["status"] == "issues"
    assert any("mapping" in issue for issue in summary["issues"])


def test_run_doctor_json_flag_emits_valid_json(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    run_doctor(SimpleNamespace(fix=False, json_output=True))
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert "runtime" in payload
    assert "packages" in payload
    assert "env_keys_configured" in payload


def test_emit_doctor_json_to_file(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out_file = tmp_path / "doctor.json"
    emit_doctor_json(output_path=str(out_file))
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["paths"]["hermes_home"] == str(tmp_path)

def test_collect_doctor_summary_handles_stub_module_without_spec(monkeypatch, tmp_path):
    import sys
    import types

    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setitem(sys.modules, "telegram", types.ModuleType("telegram"))
    summary = collect_doctor_summary()
    assert summary["packages"]["optional"]["telegram"] is True
