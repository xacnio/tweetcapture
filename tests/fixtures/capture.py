"""Refresh the DOM fixtures used by tests/test_page.py.

Run it when X changes its markup:

    python tests/fixtures/capture.py            # all fixtures
    python tests/fixtures/capture.py photo gif  # some of them

Each fixture is the <main> element of a live tweet page with scripts,
styles, class names and SVG paths removed, so the tests also prove that
page.js does not depend on X's generated class names.
"""

import asyncio
import gzip
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from tweetcapture.browser import launch_browser, new_context, new_page
from tweetcapture.screenshot import PAGE_SCRIPT
from tweetcapture.utils import parse_tweet_url

HERE = Path(__file__).parent

FIXTURES = {
    "elon": "https://x.com/elonmusk/status/1585841080431321088",
    "parent": "https://x.com/elonmusk/status/1587911540770222081",
    "photo": "https://x.com/elonmusk/status/1527418023069503511",
    "video": "https://x.com/elonmusk/status/1533408313894912001",
    "gif": "https://x.com/elonmusk/status/1521195604596113408",
    "quote": "https://x.com/X/status/1722695941348569464",
    "card": "https://x.com/verge/status/2135743497370054971",
    "poll": "https://x.com/hypergpt/status/1737793890957316278",
    "translation": "https://x.com/shafeeqkwt/status/1788956176148824210",
    "note": "https://x.com/PerceptivTrader/status/1788923630618890632",
}

SERIALIZE = r"""
() => {
  const main = document.querySelector("main").cloneNode(true);
  main.querySelectorAll("script, style, noscript, link").forEach((e) => e.remove());
  main.querySelectorAll("svg").forEach((svg) => { svg.innerHTML = ""; });
  for (const el of [main, ...main.querySelectorAll("*")]) {
    for (const name of ["class", "style", "srcset", "sizes", "data-tc-keep", "data-tc-chain", "data-tc-hide"]) el.removeAttribute(name);
  }
  return main.outerHTML;
}
"""


async def capture(browser, name, url):
    status_id = parse_tweet_url(url)[1]
    context = await new_context(browser, cookies=[{"name": "night_mode", "value": "0"}])
    try:
        page = await new_page(context, browser, PAGE_SCRIPT)
        await page.goto(url, wait_until="domcontentloaded")
        await page.wait_for_function("id => window.__tweetcapture.findFocal(id)", arg=status_id, timeout=30_000)
        await page.wait_for_timeout(4000)
        html = await page.evaluate(SERIALIZE)
    finally:
        await context.close()
    doc = f'<!doctype html>\n<html lang="en" data-theme="light" data-source="{url}">\n<head><meta charset="utf-8"></head>\n<body>\n{html}\n</body>\n</html>\n'
    path = HERE / f"{name}.html.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(doc)
    print(f"{name}: {path.name} ({path.stat().st_size // 1024} KiB)")


async def main(names):
    async with async_playwright() as p:
        browser = await launch_browser(p)
        try:
            for name in names:
                await capture(browser, name, FIXTURES[name])
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(FIXTURES)))
