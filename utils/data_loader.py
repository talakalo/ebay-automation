from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Scenario:
    name: str
    base_url: str
    query: str
    max_price: int
    limit: int = 5
    add_count: int = 1


def load_scenarios(path: str | Path) -> list[Scenario]:
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    items: list[dict[str, Any]] = raw.get("scenarios", []) or []
    scenarios: list[Scenario] = []
    for item in items:
        scenarios.append(
            Scenario(
                name=str(item["name"]),
                base_url=str(item.get("base_url") or "https://www.ebay.com"),
                query=str(item["query"]),
                max_price=int(item["max_price"]),
                limit=int(item.get("limit", 5)),
                add_count=int(item.get("add_count", 1)),
            )
        )
    return scenarios

