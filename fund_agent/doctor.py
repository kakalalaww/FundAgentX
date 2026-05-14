from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
from typing import Any

import requests

from .config import load_settings
from .tushare_private import check_tushare_connection, has_tushare_credentials
from .workspace_map import build_workspace_map


def run_doctor(*, live: bool = False) -> dict[str, Any]:
    settings = load_settings()
    workspace_root = Path(settings["workspace_root"])
    skills_root = Path(settings["skills"]["root"])

    result: dict[str, Any] = {
        "workspace": {
            "root": str(workspace_root),
            "exists": workspace_root.exists(),
        },
        "config": {
            "loaded": True,
            "report_dir": settings.get("report_dir"),
            "cache_dir": settings.get("cache_dir"),
            "data_sources": settings.get("data_sources", {}),
            "private_tushare_config": _path_status(workspace_root / "config" / "tushare.private.json"),
        },
        "commands": {
            "diagnose_script": _path_status(workspace_root / "scripts" / "diagnose.ps1"),
            "rebalance_script": _path_status(workspace_root / "scripts" / "rebalance.ps1"),
            "briefing_script": _path_status(workspace_root / "scripts" / "briefing.ps1"),
            "advisor_script": _path_status(workspace_root / "scripts" / "advisor.ps1"),
            "trade_execution_script": _path_status(workspace_root / "scripts" / "trade-execution.ps1"),
            "session_run_script": _path_status(workspace_root / "scripts" / "session-run.ps1"),
            "targets_init_script": _path_status(workspace_root / "scripts" / "targets-init.ps1"),
            "transactions_template_script": _path_status(workspace_root / "scripts" / "transactions-template.ps1"),
            "validate_ledger_script": _path_status(workspace_root / "scripts" / "validate-ledger.ps1"),
            "bootstrap_script": _path_status(workspace_root / "scripts" / "bootstrap.ps1"),
            "doctor_script": _path_status(workspace_root / "scripts" / "doctor.ps1"),
            "run_profile_script": _path_status(workspace_root / "scripts" / "run-profile.ps1"),
            "tushare_check_script": _path_status(workspace_root / "scripts" / "tushare-check.ps1"),
        },
        "packages": {
            "required": {
                "requests": _package_status("requests"),
                "bs4": _package_status("bs4"),
                "tushare": _package_status("tushare"),
            },
            "optional_current_env": {
                "xalpha": _package_status("xalpha"),
                "akshare": _package_status("akshare"),
            },
        },
        "venv_profiles": {},
        "skills": {},
        "environment": {},
        "network": {
            "live_check_enabled": live,
            "eastmoney": None,
            "private_tushare": None,
        },
    }

    for profile_name, relative_path in settings.get("venv_profiles", {}).items():
        venv_path = workspace_root / relative_path
        result["venv_profiles"][profile_name] = _venv_status(venv_path)

    for skill_name in settings["skills"]["required"]:
        skill_path = skills_root / skill_name
        result["skills"][skill_name] = {
            "path": str(skill_path),
            "exists": skill_path.exists(),
            "skill_md": (skill_path / "SKILL.md").exists(),
            "openai_yaml": (skill_path / "agents" / "openai.yaml").exists(),
        }

    for env_name in settings["environment"]["optional_env_vars"]:
        result["environment"][env_name] = bool(os.getenv(env_name))

    if live:
        result["network"]["eastmoney"] = _live_endpoint_status()
        if has_tushare_credentials():
            result["network"]["private_tushare"] = _live_tushare_status()

    result["workspace_map"] = build_workspace_map()
    result["summary"] = _build_summary(result)
    return result


