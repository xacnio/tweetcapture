import warnings

import pytest
from PIL import Image

from tweetcapture.utils import (
    add_corners,
    get_tweet_base_url,
    get_tweet_file_name,
    is_valid_tweet_url,
    normalize_tweet_url,
    parse_tweet_url,
)

from conftest import run_async


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://twitter.com/elonmusk/status/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("https://x.com/elonmusk/status/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("http://x.com/elonmusk/status/1585841080431321088?s=20&t=abc", ("elonmusk", "1585841080431321088")),
        ("https://mobile.twitter.com/elonmusk/status/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("https://www.x.com/Some_User1/status/1587911540770222081/photo/1", ("Some_User1", "1587911540770222081")),
        ("https://twitter.com/#!/elonmusk/status/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("https://twitter.com/elonmusk/statuses/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("https://fxtwitter.com/elonmusk/status/1585841080431321088", ("elonmusk", "1585841080431321088")),
        ("https://x.com/i/web/status/1585841080431321088", (None, "1585841080431321088")),
        ("https://x.com/i/status/1585841080431321088", ("i", "1585841080431321088")),
        ("  https://x.com/elonmusk/status/1585841080431321088  ", ("elonmusk", "1585841080431321088")),
    ],
)
def test_parse_tweet_url(url, expected):
    assert parse_tweet_url(url) == expected
    assert is_valid_tweet_url(url)


@pytest.mark.parametrize(
    "url",
    ["", None, 20, "https://x.com/elonmusk", "https://example.com/elonmusk/status/1", "x.com/elonmusk/status/1", "https://x.com/elonmusk/status/abc"],
)
def test_invalid_urls(url):
    assert parse_tweet_url(url) is None
    assert is_valid_tweet_url(url) is False


def test_is_valid_tweet_url_strips_query():
    url = "https://x.com/elonmusk/status/1585841080431321088"
    assert is_valid_tweet_url(url + "?lang=en") == url


def test_file_names():
    assert get_tweet_file_name("https://twitter.com/elonmusk/status/1585841080431321088") == "@elonmusk_1585841080431321088_tweetcapture.png"
    assert get_tweet_file_name("https://x.com/i/web/status/1585841080431321088") == "1585841080431321088_tweetcapture.png"
    assert get_tweet_base_url("https://x.com/ElonMusk/status/1585841080431321088") == "/elonmusk/status/1585841080431321088"
    assert normalize_tweet_url("https://mobile.twitter.com/elonmusk/status/1585841080431321088?s=1") == "https://x.com/elonmusk/status/1585841080431321088"


def test_add_corners():
    im = add_corners(Image.new("RGB", (100, 60), (255, 0, 0)), 15)
    assert im.mode == "RGBA"
    assert im.getpixel((0, 0))[3] == 0
    assert im.getpixel((99, 59))[3] == 0
    assert im.getpixel((50, 30))[3] == 255
    assert im.getpixel((50, 0))[3] == 255


def test_add_corners_is_anti_aliased():
    im = add_corners(Image.new("RGB", (200, 100), (255, 255, 255)), 30)
    corner = [im.getpixel((x, y))[3] for x in range(30) for y in range(30)]
    partial = [a for a in corner if 0 < a < 255]
    assert len(partial) >= 30  # soft edge pixels along the arc, not a hard 0/255 step
    row = [im.getpixel((x, 10))[3] for x in range(30)]
    assert row == sorted(row)


def test_add_corners_large_radius_is_clamped():
    im = add_corners(Image.new("RGB", (40, 20), (0, 0, 0)), 500)
    assert im.size == (40, 20)
    assert im.getpixel((20, 10))[3] == 255


def test_add_corners_keeps_existing_transparency():
    im = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    im = add_corners(im, 5)
    assert im.getpixel((25, 25))[3] == 0


def test_webdriver_module_still_importable():
    from tweetcapture.utils.webdriver import get_chromedriver_default_path, get_driver  # noqa: F401

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert run_async(get_driver()) is None
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)
