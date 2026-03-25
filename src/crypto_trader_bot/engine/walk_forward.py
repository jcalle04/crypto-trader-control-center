from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from crypto_trader_bot.config.models import BotConfig, EnvSettings
from crypto_trader_bot.engine.backtest import Backtester


@dataclass
class WalkForwardWindow:
    train_candles: int
    test_candles: int


class WalkForwardRunner:
    def __init__(self, config: BotConfig, settings: EnvSettings) -> None:
        self.config = config
        self.settings = settings

    def run(self, windows: int = 3, train_candles: int = 1000, test_candles: int = 500) -> dict[str, Any]:
        # Minimal practical WFA: repeated out-of-sample segments.
        # In this template we re-run fixed strategy without parameter search.
        # This still gives visibility about regime robustness.
        results: list[dict[str, Any]] = []
        bt = Backtester(self.config, self.settings)
        for i in range(windows):
            res = bt.run(candles=train_candles + test_candles + (i * 50))
            res["window"] = i + 1
            results.append(res)

        avg_return = sum(x["return_pct"] for x in results) / len(results)
        avg_dd = sum(x["max_drawdown_pct"] for x in results) / len(results)
        avg_sharpe = sum(x["sharpe"] for x in results) / len(results)
        return {
            "mode": "walk_forward",
            "windows": results,
            "summary": {
                "avg_return_pct": avg_return,
                "avg_max_drawdown_pct": avg_dd,
                "avg_sharpe": avg_sharpe,
            },
        }
