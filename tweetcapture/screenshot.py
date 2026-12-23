import asyncio
import io
import time
import warnings
from importlib import resources
from math import ceil
from os import environ, remove
from os.path import exists, splitext

from PIL import Image
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from tweetcapture.browser import VIEWPORT_HEIGHT, launch_browser, new_context, new_page
from tweetcapture.utils.utils import add_corners, get_tweet_file_name, is_valid_tweet_url, parse_tweet_url

Image.MAX_IMAGE_PIXELS = None

PAGE_SCRIPT = resources.files("tweetcapture").joinpath("page.js").read_text(encoding="utf-8")

# X only has a light and a dark theme now; "dim" is emulated on top of dark.
THEME_COOKIE = {0: "0", 1: "2", 2: "2"}
THEME_BACKGROUND = {0: (255, 255, 255), 1: (21, 32, 43), 2: (0, 0, 0)}
DIM_CSS = """
:root[data-theme="dark"] {
  --x-bg-primary: #15202b !important;
  --x-bg-secondary: #1e2732 !important;
  --x-bg-tertiary: #273340 !important;
  --x-bg-modal: #15202b !important;
  --x-bg-sheets: #15202b !important;
  --x-fg-secondary: #8b98a5 !important;
  --x-border-normal: #38444d !important;
  --x-border-divider: #38444d !important;
  --x-border-media: #38444d !important;
}
html[data-theme="dark"], html[data-theme="dark"] body { background-color: #15202b !important; }
"""

NAVIGATION_TIMEOUT = 30_000
TWEET_TIMEOUT = 30_000
MAX_CAPTURE_HEIGHT = 16_000


class TweetCaptureError(Exception):
    pass


class TweetNotFoundError(TweetCaptureError):
    pass


