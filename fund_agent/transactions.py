from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import TransactionRecord


VALID_TRADE_TYPES = {"buy", "sell", "dividend", "transfer_in", "transfer_out"}
VALID_STATUSES = {"pending", "confirmed", "canceled"}


def _normalize_code(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not digits:
        raise ValueError(f"invalid fund_code: {raw!r}")
    return digits.zfill(6)


def _parse_float(raw: str | None, *, field_name: str, line_no: int, required: bool = False) -> float | None:
    value = (raw or "").strip()
    if not value:
        if required:
            raise ValueError(f"line {line_no}: `{field_name}` is required")
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid number in `{field_name}`: {value!r}") from exc


def _parse_date(raw: str | None, *, field_name: str, line_no: int, required: bool = False) -> date | None:
    value = (raw or "").strip()
    if not value:
        if required:
            raise ValueError(f"line {line_no}: `{field_name}` is required")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: invalid date in `{field_name}` (expected YYYY-MM-DD): {value!r}") from exc


def load_transactions(path: str | Path) -> list[TransactionRecord]:
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"transactions file not found: {csv_path}")

    records: list[TransactionRecord] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("transactions csv is missing header row")

        for line_no, row in enumerate(reader, start=2):
            trade_type = (row.get("trade_type") or "").strip().lower()
            if trade_type not in VALID_TRADE_TYPES:
                raise ValueError(f"line {line_no}: unsupported `trade_type`: {trade_type!r}")
            status = (row.get("status") or "confirmed").strip().lower()
            if status not in VALID_STATUSES:
                raise ValueError(f"line {line_no}: unsupported `status`: {status!r}")

            amount = _parse_float(row.get("amount"), field_name="amount", line_no=line_no, required=True)
            assert amount is not None
            if amount <= 0:
                raise ValueError(f"line {line_no}: `amount` must be > 0")

            fee = _parse_float(row.get("fee"), field_name="fee", line_no=line_no) or 0.0
            shares = _parse_float(row.get("shares"), field_name="shares", line_no=line_no)
            nav = _parse_float(row.get("nav"), field_name="nav", line_no=line_no)

            records.append(
                TransactionRecord(
                    fund_code=_normalize_code(row.get("fund_code", "")),
                    platform=(row.get("platform") or "alipay").strip() or "alipay",
                    trade_type=trade_type,
                    trade_date=_parse_date(row.get("trade_date"), field_name="trade_date", line_no=line_no, required=True),
                    confirm_date=_parse_date(row.get("confirm_date"), field_name="confirm_date", line_no=line_no),
                    amount=amount,
                    shares=shares,
                    nav=nav,
                    fee=fee,
                    status=status,
                    source=(row.get("source") or "manual").strip() or "manual",
                    fund_name=(row.get("fund_name") or "").strip(),
                    theme=(row.get("theme") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )
    return records


def write_transactions_template(path: str | Path) -> Path:
    csv_path = Path(path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "fund_code",
                "platform",
                "trade_type",
                "trade_date",
                "confirm_date",
                "amount",
                "shares",
                "nav",
                "fee",
                "status",
                "source",
                "fund_name",
                "theme",
                "note",
            ],
        )
        writer.writeheader()
    return csv_path
