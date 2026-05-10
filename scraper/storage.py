from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal

import pandas as pd

from .parser import Product

OutputFormat = Literal["csv", "json", "sqlite"]


class DataStore:
    def __init__(self, output_path: str, fmt: OutputFormat = "csv") -> None:
        self._path = Path(output_path)
        self._fmt: OutputFormat = fmt
        self._records: list[dict] = []

    def add(self, products: list[Product]) -> None:
        for p in products:
            self._records.append(
                {"name": p.name, "price": p.price, "rating": p.rating, "url": p.url}
            )

    def flush(self) -> Path:
        df = pd.DataFrame(self._records)
        if not df.empty:
            df = df.drop_duplicates(subset=["url"])
            df = df.sort_values("price", ascending=True).reset_index(drop=True)

        self._path.parent.mkdir(parents=True, exist_ok=True)

        match self._fmt:
            case "csv":
                out = self._path.with_suffix(".csv")
                df.to_csv(out, index=False)
            case "json":
                out = self._path.with_suffix(".json")
                df.to_json(out, orient="records", indent=2, force_ascii=False)
            case "sqlite":
                out = self._path.with_suffix(".db")
                with sqlite3.connect(out) as conn:
                    df.to_sql("products", conn, if_exists="replace", index=False)
            case _:
                raise ValueError(f"Unsupported format: {self._fmt!r}")

        return out

    @property
    def count(self) -> int:
        return len(self._records)