class TweetCapture:
    driver = None  # deprecated, kept for backwards compatibility
    driver_path = None  # deprecated, kept for backwards compatibility
    chrome_opts = []  # replaced by a per-instance list in __init__
    gui = False
    mode = 3
    night_mode = 0
    wait_time = 5
    lang = None
    test = False
    show_parent_tweets = False
    parent_tweets_limit = 0
    show_mentions_count = 0
    overwrite = False
    radius = 15
    scale = 1.0
    cookies = None
    browser_path = None
    browser_channel = None
    proxy = None
    timezone = None

    hide_link_previews = False
    hide_photos = False
    hide_videos = False
    hide_gifs = False
    hide_quotes = False
    hide_share = True  # X added it later; hidden like before 0.3.0
    hide_bookmark = False
    keep_translation = False  # logged in: keep X's automatic translation

    def __init__(self, mode=3, night_mode=0, test=False, show_parent_tweets=False, parent_tweets_limit=0, show_mentions_count=0, overwrite=False, radius=15, scale=1.0):
        self.chrome_opts = []
        self._playwright = None
        self._browser = None
        self._contexts = {}  # reusable browser contexts of the shared browser
        self._debug_index = 1
        self.set_night_mode(night_mode)
        self.set_mode(mode)
        self.set_scale(scale)
        self.test = test
        self.show_parent_tweets = show_parent_tweets
        self.parent_tweets_limit = parent_tweets_limit
        self.show_mentions_count = show_mentions_count
        self.overwrite = overwrite
        self.radius = radius
        if environ.get("AUTH_TOKEN"):
            self.cookies = [{"name": "auth_token", "value": environ.get("AUTH_TOKEN")}]

    # Browser lifecycle -----------------------------------------------------

    async def start(self):
        """Launch the browser once and reuse it for every screenshot until close() is called."""
        if self._browser is not None and self._browser.is_connected():
            return self
        self._playwright = await _start_playwright()
        try:
            self._browser = await self._launch(self._playwright)
        except BaseException:
            await self._playwright.stop()
            self._playwright = None
            raise
        return self

    async def _launch(self, playwright):
        try:
            return await launch_browser(
                playwright,
                headless=not self.gui,
                executable_path=self.browser_path,
                channel=self.browser_channel,
                args=self.chrome_opts,
                proxy=self.proxy,
            )
        except PlaywrightError as err:
            raise TweetCaptureError(_launch_error(err)) from err

    async def close(self):
        contexts, self._contexts = self._contexts, {}
        for context in contexts.values():
            try:
                await (await context).close()
            except Exception:
                pass
        if self._browser is not None:
            try:
                await self._browser.close()
            except PlaywrightError:
                pass
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    async def __aenter__(self):
        return await self.start()

    async def __aexit__(self, *exc):
        await self.close()

    # Screenshot ------------------------------------------------------------

    async def screenshot(self, url, path=None, mode=None, night_mode=None, show_parent_tweets=None, parent_tweets_limit=None, show_mentions_count=None, overwrite=None, radius=None, scale=None):
        if is_valid_tweet_url(url) is False:
            raise TweetCaptureError("Invalid tweet url")
        username, status_id = parse_tweet_url(url)

        if not isinstance(path, str) or len(path) == 0:
            path = get_tweet_file_name(url)

        if exists(path):
            if (self.overwrite if overwrite is None else overwrite) is False:
                raise TweetCaptureError("File already exists")

        mode = self.mode if mode is None else mode
        night_mode = self.night_mode if night_mode is None else night_mode
        if night_mode not in THEME_COOKIE:
            night_mode = self.night_mode
        radius = self.radius if radius is None else radius
        scale = self.scale if scale is None else _valid_scale(scale, self.scale)
        options = {
            "statusId": status_id,
            "mode": mode,
            "showParents": bool(self.show_parent_tweets if show_parent_tweets is None else show_parent_tweets),
            "parentLimit": int(self.parent_tweets_limit if parent_tweets_limit is None else parent_tweets_limit),
            "mentions": int(self.show_mentions_count if show_mentions_count is None else show_mentions_count),
            "hide": {
                "linkPreviews": self.hide_link_previews,
                "photos": self.hide_photos,
                "videos": self.hide_videos,
                "gifs": self.hide_gifs,
                "quotes": self.hide_quotes,
                "share": self.hide_share,
                "bookmark": self.hide_bookmark,
            },
            "keepTranslation": bool(self.keep_translation),
        }

        page_url = f"https://x.com/{username or 'i/web'}/status/{status_id}"
        if self.lang:
            page_url += "?lang=" + self.lang

        cookies = [{"name": "night_mode", "value": THEME_COOKIE[night_mode]}] + list(self.cookies or [])
        if self._browser is not None and self._browser.is_connected():
            png = await self._capture_shared(page_url, options, night_mode, scale, cookies)
        else:
            # Not started explicitly: use a private browser for this call only.
            playwright = await _start_playwright()
            try:
                browser = await self._launch(playwright)
                try:
                    png = await self._capture_with(browser, page_url, options, night_mode, scale, cookies)
                finally:
                    await browser.close()
            finally:
                await playwright.stop()

        image = Image.open(io.BytesIO(png))
        image.load()
        if radius and radius > 0:
            image = add_corners(image.convert("RGBA"), round(radius * scale))
        _save_image(image, path, THEME_BACKGROUND[night_mode])
        return path

    async def _capture_with(self, browser, page_url, options, night_mode, scale, cookies):
        context = await self._new_context(browser, scale, cookies)
        try:
            return await self._capture_in(context, browser, page_url, options, night_mode)
        finally:
            await context.close()

    async def _capture_shared(self, page_url, options, night_mode, scale, cookies):
        # Screenshots with the same settings share a browser context, so X's
        # scripts come from the HTTP cache after the first one.
        key = (scale, self.lang, self.timezone, repr(cookies))
        task = self._contexts.get(key)
        if task is None:
            task = asyncio.ensure_future(self._new_context(self._browser, scale, cookies))
            self._contexts[key] = task
        try:
            context = await task
        except BaseException:
            self._contexts.pop(key, None)
            raise
        return await self._capture_in(context, self._browser, page_url, options, night_mode)

    async def _new_context(self, browser, scale, cookies):
        try:
            return await new_context(browser, scale=scale, lang=self.lang, cookies=cookies, timezone=self.timezone)
        except PlaywrightError as err:
            raise TweetCaptureError(f"Browser context could not be created: {_first_line(err)}") from err

    async def _capture_in(self, context, browser, page_url, options, night_mode):
        page = None
        try:
            page = await new_page(context, browser, PAGE_SCRIPT)
            return await self._capture(page, page_url, options, night_mode)
        except PlaywrightError as err:
            raise TweetCaptureError(f"Screenshot failed: {_first_line(err)}") from err
        finally:
            if page is not None:
                try:
                    await page.close()
                except PlaywrightError:
                    pass

    async def _capture(self, page, url, options, night_mode):
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=NAVIGATION_TIMEOUT)
        except PlaywrightError as err:
            raise TweetCaptureError(f"Page could not be loaded: {_first_line(err)}") from err
        if response is not None and response.status in (403, 429):
            raise TweetCaptureError(f"X refused the request (HTTP {response.status}). Try again later or use cookies.")

        try:
            await page.wait_for_function(
                "id => !!window.__tweetcapture && !!window.__tweetcapture.findFocal(id)",
                arg=options["statusId"],
                timeout=TWEET_TIMEOUT,
                polling="raf",
            )
        except PlaywrightError as err:
            message = ""
            try:
                message = await page.evaluate("window.__tweetcapture ? window.__tweetcapture.pageMessage() : ''")
            except PlaywrightError:
                pass
            message = " ".join(message.split())
            hint = f" Page says: {message!r}" if message else ""
            raise TweetNotFoundError(
                "Tweet not found. It may be deleted, protected, age-restricted or only visible when logged in." + hint
            ) from err

        await self._wait_for_thread(page, options)

        if self.test:
            await page.screenshot(path=f"web{self._debug_index}.png")
            self._debug_index += 1

        if night_mode == 1:
            options = dict(options, css=DIM_CSS)
        try:
            await page.wait_for_load_state("load", timeout=3_000)
        except PlaywrightError:
            pass

        # X re-renders parts of the page while it hydrates (e.g. when the
        # replies arrive) and that drops our markers, even mid-screenshot. So
        # check that the selected tweets are still in place after taking it.
        for attempt in range(4):
            last = attempt == 3
            result, box = await self._isolate(page, options)
            clip = {
                "x": box["x"],
                "y": box["y"],
                "width": box["width"],
                "height": min(box["height"], MAX_CAPTURE_HEIGHT),
            }
            png = await page.screenshot(clip=clip, full_page=True, animations="disabled", caret="hide", type="png")
            if await page.evaluate("() => window.__tweetcapture.bounds()") == box and (last or not box["pending"]):
                return png
            await page.wait_for_timeout(250)
        raise TweetCaptureError("Tweet could not be isolated on the page (X kept re-rendering it)")

    async def _isolate(self, page, options):
        """Hide everything but the selected tweets and return their bounds."""
        for attempt in range(4):
            result = await page.evaluate("opts => window.__tweetcapture.prepare(opts)", options)
            if not result.get("ok"):
                raise TweetNotFoundError(result.get("error") or "Tweets not found")
            if result.get("translating") and attempt < 3:
                # "Show original" was clicked; prepare the re-rendered text.
                try:
                    await page.wait_for_function("() => !window.__tweetcapture.translating()", timeout=8_000, polling=100)
                except PlaywrightError:
                    pass
                continue
            await page.evaluate("() => window.scrollTo(0, 0)")
            box = await page.evaluate("() => window.__tweetcapture.bounds()")
            if not box:
                await page.wait_for_timeout(250)
                continue
            # Grow the viewport so the whole thread is laid out and lazy images load.
            height = min(MAX_CAPTURE_HEIGHT, max(VIEWPORT_HEIGHT, ceil(box["y"] + box["height"]) + 50))
            await page.set_viewport_size({"width": page.viewport_size["width"], "height": height})
            await page.evaluate("ms => window.__tweetcapture.waitForImages(ms)", int(self.wait_time * 1000))
            box = await page.evaluate("() => window.__tweetcapture.bounds()")
            if box and box["count"] == result["count"]:
                # A video mounted after prepare() is frozen on the next round.
                if not box["pending"] or attempt == 3:
                    return result, box
                continue
        raise TweetCaptureError("Tweet could not be isolated on the page (X may have changed its layout)")

    async def _wait_for_thread(self, page, options):
        """Give parent tweets and replies a moment to load when they are requested."""
        if not options["showParents"] and options["mentions"] <= 0:
            return
        deadline = time.monotonic() + self.wait_time
        last, stable_since = None, time.monotonic()
        while time.monotonic() < deadline:
            state = await page.evaluate("id => window.__tweetcapture.findFocal(id)", options["statusId"])
            if state != last:
                last, stable_since = state, time.monotonic()
            elif time.monotonic() - stable_since >= 1.5:
                after = state["count"] - state["index"] - 1 if state else 0
                if options["mentions"] <= 0 or after >= options["mentions"] or time.monotonic() - stable_since >= 3:
                    break
            await page.wait_for_timeout(250)

    # Settings --------------------------------------------------------------

    def set_wait_time(self, time):
        if 1.0 <= time <= 10.0:
            self.wait_time = time

    def get_night_mode(self):
        return self.night_mode

    def set_night_mode(self, night_mode):
        if 0 <= night_mode <= 2:
            self.night_mode = night_mode

    def set_mode(self, mode):
        self.mode = mode

    def add_chrome_argument(self, option):
        self.chrome_opts.append(option)

    def set_lang(self, lang):
        self.lang = lang or None

    def set_chromedriver_path(self, path):
        warnings.warn(
            "chromedriver is no longer used (TweetCapture runs on Playwright). Use set_browser_path() to choose a Chrome/Chromium binary.",
            DeprecationWarning,
            stacklevel=2,
        )
        self.driver_path = path

    def set_browser_path(self, path):
        """Use a specific Chrome/Chromium executable instead of Playwright's bundled Chromium."""
        self.browser_path = path or None

    def set_browser_channel(self, channel):
        """Use an installed browser channel such as "chrome" or "msedge"."""
        self.browser_channel = channel or None

    def set_proxy(self, proxy):
        """Proxy server, e.g. "http://host:3128" or "socks5://host:1080"."""
        self.proxy = proxy or None

    def set_timezone(self, timezone):
        """IANA time zone used for the tweet timestamp, e.g. "Europe/Istanbul" (default: system time zone)."""
        self.timezone = timezone or None

    def set_cookies(self, cookies):
        if isinstance(cookies, list):
            self.cookies = cookies

    def set_scale(self, scale):
        self.scale = _valid_scale(scale, self.scale)

    def hide_all_media(self):
        self.hide_link_previews = True
        self.hide_photos = True
        self.hide_videos = True
        self.hide_gifs = True
        self.hide_quotes = True

    def hide_media(self, link_previews=None, photos=None, videos=None, gifs=None, quotes=None):
        if link_previews is not None: self.hide_link_previews = link_previews
        if photos is not None: self.hide_photos = photos
        if videos is not None: self.hide_videos = videos
        if gifs is not None: self.hide_gifs = gifs
        if quotes is not None: self.hide_quotes = quotes

    def set_keep_translation(self, keep=True):
        """When logged in, X translates tweets into the account's language.
        By default the original text is captured; keep the translation instead."""
        self.keep_translation = bool(keep)

    def hide_buttons(self, share=None, bookmark=None):
        """Hide the share and/or bookmark buttons of the action bar."""
        if share is not None: self.hide_share = share
        if bookmark is not None: self.hide_bookmark = bookmark

    def set_gui(self, gui):
        self.gui = True if gui is True else False