def format_doctor_text(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("Fund Agent Doctor")
    lines.append(f"workspace_exists: {result['workspace']['exists']}")
    lines.append(f"config_loaded: {result['config']['loaded']}")
    lines.append("")
    lines.append("Commands:")
    for name, status in result["commands"].items():
        lines.append(f"- {name}: {'ok' if status['exists'] else 'missing'}")
    lines.append("")
    lines.append("Packages:")
    for group_name in ("required", "optional_current_env"):
        lines.append(f"- {group_name}:")
        for name, status in result["packages"][group_name].items():
            version = status["version"] or "not-installed"
            lines.append(f"  {name}: {'ok' if status['installed'] else 'missing'} ({version})")
    lines.append("")
    lines.append("Virtualenv Profiles:")
    for name, status in result["venv_profiles"].items():
        packages = status.get("packages", {})
        notes = []
        for package_name, package_status in packages.items():
            if package_status["installed"]:
                notes.append(f"{package_name}:{package_status['version'] or 'ok'}")
        package_text = ", ".join(notes) if notes else "no optional packages detected"
        lines.append(f"- {name}: {'ok' if status['exists'] else 'missing'} ({package_text})")
    lines.append("")
    lines.append("Skills:")
    for name, status in result["skills"].items():
        ok = status["exists"] and status["skill_md"] and status["openai_yaml"]
        lines.append(f"- {name}: {'ok' if ok else 'incomplete'}")
    lines.append("")
    lines.append("Environment:")
    for name, present in result["environment"].items():
        lines.append(f"- {name}: {'set' if present else 'unset'}")
    if result["network"]["live_check_enabled"]:
        lines.append("")
        network = result["network"]["eastmoney"]
        if network is None:
            lines.append("Network:")
            lines.append("- eastmoney: skipped")
        else:
            lines.append("Network:")
            lines.append(
                f"- eastmoney: {'ok' if network['ok'] else 'failed'}"
                f" ({network.get('status_code', 'n/a')})"
            )
            private_tushare = result["network"]["private_tushare"]
            if private_tushare is None:
                lines.append("- private_tushare: skipped")
            else:
                lines.append(
                    f"- private_tushare: {'ok' if private_tushare['ok'] else 'failed'}"
                    f" ({private_tushare.get('http_url', 'n/a')})"
                )
    lines.append("")
    lines.append("Summary:")
    for item in result["summary"]:
        lines.append(f"- {item}")
    workspace_map = result.get("workspace_map") or {}
    routing_matrix = workspace_map.get("routing_matrix") or []
    if routing_matrix:
        lines.append("")
        lines.append("Recommended Routes:")
        for item in routing_matrix:
            lines.append(f"- {item['intent']}: {item['preferred']}")
    tushare_map = (workspace_map.get("tushare_integration") or {})
    integrated = tushare_map.get("integrated_execution_gate") or []
    probe_only = tushare_map.get("probe_only") or []
    if integrated or probe_only:
        lines.append("")
        lines.append("Tushare Routing:")
        if integrated:
            active_names = ", ".join(item["endpoint"] for item in integrated)
            lines.append(f"- active_execution_gate: {active_names}")
        if probe_only:
            probe_names = ", ".join(item["endpoint"] for item in probe_only)
            lines.append(f"- probe_only: {probe_names}")
    return "\n".join(lines)


def _package_status(name: str) -> dict[str, Any]:
    spec = importlib.util.find_spec(name)
    if spec is None:
        return {"installed": False, "version": None}
    try:
        module = __import__(name)
        version = getattr(module, "__version__", None)
    except Exception:
        version = None
    return {"installed": True, "version": version}


def _path_status(path: Path) -> dict[str, Any]:
    return {"path": str(path), "exists": path.exists()}


def _live_endpoint_status() -> dict[str, Any]:
    try:
        response = requests.get(
            "https://fundgz.1234567.com.cn/js/161725.js",
            timeout=10,
            headers={"Referer": "https://fund.eastmoney.com/"},
        )
        ok = response.ok and "jsonpgz(" in response.text
        return {"ok": ok, "status_code": response.status_code}
    except requests.RequestException as exc:
        return {"ok": False, "error": str(exc)}


def _live_tushare_status() -> dict[str, Any]:
    try:
        result = check_tushare_connection()
        return result
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _venv_status(venv_path: Path) -> dict[str, Any]:
    python_path = venv_path / "Scripts" / "python.exe"
    status: dict[str, Any] = {
        "path": str(venv_path),
        "exists": python_path.exists(),
        "python": str(python_path),
        "packages": {},
    }
    if not python_path.exists():
        return status

    for package_name in ("xalpha", "akshare"):
        status["packages"][package_name] = _python_package_status(python_path, package_name)
    return status


def _python_package_status(python_path: Path, package_name: str) -> dict[str, Any]:
    script = (
        "import importlib.metadata, importlib.util, json; "
        f"spec = importlib.util.find_spec('{package_name}'); "
        "installed = spec is not None; "
        f"version = importlib.metadata.version('{package_name}') if installed else None; "
        "print(json.dumps({'installed': installed, 'version': version}))"
    )
    try:
        completed = subprocess.run(
            [str(python_path), "-c", script],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(completed.stdout.strip())
    except Exception:
        return {"installed": False, "version": None}


def _build_summary(result: dict[str, Any]) -> list[str]:
    summary: list[str] = []
    required_packages = result["packages"]["required"]
    optional_packages = result["packages"]["optional_current_env"]

    if all(item["installed"] for item in required_packages.values()):
        summary.append("Base runtime is ready.")
    else:
        summary.append("Base runtime is incomplete; install required packages first.")

    missing_skills = [
        name
        for name, status in result["skills"].items()
        if not (status["exists"] and status["skill_md"] and status["openai_yaml"])
    ]
    if not missing_skills:
        summary.append("All required persistent fund skills are installed.")
    else:
        summary.append(f"Missing or incomplete skills: {', '.join(missing_skills)}.")

    available_optional = [name for name, status in optional_packages.items() if status["installed"]]
    profile_optional: list[str] = []
    for profile_name, profile in result["venv_profiles"].items():
        for package_name, package_status in profile.get("packages", {}).items():
            if package_status["installed"]:
                profile_optional.append(f"{package_name} via {profile_name}")
    if available_optional or profile_optional:
        summary.append(
            "Optional enhancers available: "
            + ", ".join(available_optional + profile_optional)
            + "."
        )
    else:
        summary.append("Optional enhancers xalpha and akshare are not installed yet.")

    configured_env = [name for name, present in result["environment"].items() if present]
    private_tushare_config = result["config"].get("private_tushare_config", {}).get("exists", False)
    if configured_env and private_tushare_config:
        summary.append(
            "Private Tushare workspace config is present; premium environment variables also present: "
            + ", ".join(configured_env)
            + "."
        )
    elif configured_env:
        summary.append(f"Optional premium environment variables present: {', '.join(configured_env)}.")
    elif private_tushare_config:
        summary.append("Private Tushare workspace config is present.")
    else:
        summary.append("No premium connector environment variables are configured yet.")
    return summary


if __name__ == "__main__":
    report = run_doctor(live=True)
    print(format_doctor_text(report))
    print(json.dumps(report, ensure_ascii=False, indent=2))
