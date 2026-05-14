from __future__ import annotations

import csv
from pathlib import Path

from .ledger import load_ledger
from .models import LedgerPosition, TargetProfile
from .theme_registry import resolve_theme_name


def _normalize_code(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not digits:
        raise ValueError(f"invalid fund_code: {raw!r}")
    return digits.zfill(6)


def _parse_float(raw: str | None, *, field_name: str, line_no: int) -> float | None:
    value = (raw or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid number in `{field_name}`: {value!r}") from exc


def _parse_int(raw: str | None, *, field_name: str, line_no: int) -> int:
    value = (raw or "").strip()
    if not value:
        return 2
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid integer in `{field_name}`: {value!r}") from exc


def load_target_profiles(path: str | Path) -> list[TargetProfile]:
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"targets file not found: {csv_path}")

    profiles: list[TargetProfile] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("targets csv is missing header row")
        for line_no, row in enumerate(reader, start=2):
            aggressive = _parse_float(row.get("aggressive_weight"), field_name="aggressive_weight", line_no=line_no)
            balanced = _parse_float(row.get("balanced_weight"), field_name="balanced_weight", line_no=line_no)
            max_weight = _parse_float(row.get("max_weight"), field_name="max_weight", line_no=line_no)
            min_weight = _parse_float(row.get("min_weight"), field_name="min_weight", line_no=line_no) or 0.0
            profile = TargetProfile(
                fund_code=_normalize_code(row.get("fund_code", "")),
                fund_name=(row.get("fund_name") or "").strip(),
                category=(row.get("category") or "").strip(),
                theme=(row.get("theme") or "").strip(),
                aggressive_weight=aggressive,
                balanced_weight=balanced,
                max_weight=max_weight,
                min_weight=min_weight,
                cooldown_days=_parse_int(row.get("cooldown_days"), field_name="cooldown_days", line_no=line_no),
                allow_incremental_buy=((row.get("allow_incremental_buy") or "true").strip().lower() != "false"),
                allow_trim=((row.get("allow_trim") or "true").strip().lower() != "false"),
                note=(row.get("note") or "").strip(),
            )
            profiles.append(profile)
    return profiles


def validate_target_profiles(profiles: list[TargetProfile], *, style: str) -> list[str]:
    warnings: list[str] = []
    total = 0.0
    for profile in profiles:
        weight = profile.resolve_weight(style)
        if weight is None:
            warnings.append(f"{profile.fund_code} missing `{style}` target weight")
            continue
        if not (0 <= weight <= 1):
            warnings.append(f"{profile.fund_code} has invalid `{style}` target weight {weight}")
        total += weight
        if profile.max_weight is not None and weight > profile.max_weight:
            warnings.append(f"{profile.fund_code} target {weight:.2%} exceeds max_weight {profile.max_weight:.2%}")
        if weight < profile.min_weight:
            warnings.append(f"{profile.fund_code} target {weight:.2%} is below min_weight {profile.min_weight:.2%}")
    if total > 1.000001:
        warnings.append(f"{style} target sum exceeds 100%: {total:.2%}")
    return warnings


def generate_target_profiles(
    positions: list[LedgerPosition],
    *,
    style: str,
) -> list[TargetProfile]:
    total_cost = sum(item.cost_amount for item in positions) or 1.0
    profiles: list[TargetProfile] = []
    for position in positions:
        weight = position.cost_amount / total_cost
        if style == "balanced":
            aggressive_weight = min(weight, 0.30)
            balanced_weight = min(weight, 0.22)
        else:
            aggressive_weight = min(weight, 0.40)
            balanced_weight = min(weight, 0.28)
        profiles.append(
            TargetProfile(
                fund_code=position.fund_code,
                fund_name=position.fund_name,
                category=position.manual_category,
                theme=resolve_theme_name(position.fund_code, fallback=position.manual_category),
                aggressive_weight=aggressive_weight,
                balanced_weight=balanced_weight,
                max_weight=max(aggressive_weight, balanced_weight, 0.25),
                min_weight=0.0,
                cooldown_days=2,
                allow_incremental_buy=True,
                allow_trim=True,
                note="generated_from_current_holdings",
            )
        )
    return profiles


def write_target_profiles(path: str | Path, profiles: list[TargetProfile]) -> Path:
    csv_path = Path(path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "fund_code",
                "fund_name",
                "category",
                "theme",
                "aggressive_weight",
                "balanced_weight",
                "max_weight",
                "min_weight",
                "cooldown_days",
                "allow_incremental_buy",
                "allow_trim",
                "note",
            ],
        )
        writer.writeheader()
        for profile in profiles:
            writer.writerow(
                {
                    "fund_code": profile.fund_code,
                    "fund_name": profile.fund_name,
                    "category": profile.category,
                    "theme": profile.theme,
                    "aggressive_weight": "" if profile.aggressive_weight is None else f"{profile.aggressive_weight:.6f}",
                    "balanced_weight": "" if profile.balanced_weight is None else f"{profile.balanced_weight:.6f}",
                    "max_weight": "" if profile.max_weight is None else f"{profile.max_weight:.6f}",
                    "min_weight": f"{profile.min_weight:.6f}",
                    "cooldown_days": profile.cooldown_days,
                    "allow_incremental_buy": str(profile.allow_incremental_buy).lower(),
                    "allow_trim": str(profile.allow_trim).lower(),
                    "note": profile.note,
                }
            )
    return csv_path


def generate_target_profiles_from_ledger(
    ledger_path: str | Path,
    *,
    style: str,
) -> list[TargetProfile]:
    positions = load_ledger(ledger_path)
    return generate_target_profiles(positions, style=style)
