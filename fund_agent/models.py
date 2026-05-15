from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class LedgerPosition:
    fund_code: str
    shares: float
    cost_amount: float
    platform: str = "alipay"
    fund_name: str = ""
    buy_date: date | None = None
    target_weight: float | None = None
    manual_category: str = ""
    note: str = ""

    @property
    def cost_nav(self) -> float:
        return self.cost_amount / self.shares


@dataclass(frozen=True)
class PendingOrder:
    fund_code: str
    platform: str
    pending_buy_amount: float
    order_date: date | None = None
    fund_name: str = ""
    note: str = ""


@dataclass(frozen=True)
class TransactionRecord:
    fund_code: str
    platform: str
    trade_type: str
    trade_date: date
    confirm_date: date | None
    amount: float
    shares: float | None = None
    nav: float | None = None
    fee: float = 0.0
    status: str = "confirmed"
    source: str = "manual"
    fund_name: str = ""
    theme: str = ""
    note: str = ""


@dataclass(frozen=True)
class TargetProfile:
    fund_code: str
    fund_name: str = ""
    category: str = ""
    theme: str = ""
    aggressive_weight: float | None = None
    balanced_weight: float | None = None
    max_weight: float | None = None
    min_weight: float = 0.0
    cooldown_days: int = 2
    allow_incremental_buy: bool = True
    allow_trim: bool = True
    note: str = ""

    def resolve_weight(self, style: str) -> float | None:
        if style == "balanced":
            return self.balanced_weight if self.balanced_weight is not None else self.aggressive_weight
        return self.aggressive_weight if self.aggressive_weight is not None else self.balanced_weight


@dataclass(frozen=True)
class MarketState:
    as_of: date
    market_phase: str = "neutral"
    rotation_mode: str = "mixed"
    risk_bias: str = "neutral"
    primary_theme: str = ""
    secondary_themes: tuple[str, ...] = ()
    policy_support_score: float = 0.0
    theme_strength_map: dict[str, float] = field(default_factory=dict)
    note: str = ""


@dataclass(frozen=True)
class IndexQuote:
    symbol: str
    name: str
    latest: float | None
    pct_change: float | None
    amount_yuan: float | None
    turnover_pct: float | None
    amplitude_pct: float | None


@dataclass(frozen=True)
class QuotePositionMetrics:
    symbol: str
    name: str
    latest_close: float | None = None
    latest_pct_change: float | None = None
    latest_amount_yuan: float | None = None
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    distance_to_ma5_pct: float | None = None
    distance_to_ma10_pct: float | None = None
    distance_to_ma20_pct: float | None = None
    high_20d: float | None = None
    low_20d: float | None = None
    distance_to_20d_high_pct: float | None = None
    distance_to_20d_low_pct: float | None = None
    amount_vs_5d_pct: float | None = None
    pct_change_rank_20d: int | None = None
    consecutive_up_days: int = 0
    consecutive_down_days: int = 0
    rsi14: float | None = None
    momentum_state: str = ""
    negative_alpha_20d_pct: float | None = None
    relative_alpha_20d_pct: float | None = None
    relative_alpha_60d_pct: float | None = None
    relative_alpha_state: str = ""
    sample_size: int = 0
    warning: str = ""


@dataclass(frozen=True)
class QDIIMarketSnapshot:
    nasdaq100_latest: float | None = None
    nasdaq100_pct_change: float | None = None
    nasdaq100_time: datetime | None = None
    usdcnh_latest: float | None = None
    usdcnh_pct_change: float | None = None
    usdcny_mid_latest: float | None = None
    usdcny_mid_pct_change: float | None = None
    fx_time: datetime | None = None
    etf_discount_pct_by_fund: dict[str, float | None] = field(default_factory=dict)
    etf_iopv_by_fund: dict[str, float | None] = field(default_factory=dict)
    etf_updated_at_by_fund: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class MarketBreadth:
    total_count: int
    up_count: int
    down_count: int
    flat_count: int
    limit_up_count: int
    limit_down_count: int
    amount_total_yuan: float
    source: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class TacticalSignal:
    name: str
    source: str
    trade_date: str | None = None
    as_of: datetime | None = None
    signal: str = "neutral"
    summary: str = ""
    metrics: dict[str, float | int | str | None] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class MarketEnvironmentRating:
    state: str
    label_cn: str
    score: int
    liquidity_score: int
    sentiment_score: int
    trend_score: int
    flow_score: int | None = None
    confidence: str = "medium"
    reasons: tuple[str, ...] = ()
    blocked_actions: tuple[str, ...] = ()
    allowed_actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class MarketStage:
    stage: str
    label_cn: str
    day_count: int | None = None
    basis: tuple[str, ...] = ()
    next_confirmation_needed: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportConfidence:
    level: str
    evidence_grade: str
    missing_fields: tuple[str, ...] = ()
    degraded_sources: tuple[str, ...] = ()
    decision_limit: str = "normal"
    explanation: str = ""


