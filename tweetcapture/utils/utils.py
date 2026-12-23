import base64
import os
import re

from PIL import Image, ImageChops, ImageDraw

TWEET_URL_RE = re.compile(
    r"^https?://([A-Za-z0-9.-]+)?(twitter\.com|x\.com)/(?:#!/)?(?:i/web|(\w+))/status(es)?/(\d+)",
    re.IGNORECASE,
)


def parse_tweet_url(url):
    """Return (username, status_id) for a tweet URL, or None. username is None for /i/web/status/ links."""
    if not isinstance(url, str):
        return None
    result = TWEET_URL_RE.match(url.strip())
    if result is None:
        return None
    return result[3], result[5]


def is_valid_tweet_url(url):
    """Return the tweet URL without query string/fragment, or False if it is not a tweet URL."""
    if not isinstance(url, str):
        return False
    result = TWEET_URL_RE.match(url.strip())
    if result is not None:
        return result[0]
    return False


def normalize_tweet_url(url):
    """Canonical https://x.com URL of a tweet."""
    parsed = parse_tweet_url(url)
    if parsed is None:
        return None
    username, status_id = parsed
    return f"https://x.com/{username or 'i/web'}/status/{status_id}"


def get_tweet_file_name(url):
    username, status_id = parse_tweet_url(url)
    if username is None:
        return f"{status_id}_tweetcapture.png"
    return f"@{username}_{status_id}_tweetcapture.png"


def get_tweet_base_url(url):
    username, status_id = parse_tweet_url(url)
    return f"/{(username or 'i/web').lower()}/status/{status_id}"


def get_chromedriver_default_path():
    """Deprecated: chromedriver is no longer used. Kept for backwards compatibility."""
    chrome_driver_env = os.getenv("CHROME_DRIVER")
    if chrome_driver_env is not None:
        return chrome_driver_env
    if os.name == "nt":
        return "C:/bin/chromedriver.exe"
    return "/usr/local/bin/chromedriver"


def image_base64(filename):
    if os.path.exists(filename):
        with open(filename, "rb") as image_file:
            return "data:image/png;base64," + base64.b64encode(image_file.read()).decode("ascii")
    return ""


def add_corners(im, rad):
    """Round the corners of an image (adds an alpha channel). The corners are anti-aliased."""
    rad = int(min(rad, im.size[0] // 2, im.size[1] // 2))
    if rad <= 0:
        return im
    # Draw the quarter circles 4x larger and scale them down for smooth edges.
    factor = 4
    big = Image.new("L", (rad * 2 * factor, rad * 2 * factor), 0)
    ImageDraw.Draw(big).ellipse((0, 0, rad * 2 * factor - 1, rad * 2 * factor - 1), fill=255)
    circle = big.resize((rad * 2, rad * 2), Image.BOX)
    alpha = Image.new("L", im.size, 255)
    w, h = im.size
    alpha.paste(circle.crop((0, 0, rad, rad)), (0, 0))
    alpha.paste(circle.crop((0, rad, rad, rad * 2)), (0, h - rad))
    alpha.paste(circle.crop((rad, 0, rad * 2, rad)), (w - rad, 0))
    alpha.paste(circle.crop((rad, rad, rad * 2, rad * 2)), (w - rad, h - rad))
    if im.mode == "RGBA":
        alpha = ImageChops.multiply(alpha, im.getchannel("A"))
    im.putalpha(alpha)
    return im
