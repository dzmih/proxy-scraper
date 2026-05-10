from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

_RATING_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}


@dataclass
class Product:
    name: str
    price: float
    rating: Optional[int]
    url: str


class ProductParser:
    def __init__(self, base_url: str, selectors: dict[str, str]) -> None:
        self._base_url = base_url
        self._sel = selectors

    def parse_listing(self, html: str) -> list[Product]:
        soup = BeautifulSoup(html, "lxml")
        containers = soup.select(self._sel["container"])
        return [p for c in containers if (p := self._parse_item(c)) is not None]

    def extract_next_page(self, html: str) -> Optional[str]:
        soup = BeautifulSoup(html, "lxml")
        el = soup.select_one(self._sel.get("next_page", "li.next > a"))
        if not el:
            return None
        href = el.get("href", "")
        return urljoin(self._base_url, str(href)) if href else None

    def _parse_item(self, container: Tag) -> Optional[Product]:
        name = self._extract_name(container)
        url = self._extract_url(container)
        if not name or not url:
            return None
        return Product(
            name=name,
            price=self._extract_price(container),
            rating=self._extract_rating(container),
            url=url,
        )

    def _extract_name(self, tag: Tag) -> str:
        el = tag.select_one(self._sel["name"])
        if not el:
            return ""
        title = el.get("title")
        return str(title) if title else el.get_text(strip=True)

    def _extract_price(self, tag: Tag) -> float:
        el = tag.select_one(self._sel["price"])
        if not el:
            return 0.0
        raw = el.get_text(strip=True).replace("£", "").replace("$", "").replace("€", "").strip()
        try:
            return float(raw)
        except ValueError:
            return 0.0

    def _extract_rating(self, tag: Tag) -> Optional[int]:
        el = tag.select_one(self._sel["rating"])
        if not el:
            return None
        for cls in el.get("class", []):
            word = str(cls).lower()
            if word in _RATING_WORDS:
                return _RATING_WORDS[word]
        return None

    def _extract_url(self, tag: Tag) -> str:
        el = tag.select_one(self._sel["url"])
        if not el:
            return ""
        href = el.get("href", "")
        return urljoin(self._base_url, str(href)) if href else ""
