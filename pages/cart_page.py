import re

from pages.base_page import BasePage
from utils.exceptions import ElementActionError
from utils.smart_locator import LocatorSpec

class CartPage(BasePage):
    CART_ITEMS = LocatorSpec.from_any(
        "cart.items",
        [
            "css=.cart-bucket",
            "css=[data-test-id='cart-line-item']",
        ],
    )
    # Common price selectors in cart/checkout flows (best-effort).
    LINE_PRICE = LocatorSpec.from_any(
        "cart.line_price",
        [
            "css=[data-test-id*='item-price' i]",
            "css=.item-price",
            "css=.cart-bucket-lineitem .item-price",
        ],
    )
    ITEM_LINK = LocatorSpec.from_any(
        "cart.item_link",
        [
            "css=a[href*='/itm/']",
            "xpath=//a[contains(@href,'/itm/')]",
        ],
    )
    SUBTOTAL = LocatorSpec.from_any(
        "cart.subtotal",
        [
            "css=[data-test-id*='cart-subtotal' i]",
            "css=[data-test-id*='subtotal' i]",
            "css=[data-test-id='subtotal-value']",
            "css=.font-title-3",
            "css=.atc-subtotal span",
            "css=div:has-text('Subtotal') + div",
            "xpath=//*[contains(., 'Subtotal')]/following::*[1]",
        ],
    )

    def get_cart_item_count(self):
        try:
            return self.locator.locator(self.CART_ITEMS).count()
        except Exception:
            return 0

    def _parse_price(self, text: str) -> float | None:
        if not text:
            return None
        m = re.search(r"([0-9]+(?:\\.[0-9]{2})?)", text.replace(",", ""))
        if not m:
            return None
        try:
            return float(m.group(1))
        except ValueError:
            return None

    def _ensure_on_cart(self) -> None:
        if "cart" not in (self.page.url or "").lower():
            self.open_url("https://cart.ebay.com")
        try:
            self.locator.locator(self.CART_ITEMS)
        except Exception:
            return

    def assert_item_in_cart(self, item_id: str) -> None:
        """Verify the cart contains a link to the expected item id (best-effort)."""
        self._ensure_on_cart()
        loc = self.locator.locator(self.ITEM_LINK)
        for i in range(loc.count()):
            href = loc.nth(i).get_attribute("href") or ""
            if f"/itm/{item_id}" in href:
                return
        raise ElementActionError(f"Item {item_id} was not found in cart")

    def get_line_item_prices(self) -> list[float]:
        """Return parsed line item prices currently visible in the cart."""
        self._ensure_on_cart()
        prices: list[float] = []
        loc = self.locator.locator(self.LINE_PRICE)
        for i in range(loc.count()):
            txt = loc.nth(i).inner_text(timeout=2_000)
            p = self._parse_price(txt or "")
            if p is not None:
                prices.append(p)
        return prices

    def get_subtotal(self) -> float | None:
        """Best-effort: read cart subtotal."""
        try:
            el = self.locator.locator(self.SUBTOTAL).first
            return self._parse_price(el.inner_text(timeout=2_000) or "")
        except Exception:
            return None

    def assert_total_not_exceeds(self, budget_per_item: float, items_count: int) -> None:
        """
        High-level API: assert cart total (best-effort line-item sum) <= budget_per_item * items_count.
        """
        self._ensure_on_cart()
        subtotal = self.get_subtotal()
        if subtotal is not None:
            total = subtotal
        else:
            prices = self.get_line_item_prices()
            if not prices:
                raise ElementActionError("Could not extract any line-item prices from cart")
            total = sum(prices[:items_count])
        limit = float(budget_per_item) * int(items_count)
        assert total <= limit, f"Cart total {total:.2f} exceeds limit {limit:.2f} (items_count={items_count})"





