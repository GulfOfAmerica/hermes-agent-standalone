"""Structured JSON diagnostics summary for hermes doctor --json."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_PACKAGES = ("openai", "rich", "dotenv", "yaml", "httpx")
OPTIONAL_PACKAGES = ("croniter", "telegram", "discord", "slack_bolt")
PROVIDER_ENV_VARS = (
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "NOUS_API_KEY",
    "GEMINI_API_KEY",
    "TAVILY_API_KEY",
)

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(api[_-]?key|token|secret|password|passwd|credential|private[_-]?key|webhook|authorization)"
)
_SECRET_VALUE_RE = re.compile(
    r"(^(?:sk-|gh[pousr]_|tvly-|nvapi-|xox[baprs]-|Bearer\s+|Basic\s+))",
    re.IGNORECASE,
)



def _module_available(name: str) -> bool:
    """Check whether a module is importable, safely handling sys.modules stubs."""
    if name in sys.modules:
        return sys.modules[name] is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _hermes_version() -> str:
    """Return the Hermes version, preferring the in-tree release version.

    importlib.metadata reports whatever distribution happens to be
    installed, which can be stale or a different checkout; the version
    declared in hermes_cli matches the code that is actually running.
    """
    try:
        from hermes_cli import __version__

        if __version__:
            return str(__version__)
    except Exception:
        pass
    try:
        return importlib.metadata.version("hermes-agent")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


class DoctorOutputExistsError(FileExistsError):
    """Raised when the doctor JSON output file exists and overwrite is not allowed."""


def _resolve_hermes_home() -> Path:
    raw = os.environ.get("HERMES_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".hermes"


def redact_config_dict(obj: Any) -> Any:
    """Recursively redact sensitive keys and secret-looking string values."""
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for key, value in obj.items():
            key_str = str(key)
            if _SENSITIVE_KEY_RE.search(key_str):
                sanitized[key_str] = "[REDACTED]" if value else ""
            else:
                sanitized[key_str] = redact_config_dict(value)
        return sanitized
    if isinstance(obj, list):
        return [redact_config_dict(item) for item in obj]
    if isinstance(obj, str) and _SECRET_VALUE_RE.search(obj.strip()):
        return "[REDACTED]"
    return obj


def _load_redacted_config(config_path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not config_path.is_file():
        return None, None
    try:
        import yaml
    except ImportError:
        return None, "PyYAML is not installed; cannot parse config.yaml"
    try:
        raw_text = config_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text)
    except Exception as exc:
        return None, f"Failed to parse config.yaml: {exc}"
    if data is None:
        return {}, None
    if not isinstance(data, dict):
        return None, "config.yaml root must be a YAML mapping"
    return redact_config_dict(data), None


def collect_doctor_summary(hermes_home: Path | None = None) -> dict[str, Any]:
    """Collect a structured, secret-safe JSON diagnostics report for Hermes Agent."""
    home = Path(hermes_home) if hermes_home is not None else _resolve_hermes_home()
    config_path = home / "config.yaml"
    env_path = home / ".env"

    py_info = sys.version_info
    py_supported = py_info >= (3, 10)
    in_venv = sys.prefix != sys.base_prefix

    required_pkgs = {pkg: _module_available(pkg) for pkg in REQUIRED_PACKAGES}
    optional_pkgs = {pkg: _module_available(pkg) for pkg in OPTIONAL_PACKAGES}

    env_keys_configured = {
        var: bool(os.environ.get(var, "").strip()) for var in PROVIDER_ENV_VARS
    }

    config_summary, config_error = _load_redacted_config(config_path)

    issues: list[str] = []
    warnings: list[str] = []

    if not py_supported:
        issues.append(
            f"Python 3.10+ required (found {py_info.major}.{py_info.minor}.{py_info.micro})"
        )
    if not in_venv:
        warnings.append("Not running inside a virtual environment")

    for pkg, available in required_pkgs.items():
        if not available:
            issues.append(f"Missing required package: {pkg}")

    if config_error:
        issues.append(config_error)
    elif not config_path.is_file():
        warnings.append("config.yaml not found in HERMES_HOME")

    ok = len(issues) == 0
    return {
        "status": "ok" if ok else "issues",
        "ok": ok,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": _hermes_version(),
        "runtime": {
            "python_version": platform.python_version(),
            "python_supported": py_supported,
            "in_venv": in_venv,
            "platform": platform.system(),
        },
        "paths": {
            "hermes_home": str(home),
            "hermes_home_exists": home.is_dir(),
            "config_exists": config_path.is_file(),
            "env_exists": env_path.is_file(),
        },
        "packages": {
            "required": required_pkgs,
            "optional": optional_pkgs,
        },
        "env_keys_configured": env_keys_configured,
        "config": config_summary,
        "issues": issues,
        "warnings": warnings,
    }


def emit_doctor_json(
    output_path: str | None = None,
    hermes_home: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Generate and print (or write) the structured JSON doctor summary.

    When output_path is given and already exists, raise
    DoctorOutputExistsError unless force is true, so an existing
    report is never overwritten silently.
    """
    if output_path and not force and Path(output_path).exists():
        raise DoctorOutputExistsError(
            f"Output file already exists: {output_path} (use --force to overwrite)"
        )
    summary = collect_doctor_summary(hermes_home=hermes_home)
    rendered = json.dumps(summary, indent=2, default=str) + "\n"
    if output_path:
        target = Path(output_path)
        if target.parent and not target.parent.exists():
            raise FileNotFoundError(f"Output directory does not exist: {target.parent}")
        target.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return summary
