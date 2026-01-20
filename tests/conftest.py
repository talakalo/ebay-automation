from datetime import datetime
from pathlib import Path
from config.settings import TEST_NAME
import pytest
import allure
import os

from config.settings import DEFAULT_BROWSER, DEFAULT_HEADLESS, GRID_URL
from utils.logger_config import configure_logging
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page


def pytest_addoption(parser):
    parser.addoption("--browser", action="store", default=DEFAULT_BROWSER)
    parser.addoption("--grid-url", action="store", default=GRID_URL)
    # Headless controls
    parser.addoption("--headless", action="store_true", default=DEFAULT_HEADLESS, help="Run browsers headless")
    parser.addoption("--headed", action="store_true", default=False, help="Force headed mode (overrides --headless)")
    parser.addoption("--run-id", action="store", default=None, help="Unique run id used for per-run report directories")
    parser.addoption("--reports-dir", action="store", default="reports", help="Base reports directory")
    parser.addoption("--storage-state", action="store", default=None, help="Path to Playwright storage state json to load")
    parser.addoption("--save-storage-state", action="store", default=None, help="Path to save Playwright storage state json after run")
    parser.addoption(
        "--on-block",
        action="store",
        default="skip",
        choices=("skip", "fail", "pause"),
        help="What to do if the site shows verification/CAPTCHA: skip|fail|pause",
    )
    # Default-on; can be disabled via --no-clean-artifacts.
    parser.addoption(
        "--clean-artifacts",
        action="store_true",
        default=True,
        help="Clean screenshots/reports/logs before running tests (default: on).",
    )
    parser.addoption(
        "--no-clean-artifacts",
        action="store_false",
        dest="clean_artifacts",
        help="Disable pre-test artifact cleanup.",
    )


def pytest_configure(config: pytest.Config) -> None:
    """
    Configure per-worker report directories early (important for xdist + allure).
    allure-pytest reads the results directory very early in the run, so doing this
    in fixtures is too late.
    """
    run_id = config.getoption("--run-id") or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_root = Path(config.getoption("--reports-dir")) / f"run_{run_id}"
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "master")
    reports_dir = run_root / worker_id
    reports_dir.mkdir(parents=True, exist_ok=True)

    os.environ["RUN_ID"] = run_id
    os.environ["REPORTS_DIR"] = str(reports_dir)
    os.environ["ON_BLOCK"] = str(config.getoption("--on-block") or "skip")

    allure_dir = reports_dir / "allure-results"
    allure_dir.mkdir(parents=True, exist_ok=True)

    # Force per-worker allure directory (Allure isn't safe to share between workers).
    if hasattr(config.option, "allure_report_dir"):
        config.option.allure_report_dir = str(allure_dir)
    if hasattr(config.option, "allure_results_dir"):
        config.option.allure_results_dir = str(allure_dir)


@pytest.fixture(scope="session", autouse=True)
def _setup_session(request):
    run_id = request.config.getoption("--run-id") or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_root = Path(request.config.getoption("--reports-dir")) / f"run_{run_id}"
    run_root.mkdir(parents=True, exist_ok=True)

    # xdist: isolate per worker to avoid collisions (allure in particular is not safe to share)
    worker_id = os.environ.get("PYTEST_XDIST_WORKER", "master")
    reports_dir = run_root / worker_id
    reports_dir.mkdir(parents=True, exist_ok=True)

    # expose for other modules/hooks
    os.environ["RUN_ID"] = run_id
    os.environ["REPORTS_DIR"] = str(reports_dir)

    # Configure logging into per-run folder
    configure_logging(log_path=str(reports_dir / "logs" / f"{TEST_NAME}.log"))

    def _clean_dir(path: Path, keep: set[str] | None = None) -> None:
        keep = keep or set()
        if not path.exists():
            return
        for item in path.iterdir():
            if item.name in keep:
                continue
            if item.is_dir():
                for sub in item.rglob("*"):
                    if sub.is_file():
                        sub.unlink(missing_ok=True)
                # remove empty dirs bottom-up
                for subdir in sorted([p for p in item.rglob("*") if p.is_dir()], reverse=True):
                    try:
                        subdir.rmdir()
                    except OSError:
                        pass
                try:
                    item.rmdir()
                except OSError:
                    pass
            else:
                item.unlink(missing_ok=True)

    clean = bool(request.config.getoption("clean_artifacts"))
    # Only one worker should clean (avoid races).
    if clean and worker_id in ("master", "gw0"):
        _clean_dir(run_root)

    # Ensure expected directories exist (especially for Allure).
    (reports_dir / "logs").mkdir(parents=True, exist_ok=True)
    (reports_dir / "screenshots").mkdir(parents=True, exist_ok=True)
    (reports_dir / "traces").mkdir(parents=True, exist_ok=True)
    allure_dir = reports_dir / "allure-results"
    allure_dir.mkdir(parents=True, exist_ok=True)

    yield


