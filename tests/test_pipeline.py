from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scraper.config import ScraperConfig, SelectorsConfig
from scraper.pipeline import ScraperPipeline

_SELECTORS = SelectorsConfig(
    container="article.product_pod",
    name="h3 > a",
    price="p.price_color",
    rating="p.star-rating",
    url="h3 > a",
    next_page="li.next > a",
)

_PAGE_NO_NEXT = """
<html><body>
<article class="product_pod">
    <p class="star-rating Three"></p>
    <h3><a href="catalogue/book1/index.html" title="Test Book">Test Book</a></h3>
    <p class="price_color">£10.99</p>
</article>
</body></html>
"""

_PAGE_WITH_NEXT = """
<html><body>
<article class="product_pod">
    <p class="star-rating Four"></p>
    <h3><a href="catalogue/book-p1/index.html" title="Page One Book">Page One Book</a></h3>
    <p class="price_color">£8.00</p>
</article>
<ul class="pager"><li class="next"><a href="catalogue/page-2.html">next</a></li></ul>
</body></html>
"""


def _make_config(**overrides) -> ScraperConfig:
    defaults: dict = dict(
        target_url="http://books.toscrape.com/",
        selectors=_SELECTORS,
        concurrency_limit=2,
        max_retries=2,
        backoff_base=0.001,
        request_delay_mean=0.001,
        request_delay_std=0.0001,
        page_limit=1,
    )
    defaults.update(overrides)
    return ScraperConfig(**defaults)


def _make_pipeline(**config_overrides) -> ScraperPipeline:
    return ScraperPipeline(_make_config(**config_overrides))


@pytest.mark.asyncio
async def test_run_single_page_returns_products() -> None:
    pipeline = _make_pipeline()
    with patch.object(pipeline, "_fetch_page", new=AsyncMock(return_value=_PAGE_NO_NEXT)):
        products = await pipeline.run()
    assert len(products) == 1
    assert products[0].name == "Test Book"
    assert products[0].price == pytest.approx(10.99)


@pytest.mark.asyncio
async def test_run_follows_pagination() -> None:
    pipeline = _make_pipeline(page_limit=2)
    fetch_mock = AsyncMock(side_effect=[_PAGE_WITH_NEXT, _PAGE_NO_NEXT])
    with patch.object(pipeline, "_fetch_page", new=fetch_mock):
        with patch("scraper.pipeline.gaussian_delay", new=AsyncMock()):
            products = await pipeline.run()
    assert len(products) == 2
    assert fetch_mock.call_count == 2


@pytest.mark.asyncio
async def test_run_stops_at_page_limit() -> None:
    pipeline = _make_pipeline(page_limit=1)
    fetch_mock = AsyncMock(return_value=_PAGE_WITH_NEXT)
    with patch.object(pipeline, "_fetch_page", new=fetch_mock):
        products = await pipeline.run()
    assert fetch_mock.call_count == 1
    assert len(products) == 1


@pytest.mark.asyncio
async def test_run_respects_product_limit() -> None:
    pipeline = _make_pipeline(page_limit=None)
    with patch.object(pipeline, "_fetch_page", new=AsyncMock(return_value=_PAGE_WITH_NEXT)):
        with patch("scraper.pipeline.gaussian_delay", new=AsyncMock()):
            products = await pipeline.run(limit=1)
    assert len(products) == 1


@pytest.mark.asyncio
async def test_run_handles_fetch_failure_gracefully() -> None:
    pipeline = _make_pipeline()
    with patch.object(pipeline, "_fetch_page", new=AsyncMock(return_value=None)):
        products = await pipeline.run()
    assert products == []


@pytest.mark.asyncio
async def test_fetch_page_exhausts_retries_returns_none() -> None:
    pipeline = _make_pipeline(max_retries=2, backoff_base=0.001)
    failing_ctx = MagicMock()
    failing_ctx.__aenter__ = AsyncMock(side_effect=Exception("network error"))
    failing_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("scraper.pipeline.browser_context", return_value=failing_ctx):
        with patch("asyncio.sleep", new=AsyncMock()):
            result = await pipeline._fetch_page("http://books.toscrape.com/")

    assert result is None


