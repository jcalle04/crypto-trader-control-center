from __future__ import annotations

import pandas as pd

from crypto_trader_bot.strategy.indicators import atr, ema, rsi


def test_ema_runs() -> None:
    s = pd.Series([1, 2, 3, 4, 5, 6])
    out = ema(s, 3)
    assert len(out) == len(s)
    assert float(out.iloc[-1]) > float(out.iloc[0])


def test_rsi_range() -> None:
    s = pd.Series([1, 2, 3, 2, 1, 2, 3, 4, 5, 4, 3, 4, 5, 6, 7, 8])
    out = rsi(s, 14)
    last = float(out.dropna().iloc[-1])
    assert 0 <= last <= 100


def test_atr_positive() -> None:
    frame = pd.DataFrame(
        {
            "open": [10, 11, 12, 11, 12],
            "high": [11, 12, 13, 12, 13],
            "low": [9, 10, 11, 10, 11],
            "close": [10.5, 11.5, 12.5, 11.2, 12.2],
            "volume": [100, 120, 110, 130, 125],
        }
    )
    out = atr(frame, 3)
    assert out.dropna().iloc[-1] > 0
