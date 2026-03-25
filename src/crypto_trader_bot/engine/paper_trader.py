from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from rich.console import Console

from crypto_trader_bot.config.models import BotConfig, EnvSettings
from crypto_trader_bot.data.exchange_client import ExchangeClient
from crypto_trader_bot.data.market_data import now_utc, ohlcv_to_frame
from crypto_trader_bot.copytrade.engine import CopyTradeEngine
from crypto_trader_bot.engine.state_store import StateStore
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.execution.types import Fill, Position
from crypto_trader_bot.news.engine import NewsEngine
from crypto_trader_bot.risk.risk_manager import RiskManager, exposure_usdt
from crypto_trader_bot.strategy.signal_engine import SignalEngine


class PaperTrader:
    def __init__(self, config: BotConfig, settings: EnvSettings) -> None:
        self.cfg = config
        self.settings = settings
        self.client = ExchangeClient(settings, with_auth=False)
        self.signals = SignalEngine(config.strategy)
        self.risk = RiskManager(config.risk, settings)
        self.console = Console()
        self.store = StateStore(settings.state_dir)
        self.db = TradeDatabase(settings.db_path)
        self.news = NewsEngine(config, self.db)
        self.copytrade = CopyTradeEngine(config, self.db)

        raw = self.store.load()
        self.balance = raw["balance_usdt"] or config.paper.initial_balance_usdt
        self.positions: dict[str, Position] = {}
        self.fills: list[Fill] = []

        for sym, p in raw.get("positions", {}).items():
            self.positions[sym] = Position(
                symbol=sym,
                side=p["side"],
                quantity=float(p["quantity"]),
                entry_price=float(p["entry_price"]),
                stop_loss=float(p["stop_loss"]),
                take_profit=float(p["take_profit"]),
                opened_at=datetime.fromisoformat(p["opened_at"]),
            )

        for f in raw.get("fills", []):
            self.fills.append(
                Fill(
                    symbol=f["symbol"],
                    side=f["side"],
                    quantity=float(f["quantity"]),
                    price=float(f["price"]),
                    fee=float(f["fee"]),
                    timestamp=datetime.fromisoformat(f["timestamp"]),
                    source="paper",
                )
            )

    def step(self) -> dict[str, Any]:
        news_stats = self.news.ingest_once()
        copy_stats = self.copytrade.ingest_once()
        prices: dict[str, float] = {}
        for symbol in self.cfg.universe.symbols:
            rows = self.client.fetch_ohlcv(symbol, self.cfg.universe.timeframe, limit=350)
            frame = ohlcv_to_frame(rows)
            price = float(frame.iloc[-1]["close"])
            prices[symbol] = price

            current_position = self.positions.get(symbol)
            signal = self.signals.entry_signal(symbol, frame, current_position)
            if signal is None:
                continue

            if current_position is None and signal.side == "buy":
                news_score = self.news.symbol_score(symbol, lookback_minutes=self.cfg.news.lookback_minutes)
                copy_score = self.copytrade.symbol_score(
                    symbol, lookback_minutes=self.cfg.copytrade.lookback_minutes
                )
                combined_score = self.copytrade.combined_decision_score(
                    technical_score=1.0,
                    context_score=news_score,
                    copy_score=copy_score,
                )
                if news_score <= self.cfg.news.block_buy_if_score_below:
                    self.console.log(
                        f"[yellow]Skip {symbol}: negative news score {news_score:.2f}[/yellow]"
                    )
                    continue
                if combined_score < self.cfg.copytrade.min_combined_buy_score:
                    self.console.log(
                        f"[yellow]Skip {symbol}: combined score {combined_score:.2f} "
                        f"(news={news_score:.2f}, copy={copy_score:.2f})[/yellow]"
                    )
                    continue
                decision = self.risk.can_trade(
                    signal,
                    equity=self.equity(prices),
                    current_exposure_usdt=exposure_usdt(self.positions, prices),
                    open_positions=len(self.positions),
                    mark_price=price,
                )
                if not decision.allowed:
                    self.console.log(f"[yellow]Skip {symbol}: {decision.reason}[/yellow]")
                    continue

                notional = decision.quantity * price
                if notional < self.cfg.execution.min_notional_usdt:
                    continue

                fee = notional * (self.settings.default_taker_fee_bps / 10000)
                if (notional + fee) > self.balance:
                    continue

                self.balance -= notional + fee
                self.positions[symbol] = Position(
                    symbol=symbol,
                    side="buy",
                    quantity=decision.quantity,
                    entry_price=price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    opened_at=now_utc(),
                )
                fill = Fill(
                    symbol=symbol,
                    side="buy",
                    quantity=decision.quantity,
                    price=price,
                    fee=fee,
                    timestamp=now_utc(),
                    source="paper",
                )
                self.fills.append(fill)
                boost = ""
                if news_score >= self.cfg.news.boost_buy_if_score_above:
                    boost = f" | positive news {news_score:.2f}"
                self.db.insert_fill(
                    fill,
                    mode="paper",
                    reason=(
                        f"{signal.reason}{boost} | news_score={news_score:.2f} "
                        f"| copy_score={copy_score:.2f} | combined={combined_score:.2f}"
                    ),
                )
                self.console.log(f"[green]PAPER BUY {symbol} qty={decision.quantity:.6f} @ {price:.2f}[/green]")

            elif current_position is not None and signal.side == "sell":
                qty = current_position.quantity
                notional = qty * price
                fee = notional * (self.settings.default_taker_fee_bps / 10000)
                pnl = (price - current_position.entry_price) * qty - fee
                self.balance += notional - fee
                self.risk.register_trade_result(pnl)
                fill = Fill(
                    symbol=symbol,
                    side="sell",
                    quantity=qty,
                    price=price,
                    fee=fee,
                    timestamp=now_utc(),
                    source="paper",
                )
                self.fills.append(fill)
                self.db.insert_fill(fill, mode="paper", pnl=pnl, reason=signal.reason)
                del self.positions[symbol]
                self.console.log(
                    f"[cyan]PAPER SELL {symbol} qty={qty:.6f} @ {price:.2f} pnl={pnl:.2f} USDT[/cyan]"
                )

        self.store.save(self.balance, self.positions, self.fills)
        current_exposure = exposure_usdt(self.positions, prices)
        equity_value = self.equity(prices)
        self.db.upsert_positions("paper", self.positions)
        self.db.insert_equity_snapshot(
            ts=now_utc(),
            mode="paper",
            balance_usdt=self.balance,
            equity_usdt=equity_value,
            open_positions=len(self.positions),
            exposure_usdt=current_exposure,
        )

        snapshot = {
            "mode": "paper",
            "timestamp": now_utc().isoformat(),
            "balance_usdt": self.balance,
            "equity_usdt": equity_value,
            "positions": {
                sym: asdict(pos)
                for sym, pos in self.positions.items()
            },
            "fills_count": len(self.fills),
            "news_fetched": news_stats["fetched"],
            "news_inserted": news_stats["inserted"],
            "news_impacts": news_stats["impacts"],
            "copy_fetched": copy_stats["fetched"],
            "copy_inserted": copy_stats["inserted"],
        }
        return snapshot

    def equity(self, prices: dict[str, float]) -> float:
        mark_value = sum(pos.quantity * prices.get(sym, pos.entry_price) for sym, pos in self.positions.items())
        return self.balance + mark_value
