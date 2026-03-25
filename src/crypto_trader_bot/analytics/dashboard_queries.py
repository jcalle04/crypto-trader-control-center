from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pandas as pd


def read_mode_metrics(db_path: Path, mode: str, initial_capital: float = 100.0) -> dict[str, float]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    latest = conn.execute(
        """
        SELECT balance_usdt, equity_usdt, open_positions, exposure_usdt
        FROM equity_snapshots
        WHERE mode = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (mode,),
    ).fetchone()

    fills = conn.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) AS wins,
               COALESCE(SUM(pnl), 0) AS realized_pnl
        FROM fills
        WHERE mode = ?
        """,
        (mode,),
    ).fetchone()

    conn.close()

    if latest is None:
        return {
            "balance_usdt": 0.0,
            "equity_usdt": 0.0,
            "open_positions": 0,
            "exposure_usdt": 0.0,
            "total_fills": 0,
            "win_rate_pct": 0.0,
            "realized_pnl": 0.0,
        }

    total = int(fills["total"] or 0)
    wins = int(fills["wins"] or 0)
    win_rate = (wins / total) * 100 if total > 0 else 0.0
    equity = float(latest["equity_usdt"])
    return_pct = ((equity / initial_capital) - 1.0) * 100 if initial_capital > 0 else 0.0

    return {
        "balance_usdt": float(latest["balance_usdt"]),
        "equity_usdt": equity,
        "open_positions": int(latest["open_positions"]),
        "exposure_usdt": float(latest["exposure_usdt"]),
        "total_fills": total,
        "win_rate_pct": win_rate,
        "realized_pnl": float(fills["realized_pnl"] or 0.0),
        "return_pct": return_pct,
    }


def read_mode_equity_curve(db_path: Path, mode: str, limit: int = 500) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    query = """
        SELECT ts, equity_usdt, balance_usdt
        FROM equity_snapshots
        WHERE mode = ?
        ORDER BY id DESC
        LIMIT ?
    """
    df = pd.read_sql_query(query, conn, params=[mode, limit])
    conn.close()
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["ts"])
    return df.sort_values("ts")


def read_open_positions(db_path: Path, mode: Optional[str] = None) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    if mode:
        df = pd.read_sql_query(
            """
            SELECT symbol, mode, side, quantity, entry_price, stop_loss, take_profit, opened_at
            FROM current_positions
            WHERE mode = ?
            ORDER BY symbol
            """,
            conn,
            params=[mode],
        )
    else:
        df = pd.read_sql_query(
            "SELECT symbol, mode, side, quantity, entry_price, stop_loss, take_profit, opened_at FROM current_positions ORDER BY symbol",
            conn,
        )
    conn.close()
    return df


def read_recent_fills(db_path: Path, limit: int = 200, mode: Optional[str] = None) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    if mode:
        df = pd.read_sql_query(
            """
            SELECT ts, mode, symbol, side, quantity, price, fee, pnl, reason
            FROM fills
            WHERE mode = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            conn,
            params=[mode, limit],
        )
    else:
        df = pd.read_sql_query(
            "SELECT ts, mode, symbol, side, quantity, price, fee, pnl, reason FROM fills ORDER BY id DESC LIMIT ?",
            conn,
            params=[limit],
        )
    conn.close()
    return df


def read_recent_news(db_path: Path, limit: int = 200) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    df = pd.read_sql_query(
        """
        SELECT ni.ts, ni.source, ni.title, ni.url, ni.sentiment_score
        FROM news_items ni
        ORDER BY ni.id DESC
        LIMIT ?
        """,
        conn,
        params=[limit],
    )
    conn.close()
    return df


def read_symbol_news_scores(db_path: Path, limit: int = 20) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=1)).isoformat()
    df = pd.read_sql_query(
        """
        SELECT nai.symbol, ROUND(SUM(nai.impact_score), 2) AS score_24h
        FROM news_asset_impacts nai
        JOIN news_items ni ON ni.id = nai.news_id
        WHERE ni.ts >= ?
        GROUP BY nai.symbol
        ORDER BY score_24h DESC
        LIMIT ?
        """,
        conn,
        params=[cutoff, limit],
    )
    conn.close()
    return df


def read_symbol_copy_scores(db_path: Path, limit: int = 20) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(days=1)).isoformat()
    df = pd.read_sql_query(
        """
        SELECT symbol, ROUND(AVG(score), 2) AS copy_score_24h
        FROM copy_signals
        WHERE ts >= ?
        GROUP BY symbol
        ORDER BY copy_score_24h DESC
        LIMIT ?
        """,
        conn,
        params=[cutoff, limit],
    )
    conn.close()
    return df


def read_recent_copy_signals(db_path: Path, limit: int = 200) -> pd.DataFrame:
    conn = sqlite3.connect(str(db_path))
    df = pd.read_sql_query(
        """
        SELECT ts, symbol, provider, score
        FROM copy_signals
        ORDER BY id DESC
        LIMIT ?
        """,
        conn,
        params=[limit],
    )
    conn.close()
    return df
