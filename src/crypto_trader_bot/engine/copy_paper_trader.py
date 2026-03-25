from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from rich.console import Console

from crypto_trader_bot.config.models import BotConfig, EnvSettings
from crypto_trader_bot.copytrade.engine import CopyTradeEngine
from crypto_trader_bot.data.exchange_client import ExchangeClient
from crypto_trader_bot.data.market_data import now_utc, ohlcv_to_frame
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.execution.types import Fill, Position
from crypto_trader_bot.risk.risk_manager import RiskManager, exposure_usdt


class CopyPaperTrader:
    def __init__(self, config: BotConfig, settings: EnvSettings) -> None:
        self.cfg = config
        self.settings = settings
        self.console = Console()
        self.db = TradeDatabase(settings.db_path)
        self.copytrade = CopyTradeEngine(config, self.db)
        self.client = ExchangeClient(settings, with_auth=False)
        self.risk = RiskManager(config.risk, settings)

        self.state_path = settings.state_dir / "copy_paper_state.json"
        raw = self._load_state()
        self.balance = raw.get("balance_usdt") or config.copy_only.initial_balance_usdt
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

    def _load_state(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {"balance_usdt": None, "positions": {}, "fills": []}
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def _save_state(self) -> None:
        payload = {
            "updated_at": now_utc().isoformat(),
            "balance_usdt": self.balance,
            "positions": {
                sym: {**asdict(pos), "opened_at": pos.opened_at.isoformat()}
                for sym, pos in self.positions.items()
            },
            "fills": [
                {**asdict(fill), "timestamp": fill.timestamp.isoformat()}
                for fill in self.fills[-1000:]
            ],
        }
        self.state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def step(self) -> dict[str, Any]:
        copy_stats = self.copytrade.ingest_once()
        prices: dict[str, float] = {}

        for symbol in self.cfg.universe.symbols:
            rows = self.client.fetch_ohlcv(symbol, self.cfg.universe.timeframe, limit=200)
            frame = ohlcv_to_frame(rows)
            price = float(frame.iloc[-1]["close"])
            prices[symbol] = price

            copy_score = self.copytrade.symbol_score(symbol, self.cfg.copytrade.lookback_minutes)
            pos = self.positions.get(symbol)

            if pos is None:
                if copy_score < self.cfg.copy_only.buy_score_threshold:
                    continue

                stop_loss = price * (1 - (self.cfg.copy_only.stop_loss_pct / 100))
                take_profit = price * (1 + (self.cfg.copy_only.take_profit_pct / 100))

                decision = self.risk.can_trade(
                    signal=type("Sig", (), {"stop_loss": stop_loss})(),
                    equity=self.equity(prices),
                    current_exposure_usdt=exposure_usdt(self.positions, prices),
                    open_positions=len(self.positions),
                    mark_price=price,
                )
                if not decision.allowed:
                    continue

                notional = decision.quantity * price
                if notional < self.cfg.execution.min_notional_usdt:
                    continue
                fee = notional * (self.settings.default_taker_fee_bps / 10000)
                if (notional + fee) > self.balance:
                    continue

                self.balance -= (notional + fee)
                new_pos = Position(
                    symbol=symbol,
                    side="buy",
                    quantity=decision.quantity,
                    entry_price=price,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    opened_at=now_utc(),
                )
                self.positions[symbol] = new_pos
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
                self.db.insert_fill(
                    fill,
                    mode="copy_paper",
                    reason=f"copy_only_buy score={copy_score:.2f}",
                )
                self.console.log(
                    f"[green]COPY PAPER BUY {symbol} qty={decision.quantity:.6f} @ {price:.2f} score={copy_score:.2f}[/green]"
                )

            else:
                exit_by_score = copy_score <= self.cfg.copy_only.sell_score_threshold
                exit_by_risk = price <= pos.stop_loss or price >= pos.take_profit
                if not (exit_by_score or exit_by_risk):
                    continue

                qty = pos.quantity
                notional = qty * price
                fee = notional * (self.settings.default_taker_fee_bps / 10000)
                pnl = (price - pos.entry_price) * qty - fee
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
                del self.positions[symbol]
                reason = f"copy_only_sell score={copy_score:.2f}"
                if exit_by_risk:
                    reason += " | stop_or_tp"
                self.db.insert_fill(fill, mode="copy_paper", pnl=pnl, reason=reason)
                self.console.log(
                    f"[cyan]COPY PAPER SELL {symbol} qty={qty:.6f} @ {price:.2f} pnl={pnl:.2f} score={copy_score:.2f}[/cyan]"
                )

        equity_value = self.equity(prices)
        current_exposure = exposure_usdt(self.positions, prices)
        self.db.upsert_positions("copy_paper", self.positions)
        self.db.insert_equity_snapshot(
            ts=now_utc(),
            mode="copy_paper",
            balance_usdt=self.balance,
            equity_usdt=equity_value,
            open_positions=len(self.positions),
            exposure_usdt=current_exposure,
        )
        self._save_state()

        return {
            "mode": "copy_paper",
            "timestamp": now_utc().isoformat(),
            "balance_usdt": self.balance,
            "equity_usdt": equity_value,
            "positions": {sym: asdict(p) for sym, p in self.positions.items()},
            "fills_count": len(self.fills),
            "copy_fetched": copy_stats["fetched"],
            "copy_inserted": copy_stats["inserted"],
        }

    def equity(self, prices: dict[str, float]) -> float:
        mark_value = sum(pos.quantity * prices.get(sym, pos.entry_price) for sym, pos in self.positions.items())
        return self.balance + mark_value
