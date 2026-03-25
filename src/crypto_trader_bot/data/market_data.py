from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd


def ohlcv_to_frame(rows: list[list[float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
    frame = frame.set_index("timestamp").sort_index()
    return frame.astype(float)


def now_utc() -> datetime:
    return datetime.now(tz=timezone.utc)
