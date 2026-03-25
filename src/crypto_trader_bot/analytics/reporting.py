from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any


def write_json_report(report_dir: Path, prefix: str, payload: dict[str, Any]) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out = report_dir / f"{prefix}_{stamp}.json"
    out.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return out


def dataclass_list_to_dict(items: list[Any]) -> list[dict[str, Any]]:
    return [asdict(x) for x in items]
