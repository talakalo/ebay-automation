## ebay-automation (Senior Automation Assessment)

Enterprise-style **Playwright (Python) + pytest** automation framework demonstrating:
- **E2E shopping flow**: search → filter by price → open product → add to cart → verify cart total
- **Page Object Model (POM)** + OOP + thin tests (business flows live in `flows/`)
- **Smart Locators**: each element has **2+ locator candidates** with fallback attempts + logging
- **Resilience**: explicit waits, retries with backoff (for transient Selenium errors), clear exceptions
- **Data-driven**: scenarios loaded from external YAML (`data/scenarios.yaml`)
- **Parallel/Remote-ready**: supports `--grid-url` and multiple browsers (`--browser chrome|firefox|edge`)
- **Reporting**: Allure attachments (screenshot + page source on failure)

## Project structure

```text
config/          settings + URL templates
data/            YAML scenarios (data-driven)
flows/           high-level business flows (tests call these)
pages/           POM classes
tests/           pytest tests (thin)
utils/           locator/logging helpers
```


## Setup

```bash
python -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python -m playwright install
```

Playwright browsers should be installed via `playwright install`.

## Run

Local (single worker):

```bash
./venv/bin/pytest -q
```

## Running against the real eBay site

eBay may show a verification page (“Checking your browser…”) for automated traffic. This repo supports a **human-assisted bootstrap** that saves a Playwright `storage_state.json` so subsequent runs reuse the verified session.

### 1) Bootstrap a verified session (headed)

Run once, solve the verification manually in the opened browser, then the session state is saved:

```bash
./venv/bin/pytest -q tests/test_shopping_flow.py --headed --on-block pause --save-storage-state ./.storage_state.json
```

### 2) Reuse the session state (headless or headed)

```bash
./venv/bin/pytest -q tests/test_shopping_flow.py --storage-state ./.storage_state.json
```

### Block handling

- `--on-block skip` (default): skip the test with a clear reason
- `--on-block fail`: fail immediately
- `--on-block pause`: pause so a human can solve verification and resume

Parallel (xdist):

```bash
./venv/bin/pytest -q -n 2
```

Remote (Grid/Moon):

```bash
./venv/bin/pytest -q --grid-url http://localhost:4444/wd/hub --browser chrome
```

Note: Playwright does **not** run on Selenium Grid/Moon directly. In this repo, `--grid-url` is treated as a Playwright `ws://...` endpoint **only** (if you provide one). Otherwise, local browsers are used.

Per-run report directory (unique):

```bash
./venv/bin/pytest -q --run-id my_run_01 --alluredir reports/run_my_run_01/allure-results
```

Allure results:

```bash
./venv/bin/pytest -q --alluredir reports/allure-results
allure serve reports/allure-results
```

## Artifacts
- **Screenshots + HTML on failure**: `screenshots/` (+ attached to Allure when enabled)
- **Logs**: `reports/run_<id>/logs/{TEST_NAME}.log`

By default, `screenshots/`, `reports/`, and old log files are cleaned before a run. Disable with `--no-clean-artifacts`.

## Notes / limitations

eBay can serve a “Checking your browser…” verification flow. When the framework detects a block/verification page, the test is **skipped** with a clear reason and the HTML/screenshot is saved for debugging.

## AI code review deliverable
See `docs/ai_code_review.md`.