@dataclass(frozen=True)
class CashProfile:
    total_plan_amount: float | None = None
    available_cash: float | None = None
    pending_buy_total: float = 0.0
    expected_cash: float | None = None
    recommended_reserve_pct: float | None = None
    recommended_reserve_amount: float | None = None
    deployment_budget: float | None = None
    cash_usage_pct: float | None = None
    source: str = "unknown"
    warning: str = ""


@dataclass(frozen=True)
class FundSignalState:
    fund_code: str
    peak_pnl_pct: float | None = None
    peak_pnl_amount: float | None = None
    consecutive_cost_break_days: int = 0
    consecutive_loss_leader_days: int = 0
    last_nav: float | None = None
    last_pnl_pct: float | None = None
    last_daily_pnl: float | None = None
    last_updated: datetime | None = None
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class PriceTrigger:
    label: str
    trigger_type: str
    operator: str
    price: float | None = None
    reference: str = ""
    action: str = ""
    note: str = ""


@dataclass(frozen=True)
class ActionSignal:
    fund_code: str
    fund_name: str
    action: str
    urgency: str = "none"
    current_signal: str = ""
    trigger_conditions: tuple[str, ...] = ()
    invalidation_conditions: tuple[str, ...] = ()
    execution_constraints: tuple[str, ...] = ()
    price_triggers: tuple[PriceTrigger, ...] = ()
    trade_cadence: str = "停止"
    qdii_execution_window: str = ""
    evidence_grade: str = "B"
    confidence: str = "medium"
    rationale: str = ""
    current_weight: float | None = None
    target_weight: float | None = None
    target_drift: float | None = None
    cost_line_distance_pct: float | None = None
    persistent_state: FundSignalState | None = None


@dataclass(frozen=True)
class ScenarioAction:
    scenario: str
    label_cn: str
    market_condition: str
    portfolio_action: str
    fund_actions: tuple[str, ...] = ()
    do_not_do: tuple[str, ...] = ()


@dataclass(frozen=True)
class StrategyProfile:
    version: str
    execution_cutoff_hour: int = 15
    latest_execute_time: str = "14:56 Asia/Shanghai"
    crowded_top3_weight: float = 0.82
    crowded_single_fund_weight: float = 0.40
    focus_fund_min_weight: float = 0.08
    market_flow_risk_on_yuan: float = 5e10
    market_flow_risk_off_yuan: float = -5e10
    northbound_risk_on_yi: float = 50.0
    northbound_risk_off_yi: float = -50.0


@dataclass(frozen=True)
class TradeExecutionObservability:
    strategy_version: str
    block_stage: str
    data_sources: dict[str, str]
    key_data_missing: tuple[str, ...] = ()
    downgrade_reasons: tuple[str, ...] = ()
    state_warnings: tuple[str, ...] = ()
    market_warnings: tuple[str, ...] = ()
    board_warnings: tuple[str, ...] = ()
    candidate_action_count: int = 0
    actionable_action_count: int = 0
    blocked_action_count: int = 0
    market_is_weak: bool = False
    structure_is_crowded: bool = False
    dominant_theme_weak: bool = False
    used_generated_targets: bool = False
    market_environment_state: str = ""
    market_stage: str = ""
    report_confidence: str = ""
    key_metrics: dict[str, float | int | str | None] = field(default_factory=dict)


@dataclass(frozen=True)
class ThemeTacticalContext:
    fund_code: str
    theme_name: str
    board_code: str | None = None
    board_name: str | None = None
    market_flow: TacticalSignal | None = None
    concept_flow: TacticalSignal | None = None
    industry_flow: TacticalSignal | None = None
    representative_flow: TacticalSignal | None = None
    proxy_etf_flow: TacticalSignal | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class BroadMarketSnapshot:
    generated_at: datetime
    indices: dict[str, IndexQuote]
    breadth: MarketBreadth | None
    total_amount_yuan: float | None
    avg_5d_amount_yuan: float | None
    amount_vs_5d_pct: float | None
    market_flow: TacticalSignal | None = None
    previous_5d_amount_yuan: dict[str, float] = field(default_factory=dict)
    theme_contexts: dict[str, ThemeTacticalContext] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    source_tag: str = "live"
    environment: MarketEnvironmentRating | None = None
    stage: MarketStage | None = None


@dataclass(frozen=True)
class FundHolding:
    stock_code: str
    stock_name: str
    nav_weight_pct: float


