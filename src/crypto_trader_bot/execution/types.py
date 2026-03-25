from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


Side = Literal["buy", "sell"]


@dataclass
class TradeSignal:
    symbol: str
    side: Side
    confidence: float
    reason: str
    stop_loss: float
    take_profit: float


@dataclass
class Position:
    symbol: str
    side: Side
    quantity: float
    entry_price: float
    stop_loss: float
    take_profit: float
    opened_at: datetime


@dataclass
class Fill:
    symbol: str
    side: Side
    quantity: float
    price: float
    fee: float
    timestamp: datetime
    source: Literal["paper", "live", "backtest"]
