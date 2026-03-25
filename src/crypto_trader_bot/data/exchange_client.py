from __future__ import annotations

from typing import Any

import ccxt
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from crypto_trader_bot.config.models import EnvSettings


class ExchangeClient:
    def __init__(self, settings: EnvSettings, with_auth: bool = False) -> None:
        exchange_cls = getattr(ccxt, settings.exchange)
        kwargs: dict[str, Any] = {
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        }
        if with_auth:
            kwargs["apiKey"] = settings.exchange_api_key
            kwargs["secret"] = settings.exchange_api_secret
            if settings.exchange_api_password:
                kwargs["password"] = settings.exchange_api_password

        self.exchange = exchange_cls(kwargs)

        if settings.exchange == "binance" and settings.use_testnet:
            self.exchange.set_sandbox_mode(True)

    @retry(
        stop=stop_after_attempt(4),
        wait=wait_exponential(min=1, max=8),
        retry=retry_if_exception_type((ccxt.NetworkError, ccxt.ExchangeNotAvailable)),
        reraise=True,
    )
    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int = 500) -> list[list[float]]:
        return self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)

    def fetch_ticker(self, symbol: str) -> dict[str, Any]:
        return self.exchange.fetch_ticker(symbol)

    def fetch_balance(self) -> dict[str, Any]:
        return self.exchange.fetch_balance()

    def create_market_order(self, symbol: str, side: str, amount: float) -> dict[str, Any]:
        return self.exchange.create_order(symbol, "market", side, amount)

    def market(self, symbol: str) -> dict[str, Any]:
        return self.exchange.market(symbol)
