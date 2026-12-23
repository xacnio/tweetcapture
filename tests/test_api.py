"""Public API, CLI and helpers (no network)."""

import os
import warnings

import pytest
from PIL import Image

from tweetcapture import TweetCapture, TweetCaptureError, cli
from tweetcapture.browser import _user_agent_override, locale_for, normalize_cookies
from tweetcapture.screenshot import _save_image

from conftest import run_async


def test_defaults_match_previous_versions():
    tc = TweetCapture()
    assert (tc.mode, tc.night_mode, tc.radius, tc.scale, tc.wait_time) == (3, 0, 15, 1.0, 5)
    assert tc.show_parent_tweets is False and tc.show_mentions_count == 0 and tc.overwrite is False
    assert not any([tc.hide_photos, tc.hide_videos, tc.hide_gifs, tc.hide_quotes, tc.hide_link_previews])
    # The share button did not exist before 0.3.0, so it stays hidden.
    assert tc.hide_share is True and tc.hide_bookmark is False


def test_positional_constructor_arguments():
    tc = TweetCapture(0, 2, False, True, 3, 4, True, 0, 2.0)
    assert (tc.mode, tc.night_mode, tc.show_parent_tweets, tc.parent_tweets_limit) == (0, 2, True, 3)
    assert (tc.show_mentions_count, tc.overwrite, tc.radius, tc.scale) == (4, True, 0, 2.0)


def test_setters():
    tc = TweetCapture()
    tc.set_night_mode(5)
    assert tc.get_night_mode() == 0
    tc.set_night_mode(1)
    assert tc.get_night_mode() == 1
    tc.set_wait_time(0.5)
    assert tc.wait_time == 5
    tc.set_wait_time(2)
    assert tc.wait_time == 2
    tc.set_scale(2)
    assert tc.scale == 2.0
    tc.set_scale(20.0)
    assert tc.scale == 2.0
    tc.hide_all_media()
    assert all([tc.hide_photos, tc.hide_videos, tc.hide_gifs, tc.hide_quotes, tc.hide_link_previews])
    tc.hide_media(photos=False)
    assert tc.hide_photos is False and tc.hide_videos is True
    tc.hide_buttons(share=False, bookmark=True)
    assert tc.hide_share is False and tc.hide_bookmark is True
    tc.set_cookies("nope")
    assert tc.cookies is None
    tc.set_cookies([{"name": "auth_token", "value": "x"}])
    assert tc.cookies == [{"name": "auth_token", "value": "x"}]


def test_chrome_arguments_are_per_instance():
    a, b = TweetCapture(), TweetCapture()
    a.add_chrome_argument("--foo")
    assert a.chrome_opts == ["--foo"] and b.chrome_opts == []


def test_set_chromedriver_path_is_deprecated():
    tc = TweetCapture()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        tc.set_chromedriver_path("/usr/bin/chromedriver")
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)


