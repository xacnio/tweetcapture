"""Offline tests of page.js against DOM snapshots of real X pages (tests/fixtures)."""

import pytest

IDS = {
    "elon": "1585841080431321088",
    "parent": "1587911540770222081",
    "photo": "1527418023069503511",
    "video": "1533408313894912001",
    "gif": "1521195604596113408",
    "quote": "1722695941348569464",
    "card": "2135743497370054971",
    "poll": "1737793890957316278",
    "translation": "1788956176148824210",
    "note": "1788923630618890632",
}

VISIBLE = """
([scope, selector]) => {
  const roots = scope ? [...document.querySelectorAll(scope)] : [document];
  const found = new Set(roots.flatMap((root) => [...root.querySelectorAll(selector)]));
  return [...found].filter((e) => e.checkVisibility()).length;
}
"""


def prepare(page, name, **options):
    opts = {"statusId": IDS[name], "mode": 3, "showParents": False, "parentLimit": 0, "mentions": 0, "hide": {}}
    opts.update(options)
    return page.evaluate("opts => window.__tweetcapture.prepare(opts)", opts)


def visible(page, selector, scope="[data-tc-keep]"):
    return page.evaluate(VISIBLE, [scope, selector])


def kept_hrefs(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-tc-keep]')].map(w => w.getAttribute('data-href') || 'focal')"
    )


def focal_text(page):
    return page.evaluate("() => document.querySelector('[data-tc-keep]').innerText")


@pytest.mark.parametrize("name", sorted(IDS))
def test_finds_focal_tweet(x_page, name):
    page = x_page(name)
    focal = page.evaluate("id => window.__tweetcapture.findFocal(id)", IDS[name])
    assert focal is not None
    result = prepare(page, name)
    assert result == {"ok": True, "count": 1, "focal": 0, "translating": 0}
    assert kept_hrefs(page) == ["focal"]


@pytest.mark.parametrize("name", sorted(IDS))
def test_everything_else_is_hidden(x_page, name):
    page = x_page(name)
    prepare(page, name)
    # Header, other tweets, sidebars... nothing outside the tweet stays visible.
    assert visible(page, "[data-top-chrome]", scope=None) == 0
    assert visible(page, "article", scope=None) == visible(page, "article")
    assert visible(page, "article") >= 1
    # The "more" menu is never captured.
    assert visible(page, "button[aria-haspopup=menu]:not([role=group] *)") == 0


def test_unknown_status_is_not_found(x_page):
    page = x_page("elon")
    assert page.evaluate("id => window.__tweetcapture.findFocal(id)", "123") is None
    result = page.evaluate(
        "opts => window.__tweetcapture.prepare(opts)",
        {"statusId": "123", "mode": 3, "showParents": False, "parentLimit": 0, "mentions": 0, "hide": {}},
    )
    assert result["ok"] is False


def test_mentions(x_page):
    page = x_page("elon")
    result = prepare(page, "elon", mentions=2)
    assert result == {"ok": True, "count": 3, "focal": 0, "translating": 0}
    hrefs = kept_hrefs(page)
    assert hrefs[0] == "focal" and all("/status/" in h for h in hrefs[1:])
    assert visible(page, "article") == 3


def test_mentions_more_than_available(x_page):
    page = x_page("elon")
    result = prepare(page, "elon", mentions=100)
    assert result["ok"] and result["count"] == page.evaluate("() => document.querySelectorAll('main article').length") - page.evaluate(
        "() => document.querySelectorAll('main [data-slot=\"embedded-tweet-frame\"] article').length"
    )


def test_parent_tweets(x_page):
    page = x_page("parent")
    result = prepare(page, "parent", showParents=True)
    assert result == {"ok": True, "count": 2, "focal": 1, "translating": 0}
    assert kept_hrefs(page) == ["/AOC/status/1587647032457449473", "focal"]