@pytest.mark.asyncio
async def test_fetch_page_retries_on_transient_error() -> None:
    pipeline = _make_pipeline(max_retries=3, backoff_base=0.001)

    call_count = 0

    page_mock = AsyncMock()
    page_mock.goto = AsyncMock()
    page_mock.content = AsyncMock(return_value=_PAGE_NO_NEXT)
    page_mock.mouse = AsyncMock()
    page_mock.viewport_size = {"width": 1280, "height": 800}

    new_page_ctx = MagicMock()
    new_page_ctx.__aenter__ = AsyncMock(return_value=page_mock)
    new_page_ctx.__aexit__ = AsyncMock(return_value=False)

    browser_ok = MagicMock()
    browser_ok.__aenter__ = AsyncMock(return_value=MagicMock())
    browser_ok.__aexit__ = AsyncMock(return_value=False)

    def ctx_side_effect(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise Exception("transient error")
        return browser_ok

    with patch("scraper.pipeline.browser_context", side_effect=ctx_side_effect):
        with patch("scraper.pipeline.new_page", return_value=new_page_ctx):
            with patch("scraper.pipeline.simulate_mouse_movement", new=AsyncMock()):
                with patch("scraper.pipeline.simulate_human_scroll", new=AsyncMock()):
                    with patch("scraper.pipeline.gaussian_delay", new=AsyncMock()):
                        with patch("asyncio.sleep", new=AsyncMock()):
                            result = await pipeline._fetch_page("http://books.toscrape.com/")

    assert call_count == 3
    assert result == _PAGE_NO_NEXT


@pytest.mark.asyncio
async def test_semaphore_limits_concurrency() -> None:
    pipeline = _make_pipeline(concurrency_limit=2, page_limit=None)

    concurrent_count = 0
    max_concurrent = 0
    _lock = asyncio.Lock()

    async def mock_fetch(url: str) -> None:
        nonlocal concurrent_count, max_concurrent
        async with _lock:
            concurrent_count += 1
            if concurrent_count > max_concurrent:
                max_concurrent = concurrent_count
        await asyncio.sleep(0.05)
        async with _lock:
            concurrent_count -= 1
        return None

    with patch.object(pipeline, "_fetch_page", new=mock_fetch):
        tasks = [
            pipeline._scrape_page(f"http://books.toscrape.com/page-{i}") for i in range(6)
        ]
        await asyncio.gather(*tasks)

    assert max_concurrent <= 2


@pytest.mark.asyncio
async def test_ban_detection_rotates_proxy(monkeypatch) -> None:
    from scraper.proxy import ProxyManager

    proxy_manager = ProxyManager(["proxy1:8080", "proxy2:8080"])
    pipeline = _make_pipeline()
    pipeline._proxy_manager = proxy_manager

    ban_html = "<html><body>access denied</body></html>"

    page_mock = AsyncMock()
    page_mock.goto = AsyncMock()
    page_mock.content = AsyncMock(return_value=ban_html)
    page_mock.mouse = AsyncMock()
    page_mock.viewport_size = {"width": 1280, "height": 800}

    inner_page_ctx = MagicMock()
    inner_page_ctx.__aenter__ = AsyncMock(return_value=page_mock)
    inner_page_ctx.__aexit__ = AsyncMock(return_value=False)

    browser_ctx_mock = MagicMock()
    browser_ctx_mock.__aenter__ = AsyncMock(return_value=MagicMock())
    browser_ctx_mock.__aexit__ = AsyncMock(return_value=False)

    with patch("scraper.pipeline.browser_context", return_value=browser_ctx_mock):
        with patch("scraper.pipeline.new_page", return_value=inner_page_ctx):
            with patch("scraper.pipeline.simulate_mouse_movement", new=AsyncMock()):
                with patch("scraper.pipeline.simulate_human_scroll", new=AsyncMock()):
                    with patch("scraper.pipeline.gaussian_delay", new=AsyncMock()):
                        with patch("asyncio.sleep", new=AsyncMock()):
                            result = await pipeline._fetch_page("http://books.toscrape.com/")

    assert result is None or proxy_manager._banned
