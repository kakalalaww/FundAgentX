from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import PendingOrder


def _normalize_code(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not digits:
        raise ValueError(f"invalid fund_code: {raw!r}")
    return digits.zfill(6)


def _parse_float(raw: str | None, *, field_name: str, line_no: int) -> float:
    value = (raw or "").strip()
    if not value:
        raise ValueError(f"line {line_no}: `{field_name}` is required")
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid number in `{field_name}`: {value!r}") from exc


def _parse_date(raw: str | None, *, line_no: int) -> date | None:
    value = (raw or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid date in `order_date` (expected YYYY-MM-DD): {value!r}") from exc


def load_pending_orders(path: str | Path) -> list[PendingOrder]:
    orders_path = Path(path)
    if not orders_path.exists():
        raise FileNotFoundError(f"pending orders file not found: {orders_path}")

    orders: list[PendingOrder] = []
    with orders_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("pending orders csv is missing header row")

        for line_no, row in enumerate(reader, start=2):
            fund_code = _normalize_code(row.get("fund_code", ""))
            pending_buy_amount = _parse_float(
                row.get("pending_buy_amount"),
                field_name="pending_buy_amount",
                line_no=line_no,
            )
            if pending_buy_amount <= 0:
                raise ValueError(f"line {line_no}: `pending_buy_amount` must be > 0")
            orders.append(
                PendingOrder(
                    fund_code=fund_code,
                    platform=(row.get("platform") or "alipay").strip() or "alipay",
                    pending_buy_amount=pending_buy_amount,
                    order_date=_parse_date(row.get("order_date"), line_no=line_no),
                    fund_name=(row.get("fund_name") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )
    return orders
