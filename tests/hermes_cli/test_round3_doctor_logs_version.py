"""Round 3: release version alignment, doctor --json --output, and logs --lines validation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import hermes_cli
from hermes_cli.doctor import run_doctor
from hermes_cli.doctor_json import DoctorOutputExistsError, collect_doctor_summary, emit_doctor_json
from hermes_cli.logs import tail_log

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_version_matches_latest_release():
    assert hermes_cli.__version__ == "0.15.0"
    assert hermes_cli.__release_date__ == "2026.12.28"


def test_cli_version_flag_reports_release(tmp_path):
    env = {**os.environ, "HERMES_HOME": str(tmp_path)}
    proc = subprocess.run(
        [sys.executable, "-m", "hermes_cli.main", "--version"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Hermes Agent v0.15.0 (2026.12.28)" in proc.stdout


def test_doctor_json_version_uses_in_tree_version(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    assert collect_doctor_summary()["version"] == hermes_cli.__version__


def test_doctor_json_output_writes_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out = tmp_path / "doctor.json"
    run_doctor(SimpleNamespace(fix=False, json_output=True, json_output_path=str(out), force=False))
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert "runtime" in payload
    assert "Wrote doctor report" in capsys.readouterr().out


def test_doctor_json_output_refuses_overwrite(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out = tmp_path / "doctor.json"
    out.write_text("keep me", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        run_doctor(SimpleNamespace(fix=False, json_output=True, json_output_path=str(out), force=False))
    assert exc.value.code == 2
    assert out.read_text(encoding="utf-8") == "keep me"
    assert "already exists" in capsys.readouterr().err


def test_doctor_json_output_force_overwrites(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out = tmp_path / "doctor.json"
    out.write_text("old", encoding="utf-8")
    run_doctor(SimpleNamespace(fix=False, json_output=True, json_output_path=str(out), force=True))
    assert "runtime" in json.loads(out.read_text(encoding="utf-8"))


def test_doctor_json_output_missing_directory(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out = tmp_path / "missing-dir" / "doctor.json"
    with pytest.raises(SystemExit) as exc:
        run_doctor(SimpleNamespace(fix=False, json_output=True, json_output_path=str(out), force=False))
    assert exc.value.code == 2
    assert "does not exist" in capsys.readouterr().err


def test_doctor_output_without_json_is_rejected(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        run_doctor(SimpleNamespace(fix=False, json_output=False, json_output_path=str(tmp_path / "x.json")))
    assert exc.value.code == 2
    assert "--output requires --json" in capsys.readouterr().err


def test_emit_doctor_json_existing_file_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    out = tmp_path / "doctor.json"
    out.write_text("x", encoding="utf-8")
    with pytest.raises(DoctorOutputExistsError):
        emit_doctor_json(output_path=str(out))


def test_doctor_json_without_output_still_prints(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    run_doctor(SimpleNamespace(fix=False, json_output=True))
    assert "runtime" in json.loads(capsys.readouterr().out)


def _write_log(home: Path, count: int = 10) -> None:
    log_dir = home / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"2026-12-28 10:00:{i:02d} INFO x: line {i}\n" for i in range(1, count + 1)]
    (log_dir / "agent.log").write_text("".join(lines), encoding="utf-8")


@pytest.mark.parametrize("bad", [0, -3])
def test_logs_rejects_non_positive_lines(monkeypatch, tmp_path, capsys, bad):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    _write_log(tmp_path)
    with pytest.raises(SystemExit) as exc:
        tail_log("agent", num_lines=bad)
    assert exc.value.code == 2
    out = capsys.readouterr().out
    assert "Invalid --lines value" in out
    assert "line 1" not in out


def test_logs_positive_lines_still_tails(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    _write_log(tmp_path)
    tail_log("agent", num_lines=2)
    out = capsys.readouterr().out
    assert "line 9" in out and "line 10" in out
    assert "line 8" not in out
