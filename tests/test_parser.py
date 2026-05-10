from __future__ import annotations

import pytest

from scraper.parser import Product, ProductParser

_SELECTORS: dict[str, str] = {
    "container": "article.product_pod",
    "name": "h3 > a",
    "price": "p.price_color",
    "rating": "p.star-rating",
    "url": "h3 > a",
    "next_page": "li.next > a",
}

_BASE_URL = "http://books.toscrape.com/"

_TWO_BOOKS_HTML = """
<html><body>
<article class="product_pod">
    <p class="star-rating Three"></p>
    <h3><a href="catalogue/book-one_1/index.html" title="A Light in the Attic">A Light in...</a></h3>
    <p class="price_color">£51.77</p>
</article>
<article class="product_pod">
    <p class="star-rating One"></p>
    <h3><a href="catalogue/book-two_2/index.html" title="Tipping the Velvet">Tipping the...</a></h3>
    <p class="price_color">£53.74</p>
</article>
<ul class="pager">
    <li class="next"><a href="catalogue/page-2.html">next</a></li>
</ul>
</body></html>
"""

_SINGLE_BOOK_NO_NEXT_HTML = """
<html><body>
<article class="product_pod">
    <p class="star-rating Five"></p>
    <h3><a href="catalogue/last-book_50/index.html" title="The Last Book">The Last Book</a></h3>
    <p class="price_color">£12.50</p>
</article>
</body></html>
"""

_EMPTY_HTML = "<html><body><p>No products</p></body></html>"

_MALFORMED_ITEM_HTML = """
<html><body>
<article class="product_pod">
</article>
<article class="product_pod">
    <p class="star-rating Two"></p>
    <h3><a href="catalogue/valid_1/index.html" title="Valid Book">Valid Book</a></h3>
    <p class="price_color">£9.99</p>
</article>
</body></html>
"""


def _make_parser() -> ProductParser:
    return ProductParser(_BASE_URL, _SELECTORS)


class TestParseListingCount:
    def test_two_valid_items(self) -> None:
        products = _make_parser().parse_listing(_TWO_BOOKS_HTML)
        assert len(products) == 2

    def test_empty_page(self) -> None:
        products = _make_parser().parse_listing(_EMPTY_HTML)
        assert products == []

    def test_skips_malformed_items(self) -> None:
        products = _make_parser().parse_listing(_MALFORMED_ITEM_HTML)
        assert len(products) == 1


class TestParseListingFields:
    def setup_method(self) -> None:
        self.products = _make_parser().parse_listing(_TWO_BOOKS_HTML)

    def test_names_extracted_from_title_attribute(self) -> None:
        assert self.products[0].name == "A Light in the Attic"
        assert self.products[1].name == "Tipping the Velvet"

    def test_prices_parsed_as_float(self) -> None:
        assert self.products[0].price == pytest.approx(51.77)
        assert self.products[1].price == pytest.approx(53.74)

    def test_ratings_converted_from_words(self) -> None:
        assert self.products[0].rating == 3
        assert self.products[1].rating == 1

    def test_urls_are_absolute(self) -> None:
        assert self.products[0].url == "http://books.toscrape.com/catalogue/book-one_1/index.html"
        assert self.products[1].url == "http://books.toscrape.com/catalogue/book-two_2/index.html"

    def test_five_star_rating(self) -> None:
        products = _make_parser().parse_listing(_SINGLE_BOOK_NO_NEXT_HTML)
        assert products[0].rating == 5


class TestExtractNextPage:
    def test_next_page_url_present(self) -> None:
        url = _make_parser().extract_next_page(_TWO_BOOKS_HTML)
        assert url == "http://books.toscrape.com/catalogue/page-2.html"

    def test_next_page_url_absent(self) -> None:
        url = _make_parser().extract_next_page(_SINGLE_BOOK_NO_NEXT_HTML)
        assert url is None

    def test_next_page_on_empty_page(self) -> None:
        url = _make_parser().extract_next_page(_EMPTY_HTML)
        assert url is None


class TestPriceEdgeCases:
    def test_missing_price_element_returns_zero(self) -> None:
        html = """
        <html><body>
        <article class="product_pod">
            <p class="star-rating Two"></p>
            <h3><a href="catalogue/x_1/index.html" title="Book X">Book X</a></h3>
        </article>
        </body></html>
        """
        products = _make_parser().parse_listing(html)
        assert products[0].price == 0.0

    def test_non_numeric_price_returns_zero(self) -> None:
        html = """
        <html><body>
        <article class="product_pod">
            <p class="star-rating Two"></p>
            <h3><a href="catalogue/x_1/index.html" title="Book X">Book X</a></h3>
            <p class="price_color">N/A</p>
        </article>
        </body></html>
        """
        products = _make_parser().parse_listing(html)
        assert products[0].price == 0.0
