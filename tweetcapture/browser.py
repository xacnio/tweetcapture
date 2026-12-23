"""Browser helpers built on Playwright."""

import re

from playwright.async_api import Browser, BrowserContext, Page, Playwright

VIEWPORT_WIDTH = 1024
VIEWPORT_HEIGHT = 1024

# X answers HTTP 403 when the client hints advertise a headless browser, so
# the user agent is rewritten to the one of a regular Chrome of the same version.
def _user_agent_override(user_agent, version):
    user_agent = user_agent.replace("HeadlessChrome", "Chrome")
    major = version.split(".")[0]
    if "Windows" in user_agent:
        platform, platform_version = "Windows", "10.0.0"
    elif "Mac OS X" in user_agent:
        platform, platform_version = "macOS", "14.0.0"
    else:
        platform, platform_version = "Linux", ""
    return {
        "userAgent": user_agent,
        "platform": {"Windows": "Win32", "macOS": "MacIntel"}.get(platform, "Linux x86_64"),
        "userAgentMetadata": {
            "brands": [
                {"brand": "Chromium", "version": major},
                {"brand": "Google Chrome", "version": major},
                {"brand": "Not.A/Brand", "version": "99"},
            ],
            "fullVersionList": [
                {"brand": "Chromium", "version": version},
                {"brand": "Google Chrome", "version": version},
                {"brand": "Not.A/Brand", "version": "99.0.0.0"},
            ],
            "fullVersion": version,
            "platform": platform,
            "platformVersion": platform_version,
            "architecture": "arm" if "arm" in user_agent.lower() or "aarch64" in user_agent else "x86",
            "model": "",
            "mobile": False,
            "bitness": "64",
            "wow64": False,
        },
    }


async def launch_browser(playwright: Playwright, headless=True, executable_path=None, channel=None, args=None, proxy=None) -> Browser:
    options = {"headless": headless, "args": list(args or [])}
    if executable_path:
        options["executable_path"] = executable_path
    if channel:
        options["channel"] = channel
    if proxy:
        options["proxy"] = {"server": proxy} if isinstance(proxy, str) else proxy
    return await playwright.chromium.launch(**options)


def normalize_cookies(cookies):
    """Fill in the domain and path Playwright needs for name/value cookies."""
    result = []
    for cookie in cookies or []:
        if not isinstance(cookie, dict) or not cookie.get("name"):
            continue
        cookie = dict(cookie)
        cookie["value"] = str(cookie.get("value", ""))
        if "url" not in cookie:
            cookie.setdefault("domain", ".x.com")
            cookie.setdefault("path", "/")
        result.append(cookie)
    return result


def accept_language(lang):
    if not lang:
        return "en-US,en;q=0.9"
    return f"{lang},en;q=0.8"


def locale_for(lang):
    if not lang or not re.fullmatch(r"[A-Za-z]{2,3}([-_][A-Za-z0-9]{2,8})*", lang):
        return "en-US"
    return lang.replace("_", "-")


async def new_context(browser: Browser, scale=1.0, lang=None, cookies=None, timezone=None) -> BrowserContext:
    options = {"timezone_id": timezone} if timezone else {}
    context = await browser.new_context(
        **options,
        viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT},
        device_scale_factor=scale,
        locale=locale_for(lang),
        extra_http_headers={"Accept-Language": accept_language(lang)},
        reduced_motion="reduce",
        service_workers="block",
    )
    if cookies:
        await context.add_cookies(normalize_cookies(cookies))
    return context


# Requests that never end up in the screenshot: video streams (the poster
# frame is shown instead), telemetry and the third-party login widgets.
BLOCKED_URLS = [
    "*://video.twimg.com/*",
    "*.m3u8*",
    "*.m4s*",
    "*://x.com/i/api/1.1/jot/*",
    "*://api.x.com/1.1/jot/*",
    "*://x.com/i/jot*",
    "*://accounts.google.com/*",
    "*://appleid.cdn-apple.com/*",
    "*://www.googletagmanager.com/*",
    "*://www.google-analytics.com/*",
    "*://ads-twitter.com/*",
    "*://static.ads-twitter.com/*",
]


async def new_page(context: BrowserContext, browser: Browser, init_script: str) -> Page:
    page = await context.new_page()
    user_agent = await page.evaluate("navigator.userAgent")
    session = await context.new_cdp_session(page)
    override = _user_agent_override(user_agent, browser.version)
    override["acceptLanguage"] = await page.evaluate("navigator.languages.join(',')")
    await session.send("Emulation.setUserAgentOverride", override)
    await session.send("Network.enable")
    await session.send("Network.setBlockedURLs", {"urls": BLOCKED_URLS})
    await page.add_init_script(script=init_script)
    return page
