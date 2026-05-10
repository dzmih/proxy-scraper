from __future__ import annotations

import asyncio
import random
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from playwright.async_api import BrowserContext, Page, async_playwright

from .config import ScraperConfig

_DEFAULT_USER_AGENTS: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]

_DEFAULT_VIEWPORTS: list[dict[str, int]] = [
    {"width": 1920, "height": 1080},
    {"width": 1366, "height": 768},
    {"width": 1440, "height": 900},
    {"width": 1280, "height": 800},
    {"width": 1536, "height": 864},
]

_STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
Object.defineProperty(navigator, 'plugins', {
    get: () => {
        const p = [
            { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer', description: 'Portable Document Format' },
            { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai', description: '' },
            { name: 'Native Client', filename: 'internal-nacl-plugin', description: '' },
        ];
        Object.defineProperty(p, 'length', { get: () => 3 });
        return p;
    },
});
window.chrome = { runtime: { onMessage: { addListener: () => {} } } };
const _origQuery = window.navigator.permissions.query.bind(navigator.permissions);
window.navigator.permissions.__proto__.query = (params) =>
    params.name === 'notifications'
        ? Promise.resolve({ state: Notification.permission, onchange: null })
        : _origQuery(params);
"""


async def gaussian_delay(mean: float, std: float) -> None:
    await asyncio.sleep(max(0.05, random.gauss(mean, std)))


async def simulate_human_scroll(page: Page) -> None:
    total_height: int = await page.evaluate("document.body.scrollHeight")
    current = 0
    while current < total_height:
        current = min(current + random.randint(200, 500), total_height)
        await page.evaluate(f"window.scrollTo(0, {current})")
        await asyncio.sleep(random.uniform(0.04, 0.18))


async def simulate_mouse_movement(page: Page) -> None:
    vp = page.viewport_size or {"width": 1280, "height": 800}
    for _ in range(random.randint(3, 7)):
        x = random.randint(80, vp["width"] - 80)
        y = random.randint(80, vp["height"] - 80)
        await page.mouse.move(x, y, steps=random.randint(6, 18))
        await asyncio.sleep(random.uniform(0.04, 0.14))


async def _apply_stealth(page: Page) -> None:
    await page.add_init_script(_STEALTH_SCRIPT)


@asynccontextmanager
async def browser_context(
    config: ScraperConfig,
    proxy: Optional[dict[str, str]] = None,
) -> AsyncIterator[BrowserContext]:
    user_agents = config.user_agents or _DEFAULT_USER_AGENTS
    viewports = config.viewports or _DEFAULT_VIEWPORTS

    context_kwargs: dict = {
        "viewport": random.choice(viewports),
        "user_agent": random.choice(user_agents),
        "locale": "en-US",
        "timezone_id": "America/New_York",
        "java_script_enabled": True,
        "bypass_csp": True,
        "extra_http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "DNT": "1",
        },
    }
    if proxy:
        context_kwargs["proxy"] = proxy

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
            ],
        )
        context = await browser.new_context(**context_kwargs)
        try:
            yield context
        finally:
            await context.close()
            await browser.close()


@asynccontextmanager
async def new_page(context: BrowserContext) -> AsyncIterator[Page]:
    page = await context.new_page()
    await _apply_stealth(page)
    try:
        yield page
    finally:
        await page.close()
