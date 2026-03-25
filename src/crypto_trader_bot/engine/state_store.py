from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from crypto_trader_bot.execution.types import Fill, Position


class StateStore:
    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.state_dir / "paper_state.json"

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"balance_usdt": None, "positions": {}, "fills": []}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, balance_usdt: float, positions: dict[str, Position], fills: list[Fill]) -> None:
        payload = {
            "updated_at": datetime.utcnow().isoformat(),
            "balance_usdt": balance_usdt,
            "positions": {
                sym: {
                    **asdict(pos),
                    "opened_at": pos.opened_at.isoformat(),
                }
                for sym, pos in positions.items()
            },
            "fills": [
                {
                    **asdict(fill),
                    "timestamp": fill.timestamp.isoformat(),
                }
                for fill in fills[-1000:]
            ],
        }
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
