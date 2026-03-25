from __future__ import annotations

from crypto_trader_bot.config.models import BotConfig
from crypto_trader_bot.copytrade.fetchers import BinanceTopTraderFetcher
from crypto_trader_bot.engine.trade_db import TradeDatabase


class CopyTradeEngine:
    def __init__(self, cfg: BotConfig, db: TradeDatabase) -> None:
        self.cfg = cfg
        self.db = db
        self.fetcher = BinanceTopTraderFetcher(
            period=cfg.copytrade.binance_period,
            limit=cfg.copytrade.binance_limit,
        )

    def ingest_once(self) -> dict[str, int]:
        if not self.cfg.copytrade.enabled:
            return {"fetched": 0, "inserted": 0}

        fetched = 0
        inserted = 0
        for symbol in self.cfg.universe.symbols:
            signal = self.fetcher.fetch_symbol_score(symbol)
            if signal is None:
                continue
            fetched += 1
            self.db.insert_copy_signal(
                ts=signal.ts,
                symbol=signal.symbol,
                provider=signal.provider,
                score=signal.score,
                raw=signal.raw,
            )
            inserted += 1

        return {"fetched": fetched, "inserted": inserted}

    def symbol_score(self, symbol: str, lookback_minutes: int) -> float:
        return self.db.get_symbol_copy_score(symbol, lookback_minutes)

    def combined_decision_score(self, technical_score: float, context_score: float, copy_score: float) -> float:
        w_context = self.cfg.copytrade.context_weight
        w_copy = self.cfg.copytrade.copy_weight
        # Normalized to [-1, 1]
        context_norm = max(-1.0, min(1.0, context_score / 3.0))
        copy_norm = max(-1.0, min(1.0, copy_score / 5.0))
        return (technical_score * 0.0) + (context_norm * w_context) + (copy_norm * w_copy)
