from __future__ import annotations

from datetime import datetime, timezone

from crypto_trader_bot.config.models import BotConfig
from crypto_trader_bot.engine.trade_db import TradeDatabase
from crypto_trader_bot.news.fetchers import RssNewsFetcher
from crypto_trader_bot.news.scoring import score_sentiment, symbol_impacts


class NewsEngine:
    def __init__(self, cfg: BotConfig, db: TradeDatabase) -> None:
        self.cfg = cfg
        self.db = db
        self.fetcher = RssNewsFetcher(cfg.news.rss_feeds)

    def ingest_once(self) -> dict[str, int]:
        if not self.cfg.news.enabled:
            return {"fetched": 0, "inserted": 0, "impacts": 0}

        items = self.fetcher.fetch()
        inserted = 0
        impacts_n = 0

        for item in items:
            text = f"{item.title}. {item.summary}"
            sent = score_sentiment(text)
            news_id = self.db.insert_news_item(
                ts=item.published_at,
                source=item.source,
                title=item.title,
                url=item.url,
                summary=item.summary,
                sentiment_score=sent,
                raw=item.raw,
            )
            if news_id is None:
                continue
            inserted += 1

            impacts = symbol_impacts(text, self.cfg.universe.symbols)
            for impact in impacts:
                self.db.insert_news_impact(news_id, impact.symbol, impact.impact_score, impact.reason)
                impacts_n += 1

        fg = self.fetcher.fetch_fear_greed()
        if fg is not None:
            value = fg.get("value", 0)
            cls = fg.get("value_classification", "")
            fg_score = (float(value) - 50.0) / 10.0
            now = datetime.now(tz=timezone.utc)
            news_id = self.db.insert_news_item(
                ts=now,
                source="Alternative.me Fear&Greed",
                title=f"Fear&Greed={value} ({cls})",
                url="https://alternative.me/crypto/fear-and-greed-index/",
                summary=f"Market sentiment index value {value} ({cls})",
                sentiment_score=fg_score,
                raw=fg,
            )
            if news_id is not None:
                inserted += 1
                for symbol in self.cfg.universe.symbols:
                    self.db.insert_news_impact(news_id, symbol, fg_score * 0.5, "market_sentiment_index")
                    impacts_n += 1

        return {"fetched": len(items), "inserted": inserted, "impacts": impacts_n}

    def symbol_score(self, symbol: str, lookback_minutes: int = 180) -> float:
        return self.db.get_symbol_news_score(symbol, lookback_minutes)