@pytest.fixture(scope="session")
def _playwright():
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(request, _playwright) -> Browser:
    browser_name = (request.config.getoption("--browser") or "chromium").lower()
    headless = bool(request.config.getoption("--headless"))
    if bool(request.config.getoption("--headed")):
        headless = False
    grid_url = request.config.getoption("--grid-url")

    # Playwright doesn't use Selenium Grid directly.
    # If grid_url is a ws:// endpoint, we treat it as a Playwright remote endpoint.
    if grid_url and str(grid_url).startswith("ws"):
        # connect to remote browser
        return _playwright.chromium.connect(grid_url)

    if browser_name == "chrome":
        # Use installed Chrome channel if available (often closer to real-user traffic than bundled Chromium).
        return _playwright.chromium.launch(headless=headless, channel="chrome")
    if browser_name == "chromium":
        return _playwright.chromium.launch(headless=headless)
    if browser_name == "firefox":
        return _playwright.firefox.launch(headless=headless)
    if browser_name == "edge":
        # Playwright doesn't have a separate edge engine; use chromium channel if installed.
        return _playwright.chromium.launch(headless=headless, channel="msedge")
    raise ValueError(f"Unsupported browser for Playwright: {browser_name}")


@pytest.fixture()
def context(request, browser: Browser) -> BrowserContext:
    storage_state = request.config.getoption("--storage-state")
    # Baseline "real browser" context settings (not evasion; just consistent UA/locale/viewport).
    ctx_kwargs = {
        "user_agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "viewport": {"width": 1440, "height": 900},
        "locale": "en-US",
        "timezone_id": "America/Los_Angeles",
        "java_script_enabled": True,
        "accept_downloads": True,
        "ignore_https_errors": True,
        "extra_http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
        },
    }
    if storage_state:
        ctx = browser.new_context(storage_state=storage_state, **ctx_kwargs)
    else:
        ctx = browser.new_context(**ctx_kwargs)
    yield ctx
    save_path = request.config.getoption("--save-storage-state")
    if save_path:
        try:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            ctx.storage_state(path=save_path)
        except Exception:
            pass
    ctx.close()


@pytest.fixture()
def page(request, context: BrowserContext) -> Page:
    reports_dir = Path(os.environ.get("REPORTS_DIR", "reports"))
    trace_dir = reports_dir / "traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    trace_path = trace_dir / f"{request.node.name}_{datetime.now().strftime('%H%M%S')}.zip"

    try:
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
    except Exception:
        pass

    p = context.new_page()
    yield p

    try:
        context.tracing.stop(path=str(trace_path))
    except Exception:
        pass
    p.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    
    if report.when == "call" and report.failed:
        page = item.funcargs.get("page")
        if not page:
            return

        # Per-run screenshots directory
        reports_dir = Path(os.environ.get("REPORTS_DIR", "reports"))
        out_dir = reports_dir / "screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        
        file_name = f"{item.name}_{datetime.now().strftime('%H%M%S')}"
        
        try:
            png_path = out_dir / f"{file_name}.png"
            html_path = out_dir / f"{file_name}.html"
            page.screenshot(path=str(png_path), full_page=True)
            html_path.write_text(page.content() or "", encoding="utf-8")

            try:
                allure.attach.file(str(png_path), name="screenshot", attachment_type=allure.attachment_type.PNG)
                allure.attach.file(str(html_path), name="page_source", attachment_type=allure.attachment_type.HTML)
            except Exception:
                pass
        except Exception as e:
            print(f"Failed to save artifacts: {e}")


