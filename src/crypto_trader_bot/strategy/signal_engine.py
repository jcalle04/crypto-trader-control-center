from __future__ import annotations

import math
from typing import Optional

import pandas as pd

from crypto_trader_bot.config.models import StrategyConfig
from crypto_trader_bot.execution.types import Position, TradeSignal
from crypto_trader_bot.strategy.indicators import atr, ema, rsi


class SignalEngine:
    def __init__(self, cfg: StrategyConfig) -> None:
        self.cfg = cfg

    def enrich(self, frame: pd.DataFrame) -> pd.DataFrame:
        out = frame.copy()
        out["ema_fast"] = ema(out["close"], self.cfg.trend_ema_fast)
        out["ema_slow"] = ema(out["close"], self.cfg.trend_ema_slow)
        out["rsi"] = rsi(out["close"], self.cfg.rsi_period)
        out["atr"] = atr(out, self.cfg.atr_period)
        return out

    def entry_signal(
        self, symbol: str, frame: pd.DataFrame, position: Optional[Position]
    ) -> Optional[TradeSignal]:
        if len(frame) < max(self.cfg.trend_ema_slow, self.cfg.atr_period) + 5:
            return None

        row = self.enrich(frame).iloc[-1]
        close = float(row["close"])
        atr_v = float(row["atr"])
        if math.isnan(atr_v) or atr_v <= 0:
            return None

        trend_up = row["ema_fast"] > row["ema_slow"]
        trend_down = row["ema_fast"] < row["ema_slow"]
        rsi_now = float(row["rsi"])

        if position is None:
            if trend_up and rsi_now <= self.cfg.rsi_buy:
                stop = close - (atr_v * self.cfg.atr_stop_mult)
                tp = close + (close - stop) * self.cfg.take_profit_r
                confidence = min(0.95, 0.5 + ((self.cfg.rsi_buy - rsi_now) / 100))
                return TradeSignal(
                    symbol=symbol,
                    side="buy",
                    confidence=confidence,
                    reason=f"Trend up + RSI pullback ({rsi_now:.1f})",
                    stop_loss=stop,
                    take_profit=tp,
                )
            if trend_down and rsi_now >= self.cfg.rsi_sell:
                stop = close + (atr_v * self.cfg.atr_stop_mult)
                tp = close - (stop - close) * self.cfg.take_profit_r
                confidence = min(0.95, 0.5 + ((rsi_now - self.cfg.rsi_sell) / 100))
                return TradeSignal(
                    symbol=symbol,
                    side="sell",
                    confidence=confidence,
                    reason=f"Trend down + RSI rebound ({rsi_now:.1f})",
                    stop_loss=stop,
                    take_profit=tp,
                )
            return None

        if position.side == "buy" and (close <= position.stop_loss or close >= position.take_profit):
            return TradeSignal(
                symbol=symbol,
                side="sell",
                confidence=0.99,
                reason="Exit long by stop/take-profit",
                stop_loss=position.stop_loss,
                take_profit=position.take_profit,
            )

        if position.side == "sell" and (close >= position.stop_loss or close <= position.take_profit):
            return TradeSignal(
                symbol=symbol,
                side="buy",
                confidence=0.99,
                reason="Exit short by stop/take-profit",
                stop_loss=position.stop_loss,
                take_profit=position.take_profit,
            )

        return None
