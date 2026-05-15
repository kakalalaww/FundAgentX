from __future__ import annotations

import csv
import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .ledger import load_ledger
from .models import (
    ExecutionReviewRecord,
    ExecutionRunRecord,
    FundSignalState,
    LedgerPosition,
    PositionReport,
    TargetProfile,
    TransactionRecord,
)
from .targets import load_target_profiles
from .transactions import load_transactions


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ledger_positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code TEXT NOT NULL,
    shares REAL NOT NULL,
    cost_amount REAL NOT NULL,
    platform TEXT NOT NULL DEFAULT 'alipay',
    fund_name TEXT NOT NULL DEFAULT '',
    buy_date TEXT,
    target_weight REAL,
    manual_category TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ledger_positions_code ON ledger_positions(fund_code);

CREATE TABLE IF NOT EXISTS transaction_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'alipay',
    trade_type TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    confirm_date TEXT,
    amount REAL NOT NULL,
    shares REAL,
    nav REAL,
    fee REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'confirmed',
    source TEXT NOT NULL DEFAULT 'manual',
    fund_name TEXT NOT NULL DEFAULT '',
    theme TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_transaction_records_code ON transaction_records(fund_code);
CREATE INDEX IF NOT EXISTS idx_transaction_records_trade_date ON transaction_records(trade_date);

CREATE TABLE IF NOT EXISTS target_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code TEXT NOT NULL,
    fund_name TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    theme TEXT NOT NULL DEFAULT '',
    aggressive_weight REAL,
    balanced_weight REAL,
    max_weight REAL,
    min_weight REAL NOT NULL DEFAULT 0,
    cooldown_days INTEGER NOT NULL DEFAULT 2,
    allow_incremental_buy INTEGER NOT NULL DEFAULT 1,
    allow_trim INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_target_profiles_code ON target_profiles(fund_code);

CREATE TABLE IF NOT EXISTS execution_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL UNIQUE,
    generated_at TEXT NOT NULL,
    effective_time TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    portfolio_source_path TEXT NOT NULL,
    pending_orders_path TEXT,
    targets_source_path TEXT,
    transactions_source_path TEXT,
    decision TEXT NOT NULL,
    confidence TEXT NOT NULL,
    latest_execute_time TEXT NOT NULL,
    used_generated_targets INTEGER NOT NULL DEFAULT 0,
    report_path TEXT,
    observability_path TEXT,
    markdown TEXT NOT NULL DEFAULT '',
    observability_payload TEXT NOT NULL DEFAULT '{}',
    order_rows_json TEXT NOT NULL DEFAULT '[]',
    evidence_items_json TEXT NOT NULL DEFAULT '[]',
    invalidation_items_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_execution_runs_effective_time ON execution_runs(effective_time);

CREATE TABLE IF NOT EXISTS execution_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    fund_code TEXT NOT NULL,
    review_stage TEXT NOT NULL,
    order_status TEXT NOT NULL,
    review_time TEXT NOT NULL,
    actual_action TEXT NOT NULL DEFAULT '',
    actual_amount REAL,
    actual_shares REAL,
    actual_nav REAL,
    trade_date TEXT,
    confirm_date TEXT,
    next_day_pnl_pct REAL,
    thesis_verdict TEXT NOT NULL DEFAULT '',
    misjudgment_reason TEXT NOT NULL DEFAULT '',
    verification_note TEXT NOT NULL DEFAULT '',
    synced_transaction INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_execution_reviews_run_id ON execution_reviews(run_id);

