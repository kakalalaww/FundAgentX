from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OcrDraftRow:
    fund_code: str
    shares: float | None
    cost_amount: float | None
    cost_nav: float | None
    platform: str
    fund_name: str
    buy_date: str
    target_weight: float | None
    manual_category: str
    note: str


def _normalize_code(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not digits:
        raise ValueError(f"invalid fund code: {raw!r}")
    return digits.zfill(6)


def _parse_float(raw: str) -> float | None:
    value = (raw or "").strip()
    if not value:
        return None
    return float(value)


def import_ocr_draft_csv(path: str | Path) -> list[OcrDraftRow]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"ocr draft not found: {p}")
    rows: list[OcrDraftRow] = []
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("ocr draft csv missing header")
        for line_no, row in enumerate(reader, start=2):
            try:
                fund_code = _normalize_code(row.get("fund_code", ""))
                shares = _parse_float(row.get("shares", ""))
                cost_amount = _parse_float(row.get("cost_amount", ""))
                cost_nav = _parse_float(row.get("cost_nav", ""))
                target_weight = _parse_float(row.get("target_weight", ""))
            except ValueError as exc:
                raise ValueError(f"line {line_no}: {exc}") from exc
            rows.append(
                OcrDraftRow(
                    fund_code=fund_code,
                    shares=shares,
                    cost_amount=cost_amount,
                    cost_nav=cost_nav,
                    platform=(row.get("platform") or "alipay").strip() or "alipay",
                    fund_name=(row.get("fund_name") or "").strip(),
                    buy_date=(row.get("buy_date") or "").strip(),
                    target_weight=target_weight,
                    manual_category=(row.get("manual_category") or "").strip(),
                    note=(row.get("note") or "ocr_draft").strip(),
                )
            )
    return rows


def write_ocr_normalized_ledger(draft_rows: list[OcrDraftRow], output_csv: str | Path) -> int:
    target = Path(output_csv)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "fund_code",
                "shares",
                "cost_amount",
                "cost_nav",
                "platform",
                "fund_name",
                "buy_date",
                "target_weight",
                "manual_category",
                "note",
            ],
        )
        writer.writeheader()
        for row in draft_rows:
            writer.writerow(
                {
                    "fund_code": row.fund_code,
                    "shares": "" if row.shares is None else f"{row.shares:.6f}",
                    "cost_amount": "" if row.cost_amount is None else f"{row.cost_amount:.2f}",
                    "cost_nav": "" if row.cost_nav is None else f"{row.cost_nav:.6f}",
                    "platform": row.platform,
                    "fund_name": row.fund_name,
                    "buy_date": row.buy_date,
                    "target_weight": "" if row.target_weight is None else f"{row.target_weight:.6f}",
                    "manual_category": row.manual_category,
                    "note": row.note,
                }
            )
    return len(draft_rows)
