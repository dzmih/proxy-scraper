from __future__ import annotations

import argparse
import asyncio
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional

from .browser import (
    browser_context,
    gaussian_delay,
    new_page,
    simulate_human_scroll,
    simulate_mouse_movement,
)
from .config import ScraperConfig, load_config
from .parser import Product, ProductParser
from .proxy import ProxyManager
from .storage import DataStore, OutputFormat


def _setup_logging(log_dir: str = "logs") -> logging.Logger:
    Path(log_dir).mkdir(exist_ok=True)
    logger = logging.getLogger("scraper")
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = logging.handlers.RotatingFileHandler(
        f"{log_dir}/scraper.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.DEBUG)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    stream_handler.setLevel(logging.INFO)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


logger = _setup_logging()


class ScraperPipeline:
    def __init__(self, config: ScraperConfig) -> None:
        self._config = config
        self._semaphore = asyncio.Semaphore(config.concurrency_limit)
        self._proxy_manager: Optional[ProxyManager] = ProxyManager.from_config(
            config.proxy_list_path
        )
        self._parser = ProductParser(
            config.target_url,
            {
                "container": config.selectors.container,
                "name": config.selectors.name,
                "price": config.selectors.price,
                "rating": config.selectors.rating,
                "url": config.selectors.url,
                "next_page": config.selectors.next_page,
            },
        )

    async def _fetch_page(self, url: str) -> Optional[str]:
        proxy = self._proxy_manager.next() if self._proxy_manager else None

        for attempt in range(self._config.max_retries):
            try:
                async with browser_context(self._config, proxy=proxy) as ctx:
                    async with new_page(ctx) as page:
                        await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                        await simulate_mouse_movement(page)
                        await gaussian_delay(
                            self._config.request_delay_mean,
                            self._config.request_delay_std,
                        )
                        await simulate_human_scroll(page)
                        await gaussian_delay(
                            self._config.request_delay_mean / 2,
                            self._config.request_delay_std,
                        )
                        html = await page.content()

                if self._proxy_manager and self._proxy_manager.is_banned_response(200, html):
                    logger.warning("Ban pattern detected on %s — rotating proxy", url)
                    self._proxy_manager.ban_current()
                    proxy = self._proxy_manager.next()
                    continue

                return html

            except Exception as exc:
                backoff = self._config.backoff_base**attempt
                logger.warning(
                    "Attempt %d/%d failed for %s: %s — retrying in %.2fs",
                    attempt + 1,
                    self._config.max_retries,
                    url,
                    exc,
                    backoff,
                )
                if self._proxy_manager:
                    self._proxy_manager.ban_current()
                    proxy = self._proxy_manager.next()
                await asyncio.sleep(backoff)

        logger.error("All %d retries exhausted for %s", self._config.max_retries, url)
        return None

    async def _scrape_page(self, url: str) -> tuple[list[Product], Optional[str]]:
        async with self._semaphore:
            html = await self._fetch_page(url)
            if not html:
                return [], None
            products = self._parser.parse_listing(html)
            next_url = self._parser.extract_next_page(html)
            logger.info("Scraped %d products from %s", len(products), url)
            return products, next_url

    async def run(self, limit: Optional[int] = None) -> list[Product]:
        all_products: list[Product] = []
        current_url: Optional[str] = self._config.target_url
        pages_scraped = 0

        while current_url:
            products, next_url = await self._scrape_page(current_url)
            all_products.extend(products)
            pages_scraped += 1

            logger.info(
                "Page %d complete — total products collected: %d",
                pages_scraped,
                len(all_products),
            )

            if limit is not None and len(all_products) >= limit:
                all_products = all_products[:limit]
                logger.info("Product limit %d reached — stopping", limit)
                break

            if self._config.page_limit and pages_scraped >= self._config.page_limit:
                logger.info("Page limit %d reached — stopping", self._config.page_limit)
                break

            current_url = next_url
            if current_url:
                await gaussian_delay(
                    self._config.request_delay_mean,
                    self._config.request_delay_std,
                )

        return all_products


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Production-grade async web scraper",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--config", required=True, help="Path to YAML config file")
    parser.add_argument(
        "--output",
        default=None,
        help="Output file path without extension (overrides config)",
    )
    parser.add_argument(
        "--format",
        choices=["csv", "json", "sqlite"],
        default=None,
        dest="fmt",
        help="Output format (overrides config)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of products to scrape",
    )
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    config = load_config(args.config)

    if args.fmt:
        config.output_format = args.fmt
    if args.output:
        config.output_path = args.output

    pipeline = ScraperPipeline(config)
    products = await pipeline.run(limit=args.limit)

    store = DataStore(config.output_path, fmt=config.output_format)  # type: ignore[arg-type]
    store.add(products)
    out_path = store.flush()

    logger.info("Saved %d products to %s", store.count, out_path)


if __name__ == "__main__":
    asyncio.run(main())