def test_parent_limit(x_page):
    page = x_page("parent")
    result = prepare(page, "parent", showParents=True, parentLimit=1, mentions=1)
    assert result == {"ok": True, "count": 3, "focal": 1, "translating": 0}


def test_parents_not_shown_by_default(x_page):
    page = x_page("gif")
    assert prepare(page, "gif")["count"] == 1
    assert prepare(page, "gif", showParents=True)["count"] == 2


@pytest.mark.parametrize(
    "mode, bar, time, views",
    [
        (0, False, False, False),
        (1, True, False, True),
        (2, True, True, False),
        (3, True, True, True),
        (4, False, True, False),
    ],
)
def test_modes(x_page, mode, bar, time, views):
    page = x_page("translation")
    prepare(page, "translation", mode=mode)
    status = IDS["translation"]
    assert (visible(page, "[role=group] [data-engagement-action=like]") == 1) is bar
    info_links = f'a[href$="/status/{status}"]:not([aria-hidden])'
    texts = page.evaluate(
        "sel => [...document.querySelectorAll(sel)].filter(e => e.checkVisibility()).map(e => e.innerText)",
        f"[data-tc-keep] {info_links}",
    )
    assert any("2024" in t for t in texts) is time
    assert any("Views" in t for t in texts) is views


def test_mode_on_replies(x_page):
    page = x_page("elon")
    prepare(page, "elon", mode=0, mentions=2)
    assert visible(page, "[data-engagement-action]") == 0
    page = x_page("elon")
    prepare(page, "elon", mode=4, mentions=2)
    # Replies keep their action bar unless everything is hidden (mode 0).
    assert visible(page, "[data-engagement-action=like]") == 2


def test_translation_button_hidden_text_kept(x_page):
    # Issue #61: the tweet text in other scripts must stay in the screenshot.
    page = x_page("translation")
    prepare(page, "translation")
    assert visible(page, 'svg[data-icon*="grok"]') == 0
    text = focal_text(page)
    assert "Show translation" not in text
    assert "#CSKvsGT" in text
    assert visible(page, '[lang="ta"]') == 1


def test_long_note_tweet_is_complete(x_page):
    # Issue #60: long posts must not be cut.
    page = x_page("note")
    prepare(page, "note")
    text = page.evaluate("() => document.querySelector('[data-tc-keep] [lang]').textContent")
    assert len(text) > 1500
    assert text.rstrip().endswith("Go get it!")


def test_share_and_bookmark_kept_by_default(x_page):
    page = x_page("elon")
    prepare(page, "elon")
    assert visible(page, "[data-engagement-action=share]") == 1
    assert visible(page, "[data-engagement-action=bookmark] button, button[data-engagement-action=bookmark]") >= 1


@pytest.mark.parametrize("share, bookmark", [(True, False), (False, True), (True, True)])
def test_hide_share_and_bookmark(x_page, share, bookmark):
    page = x_page("elon")
    prepare(page, "elon", mentions=2, hide={"share": share, "bookmark": bookmark})
    assert (visible(page, "[data-engagement-action=share]") == 0) is share
    assert (visible(page, "[data-engagement-action=bookmark]") == 0) is bookmark
    assert visible(page, "[data-engagement-action=like]") == 3


def test_hide_photos(x_page):
    page = x_page("photo")
    prepare(page, "photo")
    assert visible(page, 'a[href*="/photo/"]') == 1
    page = x_page("photo")
    prepare(page, "photo", hide={"photos": True})
    assert visible(page, 'a[href*="/photo/"]') == 0
    assert "To be clear" in focal_text(page)
    assert visible(page, "[data-engagement-action=like]") == 1


def test_video_is_frozen_to_poster(x_page):
    page = x_page("video")
    prepare(page, "video")
    assert visible(page, "video") == 1
    assert visible(page, "img[data-tc-poster]") == 1
    assert page.evaluate("() => document.querySelector('[data-tc-keep] video').paused")
    # Player controls are not captured.
    assert visible(page, "video ~ *:not([data-tc-poster])") == 0


