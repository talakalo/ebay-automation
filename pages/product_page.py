import re
import random

from pages.base_page import BasePage
from utils.exceptions import ElementActionError
from utils.smart_locator import LocatorSpec
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

class ProductPage(BasePage):
    # eBay varies; keep multiple candidates.
    ADD_TO_CART = LocatorSpec.from_any(
        "product.add_to_cart",
        [
            "css=#atcBtn_btn_1",
            "css=a[aria-label*='Add to cart' i]",
            "css=button[aria-label*='Add to cart' i]",
            # Newer eBay ATC component (codegen often records data-testid)
            "css=[data-testid='x-atc-action'] [data-testid='ux-call-to-action']",
            "xpath=//*[self::a or self::button][contains(normalize-space(.), 'Add to cart')]",
        ],
    )

    PRODUCT_TITLE = LocatorSpec.from_any(
        "product.title",
        [
            "css=h1.x-item-title__mainTitle span",
            "css=h1.x-item-title__mainTitle",
            "css=h1",
        ],
    )

    ADDED_TO_CART_HINT = LocatorSpec.from_any(
        "product.added_to_cart_hint",
        [
            "text=Added to cart",
            "xpath=//*[contains(.,'Added to cart')]",
        ],
    )

    CLOSE_DIALOG = LocatorSpec.from_any(
        "product.close_dialog",
        [
            "css=button[aria-label='Close dialog']",
            "css=button[aria-label*='Close' i]",
            "xpath=//button[contains(translate(@aria-label,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'close')]",
        ],
    )

    @staticmethod
    def extract_item_id(url: str) -> str | None:
        m = re.search(r"/itm/(\d+)", url or "")
        return m.group(1) if m else None

    def navigate_to_product(self, url: str) -> None:
        """High-level API: navigate to a product page and wait until it stabilizes."""
        self.open_url(url)
        try:
            self.locator.locator(self.PRODUCT_TITLE)
        except Exception:
            return

    def assert_opened_product(self, expected_href: str | None = None, expected_item_id: str | None = None) -> None:
        """Verify the product page corresponds to what we clicked (by item id in URL)."""
        current = self.page.url or ""
        actual_id = self.extract_item_id(current)
        expected_id = expected_item_id or (self.extract_item_id(expected_href or "") if expected_href else None)
        if expected_id and actual_id and expected_id != actual_id:
            raise ElementActionError(f"Opened product does not match clicked item (expected={expected_id}, actual={actual_id}, url={current!r})")

    def select_random_variants_if_present(self) -> None:
        """
        If eBay listing requires variants (size/color), they are often under select#msku-sel-*.
        This method selects random available options.

        Real eBay also uses *button-based* pickers (role=button, name like "Size: Select", "Color: Select").
        We handle both patterns (best-effort).
        """
        # 1) <select> based variants
        selects = self.page.locator("css=select[id^='msku-sel-']")
        for i in range(selects.count()):
            sel = selects.nth(i)
            try:
                values = sel.locator("css=option").evaluate_all(
                    """opts => opts
                      .filter(o => !o.disabled && o.value && o.value.trim().length > 0)
                      .map(o => o.value)"""
                )
                if not values:
                    continue
                sel.select_option(value=random.choice(values))
            except Exception:
                continue

        # 1b) Generic <select> elements (some listings use different ids)
        self._select_from_select_elements()

        # 2) Button/listbox based variants (codegen commonly records these)
        # Button-based pickers (accessible names like "US Shoe Size: Select", "Color: Select", etc.)
        def _pick_from_button(name_re: str) -> None:
            try:
                btn = self.page.get_by_role("button", name=re.compile(name_re, re.I)).first
                btn.click(timeout=2_000)
            except Exception:
                return

            # Prefer role=option; fall back to listbox items
            options = self.page.get_by_role("option")
            if options.count() == 0:
                options = self.page.locator("[role='listbox'] *")
            # Avoid non-options like "Most popular"
            options = options.filter(has_not_text=re.compile(r"most popular", re.I))

            for _ in range(6):
                if options.count() == 0:
                    return
                idx = random.randrange(0, min(options.count(), 12))
                opt = options.nth(idx)
                try:
                    txt = (opt.inner_text(timeout=500) or "").strip()
                    if not txt or re.search(r"\bselect\b", txt, re.I):
                        continue
                    opt.click(timeout=2_000)
                    self.page.wait_for_timeout(300)
                    return
                except Exception:
                    continue

        try:
            _pick_from_button(r"(shoe size|us shoe size|size).*select")
            _pick_from_button(r"(color|colour).*select")
        except Exception:
            pass

    def _select_from_select_elements(self) -> None:
        selects = self.page.locator("select")
        for i in range(selects.count()):
            sel = selects.nth(i)
            try:
                if not sel.is_visible():
                    continue
            except Exception:
                continue
            try:
                current = (sel.input_value() or "").strip()
            except Exception:
                current = ""
            if current:
                continue
            try:
                values = sel.locator("css=option").evaluate_all(
                    """opts => opts
                      .filter(o => !o.disabled && o.value && o.value.trim().length > 0)
                      .filter(o => !/select/i.test(o.textContent || ""))
                      .map(o => o.value)"""
                )
                if values:
                    sel.select_option(value=random.choice(values))
                    self.page.wait_for_timeout(200)
            except Exception:
                continue

        # Prefer explicit Color/Size selects if present
        for label_re in (r"color", r"size"):
            try:
                combo = self.page.get_by_role("combobox", name=re.compile(label_re, re.I)).first
                if combo and combo.is_visible():
                    current = (combo.input_value() or "").strip()
                    if not current:
                        values = combo.locator("css=option").evaluate_all(
                            """opts => opts
                              .filter(o => !o.disabled && o.value && o.value.trim().length > 0)
                              .filter(o => !/select/i.test(o.textContent || ""))
                              .map(o => o.value)"""
                        )
                        if values:
                            combo.select_option(value=random.choice(values))
                            self.page.wait_for_timeout(200)
            except Exception:
                continue

    def _has_unselected_variants(self) -> bool:
        try:
            # Any visible "Select" buttons inside variant panel
            if self.page.locator("[data-testid='x-msku-evo'] button:has-text('Select')").count() > 0:
                return True
        except Exception:
            pass
        try:
            selects = self.page.locator("select")
            for i in range(selects.count()):
                sel = selects.nth(i)
                if not sel.is_visible():
                    continue
                try:
                    val = (sel.input_value() or "").strip()
                except Exception:
                    val = ""
                if not val:
                    return True
        except Exception:
            pass
        return False

    def _dismiss_variant_overlays(self) -> None:
        """
        If a listbox/option overlay is still open, it can block Add to cart.
        Best-effort: close with Escape and click outside.
        """
        try:
            overlay = self.page.locator("[role='listbox'], .listbox__option")
            if overlay.count() == 0:
                return
            if overlay.first.is_visible():
                try:
                    self.page.keyboard.press("Escape")
                except Exception:
                    pass
                try:
                    self.page.locator("body").click(position={"x": 5, "y": 5})
                except Exception:
                    pass
                try:
                    overlay.first.wait_for(state="hidden", timeout=2_000)
                except Exception:
                    pass
        except Exception:
            return

    def add_to_cart(self):
        self.select_random_variants_if_present()
        if self._has_unselected_variants():
            # retry once if a required selection is still missing
            self.select_random_variants_if_present()
        if self._has_unselected_variants():
            raise ElementActionError("Product requires color/size selection before adding to cart")
        self._dismiss_variant_overlays()
        try:
            self.locator.click(self.ADD_TO_CART)
            # eBay may navigate to cart OR show an "Added to cart" overlay.
            try:
                self.page.wait_for_url(re.compile(r"cart\\.ebay\\.com"), timeout=7_000)
                return
            except Exception:
                pass
            try:
                self.locator.locator(self.ADDED_TO_CART_HINT).first.wait_for(state="visible", timeout=7_000)
                # Best-effort close overlay to keep browsing stable.
                try:
                    self.locator.click(self.CLOSE_DIALOG)
                except Exception:
                    pass
            except Exception:
                # If neither navigation nor overlay appears, continue and let cart assertion handle it.
                pass
        except Exception as e:
            raise ElementActionError("Failed to find/click an Add to cart button on ProductPage") from e

    def has_add_to_cart_option(self, timeout_s: int = 5) -> bool:
        """Return True if an Add to cart button is found/clickable (best-effort)."""
        try:
            # Temporarily override wait by constructing a new locator with shorter timeout
            from utils.smart_locator import SmartLocator

            tmp = SmartLocator(page=self.page, logger=self.logger, timeout_ms=timeout_s * 1000)
            tmp.locator(self.ADD_TO_CART).first.is_enabled()
            return True
        except Exception:
            return False