async def _start_playwright():
    try:
        return await async_playwright().start()
    except Exception as err:
        hint = ""
        if "libatomic" in str(err) or "Connection closed" in str(err):
            hint = " On minimal Linux systems install libatomic1 (apt install libatomic1)."
        raise TweetCaptureError(f"Playwright could not be started: {_first_line(err)}.{hint}") from err


def _valid_scale(scale, default):
    if isinstance(scale, (int, float)) and not isinstance(scale, bool) and 0.0 < scale <= 14.0:
        return float(scale)
    return default


def _first_line(err):
    return str(err).strip().splitlines()[0] if str(err).strip() else type(err).__name__


def _launch_error(err):
    text = str(err)
    if "Executable doesn't exist" in text or "playwright install" in text:
        return "Chromium is not installed. Run: python -m playwright install chromium"
    return f"Browser could not be started: {_first_line(err)}"


def _save_image(image, path, background):
    ext = splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".bmp") and image.mode in ("RGBA", "LA", "P"):
        flat = Image.new("RGB", image.size, background)
        flat.paste(image, mask=image.convert("RGBA").getchannel("A"))
        image = flat
    if exists(path):
        remove(path)
    if ext in (".jpg", ".jpeg"):
        image.save(path, quality=95)
    elif ext == ".webp":
        # Lossy WebP blurs text; lossless is still smaller than PNG.
        image.save(path, format="WEBP", lossless=True, method=6)
    elif ext in ("", ".png") or ext not in Image.registered_extensions():
        image.save(path, format="PNG")
    else:
        image.save(path)