@dataclass(frozen=True)
class FundSnapshot:
    code: str
    name: str
    fund_type: str
    latest_nav_date: date
    latest_nav: float
    estimated_nav: float | None
    estimated_change_pct: float | None
    estimated_time: datetime | None
    managers: tuple[str, ...] = ()
    current_scale_billion: float | None = None
    buy_rate_pct: float | None = None
    min_purchase: float | None = None
    period_returns: dict[str, float | None] = field(default_factory=dict)
    cumulative_nav_history: tuple[tuple[date, float], ...] = ()
    top_holdings: tuple[FundHolding, ...] = ()

    @property
    def active_nav(self) -> float:
        return self.estimated_nav if self.estimated_nav is not None else self.latest_nav


@dataclass
class PositionReport:
    fund_code: str
    fund_name: str
    platform: str
    fund_type: str
    shares: float
    cost_amount: float
    cost_nav: float
    current_nav: float
    current_value: float
    pnl_amount: float
    pnl_pct: float
    weight: float
    latest_nav_date: date
    estimated_time: datetime | None
    managers: tuple[str, ...]
    current_scale_billion: float | None
    target_weight: float | None
    period_returns: dict[str, float | None]
    top_holdings: tuple[FundHolding, ...]
    note: str
    target_style: str = "aggressive"
    category: str = ""
    theme: str = ""


@dataclass
class PortfolioReport:
    generated_at: datetime
    ledger_path: str
    total_cost: float
    total_value: float
    total_pnl_amount: float
    total_pnl_pct: float
    positions: list[PositionReport]
    category_allocation: dict[str, float]
    platform_allocation: dict[str, float]
    manager_allocation: dict[str, float]
    stock_overlap: list[tuple[str, float]]
    risk_flags: list[str]
    suggestions: list[str]


@dataclass
class AdvisorReport:
    generated_at: datetime
    portfolio_source_path: str
    pending_orders_path: str | None
    target_source_path: str | None
    transactions_source_path: str | None
    market_state_path: str | None
    target_style: str
    analysis_mode: str
    pending_buy_total: float
    confirmed_report: PortfolioReport
    expected_report: PortfolioReport
    pending_orders: list[PendingOrder]
    target_profiles: list[TargetProfile]
    market_state: MarketState | None
    market_snapshot: BroadMarketSnapshot | None
    expected_rebalance_plan: RebalancePlan | None
    execution_warnings: list[str]
    warnings: list[str]
    diagnostics: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class RebalanceAction:
    fund_code: str
    fund_name: str
    current_weight: float
    target_weight: float
    current_value: float
    target_value: float
    gap_value: float
    buy_amount: float
    sell_amount: float
    drift: float
    note: str = ""
    blocked: bool = False
    blocked_reason: str = ""


@dataclass
class RebalancePlan:
    generated_at: datetime
    ledger_path: str
    total_value: float
    new_cash: float
    allow_sell: bool
    actions: list[RebalanceAction]
    summary: list[str]


@dataclass
class PortfolioState:
    source_path: str
    positions: list[LedgerPosition]
    pending_orders: list[PendingOrder]
    transactions: list[TransactionRecord]
    target_profiles: list[TargetProfile]
    target_style: str
    warnings: list[str]


@dataclass
class SessionArtifacts:
    summary_path: str
    advisor_report_path: str | None = None
    portfolio_report_path: str | None = None
    briefing_report_path: str | None = None
    rebalance_report_path: str | None = None


@dataclass(frozen=True)
class ExecutionRunRecord:
    run_id: str
    generated_at: datetime
    effective_time: datetime
    strategy_version: str
    portfolio_source_path: str
    pending_orders_path: str | None
    targets_source_path: str | None
    transactions_source_path: str | None
    decision: str
    confidence: str
    latest_execute_time: str
    used_generated_targets: bool
    report_path: str | None = None
    observability_path: str | None = None
    markdown: str = ""
    observability_payload: dict[str, object] = field(default_factory=dict)
    order_rows: tuple[dict[str, object], ...] = ()
    evidence_items: tuple[dict[str, object], ...] = ()
    invalidation_items: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExecutionReviewRecord:
    run_id: str
    fund_code: str
    review_stage: str
    order_status: str
    review_time: datetime
    actual_action: str = ""
    actual_amount: float | None = None
    actual_shares: float | None = None
    actual_nav: float | None = None
    trade_date: date | None = None
    confirm_date: date | None = None
    next_day_pnl_pct: float | None = None
    thesis_verdict: str = ""
    misjudgment_reason: str = ""
    verification_note: str = ""
    synced_transaction: bool = False
