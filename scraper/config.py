from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class SelectorsConfig:
    container: str
    name: str
    price: str
    rating: str
    url: str
    next_page: str


@dataclass
class ScraperConfig:
    target_url: str
    selectors: SelectorsConfig
    output_format: str = "csv"
    output_path: str = "output/products"
    proxy_list_path: Optional[str] = None
    concurrency_limit: int = 3
    max_retries: int = 3
    backoff_base: float = 2.0
    page_limit: Optional[int] = None
    request_delay_mean: float = 2.0
    request_delay_std: float = 0.5
    user_agents: list[str] = field(default_factory=list)
    viewports: list[dict[str, int]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScraperConfig:
        selectors_raw = data.pop("selectors", {})
        selectors = SelectorsConfig(**selectors_raw)
        data["user_agents"] = data.get("user_agents") or []
        data["viewports"] = data.get("viewports") or []
        return cls(selectors=selectors, **data)


def load_config(path: str | Path) -> ScraperConfig:
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return ScraperConfig.from_dict(raw)
