
"""Round 4: log BOM/directory handling, insights/sessions validation, export overwrite guard."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from hermes_cli.logs import tail_log

REPO_ROOT = Path(__file__).resolve().parents[2]

OLD = "2020-01-01 10:00:00 INFO a: old line\n"
NEW = "2999-12-28 10:00:01 ERROR a: recent line\n"


def run_cli(args, home: Path, timeout: int = 120):
    env = {**os.environ, "HERMES_HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-m", "hermes_cli.main", *args],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )


def _write_log(home: Path, bom: bool) -> Path:
    log_dir = home / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "agent.log"
    data = (OLD + NEW).encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("bom", [False, True])
def test_logs_since_filters_old_first_line(monkeypatch, tmp_path, capsys, bom):
    _write_log(tmp_path, bom)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    tail_log("agent", since="1h")
    out = capsys.readouterr().out
    assert "recent line" in out
    assert "old line" not in out
    assert "\ufeff" not in out


def test_logs_bom_not_printed(monkeypatch, tmp_path, capsys):
    _write_log(tmp_path, True)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    tail_log("agent")
    out = capsys.readouterr().out
    assert "old line" in out
    assert "\ufeff" not in out


def test_logs_directory_in_place_of_file(monkeypatch, tmp_path, capsys):
    (tmp_path / "logs" / "agent.log").mkdir(parents=True)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        tail_log("agent")
    assert exc.value.code == 1
    assert "is a directory" in capsys.readouterr().out


@pytest.mark.parametrize("days", ["0", "-5"])
def test_insights_rejects_non_positive_days(tmp_path, days):
    proc = run_cli(["insights", "--days", days], tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "Invalid --days" in proc.stdout


@pytest.mark.parametrize("args", [["sessions", "list", "--limit", "0"], ["sessions", "list", "--limit", "-1"], ["sessions", "browse", "--limit", "-3"]])
def test_sessions_rejects_non_positive_limit(tmp_path, args):
    proc = run_cli(args, tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "Invalid --limit" in proc.stdout


def test_sessions_list_positive_limit_still_works(tmp_path):
    proc = run_cli(["sessions", "list", "--limit", "5"], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_sessions_prune_rejects_negative_older_than(tmp_path):
    proc = run_cli(["sessions", "prune", "--older-than", "-1", "--yes"], tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "Invalid --older-than" in proc.stdout


def test_sessions_prune_zero_older_than_allowed(tmp_path):
    proc = run_cli(["sessions", "prune", "--older-than", "0", "--yes"], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "Pruned" in proc.stdout


def test_sessions_export_refuses_overwrite(tmp_path):
    out = tmp_path / "export.jsonl"
    out.write_text("keep me\n", encoding="utf-8")
    proc = run_cli(["sessions", "export", str(out)], tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "already exists" in proc.stdout
    assert out.read_text(encoding="utf-8") == "keep me\n"


def test_sessions_export_force_overwrites(tmp_path):
    out = tmp_path / "export.jsonl"
    out.write_text("keep me\n", encoding="utf-8")
    proc = run_cli(["sessions", "export", str(out), "--force"], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "keep me" not in out.read_text(encoding="utf-8")


def test_sessions_export_new_file(tmp_path):
    out = tmp_path / "new.jsonl"
    proc = run_cli(["sessions", "export", str(out)], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out.exists()


def test_sessions_export_directory_rejected(tmp_path):
    proc = run_cli(["sessions", "export", str(tmp_path)], tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "is a directory" in proc.stdout


def test_sessions_export_stdout_unaffected(tmp_path):
    proc = run_cli(["sessions", "export", "-"], tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