CREATE TABLE IF NOT EXISTS portfolio_signal_state (
    fund_code TEXT PRIMARY KEY,
    peak_pnl_pct REAL,
    peak_pnl_amount REAL,
    consecutive_cost_break_days INTEGER NOT NULL DEFAULT 0,
    consecutive_loss_leader_days INTEGER NOT NULL DEFAULT 0,
    last_nav REAL,
    last_pnl_pct REAL,
    last_daily_pnl REAL,
    last_updated TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _finalize(conn: sqlite3.Connection) -> None:
    conn.commit()
    conn.close()


def init_ledger_db(db_path: str | Path) -> None:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
    finally:
        _finalize(conn)


def import_csv_to_db(csv_path: str | Path, db_path: str | Path, *, replace: bool = True) -> int:
    positions = load_ledger(csv_path)
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        if replace:
            conn.execute("DELETE FROM ledger_positions")
        conn.executemany(
            """
            INSERT INTO ledger_positions (
                fund_code, shares, cost_amount, platform, fund_name, buy_date,
                target_weight, manual_category, note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p.fund_code,
                    p.shares,
                    p.cost_amount,
                    p.platform,
                    p.fund_name,
                    p.buy_date.isoformat() if p.buy_date else None,
                    p.target_weight,
                    p.manual_category,
                    p.note,
                    now,
                    now,
                )
                for p in positions
            ],
        )
    finally:
        _finalize(conn)
    return len(positions)


def import_transactions_to_db(csv_path: str | Path, db_path: str | Path, *, replace: bool = True) -> int:
    records = load_transactions(csv_path)
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        if replace:
            conn.execute("DELETE FROM transaction_records")
        conn.executemany(
            """
            INSERT INTO transaction_records (
                fund_code, platform, trade_type, trade_date, confirm_date, amount,
                shares, nav, fee, status, source, fund_name, theme, note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    item.fund_code,
                    item.platform,
                    item.trade_type,
                    item.trade_date.isoformat(),
                    item.confirm_date.isoformat() if item.confirm_date else None,
                    item.amount,
                    item.shares,
                    item.nav,
                    item.fee,
                    item.status,
                    item.source,
                    item.fund_name,
                    item.theme,
                    item.note,
                    now,
                    now,
                )
                for item in records
            ],
        )
    finally:
        _finalize(conn)
    return len(records)


