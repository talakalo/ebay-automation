## AI code review (short)

### 1) Architecture (POM/OOP)
- Problem: UI actions in tests, mixed responsibilities.
- Fix: move UI logic into `pages/`, keep flows in `flows/`, tests thin.

### 2) Smart locators
- Problem: single brittle selector.
- Fix: 2+ candidates with retries/backoff + logging.

### 3) Stability
- Problem: flaky waits, no recovery.
- Fix: explicit waits, retry on transient failures, better errors.

### 4) Pagination
- Problem: only first page.
- Fix: loop pages until limit reached or no next page.

### 5) Variants
- Problem: add‑to‑cart fails when size/color required.
- Fix: detect dropdowns/buttons and select a valid option.

### 6) Reporting
- Problem: hard to debug failures.
- Fix: attach screenshot + HTML + trace on failure.

### 7) Blocking
- Problem: verification/CAPTCHA stops run.
- Fix: detect and fail/skip/pause with evidence.
## AI-generated code review (static)

This section summarizes typical issues seen in AI-generated UI automation code and how to correct them, aligned to the assessment criteria.

### 1) Architecture (POM/OOP/SRP)
- **Problem**: Selenium calls inside tests, long test methods, no separation of concerns.
  - **Fix**: Move page interactions into `pages/*_page.py` (POM), and business orchestration into `flows/*`.
  - **Repo reference**: `flows/shopping_flow.py` is the business layer; `tests/test_shopping_flow.py` stays thin.

### 2) Smart locators (fallbacks) + logging
- **Problem**: Single brittle locator per element; test breaks with small UI changes.
  - **Fix**: Define **2+ locator candidates** per element and retry them in order.
  - **Repo reference**: `utils/smart_locator.py` (`LocatorSpec`, `SmartLocator.find()`), integrated via `pages/base_page.py` (`self.locator`).
  - **Logging**: Each attempt logs which locator was tried and whether it succeeded.

### 3) Stability (waits, retry, backoff)
- **Problem**: `sleep()` usage, missing waits, flaky clicks, no recovery from transient failures.
  - **Fix**:
    - Prefer explicit waits (`WebDriverWait`) for presence/visibility/clickability.
    - Add retry/backoff for transient Selenium errors (stale elements, click interception, timeouts).
  - **Repo reference**:
    - Backoff in `utils/smart_locator.py`

### 4) Price parsing robustness
- **Problem**: naive parsing (fails on ranges like `$10.99 to $20.00`, different currencies, commas).
  - **Fix**: parse first numeric token, normalize commas, treat ranges carefully.
  - **Repo reference**: `pages/cart_page.py` (`_parse_price`) and `pages/search_page.py` parsing inside result iteration.

### 5) Pagination in search
- **Problem**: only scrapes first page; returns < limit even though more pages exist.
  - **Fix**: loop pages until `limit` reached or no next page.
  - **Repo reference**: `pages/search_page.py` (pagination loop + `NEXT_PAGE` fallback locator).

### 6) Variants selection (size/color)
- **Problem**: add-to-cart fails because listing requires selecting a size/color.
  - **Fix**: detect variant controls and select an available value (random) before clicking add-to-cart.
  - **Repo reference**: `pages/product_page.py` (`select_random_variants_if_present()`).

### 7) Parallelization + remote execution
- **Problem**: shared driver across tests; no Grid support; non-isolated sessions.
  - **Fix**: per-test Playwright context fixture + `--grid-url` (Playwright ws endpoint) + `pytest-xdist`.
  - **Repo reference**: `tests/conftest.py` browser/context fixtures.

### 8) Reporting + diagnostics
- **Problem**: failures are hard to debug; no screenshot, no HTML, no logs.
  - **Fix**: attach screenshot + page source + logs to Allure; use per-run output directories.
  - **Repo reference**: `tests/conftest.py` attaches screenshot+HTML to Allure; per-run dirs under `reports/run_<id>/`.

### 9) Real-world caveat (site verification)
- **Problem**: public sites may serve “Checking your browser…” verification pages.
  - **Fix**: detect “blocked” pages and handle gracefully (skip with evidence) while keeping framework structure correct.
  - **Repo reference**: `pages/search_page.py` raises `SiteBlockedError`, tests skip with reason.

