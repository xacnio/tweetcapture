"""End-to-end tests against x.com. Opt-in: TWEETCAPTURE_LIVE=1 pytest -m live"""

import pytest
from PIL import Image

from tweetcapture import TweetCapture, TweetNotFoundError

from conftest import run_async

pytestmark = pytest.mark.live

ELON = "https://x.com/elonmusk/status/1585841080431321088"
PHOTO = "https://x.com/elonmusk/status/1527418023069503511"
NOTE = "https://x.com/PerceptivTrader/status/1788923630618890632"
PARENT = "https://x.com/elonmusk/status/1587911540770222081"


def shot(tmp_path, url, name="out.png", setup=None, **kwargs):
    tc = TweetCapture(overwrite=True)
    if setup:
        setup(tc)
    path = run_async(tc.screenshot(url, str(tmp_path / name), **kwargs))
    return Image.open(path).convert("RGBA")


def center_pixel_row(im, y):
    return im.getpixel((im.width // 2, y))[:3]


@pytest.mark.parametrize("night_mode, background", [(0, (255, 255, 255)), (1, (21, 32, 43)), (2, (0, 0, 0))])
def test_themes(tmp_path, night_mode, background):
    im = shot(tmp_path, ELON, night_mode=night_mode)
    assert 560 <= im.width <= 640
    assert 80 <= im.height <= 400
    assert im.getpixel((0, 0))[3] == 0  # rounded corner
    assert center_pixel_row(im, 2) == background


def test_modes_change_height(tmp_path):
    heights = {mode: shot(tmp_path, ELON, f"m{mode}.png", mode=mode).height for mode in range(5)}
    assert heights[0] < heights[4] < heights[3]
    assert heights[0] < heights[1] <= heights[3]
    assert heights[2] == heights[3]


def test_scale(tmp_path):
    base = shot(tmp_path, ELON, "s1.png")
    big = shot(tmp_path, ELON, "s2.png", scale=2.0)
    assert abs(big.width - base.width * 2) <= 2
    assert abs(big.height - base.height * 2) <= 4


def test_no_radius(tmp_path):
    im = shot(tmp_path, ELON, radius=0)
    assert im.getpixel((0, 0))[3] == 255


def test_hide_photos(tmp_path):
    full = shot(tmp_path, PHOTO, "full.png")
    hidden = shot(tmp_path, PHOTO, "hidden.png", setup=lambda tc: tc.hide_media(photos=True))
    assert hidden.height < full.height - 200


def test_long_tweet_is_not_cut(tmp_path):
    # Issue #60
    assert shot(tmp_path, NOTE).height > 1200


def test_parents_and_mentions(tmp_path):
    single = shot(tmp_path, PARENT, "single.png")
    with_parent = shot(tmp_path, PARENT, "parent.png", show_parent_tweets=True)
    with_mentions = shot(tmp_path, ELON, "mentions.png", show_mentions_count=2)
    assert with_parent.height > single.height + 60
    assert with_mentions.height > 400


def test_jpeg_output(tmp_path):
    tc = TweetCapture(overwrite=True)
    path = run_async(tc.screenshot(ELON, str(tmp_path / "out.jpg"), night_mode=2))
    im = Image.open(path)
    assert im.format == "JPEG" and im.mode == "RGB"
    assert max(im.getpixel((1, 1))) < 10  # corner flattened onto the theme background


def test_shared_browser_concurrent(tmp_path):
    import asyncio

    async def run():
        async with TweetCapture(overwrite=True) as tc:
            return await asyncio.gather(
                tc.screenshot(ELON, str(tmp_path / "a.png")),
                tc.screenshot(PHOTO, str(tmp_path / "b.png")),
                tc.screenshot(PARENT, str(tmp_path / "c.png")),
            )

    paths = run_async(run())
    assert all(Image.open(p).width > 500 for p in paths)


def test_missing_tweet(tmp_path):
    with pytest.raises(TweetNotFoundError):
        run_async(TweetCapture().screenshot("https://x.com/elonmusk/status/1", str(tmp_path / "x.png")))
