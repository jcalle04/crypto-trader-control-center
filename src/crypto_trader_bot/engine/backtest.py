from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pandas as pd

from crypto_trader_bot.config.models import BotConfig, EnvSettings
from crypto_trader_bot.data.exchange_client import ExchangeClient
from crypto_trader_bot.data.market_data import ohlcv_to_frame
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.execution.types import Fill, Position
from crypto_trader_bot.strategy.signal_engine import SignalEngine


class Backtester:
    def __init__(self, config: BotConfig, settings: EnvSettings) -> None:
        self.config = config
        self.settings = settings
        self.engine = SignalEngine(config.strategy)
        self.client = ExchangeClient(settings, with_auth=False)
        self.db = TradeDatabase(settings.db_path)

    def run(self, candles: int = 1000) -> dict[str, Any]:
        balance = self.config.backtest.initial_balance_usdt
        equity_curve: list[float] = [balance]
        fills: list[Fill] = []
        positions: dict[str, Position] = {}

        fee_rate = self.config.backtest.taker_fee_bps / 10000
        slippage = self.config.backtest.slippage_bps / 10000

        for symbol in self.config.universe.symbols:
            rows = self.client.fetch_ohlcv(symbol, self.config.universe.timeframe, limit=candles)
            frame = ohlcv_to_frame(rows)
            for i in range(self.config.backtest.warmup_candles, len(frame)):
                hist = frame.iloc[: i + 1]
                price = float(hist.iloc[-1]["close"])
                pos = positions.get(symbol)
                signal = self.engine.entry_signal(symbol, hist, pos)
                if signal is None:
                    continue

                if pos is None and signal.side == "buy":
                    notional = balance * 0.1
                    if notional < self.config.execution.min_notional_usdt:
                        continue
                    qty = notional / (price * (1 + slippage))
                    fill_price = price * (1 + slippage)
                    fee = (qty * fill_price) * fee_rate
                    balance -= (qty * fill_price) + fee
                    positions[symbol] = Position(
                        symbol=symbol,
                        side="buy",
                        quantity=qty,
                        entry_price=fill_price,
                        stop_loss=signal.stop_loss,
                        take_profit=signal.take_profit,
                        opened_at=hist.index[-1].to_pydatetime(),
                    )
                    fills.append(
                        Fill(
                            symbol=symbol,
                            side="buy",
                            quantity=qty,
                            price=fill_price,
                            fee=fee,
                            timestamp=hist.index[-1].to_pydatetime(),
                            source="backtest",
                        )
                    )
                elif pos is not None and signal.side == "sell":
                    fill_price = price * (1 - slippage)
                    qty = pos.quantity
                    proceeds = qty * fill_price
                    fee = proceeds * fee_rate
                    balance += proceeds - fee
                    fills.append(
                        Fill(
                            symbol=symbol,
                            side="sell",
                            quantity=qty,
                            price=fill_price,
                            fee=fee,
                            timestamp=hist.index[-1].to_pydatetime(),
                            source="backtest",
                        )
                    )
                    del positions[symbol]
                    equity_curve.append(balance)

        open_value = 0.0
        for sym, pos in positions.items():
            ticker = self.client.fetch_ticker(sym)
            open_value += pos.quantity * float(ticker["last"])
        final_equity = balance + open_value
        equity_curve.append(final_equity)
        for fill in fills:
            self.db.insert_fill(fill, mode="backtest")
        self.db.upsert_positions("backtest", positions)
        self.db.insert_equity_snapshot(
            ts=pd.Timestamp.utcnow().to_pydatetime(),
            mode="backtest",
            balance_usdt=balance,
            equity_usdt=final_equity,
            open_positions=len(positions),
            exposure_usdt=open_value,
        )

        returns = pd.Series(equity_curve).pct_change().dropna()
        sharpe = (returns.mean() / returns.std()) * (365**0.5) if len(returns) > 1 and returns.std() > 0 else 0.0
        max_dd = _max_drawdown(pd.Series(equity_curve))

        return {
            "mode": "backtest",
            "initial_balance": self.config.backtest.initial_balance_usdt,
            "final_equity": final_equity,
            "return_pct": ((final_equity / self.config.backtest.initial_balance_usdt) - 1) * 100,
            "num_fills": len(fills),
            "sharpe": sharpe,
            "max_drawdown_pct": max_dd,
            "fills": [asdict(f) for f in fills[-200:]],
        }


def _max_drawdown(equity_curve: pd.Series) -> float:
    peak = equity_curve.cummax()
    dd = (equity_curve - peak) / peak
    return float(abs(dd.min()) * 100) if not dd.empty else 0.0
