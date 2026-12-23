import gzip
import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
LIVE = os.environ.get("TWEETCAPTURE_LIVE") == "1"


def pytest_collection_modifyitems(config, items):
    if LIVE:
        return
    skip = pytest.mark.skip(reason="live test, set TWEETCAPTURE_LIVE=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


def run_async(coro):
    """asyncio.run() in a worker thread (the sync Playwright fixture owns the main loop)."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coro).result()


def load_fixture(name):
    with gzip.open(FIXTURES / f"{name}.html.gz", "rt", encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def x_page(browser):
    """Open a saved X page (no network) with page.js loaded."""
    from tweetcapture.screenshot import PAGE_SCRIPT

    context = browser.new_context()
    context.route("**/*", lambda route: route.abort())
    page = context.new_page()

    def open_fixture(name):
        page.set_content(load_fixture(name))
        page.add_script_tag(content=PAGE_SCRIPT)
        return page

    yield open_fixture
    context.close()
