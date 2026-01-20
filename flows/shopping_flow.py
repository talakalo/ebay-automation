from __future__ import annotations

import os
from datetime import datetime
from dataclasses import dataclass

from pages.cart_page import CartPage
from pages.product_page import ProductPage
from pages.search_page import SearchPage
from utils.exceptions import SiteBlockedError
from flows.auth_flow import AuthFlow, Credentials
import allure


@dataclass(frozen=True)
class SearchResult:
    href: str
    item_id: str | None
    listing_id: str | None


class ShoppingFlow:
    def __init__(self, page):
        self.page = page
        self.auth_flow = AuthFlow(page)
        self.search_page = SearchPage(page)
        self.cart_page = CartPage(page)

    def _reset_pages(self, page) -> None:
        """Recreate page objects if the underlying Page was recreated."""
        if page is self.page:
            return
        self.page = page
        self.auth_flow = AuthFlow(page)
        self.search_page = SearchPage(page)
        self.cart_page = CartPage(page)

    # --- Required function names (assessment) ---
    def searchItemsByNameUnderPrice(self, query: str, maxPrice: int, limit: int = 5, *, base_url: str) -> list[str]:
        try:
            urls = self.search_page.search_items_by_name_under_price(
                query=query,
                max_price=maxPrice,
                limit=limit,
                base_url=base_url,
            )
            self._reset_pages(self.search_page.page)
            return urls
        except SiteBlockedError:
            on_block = os.environ.get("ON_BLOCK", "skip").lower()
            if on_block == "pause":
                self.search_page.pause_for_manual_verification_if_supported()
                # retry once after manual intervention
                urls = self.search_page.search_items_by_name_under_price(
                    query=query,
                    max_price=maxPrice,
                    limit=limit,
                    base_url=base_url,
                )
                self._reset_pages(self.search_page.page)
                return urls
            raise

    def addItemsToCart(self, urls: list[str], *, base_url: str, query: str, max_price: int) -> None:
        items: list[SearchResult] = []
        for href in urls:
            item_id = SearchPage.extract_item_id(href)
            listing_id = self.search_page.listing_id_by_href.get(href)
            items.append(SearchResult(href=href, item_id=item_id, listing_id=listing_id))
        self.add_items_to_cart(base_url=base_url, query=query, max_price=max_price, items=items)

    def assertCartTotalNotExceeds(self, budgetPerItem: float, itemsCount: int) -> None:
        self.assert_cart_total_not_exceeds(budget_per_item=budgetPerItem, items_count=itemsCount)

    # --- Business flow helpers ---
    def ensure_authenticated(self, *, base_url: str, creds: Credentials | None = None) -> None:
        self.auth_flow.ensure_authenticated(base_url=base_url, creds=creds)

    def search_items_by_name_under_price(self, *, base_url: str, query: str, max_price: int, limit: int = 5) -> list[SearchResult]:
        hrefs = self.search_page.search_items_by_name_under_price(query=query, max_price=max_price, limit=limit, base_url=base_url)
        results: list[SearchResult] = []
        for href in hrefs:
            item_id = SearchPage.extract_item_id(href)
            if item_id:
                results.append(SearchResult(href=href, item_id=item_id))
        return results

    def add_items_to_cart(self, *, base_url: str, query: str, max_price: int, items: list[SearchResult]) -> None:
        for item in items:
            origin_page, product_page, opened_new_tab = self.search_page.click_product_from_results(
                item.item_id,
                href=item.href,
                listing_id=item.listing_id,
            )
            product = ProductPage(product_page)
            product.assert_opened_product(expected_href=item.href, expected_item_id=item.item_id)
            # Some listings may not support add-to-cart; skip them gracefully.
            if not product.has_add_to_cart_option(timeout_s=5):
                if opened_new_tab:
                    product_page.close()
                    self.search_page = SearchPage(origin_page)
                else:
                    self.search_page.open_search(base_url, category=query, price=max_price)
                continue

            product.add_to_cart()

            # Evidence per item (requirement): screenshot after adding
            reports_dir = os.environ.get("REPORTS_DIR", "reports")
            out_dir = os.path.join(reports_dir, "screenshots")
            os.makedirs(out_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            png_path = os.path.join(out_dir, f"ADDED_item_{item.item_id}_{ts}.png")
            try:
                product_page.screenshot(path=png_path, full_page=True)
                try:
                    allure.attach.file(png_path, name=f"added_{item.item_id}", attachment_type=allure.attachment_type.PNG)
                except Exception:
                    pass
            except Exception:
                pass

            self.cart_page.assert_item_in_cart(item.item_id)
            if opened_new_tab:
                product_page.close()
                self.search_page = SearchPage(origin_page)
                self.cart_page = CartPage(origin_page)
            else:
                self.search_page.open_search(base_url, category=query, price=max_price)

    def assert_cart_total_not_exceeds(self, *, budget_per_item: float, items_count: int) -> None:
        self.cart_page.assert_total_not_exceeds(budget_per_item=budget_per_item, items_count=items_count)