def import_targets_to_db(csv_path: str | Path, db_path: str | Path, *, replace: bool = True) -> int:
    profiles = load_target_profiles(csv_path)
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        if replace:
            conn.execute("DELETE FROM target_profiles")
        conn.executemany(
            """
            INSERT INTO target_profiles (
                fund_code, fund_name, category, theme, aggressive_weight, balanced_weight,
                max_weight, min_weight, cooldown_days, allow_incremental_buy, allow_trim, note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    item.fund_code,
                    item.fund_name,
                    item.category,
                    item.theme,
                    item.aggressive_weight,
                    item.balanced_weight,
                    item.max_weight,
                    item.min_weight,
                    item.cooldown_days,
                    1 if item.allow_incremental_buy else 0,
                    1 if item.allow_trim else 0,
                    item.note,
                    now,
                    now,
                )
                for item in profiles
            ],
        )
    finally:
        _finalize(conn)
    return len(profiles)


def upsert_execution_run(record: ExecutionRunRecord, db_path: str | Path) -> None:
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            """
            INSERT INTO execution_runs (
                run_id, generated_at, effective_time, strategy_version, portfolio_source_path,
                pending_orders_path, targets_source_path, transactions_source_path, decision, confidence,
                latest_execute_time, used_generated_targets, report_path, observability_path, markdown,
                observability_payload, order_rows_json, evidence_items_json, invalidation_items_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                generated_at=excluded.generated_at,
                effective_time=excluded.effective_time,
                strategy_version=excluded.strategy_version,
                portfolio_source_path=excluded.portfolio_source_path,
                pending_orders_path=excluded.pending_orders_path,
                targets_source_path=excluded.targets_source_path,
                transactions_source_path=excluded.transactions_source_path,
                decision=excluded.decision,
                confidence=excluded.confidence,
                latest_execute_time=excluded.latest_execute_time,
                used_generated_targets=excluded.used_generated_targets,
                report_path=excluded.report_path,
                observability_path=excluded.observability_path,
                markdown=excluded.markdown,
                observability_payload=excluded.observability_payload,
                order_rows_json=excluded.order_rows_json,
                evidence_items_json=excluded.evidence_items_json,
                invalidation_items_json=excluded.invalidation_items_json,
                updated_at=excluded.updated_at
            """,
            (
                record.run_id,
                record.generated_at.isoformat(sep=" ", timespec="seconds"),
                record.effective_time.isoformat(sep=" ", timespec="seconds"),
                record.strategy_version,
                record.portfolio_source_path,
                record.pending_orders_path,
                record.targets_source_path,
                record.transactions_source_path,
                record.decision,
                record.confidence,
                record.latest_execute_time,
                1 if record.used_generated_targets else 0,
                record.report_path,
                record.observability_path,
                record.markdown,
                json.dumps(record.observability_payload, ensure_ascii=False),
                json.dumps(list(record.order_rows), ensure_ascii=False),
                json.dumps(list(record.evidence_items), ensure_ascii=False),
                json.dumps(list(record.invalidation_items), ensure_ascii=False),
                now,
                now,
            ),
        )
    finally:
        _finalize(conn)


def insert_execution_review(record: ExecutionReviewRecord, db_path: str | Path) -> None:
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            """
            INSERT INTO execution_reviews (
                run_id, fund_code, review_stage, order_status, review_time, actual_action,
                actual_amount, actual_shares, actual_nav, trade_date, confirm_date, next_day_pnl_pct,
                thesis_verdict, misjudgment_reason, verification_note, synced_transaction, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.run_id,
                record.fund_code,
                record.review_stage,
                record.order_status,
                record.review_time.isoformat(sep=" ", timespec="seconds"),
                record.actual_action,
                record.actual_amount,
                record.actual_shares,
                record.actual_nav,
                record.trade_date.isoformat() if record.trade_date else None,
                record.confirm_date.isoformat() if record.confirm_date else None,
                record.next_day_pnl_pct,
                record.thesis_verdict,
                record.misjudgment_reason,
                record.verification_note,
                1 if record.synced_transaction else 0,
                now,
                now,
            ),
        )
    finally:
        _finalize(conn)


def load_signal_states_from_db(db_path: str | Path) -> dict[str, FundSignalState]:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        rows = conn.execute(
            """
            SELECT fund_code, peak_pnl_pct, peak_pnl_amount, consecutive_cost_break_days,
                   consecutive_loss_leader_days, last_nav, last_pnl_pct, last_daily_pnl,
                   last_updated, payload_json
            FROM portfolio_signal_state
            ORDER BY fund_code ASC
            """
        ).fetchall()
    finally:
        conn.close()
    states: dict[str, FundSignalState] = {}
    for row in rows:
        payload: dict[str, object]
        try:
            raw_payload = json.loads(row["payload_json"] or "{}")
            payload = raw_payload if isinstance(raw_payload, dict) else {}
        except json.JSONDecodeError:
            payload = {}
        states[row["fund_code"]] = FundSignalState(
            fund_code=row["fund_code"],
            peak_pnl_pct=float(row["peak_pnl_pct"]) if row["peak_pnl_pct"] is not None else None,
            peak_pnl_amount=float(row["peak_pnl_amount"]) if row["peak_pnl_amount"] is not None else None,
            consecutive_cost_break_days=int(row["consecutive_cost_break_days"] or 0),
            consecutive_loss_leader_days=int(row["consecutive_loss_leader_days"] or 0),
            last_nav=float(row["last_nav"]) if row["last_nav"] is not None else None,
            last_pnl_pct=float(row["last_pnl_pct"]) if row["last_pnl_pct"] is not None else None,
            last_daily_pnl=float(row["last_daily_pnl"]) if row["last_daily_pnl"] is not None else None,
            last_updated=datetime.fromisoformat(row["last_updated"]) if row["last_updated"] else None,
            payload=payload,
        )
    return states


def upsert_signal_states(states: dict[str, FundSignalState] | list[FundSignalState], db_path: str | Path) -> None:
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    items = list(states.values()) if isinstance(states, dict) else list(states)
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.executemany(
            """
            INSERT INTO portfolio_signal_state (
                fund_code, peak_pnl_pct, peak_pnl_amount, consecutive_cost_break_days,
                consecutive_loss_leader_days, last_nav, last_pnl_pct, last_daily_pnl,
                last_updated, payload_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fund_code) DO UPDATE SET
                peak_pnl_pct=excluded.peak_pnl_pct,
                peak_pnl_amount=excluded.peak_pnl_amount,
                consecutive_cost_break_days=excluded.consecutive_cost_break_days,
                consecutive_loss_leader_days=excluded.consecutive_loss_leader_days,
                last_nav=excluded.last_nav,
                last_pnl_pct=excluded.last_pnl_pct,
                last_daily_pnl=excluded.last_daily_pnl,
                last_updated=excluded.last_updated,
                payload_json=excluded.payload_json,
                updated_at=excluded.updated_at
            """,
            [
                (
                    item.fund_code,
                    item.peak_pnl_pct,
                    item.peak_pnl_amount,
                    int(item.consecutive_cost_break_days),
                    int(item.consecutive_loss_leader_days),
                    item.last_nav,
                    item.last_pnl_pct,
                    item.last_daily_pnl,
                    (item.last_updated or datetime.now()).isoformat(sep=" ", timespec="seconds"),
                    json.dumps(item.payload, ensure_ascii=False),
                    now,
                    now,
                )
                for item in items
            ],
        )
    finally:
        _finalize(conn)


def update_signal_states_from_reports(
    reports: list[PositionReport],
    *,
    daily_pnl_by_code: dict[str, float] | None = None,
    confirmed_nav_by_code: dict[str, float] | None = None,
    db_path: str | Path,
    as_of: datetime | None = None,
) -> dict[str, FundSignalState]:
    previous = load_signal_states_from_db(db_path)
    daily_pnl = daily_pnl_by_code or {}
    min_daily_pnl = min((value for value in daily_pnl.values() if value < 0), default=None)
    updated_at = as_of or datetime.now()
    updated: dict[str, FundSignalState] = {}
    for report in reports:
        prior = previous.get(report.fund_code)
        same_day_update = bool(prior and prior.last_updated and prior.last_updated.date() == updated_at.date())
        legacy_same_day_state = bool(same_day_update and prior and "confirmed_nav" not in prior.payload)
        pnl_pct = report.pnl_pct * 100.0
        peak_pnl_pct = pnl_pct
        if prior is not None and prior.peak_pnl_pct is not None:
            peak_pnl_pct = max(peak_pnl_pct, prior.peak_pnl_pct)
        peak_pnl_amount = report.pnl_amount
        if prior is not None and prior.peak_pnl_amount is not None:
            peak_pnl_amount = max(peak_pnl_amount, prior.peak_pnl_amount)
        confirmed_nav = (confirmed_nav_by_code or {}).get(report.fund_code, report.current_nav)
        cost_break_days = 0
        if confirmed_nav < report.cost_nav:
            previous_break_days = prior.consecutive_cost_break_days if prior else 0
            if same_day_update:
                cost_break_days = 1 if legacy_same_day_state else max(previous_break_days, 1)
            else:
                cost_break_days = previous_break_days + 1
        current_daily_pnl = daily_pnl.get(report.fund_code)
        is_loss_leader = min_daily_pnl is not None and current_daily_pnl == min_daily_pnl
        if is_loss_leader:
            previous_loss_leader_days = prior.consecutive_loss_leader_days if prior else 0
            if same_day_update:
                loss_leader_days = 1 if legacy_same_day_state else max(previous_loss_leader_days, 1)
            else:
                loss_leader_days = previous_loss_leader_days + 1
        else:
            loss_leader_days = 0
        updated[report.fund_code] = FundSignalState(
            fund_code=report.fund_code,
            peak_pnl_pct=peak_pnl_pct,
            peak_pnl_amount=peak_pnl_amount,
            consecutive_cost_break_days=cost_break_days,
            consecutive_loss_leader_days=loss_leader_days,
            last_nav=confirmed_nav,
            last_pnl_pct=pnl_pct,
            last_daily_pnl=current_daily_pnl,
            last_updated=updated_at,
            payload={
                "fund_name": report.fund_name,
                "current_weight": report.weight,
                "cost_nav": report.cost_nav,
                "confirmed_nav": confirmed_nav,
                "current_value": report.current_value,
                "is_loss_leader": is_loss_leader,
            },
        )
    upsert_signal_states(updated, db_path)
    return updated


def load_positions_from_db(db_path: str | Path) -> list[LedgerPosition]:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        rows = conn.execute(
            """
            SELECT fund_code, shares, cost_amount, platform, fund_name, buy_date,
                   target_weight, manual_category, note
            FROM ledger_positions
            ORDER BY id ASC
            """
        ).fetchall()
    finally:
        conn.close()
    positions: list[LedgerPosition] = []
    for row in rows:
        positions.append(
            LedgerPosition(
                fund_code=row["fund_code"],
                shares=float(row["shares"]),
                cost_amount=float(row["cost_amount"]),
                platform=row["platform"] or "alipay",
                fund_name=row["fund_name"] or "",
                buy_date=date.fromisoformat(row["buy_date"]) if row["buy_date"] else None,
                target_weight=float(row["target_weight"]) if row["target_weight"] is not None else None,
                manual_category=row["manual_category"] or "",
                note=row["note"] or "",
            )
        )
    return positions


def load_transactions_from_db(db_path: str | Path) -> list[TransactionRecord]:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        rows = conn.execute(
            """
            SELECT fund_code, platform, trade_type, trade_date, confirm_date, amount,
                   shares, nav, fee, status, source, fund_name, theme, note
            FROM transaction_records
            ORDER BY trade_date ASC, id ASC
            """
        ).fetchall()
    finally:
        conn.close()
    records: list[TransactionRecord] = []
    for row in rows:
        records.append(
            TransactionRecord(
                fund_code=row["fund_code"],
                platform=row["platform"] or "alipay",
                trade_type=row["trade_type"],
                trade_date=date.fromisoformat(row["trade_date"]),
                confirm_date=date.fromisoformat(row["confirm_date"]) if row["confirm_date"] else None,
                amount=float(row["amount"]),
                shares=float(row["shares"]) if row["shares"] is not None else None,
                nav=float(row["nav"]) if row["nav"] is not None else None,
                fee=float(row["fee"] or 0.0),
                status=row["status"] or "confirmed",
                source=row["source"] or "manual",
                fund_name=row["fund_name"] or "",
                theme=row["theme"] or "",
                note=row["note"] or "",
            )
        )
    return records


def load_target_profiles_from_db(db_path: str | Path) -> list[TargetProfile]:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        rows = conn.execute(
            """
            SELECT fund_code, fund_name, category, theme, aggressive_weight, balanced_weight,
                   max_weight, min_weight, cooldown_days, allow_incremental_buy, allow_trim, note
            FROM target_profiles
            ORDER BY id ASC
            """
        ).fetchall()
    finally:
        conn.close()
    profiles: list[TargetProfile] = []
    for row in rows:
        profiles.append(
            TargetProfile(
                fund_code=row["fund_code"],
                fund_name=row["fund_name"] or "",
                category=row["category"] or "",
                theme=row["theme"] or "",
                aggressive_weight=float(row["aggressive_weight"]) if row["aggressive_weight"] is not None else None,
                balanced_weight=float(row["balanced_weight"]) if row["balanced_weight"] is not None else None,
                max_weight=float(row["max_weight"]) if row["max_weight"] is not None else None,
                min_weight=float(row["min_weight"] or 0.0),
                cooldown_days=int(row["cooldown_days"] or 2),
                allow_incremental_buy=bool(row["allow_incremental_buy"]),
                allow_trim=bool(row["allow_trim"]),
                note=row["note"] or "",
            )
        )
    return profiles


def export_db_to_csv(db_path: str | Path, csv_path: str | Path) -> int:
    positions = load_positions_from_db(db_path)
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "fund_code",
                "shares",
                "cost_amount",
                "platform",
                "fund_name",
                "buy_date",
                "target_weight",
                "manual_category",
                "note",
            ],
        )
        writer.writeheader()
        for p in positions:
            writer.writerow(
                {
                    "fund_code": p.fund_code,
                    "shares": f"{p.shares:.6f}",
                    "cost_amount": f"{p.cost_amount:.2f}",
                    "platform": p.platform,
                    "fund_name": p.fund_name,
                    "buy_date": p.buy_date.isoformat() if p.buy_date else "",
                    "target_weight": "" if p.target_weight is None else f"{p.target_weight:.6f}",
                    "manual_category": p.manual_category,
                    "note": p.note,
                }
            )
    return len(positions)


def get_db_stats(db_path: str | Path) -> dict[str, int]:
    conn = _connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        return {
            "positions": int(conn.execute("SELECT COUNT(*) FROM ledger_positions").fetchone()[0]),
            "transactions": int(conn.execute("SELECT COUNT(*) FROM transaction_records").fetchone()[0]),
            "targets": int(conn.execute("SELECT COUNT(*) FROM target_profiles").fetchone()[0]),
            "execution_runs": int(conn.execute("SELECT COUNT(*) FROM execution_runs").fetchone()[0]),
            "execution_reviews": int(conn.execute("SELECT COUNT(*) FROM execution_reviews").fetchone()[0]),
            "signal_states": int(conn.execute("SELECT COUNT(*) FROM portfolio_signal_state").fetchone()[0]),
        }
    finally:
        conn.close()
