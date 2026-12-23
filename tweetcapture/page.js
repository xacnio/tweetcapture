// Page-side logic for TweetCapture.
//
// Injected into every page as an init script. It deliberately avoids X's
// generated class names (they change with every redesign) and relies on
// semantic markers instead: <article>, data-href, role, aria-*, data-slot,
// data-engagement-action and status links.
(() => {
  if (window.__tweetcapture) return;

  const KEEP = "data-tc-keep";
  const CHAIN = "data-tc-chain";
  const HIDE = "data-tc-hide";
  const STYLE_ID = "tweetcapture-style";

  const QUOTE = '[data-slot="embedded-tweet-frame"]';
  // Elements that mark a distinct piece of tweet content. Used to decide how
  // far up the tree a hidden media element can be collapsed.
  const MARKERS = [
    "[role=group]",
    "[role=list]",
    "[dir=auto]",
    QUOTE,
    "video",
    'a[href*="/photo/"]',
    "a[target=_blank]",
  ].join(",");

  const statusIdOf = (href) => {
    const m = /\/status(?:es)?\/(\d+)/.exec(href || "");
    return m ? m[1] : null;
  };

  const hide = (el) => el && el.setAttribute(HIDE, "");
  const isHidden = (el) => !!el.closest(`[${HIDE}]`);
  const inQuote = (el, article) => {
    const q = el.closest(QUOTE);
    return !!q && article.contains(q);
  };

  // Top-level tweets on the page in document order (quoted tweets excluded).
  function findTweets(statusId) {
    const tweets = [];
    for (const article of document.querySelectorAll("article")) {
      if (article.closest(QUOTE)) continue;
      if (article.parentElement && article.parentElement.closest("article")) continue;
      const wrapper = article.closest("[data-href]");
      if (wrapper) {
        const id = statusIdOf(wrapper.getAttribute("data-href"));
        // Promoted tweets (ads between the replies) have no timestamp link to
        // their own status.
        const dated = [...article.querySelectorAll('a[href*="/status/"]')].some(
          (a) => !inQuote(a, article) && statusIdOf(a.getAttribute("href")) === id
        );
        if (dated) tweets.push({ article, wrapper, id, focal: false });
        continue;
      }
      // The focal tweet is not wrapped in a link container; it holds plain
      // links to its own status URL (timestamp, views).
      const own = [...article.querySelectorAll('a[href*="/status/"]')].some(
        (a) => !inQuote(a, article) && statusIdOf(a.getAttribute("href")) === statusId
      );
      tweets.push({
        article,
        wrapper: article.parentElement || article,
        id: own ? statusId : null,
        focal: own,
      });
    }
    // Only one focal tweet: the first one that links to the requested status.
    let seen = false;
    for (const t of tweets) {
      if (t.focal && seen) t.focal = false;
      if (t.focal) seen = true;
    }
    return tweets;
  }

  function findFocal(statusId) {
    const tweets = findTweets(statusId);
    const i = tweets.findIndex((t) => t.focal);
    return i === -1 ? null : { index: i, count: tweets.length };
  }

  function select(tweets, opts) {
    const focal = tweets.findIndex((t) => t.focal);
    if (focal === -1) return { selected: [], focal: -1 };
    let start = focal;
    if (opts.showParents) {
      start = 0;
      if (opts.parentLimit > 0) start = Math.max(0, focal - opts.parentLimit);
    }
    let end = focal + 1;
    if (opts.mentions > 0) end = Math.min(tweets.length, focal + 1 + opts.mentions);
    return { selected: tweets.slice(start, end), focal: focal - start };
  }

  // Climb from el while the parent holds no other visible content marker.
  function contentItem(el, article) {
    let cur = el;
    while (cur.parentElement && cur.parentElement !== article) {
      const p = cur.parentElement;
      const foreign = [...p.querySelectorAll(MARKERS)].some(
        (m) => !cur.contains(m) && !m.contains(cur) && !isHidden(m)
      );
      if (foreign) break;
      cur = p;
    }
    return cur;
  }

  const isGif = (video) => {
    if ((video.getAttribute("poster") || "").includes("/tweet_video_thumb/")) return true;
    const box = video.parentElement && video.parentElement.parentElement;
    return !!box && [...box.querySelectorAll("div,span")].some((e) => e.childElementCount === 0 && e.textContent.trim() === "GIF");
  };

  // Before the player hydrates, a video is only a thumbnail <img> in the box
  // that will later hold the <video>.
  const VIDEO_THUMB = /\/(ext_tw_video_thumb|amplify_video_thumb|tweet_video_thumb)\//;
  const videoThumbs = (article) =>
    [...article.querySelectorAll("img")].filter(
      (img) => VIDEO_THUMB.test(img.getAttribute("src") || "") && !img.closest("[data-tc-player]") && !isHidden(img)
    );

  function gifBadge() {
    const badge = document.createElement("div");
    badge.setAttribute("data-tc-badge", "");
    badge.textContent = "GIF";
    badge.style.cssText =
      "position:absolute;left:12px;bottom:12px;padding:0 6px;height:24px;display:flex;align-items:center;" +
      "border-radius:4px;background:rgba(0,0,0,0.8);color:#fff;font-weight:700;font-size:13px;line-height:1;pointer-events:none;";
    return badge;
  }

  function hideMedia(article, h) {
    if (h.linkPreviews) {
      for (const a of article.querySelectorAll("a[target=_blank]")) {
        if (isHidden(a)) continue;
        // Links inside the tweet text are not previews.
        if (a.parentElement && a.parentElement.closest("[dir=auto]")) continue;
        hide(contentItem(a, article));
      }
    }
    if (h.quotes) {
      for (const q of article.querySelectorAll(QUOTE)) {
        if (!isHidden(q)) hide(contentItem(q, article));
      }
    }
    for (const v of article.querySelectorAll("video")) {
      if (isHidden(v)) continue;
      const gif = isGif(v);
      if ((gif && h.gifs) || (!gif && h.videos)) hide(contentItem(v, article));
    }
    for (const img of videoThumbs(article)) {
      const gif = img.getAttribute("src").includes("/tweet_video_thumb/");
      if ((gif && h.gifs) || (!gif && h.videos)) hide(contentItem(img, article));
    }
    if (h.photos) {
      for (const a of article.querySelectorAll('a[href*="/photo/"]')) {
        if (!isHidden(a)) hide(contentItem(a, article));
      }
    }
  }

  // X's player may not be able to play the stream (proprietary codecs are
  // missing in open-source Chromium builds) and a playing video makes the
  // screenshot non-deterministic, so show the poster frame instead.
  function freezeVideos(article) {
    for (const v of article.querySelectorAll("video")) {
      if (isHidden(v) || v.hasAttribute("data-tc-frozen")) continue;
      v.setAttribute("data-tc-frozen", "");
      const gif = isGif(v);
      try {
        v.autoplay = false;
        v.muted = true;
        v.pause();
      } catch (e) {}
      const box = v.parentElement;
      if (!box) continue;
      // Player overlays (spinner, play/pause, gradients) would show a random
      // state; the CSS rule on data-tc-player also hides overlays added later.
      box.setAttribute("data-tc-player", "");
      const poster = v.getAttribute("poster");
      if (poster) {
        const img = document.createElement("img");
        img.setAttribute("data-tc-poster", "");
        img.src = poster;
        img.alt = "";
        img.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover;pointer-events:none;";
        box.appendChild(img);
      }
      if (gif && !box.querySelector(":scope > [data-tc-badge]")) box.appendChild(gifBadge());
    }
    // Not hydrated yet: mark the thumbnail's box now, so the player overlays
    // (play button, duration) that replace it later stay hidden.
    for (const img of videoThumbs(article)) {
      const box = img.parentElement;
      if (!box) continue;
      box.setAttribute("data-tc-player", "");
      img.setAttribute("data-tc-poster", "");
      if (img.getAttribute("src").includes("/tweet_video_thumb/")) box.appendChild(gifBadge());
    }
  }

  // Hide el and every ancestor (below stop) left without visible children.
  function hideCollapsing(el, stop) {
    hide(el);
    let p = el.parentElement;
    while (p && p !== stop && stop.contains(p) && [...p.children].every((c) => c.hasAttribute(HIDE))) {
      hide(p);
      p = p.parentElement;
    }
  }

  // Optionally drop the share/bookmark buttons from the action bar.
  function hideActionButtons(article, h) {
    const bar = engagementBar(article);
    if (!bar) return;
    const actions = [];
    if (h.share) actions.push('[data-engagement-action="share"]');
    if (h.bookmark) actions.push('[data-engagement-action="bookmark"]');
    if (actions.length) for (const el of bar.querySelectorAll(actions.join(","))) hideCollapsing(el, bar);
    // On some tweets (e.g. subscriber-only ones) the share button is a plain
    // button without data-engagement-action: the only unmarked button besides
    // Grok's.
    if (h.share) {
      for (const b of bar.querySelectorAll("button")) {
        if (!b.closest("[data-engagement-action]") && !b.querySelector('svg[data-icon*="grok"]')) hideCollapsing(b, bar);
      }
    }
    // Grok's "Explain this post" button (logged in).
    for (const icon of bar.querySelectorAll('svg[data-icon*="grok"]')) {
      const button = icon.closest("button");
      if (button) hideCollapsing(button, bar);
    }
  }

  function engagementBar(article) {
    for (const g of article.querySelectorAll("[role=group]")) {
      if (inQuote(g, article)) continue;
      if (g.querySelector("[data-engagement-action]")) return g;
    }
    return null;
  }

  // Collapse to the outermost ancestor that only wraps el (keeps margins out).
  function soleWrapper(el, article) {
    let cur = el;
    while (cur.parentElement && cur.parentElement !== article && cur.parentElement.childElementCount === 1) {
      cur = cur.parentElement;
    }
    return cur;
  }

  function hideMenus(article) {
    for (const b of article.querySelectorAll("button[aria-haspopup=menu]")) {
      if (inQuote(b, article) || b.closest("[role=group]")) continue;
      const box = b.parentElement;
      // The "more" button sits in its own container on the right of the header,
      // together with extras such as subscribe/follow buttons when logged in.
      if (box && box !== article && !box.querySelector("img[alt^=\"@\"], [data-post-avatar], [dir=auto], [dir=ltr]")) hide(box);
      else hide(b);
    }
  }

  // Grok translation blocks above the tweet text: "Show translation" or, when
  // logged in and X auto-translated the text into the account's language (the
  // text then has no lang attribute), "Translated from ... / Show original"
  // with a settings button.
  function translations(article) {
    const found = [];
    for (const icon of article.querySelectorAll('svg[data-icon*="grok"]')) {
      // Skip "Explain this post" in the header (a labelled button).
      if (inQuote(icon, article) || icon.closest("button[aria-label]")) continue;
      let block = icon;
      while (block.parentElement && block.parentElement !== article && !block.parentElement.querySelector(":scope > [dir=auto]")) {
        block = block.parentElement;
      }
      const text = block.parentElement && block.parentElement.querySelector(":scope > [dir=auto]");
      const row = icon.closest("div");
      const button = row && [...row.querySelectorAll("button")].find((b) => !b.hasAttribute("aria-label"));
      found.push({ icon, block, row, button, translated: !!text && !text.hasAttribute("lang") });
    }
    return found;
  }

  // Switch auto-translated text back to the original. Returns true if a click
  // was needed (X re-renders the text afterwards).
  const clicked_ = new WeakMap();
  function showOriginal(article) {
    let clicked = false;
    for (const t of translations(article)) {
      if (!t.translated || !t.button) continue;
      // X only handles the click a few seconds after the page loaded (earlier
      // clicks do nothing); then the text switches at once. Retry until then.
      const last = clicked_.get(article);
      if (!last || performance.now() - last > 400) {
        clicked_.set(article, performance.now());
        t.button.click();
      }
      clicked = true;
    }
    return clicked;
  }

  function hideTranslationUI(article, keepTranslation) {
    for (const t of translations(article)) {
      if (t.translated && keepTranslation) {
        // Keep "Translated from ...", drop "Show original" and the settings.
        if (t.button) hide(t.button);
        for (const b of t.block.querySelectorAll("button")) if (!t.row || !t.row.contains(b)) hide(b);
      } else if (t.block !== article && !t.block.querySelector("[lang], [role=group], a[href]")) {
        hide(t.block);
      } else {
        hide(t.icon.closest("button") || t.icon);
      }
    }
  }

  // Extras shown when logged in: the reply box under the action bar (with the
  // viewer's own avatar; first a placeholder, later the real composer) and
  // "rate this translation". Everything after the action bar is X's UI, and
  // the isolation CSS keeps hiding it when it mounts late.
  function hideViewerExtras(article, wrapper) {
    const bar = engagementBar(article);
    if (bar) {
      const top = soleWrapper(bar, article);
      top.setAttribute("data-tc-bar", "");
      for (let n = top.nextElementSibling; n; n = n.nextElementSibling) hide(n);
    }
    // The composer mounts late, so the isolation CSS also hides it.
    for (const composer of wrapper.querySelectorAll("[data-composer]")) {
      const box = composer.parentElement;
      hide(box && box !== wrapper && box !== article && !box.contains(article) ? box : composer);
    }
    for (const icon of article.querySelectorAll('svg[data-icon*="thumbs-up"]')) {
      if (inQuote(icon, article)) continue;
      const row = icon.closest("div");
      if (row && row !== article && !row.querySelector("[dir=auto], [role=group], a[href]")) hide(row);
      else hide(icon.closest("button") || icon);
    }
  }

  // Timestamp/views row of the focal tweet.
  function infoRow(article, statusId) {
    const links = [...article.querySelectorAll('a[href*="/status/"]')].filter(
      (a) =>
        !inQuote(a, article) &&
        !a.hasAttribute("aria-hidden") &&
        !a.closest("[role=group]") &&
        statusIdOf(a.getAttribute("href")) === statusId &&
        !/\/(photo|video|analytics|quotes|retweets|likes)\b/.test(a.getAttribute("href"))
    );
    if (!links.length) return null;
    const time = links[0];
    let row = time.parentElement;
    while (row && row !== article && !row.contains(links[links.length - 1])) row = row.parentElement;
    while (row && row !== article && row.tagName !== "DIV") row = row.parentElement;
    if (!row || row === article) return null;
    const views = links.slice(1).filter((a) => row.contains(a));
    const timeBox = time.parentElement && time.parentElement !== row ? time.parentElement : time;
    const separators = [...row.children].filter((c) => c.getAttribute("aria-hidden") === "true");
    return { row, time: timeBox, views, separators };
  }

  function applyFocalMode(article, mode, statusId) {
    const bar = engagementBar(article);
    const info = infoRow(article, statusId);
    const hideBar = () => bar && hide(soleWrapper(bar, article));
    if (mode === 0) {
      hideBar();
      if (info) hide(info.row);
    } else if (mode === 1) {
      if (info) {
        if (info.views.length) {
          hide(info.time);
          info.separators.forEach(hide);
        } else {
          hide(info.row);
        }
      }
    } else if (mode === 2 || mode === 4) {
      if (mode === 4) hideBar();
      if (info) {
        info.views.forEach(hide);
        info.separators.forEach(hide);
      }
    }
    // mode 3 keeps everything.
  }

  function applyOtherMode(article, mode) {
    if (mode === 0) {
      const bar = engagementBar(article);
      if (bar) hide(soleWrapper(bar, article));
    }
  }

  // Hide everything on the page except the selected tweets.
  function isolate(wrappers) {
    for (const w of wrappers) {
      w.setAttribute(KEEP, "");
      for (let p = w.parentElement; p && p !== document.documentElement; p = p.parentElement) p.setAttribute(CHAIN, "");
    }
    if (!document.getElementById(STYLE_ID)) {
      const style = document.createElement("style");
      style.id = STYLE_ID;
      style.textContent = `
        body *:not([${CHAIN}]):not([${KEEP}]):not([${KEEP}] *) { display: none !important; }
        [${HIDE}] { display: none !important; }
        [data-tc-player] > :not(video):not([data-tc-poster]):not([data-tc-badge]) { display: none !important; }
        [${KEEP}] :has(> [data-composer]), [${KEEP}] [data-tc-bar] ~ * { display: none !important; }
        [${CHAIN}] { position: static !important; transform: none !important; }
        html, body { overflow: visible !important; }
        * { caret-color: transparent !important; }
      `;
      document.head.appendChild(style);
    }
  }

  // Thread connector lines drawn above/below the avatar. The first and last
  // selected tweets would otherwise point at tweets that are not captured.
  function hideThreadLines(article, above, below) {
    const avatar = article.querySelector("[data-post-avatar]");
    if (!avatar) return;
    const ar = avatar.getBoundingClientRect();
    for (const el of article.querySelectorAll("[aria-hidden=true]")) {
      if (el.childElementCount || getComputedStyle(el).position !== "absolute") continue;
      const r = el.getBoundingClientRect();
      if (!r.height || r.width > 4 || r.right < ar.left || r.left > ar.right) continue;
      if ((above && r.bottom <= ar.top + 1) || (below && r.top >= ar.bottom - 1)) hide(el);
    }
  }

  // Keeps clicking "Show original" on the selected tweets; true while one of
  // them still shows X's automatic translation.
  let lastOpts = null;
  function translating() {
    if (!lastOpts) return false;
    let pending = false;
    for (const t of select(findTweets(lastOpts.statusId), lastOpts).selected) {
      if (showOriginal(t.article)) pending = true;
    }
    return pending;
  }

  function prepare(opts) {
    for (const el of document.querySelectorAll(`[${KEEP}], [${CHAIN}]`)) {
      el.removeAttribute(KEEP);
      el.removeAttribute(CHAIN);
    }
    if (opts.css && !document.getElementById(STYLE_ID + "-extra")) {
      const style = document.createElement("style");
      style.id = STYLE_ID + "-extra";
      style.textContent = opts.css;
      document.head.appendChild(style);
    }
    lastOpts = opts;
    const tweets = findTweets(opts.statusId);
    const { selected, focal } = select(tweets, opts);
    if (!selected.length) return { ok: false, error: "Tweet not found on the page" };

    let translating = 0;
    selected.forEach((t, i) => {
      hideMedia(t.article, opts.hide || {});
      freezeVideos(t.article);
      if (!opts.keepTranslation && showOriginal(t.article)) translating++;
      hideMenus(t.article);
      hideTranslationUI(t.article, !!opts.keepTranslation);
      hideViewerExtras(t.article, t.wrapper);
      hideActionButtons(t.article, opts.hide || {});
      hideThreadLines(t.article, i === 0, i === selected.length - 1);
      if (i === focal) applyFocalMode(t.article, opts.mode, opts.statusId);
      else applyOtherMode(t.article, opts.mode);
    });

    // Remove the divider under the last tweet and the hover/focus styling.
    for (const t of selected) {
      t.wrapper.style.setProperty("outline", "none", "important");
      t.wrapper.style.setProperty("background-color", "transparent", "important");
    }
    selected[selected.length - 1].wrapper.style.setProperty("border-bottom-width", "0", "important");

    isolate(selected.map((t) => t.wrapper));
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    return { ok: true, count: selected.length, focal, translating };
  }

  // Bounding box (document coordinates) of the selected tweets.
  function bounds() {
    const els = [...document.querySelectorAll(`[${KEEP}]`)];
    if (!els.length) return null;
    let top = Infinity, left = Infinity, right = -Infinity, bottom = -Infinity;
    for (const el of els) {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      top = Math.min(top, r.top);
      left = Math.min(left, r.left);
      right = Math.max(right, r.right);
      bottom = Math.max(bottom, r.bottom);
    }
    if (!isFinite(top)) return null;
    // Videos X (re)mounted after prepare() still show the player overlays.
    const pending =
      [...document.querySelectorAll(`[${KEEP}] video:not([data-tc-frozen])`)].filter((v) => !isHidden(v)).length +
      els.reduce((n, el) => n + videoThumbs(el).length, 0);
    return { x: left + scrollX, y: top + scrollY, width: right - left, height: bottom - top, count: els.length, pending };
  }

  // Resolve once every visible image of the selected tweets has loaded.
  async function waitForImages(timeoutMs) {
    const imgs = [...document.querySelectorAll(`[${KEEP}] img`)].filter((img) => !isHidden(img));
    for (const img of imgs) {
      if (img.loading === "lazy") img.loading = "eager";
    }
    const one = (img) =>
      img.complete && img.naturalWidth
        ? Promise.resolve()
        : new Promise((res) => {
            img.addEventListener("load", res, { once: true });
            img.addEventListener("error", res, { once: true });
          });
    const timer = new Promise((res) => setTimeout(res, timeoutMs));
    await Promise.race([Promise.all(imgs.map(one)), timer]);
    if (document.fonts && document.fonts.ready) await Promise.race([document.fonts.ready, timer]);
    await frames(2);
    return imgs.filter((img) => !(img.complete && img.naturalWidth)).length;
  }

  // Resolve after n rendered frames (layout and paint are up to date).
  function frames(n) {
    return new Promise((resolve) => {
      const step = () => (--n <= 0 ? resolve() : requestAnimationFrame(step));
      requestAnimationFrame(step);
    });
  }

  // Text of the page's main area, used to explain why a tweet was not found.
  function pageMessage() {
    const main = document.querySelector("main") || document.body;
    return main ? main.innerText.trim().slice(0, 300) : "";
  }

  window.__tweetcapture = { findTweets, findFocal, prepare, translating, bounds, waitForImages, frames, pageMessage };
})();
