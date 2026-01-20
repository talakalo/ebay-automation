import os
import pytest
from utils.exceptions import SiteBlockedError
from utils.data_loader import load_scenarios
from flows.shopping_flow import ShoppingFlow

@pytest.mark.smoke
class TestShoppingFlow:
    @pytest.mark.parametrize("scenario", load_scenarios("data/scenarios.yaml"), ids=lambda s: s.name)
    def test_search_and_add_to_cart(self, page, scenario):
        flow = ShoppingFlow(page)
        try:
            urls = flow.searchItemsByNameUnderPrice(scenario.query, scenario.max_price, scenario.limit, base_url=scenario.base_url)
        except SiteBlockedError as e:
            mode = (os.environ.get("ON_BLOCK") or "skip").lower()
            if mode == "fail":
                pytest.fail(str(e))
            pytest.skip(str(e))
        # Spec: returning 0 items is valid; but for this E2E we require at least 1 to continue.
        assert len(urls) > 0, f"No items found under ${scenario.max_price}"
        
        flow.addItemsToCart(
            urls[: scenario.add_count],
            base_url=scenario.base_url,
            query=scenario.query,
            max_price=scenario.max_price,
        )
        
        # 3. Verify total (best-effort; cart pages vary)
        flow.assertCartTotalNotExceeds(
            budgetPerItem=scenario.max_price,
            itemsCount=min(len(urls), scenario.add_count),
        )