def test_auth_token_env(monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN", "secret")
    assert TweetCapture().cookies == [{"name": "auth_token", "value": "secret"}]


def test_invalid_url_raises():
    with pytest.raises(Exception, match="Invalid tweet url"):
        run_async(TweetCapture().screenshot("https://example.com/nope"))
    assert issubclass(TweetCaptureError, Exception)


def test_existing_file_raises(tmp_path):
    path = tmp_path / "out.png"
    path.write_bytes(b"x")
    with pytest.raises(Exception, match="File already exists"):
        run_async(TweetCapture().screenshot("https://x.com/elonmusk/status/1585841080431321088", str(path)))


def test_save_image_formats(tmp_path):
    im = Image.new("RGBA", (10, 10), (255, 0, 0, 0))
    _save_image(im.copy(), str(tmp_path / "a.png"), (0, 0, 0))
    assert Image.open(tmp_path / "a.png").mode == "RGBA"
    _save_image(im.copy(), str(tmp_path / "a.jpg"), (21, 32, 43))
    text = Image.effect_noise((10, 10), 80).convert("RGBA")
    _save_image(text.copy(), str(tmp_path / "a.webp"), (21, 32, 43))
    webp = Image.open(tmp_path / "a.webp")
    assert webp.format == "WEBP"
    assert list(webp.convert("RGBA").getdata()) == list(text.getdata())  # lossless
    jpg = Image.open(tmp_path / "a.jpg")
    assert jpg.mode == "RGB"
    assert all(abs(a - b) < 8 for a, b in zip(jpg.getpixel((5, 5)), (21, 32, 43)))
    _save_image(im.copy(), str(tmp_path / "noext"), (0, 0, 0))
    assert Image.open(tmp_path / "noext").format == "PNG"


def test_user_agent_override_removes_headless():
    ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0.6778.33 Safari/537.36"
    override = _user_agent_override(ua, "131.0.6778.33")
    assert "Headless" not in override["userAgent"]
    brands = [b["brand"] for b in override["userAgentMetadata"]["brands"]]
    assert not any("Headless" in b for b in brands)
    assert override["userAgentMetadata"]["platform"] == "Linux"
    win = _user_agent_override(ua.replace("X11; Linux x86_64", "Windows NT 10.0; Win64; x64"), "131.0.0.0")
    assert win["userAgentMetadata"]["platform"] == "Windows"


def test_normalize_cookies():
    cookies = normalize_cookies([{"name": "a", "value": 1}, {"name": "b", "value": "2", "domain": ".twitter.com"}, {"value": "x"}, "bad"])
    assert cookies == [
        {"name": "a", "value": "1", "domain": ".x.com", "path": "/"},
        {"name": "b", "value": "2", "domain": ".twitter.com", "path": "/"},
    ]


def test_locale_for():
    assert locale_for(None) == "en-US"
    assert locale_for("tr") == "tr"
    assert locale_for("pt_BR") == "pt-BR"
    assert locale_for("../../etc") == "en-US"


def test_cli_parse_cookies():
    assert cli.parse_cookies("auth_token=abc; ct0=d=e ;broken;=x") == [
        {"name": "auth_token", "value": "abc"},
        {"name": "ct0", "value": "d=e"},
    ]


def test_cli_build_capture():
    args = cli.parse_args(["https://x.com/elonmusk/status/1585841080431321088", "-m", "1", "-n", "2", "-r", "0", "-s", "2", "-sp", "-spl", "2", "-sm", "3", "-hp", "-hq", "-ss", "--lang", "tr", "--cookies", "auth_token=a", "--overwrite"])
    tc = cli.build_capture(args)
    assert (tc.mode, tc.night_mode, tc.radius, tc.scale) == (1, 2, 0, 2.0)
    assert (tc.show_parent_tweets, tc.parent_tweets_limit, tc.show_mentions_count, tc.overwrite) == (True, 2, 3, True)
    assert tc.hide_photos and tc.hide_quotes and not tc.hide_videos
    assert not tc.hide_share and not tc.hide_bookmark
    assert cli.build_capture(cli.parse_args(["https://x.com/a/status/1"])).hide_share
    assert cli.parse_args(["https://x.com/a/status/1"]).jobs == 4
    assert not cli.build_capture(cli.parse_args(["https://x.com/a/status/1"])).keep_translation
    assert cli.build_capture(cli.parse_args(["https://x.com/a/status/1", "-kt"])).keep_translation
    assert cli.parse_args(["https://x.com/a/status/1", "-j", "2"]).jobs == 2
    assert tc.lang == "tr" and tc.cookies == [{"name": "auth_token", "value": "a"}]


def test_cli_hide_all_and_old_flags(capsys):
    args = cli.parse_args(["https://x.com/elonmusk/status/1585841080431321088", "-ha", "--chromedriver", "/usr/bin/chromedriver"])
    tc = cli.build_capture(args)
    assert all([tc.hide_photos, tc.hide_videos, tc.hide_gifs, tc.hide_quotes, tc.hide_link_previews])
    assert "--chromedriver" in capsys.readouterr().err


def test_cli_output_paths():
    urls = ["https://x.com/elonmusk/status/1585841080431321088", "https://x.com/X/status/1722695941348569464"]
    assert cli.output_paths(urls[:1], "a.png") == ["a.png"]
    assert cli.output_paths(urls[:1], "") == [""]
    assert cli.output_paths(urls, "") == ["@elonmusk_1585841080431321088_tweetcapture.png", "@X_1722695941348569464_tweetcapture.png"]
    assert cli.output_paths(urls, "out") == [os.path.join("out", "@elonmusk_1585841080431321088_tweetcapture.png"), os.path.join("out", "@X_1722695941348569464_tweetcapture.png")]


def test_cli_invalid_url_exit_code(capsys):
    assert cli.main(["https://example.com/nope"]) == 1
    assert "Invalid tweet url" in capsys.readouterr().err
