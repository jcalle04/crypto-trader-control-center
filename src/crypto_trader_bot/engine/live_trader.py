from __future__ import annotations

from datetime import datetime
from typing import Any

from rich.console import Console

from crypto_trader_bot.config.models import BotConfig, EnvSettings
from crypto_trader_bot.copytrade.engine import CopyTradeEngine
from crypto_trader_bot.data.exchange_client import ExchangeClient
from crypto_trader_bot.data.market_data import now_utc, ohlcv_to_frame
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.execution.types import Fill, Position
from crypto_trader_bot.news.engine import NewsEngine
from crypto_trader_bot.risk.risk_manager import RiskManager, exposure_usdt
from crypto_trader_bot.strategy.signal_engine import SignalEngine


class LiveTrader:
    def __init__(self, config: BotConfig, settings: EnvSettings) -> None:
        self.cfg = config
        self.settings = settings
        self.console = Console()
        self.client = ExchangeClient(settings, with_auth=True)
        self.signals = SignalEngine(config.strategy)
        self.risk = RiskManager(config.risk, settings)
        self.db = TradeDatabase(settings.db_path)
        self.news = NewsEngine(config, self.db)
        self.copytrade = CopyTradeEngine(config, self.db)
        self.positions: dict[str, Position] = self.db.load_positions("live")

    def validate_live_guard(self) -> None:
        if self.cfg.live.dry_run_guard:
            raise RuntimeError(
                "Live guard is enabled in config.yaml (live.dry_run_guard=true). "
                "Set it to false explicitly before live trading."
            )

        if not self.settings.exchange_api_key or not self.settings.exchange_api_secret:
            raise RuntimeError("Missing EXCHANGE_API_KEY/EXCHANGE_API_SECRET in .env")

    def _fetch_equity_usdt(self) -> float:
        bal = self.client.fetch_balance()
        usdt = bal.get("USDT") or {}
        total = usdt.get("total")
        if total is None:
            total = bal.get("total", {}).get("USDT", 0.0)
        return float(total or 0.0)

    def step(self) -> dict[str, Any]:
        news_stats = self.news.ingest_once()
        copy_stats = self.copytrade.ingest_once()
        prices: dict[str, float] = {}
        equity = self._fetch_equity_usdt()

        for symbol in self.cfg.universe.symbols:
            rows = self.client.fetch_ohlcv(symbol, self.cfg.universe.timeframe, limit=350)
            frame = ohlcv_to_frame(rows)
            price = float(frame.iloc[-1]["close"])
            prices[symbol] = price
            pos = self.positions.get(symbol)
            signal = self.signals.entry_signal(symbol, frame, pos)
            if signal is None:
                continue

            if pos is None and signal.side == "buy":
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
                        f"[yellow]LIVE skip {symbol}: negative news score {news_score:.2f}[/yellow]"
                    )
                    continue
                if combined_score < self.cfg.copytrade.min_combined_buy_score:
                    self.console.log(
                        f"[yellow]LIVE skip {symbol}: combined score {combined_score:.2f} "
                        f"(news={news_score:.2f}, copy={copy_score:.2f})[/yellow]"
                    )
                    continue
                decision = self.risk.can_trade(
                    signal,
                    equity=equity,
                    current_exposure_usdt=exposure_usdt(self.positions, prices),
                    open_positions=len(self.positions),
                    mark_price=price,
                )
                if not decision.allowed:
                    self.console.log(f"[yellow]LIVE skip {symbol}: {decision.reason}[/yellow]")
                    continue

                market = self.client.market(symbol)
                min_amount = float(market.get("limits", {}).get("amount", {}).get("min") or 0.0)
                qty = max(decision.quantity, min_amount)
                notional = qty * price
                if notional < self.cfg.execution.min_notional_usdt:
                    continue

                order = self.client.create_market_order(symbol, "buy", qty)
                avg_price = float(order.get("average") or price)
                fee = float((order.get("fee") or {}).get("cost") or 0.0)
                self.positions[symbol] = Position(
                    symbol=symbol,
                    side="buy",
                    quantity=qty,
                    entry_price=avg_price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    opened_at=now_utc(),
                )
                self.db.insert_fill(
                    Fill(
                        symbol=symbol,
                        side="buy",
                        quantity=qty,
                        price=avg_price,
                        fee=fee,
                        timestamp=now_utc(),
                        source="live",
                    ),
                    mode="live",
                    reason=(
                        f"{signal.reason} | news_score={news_score:.2f} "
                        f"| copy_score={copy_score:.2f} | combined={combined_score:.2f}"
                    ),
                )
                self.console.log(f"[green]LIVE BUY {symbol} qty={qty:.6f} avg={avg_price:.2f}[/green]")

            elif pos is not None and signal.side == "sell":
                qty = pos.quantity
                order = self.client.create_market_order(symbol, "sell", qty)
                avg_price = float(order.get("average") or price)
                fee = float((order.get("fee") or {}).get("cost") or 0.0)
                pnl = (avg_price - pos.entry_price) * qty - fee
                self.risk.register_trade_result(pnl)
                self.db.insert_fill(
                    Fill(
                        symbol=symbol,
                        side="sell",
                        quantity=qty,
                        price=avg_price,
                        fee=fee,
                        timestamp=now_utc(),
                        source="live",
                    ),
                    mode="live",
                    pnl=pnl,
                    reason=signal.reason,
                )
                del self.positions[symbol]
                self.console.log(f"[cyan]LIVE SELL {symbol} qty={qty:.6f} avg={avg_price:.2f} pnl={pnl:.2f}[/cyan]")

        current_exposure = exposure_usdt(self.positions, prices)
        self.db.upsert_positions("live", self.positions)
        self.db.insert_equity_snapshot(
            ts=now_utc(),
            mode="live",
            balance_usdt=equity,
            equity_usdt=equity,
            open_positions=len(self.positions),
            exposure_usdt=current_exposure,
        )

        return {
            "mode": "live",
            "timestamp": datetime.utcnow().isoformat(),
            "equity_usdt": equity,
            "open_positions": len(self.positions),
            "news_fetched": news_stats["fetched"],
            "news_inserted": news_stats["inserted"],
            "news_impacts": news_stats["impacts"],
            "copy_fetched": copy_stats["fetched"],
            "copy_inserted": copy_stats["inserted"],
        }
