import os
from urllib.parse import quote_plus


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


BASE_URL = env("BASE_URL", "https://www.ebay.com")
DEFAULT_BROWSER = env("BROWSER", "chrome")
DEFAULT_HEADLESS = (env("HEADLESS", "false") or "false").lower() in ("1", "true", "yes", "y")
GRID_URL = env("GRID_URL", None)
CATEGORY = env("CATEGORY", "shoes")
TEST_NAME = env("TEST_NAME", "test_shopping_flow")
PRICE = int(env("PRICE", "220") or "220")
RUN_ID = env("RUN_ID", None)
REPORTS_DIR = env("REPORTS_DIR", "reports")

# Template for direct-search navigation.
# Example:
#   https://www.ebay.com/sch/i.html?_nkw=shoes&_sacat=0&_from=R40&rt=nc&_udhi=220
SEARCH_PATH_TEMPLATE = "sch/i.html?_nkw={category}&_sacat=0&_from=R40&rt=nc&_udhi={price}"


def build_search_url(base_url: str, category: str, price: int | str) -> str:
    """Build an eBay search URL using the standard template (URL-encoded)."""
    category_q = quote_plus(str(category))
    price_q = quote_plus(str(price))
    return f"{base_url.rstrip('/')}{SEARCH_PATH_TEMPLATE.format(category=category_q, price=price_q)}"





