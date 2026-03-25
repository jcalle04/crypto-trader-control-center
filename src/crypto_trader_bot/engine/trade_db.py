from __future__ import annotations

import sqlite3
import json
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from crypto_trader_bot.execution.types import Fill, Position


class TradeDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS fills (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL,
              mode TEXT NOT NULL,
              symbol TEXT NOT NULL,
              side TEXT NOT NULL,
              quantity REAL NOT NULL,
              price REAL NOT NULL,
              fee REAL NOT NULL,
              pnl REAL,
              reason TEXT
            );

            CREATE TABLE IF NOT EXISTS equity_snapshots (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL,
              mode TEXT NOT NULL,
              balance_usdt REAL NOT NULL,
              equity_usdt REAL NOT NULL,
              open_positions INTEGER NOT NULL,
              exposure_usdt REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS current_positions (
              symbol TEXT PRIMARY KEY,
              mode TEXT NOT NULL,
              side TEXT NOT NULL,
              quantity REAL NOT NULL,
              entry_price REAL NOT NULL,
              stop_loss REAL NOT NULL,
              take_profit REAL NOT NULL,
              opened_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_fills_ts ON fills(ts);
            CREATE INDEX IF NOT EXISTS idx_equity_ts ON equity_snapshots(ts);

            CREATE TABLE IF NOT EXISTS news_items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL,
              source TEXT NOT NULL,
              title TEXT NOT NULL,
              url TEXT NOT NULL,
              url_hash TEXT NOT NULL UNIQUE,
              summary TEXT NOT NULL,
              sentiment_score REAL NOT NULL,
              raw_json TEXT
            );

            CREATE TABLE IF NOT EXISTS news_asset_impacts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              news_id INTEGER NOT NULL,
              symbol TEXT NOT NULL,
              impact_score REAL NOT NULL,
              reason TEXT NOT NULL,
              FOREIGN KEY(news_id) REFERENCES news_items(id)
            );

            CREATE INDEX IF NOT EXISTS idx_news_ts ON news_items(ts);
            CREATE INDEX IF NOT EXISTS idx_news_asset_symbol ON news_asset_impacts(symbol);

            CREATE TABLE IF NOT EXISTS copy_signals (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL,
              symbol TEXT NOT NULL,
              provider TEXT NOT NULL,
              score REAL NOT NULL,
              raw_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_copy_symbol_ts ON copy_signals(symbol, ts);
            """
        )
        self.conn.commit()

    def insert_fill(self, fill: Fill, mode: str, pnl: Optional[float] = None, reason: str = "") -> None:
        self.conn.execute(
            """
            INSERT INTO fills (ts, mode, symbol, side, quantity, price, fee, pnl, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fill.timestamp.isoformat(),
                mode,
                fill.symbol,
                fill.side,
                fill.quantity,
                fill.price,
                fill.fee,
                pnl,
                reason,
            ),
        )
        self.conn.commit()

    def upsert_positions(self, mode: str, positions: dict[str, Position]) -> None:
        now = datetime.utcnow().isoformat()
        existing_symbols = {
            row["symbol"]
            for row in self.conn.execute("SELECT symbol FROM current_positions").fetchall()
        }

        for symbol, position in positions.items():
            self.conn.execute(
                """
                INSERT INTO current_positions
                (symbol, mode, side, quantity, entry_price, stop_loss, take_profit, opened_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                  mode=excluded.mode,
                  side=excluded.side,
                  quantity=excluded.quantity,
                  entry_price=excluded.entry_price,
                  stop_loss=excluded.stop_loss,
                  take_profit=excluded.take_profit,
                  opened_at=excluded.opened_at,
                  updated_at=excluded.updated_at
                """,
                (
                    symbol,
                    mode,
                    position.side,
                    position.quantity,
                    position.entry_price,
                    position.stop_loss,
                    position.take_profit,
                    position.opened_at.isoformat(),
                    now,
                ),
            )

        to_delete = existing_symbols - set(positions.keys())
        for symbol in to_delete:
            self.conn.execute("DELETE FROM current_positions WHERE symbol = ?", (symbol,))

        self.conn.commit()

    def insert_equity_snapshot(
        self,
        ts: datetime,
        mode: str,
        balance_usdt: float,
        equity_usdt: float,
        open_positions: int,
        exposure_usdt: float,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO equity_snapshots
            (ts, mode, balance_usdt, equity_usdt, open_positions, exposure_usdt)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (ts.isoformat(), mode, balance_usdt, equity_usdt, open_positions, exposure_usdt),
        )
        self.conn.commit()

    def load_positions(self, mode: str) -> dict[str, Position]:
        rows = self.conn.execute(
            """
            SELECT symbol, side, quantity, entry_price, stop_loss, take_profit, opened_at
            FROM current_positions
            WHERE mode = ?
            """,
            (mode,),
        ).fetchall()
        positions: dict[str, Position] = {}
        for row in rows:
            positions[row["symbol"]] = Position(
                symbol=row["symbol"],
                side=row["side"],
                quantity=float(row["quantity"]),
                entry_price=float(row["entry_price"]),
                stop_loss=float(row["stop_loss"]),
                take_profit=float(row["take_profit"]),
                opened_at=datetime.fromisoformat(row["opened_at"]),
            )
        return positions

    def insert_news_item(
        self,
        ts: datetime,
        source: str,
        title: str,
        url: str,
        summary: str,
        sentiment_score: float,
        raw: dict,
    ) -> Optional[int]:
        url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()
        cur = self.conn.execute("SELECT id FROM news_items WHERE url_hash = ?", (url_hash,))
        if cur.fetchone() is not None:
            return None

        cursor = self.conn.execute(
            """
            INSERT INTO news_items (ts, source, title, url, url_hash, summary, sentiment_score, raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts.isoformat(),
                source,
                title,
                url,
                url_hash,
                summary,
                sentiment_score,
                json.dumps(raw, default=str),
            ),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def insert_news_impact(self, news_id: int, symbol: str, impact_score: float, reason: str) -> None:
        self.conn.execute(
            """
            INSERT INTO news_asset_impacts (news_id, symbol, impact_score, reason)
            VALUES (?, ?, ?, ?)
            """,
            (news_id, symbol, impact_score, reason),
        )
        self.conn.commit()

    def get_symbol_news_score(self, symbol: str, lookback_minutes: int = 180) -> float:
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(minutes=lookback_minutes)).isoformat()
        row = self.conn.execute(
            """
            SELECT COALESCE(SUM(impact_score), 0) AS score
            FROM news_asset_impacts nai
            JOIN news_items ni ON ni.id = nai.news_id
            WHERE nai.symbol = ?
              AND ni.ts >= ?
            """,
            (symbol, cutoff),
        ).fetchone()
        return float((row or {"score": 0})["score"] or 0.0)

    def insert_copy_signal(
        self, ts: datetime, symbol: str, provider: str, score: float, raw: dict
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO copy_signals (ts, symbol, provider, score, raw_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ts.isoformat(), symbol, provider, score, json.dumps(raw, default=str)),
        )
        self.conn.commit()

    def get_symbol_copy_score(self, symbol: str, lookback_minutes: int = 120) -> float:
        cutoff = (datetime.now(tz=timezone.utc) - timedelta(minutes=lookback_minutes)).isoformat()
        row = self.conn.execute(
            """
            SELECT AVG(score) AS score
            FROM copy_signals
            WHERE symbol = ?
              AND ts >= ?
            """,
            (symbol, cutoff),
        ).fetchone()
        return float((row or {"score": 0})["score"] or 0.0)

    def close(self) -> None:
        self.conn.close()
