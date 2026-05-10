# Async Web Scraper

A production-grade async web scraper built with Playwright, BeautifulSoup4, and pandas. Designed for portfolio demonstration against [books.toscrape.com](http://books.toscrape.com/) — a legal, purpose-built scraping sandbox.

## Features

| Feature | Implementation |
|---|---|
| Async I/O | `asyncio` + Playwright async API |
| Stealth | Randomized viewport/UA, disabled `navigator.webdriver`, spoofed plugins/permissions |
| Human simulation | Gaussian delays, mouse movement, incremental scroll |
| Proxy rotation | File or env var, ban detection, automatic failover |
| Concurrency control | `asyncio.Semaphore` with configurable limit |
| Retry / backoff | Exponential backoff, per-attempt proxy rotation |
| Flexible output | CSV, JSON, or SQLite via pandas |
| Configuration | Declarative YAML; CLI flags override any field |
| Logging | Rotating file log + stdout mirror |

## Quick Start

```bash
pip install -r requirements.txt
playwright install chromium

cp config.example.yaml config.yaml
python -m scraper.pipeline --config config.yaml --format csv --limit 100
```

## CLI Reference

```
python -m scraper.pipeline --config <path> [--output <path>] [--format csv|json|sqlite] [--limit N]
```

| Flag | Description |
|---|---|
| `--config` | Path to YAML config file (required) |
| `--output` | Output path without extension; overrides `output_path` in config |
| `--format` | Export format; overrides `output_format` in config |
| `--limit` | Cap on total products scraped |

## Configuration

All fields documented in `config.example.yaml`:

```yaml
target_url: "http://books.toscrape.com/"

selectors:
  container: "article.product_pod"
  name: "h3 > a"
  price: "p.price_color"
  rating: "p.star-rating"
  url: "h3 > a"
  next_page: "li.next > a"

output_format: "csv"       # csv | json | sqlite
output_path: "output/books"
proxy_list_path: null      # path to newline-separated proxy list, or null
concurrency_limit: 3       # max simultaneous browser contexts
max_retries: 3
backoff_base: 2.0          # seconds; retry N uses base^N
page_limit: 5              # null = scrape all pages
request_delay_mean: 2.0    # gaussian mean between requests (seconds)
request_delay_std: 0.5
```

### Proxy List Format

One proxy per line — bare `host:port` or full URL:

```
192.168.1.1:8080
http://user:pass@proxy.example.com:3128
socks5://10.0.0.2:1080
```

Or export as a comma-separated env variable:

```bash
export PROXY_LIST="192.168.1.1:8080,10.0.0.2:3128"
```

## Running Tests

```bash
pytest
```

Tests use mocked Playwright responses — no network access required.

## Project Structure

```
scraper/
├── scraper/
│   ├── __init__.py       # Public re-exports
│   ├── browser.py        # Playwright context factory, stealth patches, human simulation
│   ├── config.py         # YAML loader, typed dataclasses
│   ├── parser.py         # BeautifulSoup4 extraction → Product dataclass
│   ├── pipeline.py       # Async pipeline, retry logic, semaphore, argparse CLI
│   ├── proxy.py          # ProxyManager — rotation, ban detection
│   └── storage.py        # DataStore — pandas normalisation + CSV/JSON/SQLite export
├── tests/
│   ├── test_parser.py    # Parser unit tests (no network)
│   └── test_pipeline.py  # Pipeline tests with mocked Playwright
├── config.example.yaml
├── pytest.ini
├── requirements.txt
└── README.md
```

## Extending to Other Sites

1. Copy `config.example.yaml` and update `target_url` and `selectors` to match the target site's DOM.
2. If the site uses a non-standard product schema, subclass `ProductParser` and override `_parse_item`.
3. Adjust `request_delay_mean` / `request_delay_std` to respect the site's rate limits.

## Output Example (CSV)

```
name,price,rating,url
A Light in the Attic,51.77,3,http://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html
Tipping the Velvet,53.74,1,http://books.toscrape.com/catalogue/tipping-the-velvet_999/index.html
...
```
