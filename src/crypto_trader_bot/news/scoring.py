from __future__ import annotations

from dataclasses import dataclass


POSITIVE_WORDS = {
    "surge", "rally", "breakout", "approval", "adoption", "bullish", "upgrade", "beat", "inflow"
}
NEGATIVE_WORDS = {
    "hack", "exploit", "lawsuit", "ban", "selloff", "bearish", "liquidation", "outflow", "fraud"
}

SYMBOL_KEYWORDS = {
    "BTC/USDT": {"bitcoin", "btc"},
    "ETH/USDT": {"ethereum", "eth", "ether"},
    "SOL/USDT": {"solana", "sol"},
}


@dataclass
class NewsImpact:
    symbol: str
    impact_score: float
    reason: str


def score_sentiment(text: str) -> float:
    low = text.lower()
    score = 0.0
    for w in POSITIVE_WORDS:
        if w in low:
            score += 1.0
    for w in NEGATIVE_WORDS:
        if w in low:
            score -= 1.0
    return score


def symbol_impacts(text: str, universe: list[str]) -> list[NewsImpact]:
    low = text.lower()
    sent = score_sentiment(text)
    impacts: list[NewsImpact] = []
    for symbol in universe:
        keys = SYMBOL_KEYWORDS.get(symbol, {symbol.split("/")[0].lower()})
        hit = any(k in low for k in keys)
        if hit:
            impacts.append(NewsImpact(symbol=symbol, impact_score=sent, reason="keyword_match"))
    return impacts