def test_hide_videos(x_page):
    page = x_page("video")
    prepare(page, "video", hide={"videos": True})
    assert visible(page, "video") == 0
    assert "Deck from SpaceX" in focal_text(page)


def test_gif_is_not_a_video(x_page):
    page = x_page("gif")
    prepare(page, "gif", hide={"videos": True})
    assert visible(page, "video") == 1
    assert visible(page, "[data-tc-badge]") == 1


def test_hide_gifs(x_page):
    page = x_page("gif")
    prepare(page, "gif", hide={"gifs": True})
    assert visible(page, "video") == 0
    page = x_page("video")
    prepare(page, "video", hide={"gifs": True})
    assert visible(page, "video") == 1


def test_hide_quotes(x_page):
    page = x_page("quote")
    prepare(page, "quote")
    assert visible(page, '[data-slot="embedded-tweet-frame"]') == 1
    page = x_page("quote")
    prepare(page, "quote", hide={"quotes": True})
    assert visible(page, '[data-slot="embedded-tweet-frame"]') == 0
    assert "livestreams are now more interactive" in focal_text(page)


def test_hide_photos_inside_quote(x_page):
    page = x_page("quote")
    prepare(page, "quote", hide={"photos": True})
    assert visible(page, '[data-slot="embedded-tweet-frame"]') == 1
    assert visible(page, 'a[href*="/photo/"]') == 0
    assert "chat is now available" in focal_text(page)


def test_hide_link_previews(x_page):
    page = x_page("card")
    prepare(page, "card")
    assert visible(page, "a[target=_blank]") == 2
    page = x_page("card")
    prepare(page, "card", hide={"linkPreviews": True})
    assert visible(page, "a[target=_blank]") == 0
    assert "Affordable Windows laptops" in focal_text(page)


def test_poll_is_kept(x_page):
    page = x_page("poll")
    prepare(page, "poll", hide={"photos": True, "videos": True, "gifs": True, "quotes": True, "linkPreviews": True})
    assert visible(page, "[role=listitem]") == 4


def test_prepare_twice_is_stable(x_page):
    page = x_page("elon")
    prepare(page, "elon", mentions=2)
    result = prepare(page, "elon")
    assert result["count"] == 1
    assert page.evaluate("() => document.querySelectorAll('[data-tc-keep]').length") == 1
    assert visible(page, "article", scope=None) == 1


# Logged-in pages contain the viewer's account, so they are not saved as
# fixtures; these tests add X's logged-in extras to a saved page instead.
ADD_REPLY_BOX = """
([id, composer]) => {
  const article = window.__tweetcapture.findTweets(id).find(t => t.focal).article;
  let top = article.querySelector('[role=group]');
  while (top.parentElement !== article && top.parentElement.childElementCount === 1) top = top.parentElement;
  const box = document.createElement('div');
  box.innerHTML = composer
    ? '<div><div></div><div data-composer="v2"><a href="/viewer"><img alt="@viewer"></a><button>Reply</button></div></div>'
    : '<div><div></div><div><a href="/viewer"><img alt="@viewer"></a><div><span>Post your reply</span><button disabled>Reply</button></div></div></div>';
  top.after(box);
}
"""


@pytest.mark.parametrize("composer", [False, True])
def test_logged_in_reply_box_hidden(x_page, composer):
    page = x_page("elon")
    page.evaluate(ADD_REPLY_BOX, [IDS["elon"], composer])
    prepare(page, "elon")
    assert visible(page, 'img[alt="@viewer"]') == 0
    assert visible(page, "[data-engagement-action=like]") == 1
    # X mounts the real composer later; it must stay hidden.
    page.evaluate(ADD_REPLY_BOX, [IDS["elon"], not composer])
    assert visible(page, 'img[alt="@viewer"]') == 0


