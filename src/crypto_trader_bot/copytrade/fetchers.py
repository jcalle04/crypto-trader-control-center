from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import requests


@dataclass
class CopySignal:
    symbol: str
    provider: str
    score: float
    ts: datetime
    raw: dict[str, Any]


class BinanceTopTraderFetcher:
    """Public futures endpoint with top trader account long/short ratios."""

    BASE_URL = "https://fapi.binance.com"

    def __init__(self, period: str = "5m", limit: int = 30, timeout_seconds: int = 10) -> None:
        self.period = period
        self.limit = limit
        self.timeout_seconds = timeout_seconds

    def fetch_symbol_score(self, symbol: str) -> Optional[CopySignal]:
        futures_symbol = symbol.replace("/", "")
        url = f"{self.BASE_URL}/futures/data/topLongShortAccountRatio"
        params = {
            "symbol": futures_symbol,
            "period": self.period,
            "limit": self.limit,
        }

        try:
            resp = requests.get(url, params=params, timeout=self.timeout_seconds)
            resp.raise_for_status()
            data = resp.json()
            if not data:
                return None

            ratios = [float(row.get("longShortRatio", 1.0)) for row in data]
            last = ratios[-1]
            avg = sum(ratios) / len(ratios)
            # Convert ratio around 1.0 into bounded score [-5, +5]
            centered = ((last - 1.0) * 0.7) + ((avg - 1.0) * 0.3)
            score = math.tanh(centered * 3.0) * 5.0
            return CopySignal(
                symbol=symbol,
                provider="binance_top_trader_ratio",
                score=score,
                ts=datetime.now(tz=timezone.utc),
                raw={"rows": data, "last": last, "avg": avg},
            )
        except Exception:
            return None
