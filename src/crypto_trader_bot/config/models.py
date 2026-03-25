from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class UniverseConfig(BaseModel):
    symbols: list[str]
    timeframe: str = "15m"


class StrategyConfig(BaseModel):
    name: str = "momentum_reversion"
    trend_ema_fast: int = 20
    trend_ema_slow: int = 100
    rsi_period: int = 14
    rsi_buy: float = 42.0
    rsi_sell: float = 62.0
    atr_period: int = 14
    atr_stop_mult: float = 2.2
    take_profit_r: float = 1.8


class RiskConfig(BaseModel):
    risk_per_trade_pct: float = 0.6
    max_exposure_pct: float = 40.0
    stop_after_consecutive_losses: int = 4


class ExecutionConfig(BaseModel):
    poll_seconds: int = 60
    order_type: Literal["market", "limit"] = "market"
    allow_short: bool = False
    min_notional_usdt: float = 10.0


class BacktestConfig(BaseModel):
    warmup_candles: int = 220
    slippage_bps: float = 6.0
    taker_fee_bps: float = 10.0
    initial_balance_usdt: float = 100.0


class PaperConfig(BaseModel):
    initial_balance_usdt: float = 100.0


class LiveConfig(BaseModel):
    dry_run_guard: bool = True


class NewsConfig(BaseModel):
    enabled: bool = True
    poll_seconds: int = 60
    lookback_minutes: int = 180
    block_buy_if_score_below: float = -2.0
    boost_buy_if_score_above: float = 2.0
    rss_feeds: list[str] = Field(
        default_factory=lambda: [
            "https://www.coindesk.com/arc/outboundfeeds/rss/",
            "https://cointelegraph.com/rss",
            "https://www.theblock.co/rss.xml",
            "https://decrypt.co/feed",
        ]
    )


class CopyTradeConfig(BaseModel):
    enabled: bool = True
    lookback_minutes: int = 120
    context_weight: float = 0.5
    copy_weight: float = 0.5
    min_combined_buy_score: float = 0.0
    binance_period: str = "5m"
    binance_limit: int = 30


class CopyOnlyConfig(BaseModel):
    enabled: bool = True
    initial_balance_usdt: float = 100.0
    buy_score_threshold: float = 0.8
    sell_score_threshold: float = -0.2
    stop_loss_pct: float = 2.0
    take_profit_pct: float = 3.5


class BotConfig(BaseModel):
    universe: UniverseConfig
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    backtest: BacktestConfig = Field(default_factory=BacktestConfig)
    paper: PaperConfig = Field(default_factory=PaperConfig)
    live: LiveConfig = Field(default_factory=LiveConfig)
    news: NewsConfig = Field(default_factory=NewsConfig)
    copytrade: CopyTradeConfig = Field(default_factory=CopyTradeConfig)
    copy_only: CopyOnlyConfig = Field(default_factory=CopyOnlyConfig)


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    exchange: str = "binance"
    exchange_api_key: Optional[str] = None
    exchange_api_secret: Optional[str] = None
    exchange_api_password: Optional[str] = None
    use_testnet: bool = True

    max_daily_drawdown_pct: float = 2.5
    max_position_pct: float = 15.0
    max_open_positions: int = 3
    max_slippage_bps: float = 8.0
    default_taker_fee_bps: float = 10.0
    default_maker_fee_bps: float = 8.0
    kill_switch: bool = False

    log_level: str = "INFO"
    state_dir: Path = Path("./state")
    report_dir: Path = Path("./reports")
    db_path: Path = Path("./state/trading.db")