def test_logged_in_grok_button_hidden(x_page):
    page = x_page("elon")
    page.evaluate(
        """() => { for (const g of document.querySelectorAll('[role=group]')) {
          const b = document.createElement('button'); b.setAttribute('aria-label', 'Explain this post');
          b.innerHTML = '<svg data-icon="icon-logo-grok"></svg>'; g.appendChild(b); } }"""
    )
    prepare(page, "elon", mentions=2)
    assert visible(page, 'svg[data-icon="icon-logo-grok"]') == 0
    assert visible(page, "[data-engagement-action=like]") == 3


ADD_TRANSLATION = """
id => {
  const article = window.__tweetcapture.findTweets(id).find(t => t.focal).article;
  const text = article.querySelector('[dir=auto][lang]');
  const original = text.textContent;
  text.removeAttribute('lang');
  text.textContent = 'kuş özgür';
  const block = document.createElement('div');
  block.innerHTML = '<div><span><svg data-icon="icon-logo-grok"></svg></span><span>Translated from English</span>' +
    '<button type="button"><span>Show original</span></button></div>' +
    '<button aria-label="About auto-translation"><svg data-icon="icon-settings"></svg></button>';
  text.before(block);
  const rate = document.createElement('div');
  rate.innerHTML = '<span role="status">Rate this translation:</span><button aria-label="good"><svg data-icon="icon-thumbs-up"></svg></button>';
  text.after(rate);
  block.querySelector('button[type=button]').addEventListener('click', () => {
    text.setAttribute('lang', 'en');
    text.textContent = original;
    block.querySelector('span:nth-child(2)').textContent = '';
    block.querySelector('button[type=button] span').textContent = 'Show translation';
    rate.remove();
  });
}
"""


def test_logged_in_translation_shows_original(x_page):
    page = x_page("elon")
    page.evaluate(ADD_TRANSLATION, IDS["elon"])
    assert prepare(page, "elon")["translating"] == 1  # clicked "Show original"
    assert page.evaluate("() => !window.__tweetcapture.translating()")
    assert prepare(page, "elon")["translating"] == 0
    text = focal_text(page)
    assert "the bird is freed" in text
    assert "kuş" not in text and "Show translation" not in text
    assert visible(page, 'svg[data-icon="icon-settings"]') == 0


def test_logged_in_translation_kept(x_page):
    page = x_page("elon")
    page.evaluate(ADD_TRANSLATION, IDS["elon"])
    assert prepare(page, "elon", keepTranslation=True)["translating"] == 0
    text = focal_text(page)
    assert "kuş özgür" in text and "Translated from English" in text
    assert "Show original" not in text and "Rate this translation" not in text
    assert visible(page, 'svg[data-icon="icon-settings"]') == 0


def test_promoted_replies_are_skipped(x_page):
    page = x_page("elon")
    replies = page.evaluate(
        "id => window.__tweetcapture.findTweets(id).filter(t => !t.focal).map(t => t.wrapper.getAttribute('data-href'))",
        IDS["elon"],
    )
    # An ad looks like a reply without a timestamp link to its own status.
    page.evaluate(
        """id => {
          const focal = window.__tweetcapture.findTweets(id).find(t => t.focal);
          const reply = window.__tweetcapture.findTweets(id).find(t => !t.focal).wrapper;
          const ad = reply.cloneNode(true);
          ad.setAttribute('data-href', '/advertiser/status/123');
          for (const a of ad.querySelectorAll('a[href*="/status/"]')) a.remove();
          let box = reply; while (box.parentElement && !box.parentElement.contains(focal.wrapper)) box = box.parentElement;
          box.before(ad.outerHTML ? Object.assign(document.createElement('div'), { innerHTML: ad.outerHTML }).firstChild : ad);
        }""",
        IDS["elon"],
    )
    prepare(page, "elon", mentions=1)
    assert kept_hrefs(page) == ["focal", replies[0]]
