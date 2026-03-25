from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Optional

from crypto_trader_bot.config.models import EnvSettings, RiskConfig
from crypto_trader_bot.execution.types import Position, TradeSignal


@dataclass
class RiskDecision:
    allowed: bool
    reason: str
    quantity: float = 0.0


class RiskManager:
    def __init__(self, cfg: RiskConfig, settings: EnvSettings) -> None:
        self.cfg = cfg
        self.settings = settings
        self._current_day: date = datetime.now(tz=timezone.utc).date()
        self._daily_start_equity: Optional[float] = None
        self._consecutive_losses: int = 0

    def reset_day_if_needed(self, equity: float) -> None:
        today = datetime.now(tz=timezone.utc).date()
        if today != self._current_day:
            self._current_day = today
            self._daily_start_equity = equity
            self._consecutive_losses = 0
        if self._daily_start_equity is None:
            self._daily_start_equity = equity

    def register_trade_result(self, pnl: float) -> None:
        if pnl < 0:
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0

    def can_trade(
        self,
        signal: TradeSignal,
        equity: float,
        current_exposure_usdt: float,
        open_positions: int,
        mark_price: float,
    ) -> RiskDecision:
        self.reset_day_if_needed(equity)

        if self.settings.kill_switch:
            return RiskDecision(False, "Kill switch enabled")

        if self._daily_start_equity is not None and self._daily_start_equity > 0:
            drawdown = ((self._daily_start_equity - equity) / self._daily_start_equity) * 100
            if drawdown >= self.settings.max_daily_drawdown_pct:
                return RiskDecision(False, f"Daily drawdown limit reached ({drawdown:.2f}%)")

        if open_positions >= self.settings.max_open_positions:
            return RiskDecision(False, "Max open positions reached")

        if self._consecutive_losses >= self.cfg.stop_after_consecutive_losses:
            return RiskDecision(False, "Consecutive loss limit reached")

        if current_exposure_usdt >= equity * (self.cfg.max_exposure_pct / 100):
            return RiskDecision(False, "Portfolio max exposure reached")

        risk_amount = equity * (self.cfg.risk_per_trade_pct / 100)
        unit_risk = abs(mark_price - signal.stop_loss)
        if unit_risk <= 0:
            return RiskDecision(False, "Invalid stop-loss distance")

        qty = risk_amount / unit_risk
        max_pos_qty = (equity * (self.settings.max_position_pct / 100)) / mark_price
        qty = min(qty, max_pos_qty)

        if qty <= 0:
            return RiskDecision(False, "Quantity <= 0 after risk sizing")

        return RiskDecision(True, "Allowed", quantity=qty)


def exposure_usdt(positions: dict[str, Position], last_prices: dict[str, float]) -> float:
    total = 0.0
    for sym, p in positions.items():
        total += abs(p.quantity) * last_prices.get(sym, p.entry_price)
    return total
