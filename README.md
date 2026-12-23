# TweetCapture

Easily take screenshots of tweets/mentions and save them as image.

TweetCapture opens the tweet in a headless Chromium ([Playwright](https://playwright.dev/python/)), hides everything except the tweet and saves it as an image (PNG, JPG or WebP). Works on Windows, macOS, Linux and Docker. See [Releases](https://github.com/Xacnio/tweetcapture/releases) for what's new.

## Installation

```
pip install tweet-capture
python -m playwright install chromium
```

On Linux, let Playwright install the system libraries and fonts too: `python -m playwright install --with-deps chromium`. On minimal images (Docker, servers) Playwright's driver also needs `libatomic1` (`apt install libatomic1`).

Requires Python 3.10 or newer.

## Command-Line Usage

```
tweetcapture https://x.com/elonmusk/status/1585841080431321088
tweetcapture -n 2 -m 0 -s 2 -o tweet.png https://x.com/elonmusk/status/1585841080431321088
tweetcapture -o screenshots/ https://x.com/... https://x.com/...   # several tweets, one browser
tweetcapture -h
```

| Option | |
| --- | --- |
| `-m`, `--mode` | What to show around the tweet (0-4, see [Modes](#modes)) |
| `-n`, `--night-mode` | Theme: 0 light, 1 dim, 2 dark |
| `-s`, `--scale` | Image scale (2.0 = retina quality) |
| `-r`, `--radius` | Corner radius (0 = square corners) |
| `-o`, `--output` | Output file (`.png`, `.jpg`, `.webp`), or a directory with several URLs |
| `-sp`, `-spl` | Show parent tweets, limit their count |
| `-sm N` | Show the first N mentions (replies) |
| `-hp`, `-hv`, `-hg`, `-hq`, `-hlp`, `-ha` | Hide photos, videos, gifs, quotes, link previews, all media |
| `-ss` | Show the share button (hidden by default) |
| `-hb` | Hide the bookmark button |
| `-kt` | With cookies, keep X's automatic translation (the original text is captured by default) |
| `-j`, `--jobs` | How many of several URLs to capture at the same time (default 4) |
| `--lang`, `--timezone` | Language of X's interface, time zone of the timestamp |
| `--cookies` | Cookies, e.g. `auth_token=...` (or the `AUTH_TOKEN` environment variable) |
| `--proxy` | Proxy server (`http://host:port`, `socks5://host:port`) |
| `--browser`, `--browser-channel` | Use another Chrome/Chromium binary, or an installed channel (`chrome`, `msedge`) |
| `-t` | Maximum time to wait for media and threads (1-10 s) |
| `--overwrite`, `--gui`, `-d` | Overwrite output, show the browser window, debug output |

The exit code is non-zero when a screenshot fails.

## Code Usage

```python
import asyncio
from tweetcapture import TweetCapture

async def main():
    tweet = TweetCapture(mode=3, night_mode=2)
    tweet.hide_media(photos=True)
    path = await tweet.screenshot("https://x.com/elonmusk/status/1585841080431321088", "tweet.png", scale=2.0)

    # Reuse one browser for many screenshots (they can run concurrently):
    urls = ["https://x.com/elonmusk/status/1585841080431321088", "https://x.com/X/status/1722695941348569464"]
    async with TweetCapture() as tweet:
        await asyncio.gather(*(tweet.screenshot(url) for url in urls))

asyncio.run(main())
```

Errors are raised as `TweetCaptureError` (`TweetNotFoundError` when the tweet is deleted, protected or needs login); both are `Exception` subclasses.

- [Cli](https://github.com/Xacnio/tweetcapture/blob/main/tweetcapture/cli.py)
- [Code Examples](https://github.com/Xacnio/tweetcapture/tree/main/examples)

### Upgrading from 0.2.x

The public API is unchanged: the `TweetCapture` constructor, `screenshot()` and every setter work as before. Changes:

- Run `python -m playwright install chromium` once after upgrading (the browser is no longer driven through chromedriver).
  `set_chromedriver_path()` and `--chromedriver` are accepted but ignored; use `set_browser_path()` / `--browser` to pick a binary.
- Python 3.10+ is required (older Pythons keep installing `tweet-capture==0.2.5`).
- X removed its "Dim" theme; `night_mode=1` is emulated on top of the dark theme.
- X merged the counters into the action bar; mode 2 hides the view count, mode 3 shows it.
- X added a share button to the action bar. It is hidden by default like before; show it with `hide_buttons(share=False)` / `-ss`.
- `scale` renders at a higher device pixel ratio (sharper text) and `radius` is scaled with it.
- `.webp` output is saved lossless.
- New: several URLs on the command line, `hide_buttons(share=, bookmark=)`, `set_timezone()`, `set_proxy()`, `async with TweetCapture()`.

## Docker Usage
Screenshots are saved to the current directory.

Linux / macOS:
```bash
docker run --rm -v "$(pwd):/app" --user "$(id -u):$(id -g)" xacnio/tweetcapture https://x.com/elonmusk/status/1585841080431321088
```

Windows (PowerShell):
```powershell
docker run --rm -v "${PWD}:/app" xacnio/tweetcapture https://x.com/elonmusk/status/1585841080431321088
```

Windows (Command Prompt):
```bat
docker run --rm -v "%cd%:/app" xacnio/tweetcapture https://x.com/elonmusk/status/1585841080431321088
```

- The image is also on GitHub's registry: use `ghcr.io/xacnio/tweetcapture` instead of `xacnio/tweetcapture` in the commands above.
- Every option works the same way, e.g. add `-h` for help or `-n 2 -s 2` after the image name.
- Pass several URLs to one `docker run`: they share one browser and are captured in parallel, which is much faster than starting a container per tweet.
- `--user` keeps the files owned by you on Linux. Add `-e TZ=Europe/Istanbul` to set the time zone of the timestamp (UTC by default).

Build it yourself with `docker build -t tweetcapture .`

## Modes

| #   |                                                   |                                                      |
| --- | ------------------------------------------------- | ---------------------------------------------------- |
| 0   | Hide everything outside tweet content and author. | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode0.png" width="300"> |
| 1   | Show retweet/like counts.                         | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode1.png" width="300"> |
| 2   | Show retweet/like counts and timestamp (no views). | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode2.png" width="300"> |
| 3   | Show everything (with views).                     | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode3.png" width="300"> |
| 4   | Show timestamp.                                   | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode4.png" width="300"> |

## Night Modes

| #   |            |                                                      |
| --- | ---------- | ---------------------------------------------------- |
| 0   | Light mode | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode4.png" width="300"> |
| 1   | Dim mode   | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode1.png" width="300"> |
| 2   | Dark mode  | <img src="https://raw.githubusercontent.com/Xacnio/tweetcapture/main/tweetcapture/assets/mode3.png" width="300"> |

## Show Mentions Example
_Only the replies X loads first can be captured ("show more" is not supported). Limit the count with `-sm <count>`._
```
tweetcapture -sm 3 https://x.com/elonmusk/status/1585841080431321088
```

## Show Parent Tweets Example
```
tweetcapture -sp https://x.com/elonmusk/status/1587911540770222081
```

## Testing
```
pip install -e ".[test]"
python -m playwright install chromium
pytest                              # offline tests on saved X pages (tests/fixtures)
TWEETCAPTURE_LIVE=1 pytest -m live  # end-to-end tests against x.com
python tests/fixtures/capture.py    # refresh the saved pages after X changes its layout
```
