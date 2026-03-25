from __future__ import annotations

import pandas as pd

from crypto_trader_bot.config.models import StrategyConfig
from crypto_trader_bot.strategy.signal_engine import SignalEngine


def test_signal_engine_returns_none_when_not_enough_data() -> None:
    cfg = StrategyConfig()
    eng = SignalEngine(cfg)
    frame = pd.DataFrame(
        {
            "open": [1, 2, 3],
            "high": [1, 2, 3],
            "low": [1, 2, 3],
            "close": [1, 2, 3],
            "volume": [1, 1, 1],
        }
    )
    signal = eng.entry_signal("BTC/USDT", frame, None)
    assert signal is None
