from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import LedgerPosition


def _parse_float(raw: str | None, *, field_name: str, line_no: int) -> float | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid number in `{field_name}`: {value!r}") from exc


def _parse_date(raw: str | None, *, field_name: str, line_no: int) -> date | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid date in `{field_name}` (expected YYYY-MM-DD): {value!r}") from exc


def _normalize_code(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not digits:
        raise ValueError(f"invalid fund_code: {raw!r}")
    return digits.zfill(6)


def load_ledger(path: str | Path) -> list[LedgerPosition]:
    ledger_path = Path(path)
    if not ledger_path.exists():
        raise FileNotFoundError(f"ledger not found: {ledger_path}")

    positions: list[LedgerPosition] = []
    with ledger_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("ledger csv is missing header row")

        seen_codes: set[str] = set()
        for line_no, row in enumerate(reader, start=2):
            fund_code = _normalize_code(row.get("fund_code", ""))
            shares = _parse_float(row.get("shares"), field_name="shares", line_no=line_no)
            cost_amount = _parse_float(row.get("cost_amount"), field_name="cost_amount", line_no=line_no)
            cost_nav = _parse_float(row.get("cost_nav"), field_name="cost_nav", line_no=line_no)

            if shares is None and cost_amount is not None and cost_nav is not None:
                shares = cost_amount / cost_nav
            if cost_amount is None and shares is not None and cost_nav is not None:
                cost_amount = shares * cost_nav

            if shares is None or cost_amount is None:
                raise ValueError(
                    f"line {line_no}: requires fund_code plus shares/cost_amount or cost_nav fallback"
                )
            if shares <= 0:
                raise ValueError(f"line {line_no}: `shares` must be > 0")
            if cost_amount <= 0:
                raise ValueError(f"line {line_no}: `cost_amount` must be > 0")

            target_weight = _parse_float(row.get("target_weight"), field_name="target_weight", line_no=line_no)
            if target_weight is not None and not (0 <= target_weight <= 1):
                raise ValueError(f"line {line_no}: `target_weight` must be in [0, 1]")

            if fund_code in seen_codes:
                raise ValueError(f"line {line_no}: duplicate `fund_code` detected: {fund_code}")
            seen_codes.add(fund_code)

            positions.append(
                LedgerPosition(
                    fund_code=fund_code,
                    shares=shares,
                    cost_amount=cost_amount,
                    platform=(row.get("platform") or "alipay").strip() or "alipay",
                    fund_name=(row.get("fund_name") or "").strip(),
                    buy_date=_parse_date(row.get("buy_date"), field_name="buy_date", line_no=line_no),
                    target_weight=target_weight,
                    manual_category=(row.get("manual_category") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )

    if not positions:
        raise ValueError("ledger is empty")

    return positions
