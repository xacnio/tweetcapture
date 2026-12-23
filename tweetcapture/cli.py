import argparse
import os
import sys
import traceback
from asyncio import Semaphore, gather, run

from tweetcapture import TweetCapture, __version__
from tweetcapture.utils.utils import get_tweet_file_name, is_valid_tweet_url


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="tweetcapture", description='Take a tweet screenshot.')
    parser.add_argument('url', type=str, nargs='+', help="Tweet URL(s)")
    parser.add_argument('-m', "--mode", type=int, help="Mods to show/hide some tweet items (0-4)", default=3)
    parser.add_argument('-t', type=float, help="Maximum time to wait for media and threads to load (1.0-10.0)", default=5.0)
    parser.add_argument("-n", "--night-mode", type=int, help="Theme: 0 = light, 1 = dim, 2 = dark (0-2)", default=0)
    parser.add_argument('--lang', type=str, help="Browser language code (tr,en,es,..)", default="")
    parser.add_argument('--chromedriver', type=str, help=argparse.SUPPRESS, default="")
    parser.add_argument('--browser', type=str, help="Custom Chrome/Chromium executable path", default="")
    parser.add_argument('--browser-channel', type=str, help="Installed browser channel to use instead of the bundled Chromium (chrome, msedge, ...)", default="")
    parser.add_argument('--timezone', type=str, help="Time zone of the timestamp, e.g. Europe/Istanbul (default: system)", default="")
    parser.add_argument('--proxy', type=str, help="Proxy server (http://host:port, socks5://host:port)", default="")
    parser.add_argument('-o', '--output', type=str, help="Output file name (a directory when several URLs are given)", default="")
    parser.add_argument('-sp', '--show-parent-tweets', dest='show_parent_tweets', action='store_true', help="Show parent tweets")
    parser.add_argument('-spl', '--show-parent-limit', type=int, help="Show parent tweets limit (default: -1 = unlimited)", default=-1)
    parser.add_argument('-sm', '--show-mentions', type=int, help="Show mentions count (default: 0)", default=0)
    parser.add_argument('-r', '--radius', type=int, help="Image radius", default=15)
    parser.add_argument('-s', '--scale', type=float, help="Screenshot scale (between 0.0 and 14.0) (1.0 = original, 2.0 = 2x high) (default: 1.0)", default=1.0)

    parser.add_argument('-hp', '--hide-photos', dest='hide_tweet_photos', action='store_true', help="Hide tweet photos")
    parser.add_argument('-hv', '--hide-videos', dest='hide_tweet_videos', action='store_true', help="Hide tweet videos")
    parser.add_argument('-hg', '--hide-gifs', dest='hide_tweet_gifs', action='store_true', help="Hide tweet gifs")
    parser.add_argument('-hq', '--hide-quotes', dest='hide_tweet_quotes', action='store_true', help="Hide tweet quotes")
    parser.add_argument('-hlp', '--hide-link-previews', dest='hide_tweet_link_previews', action='store_true', help="Hide tweet link previews")
    parser.add_argument('-ha', '--hide-all', dest='hide_all_tweet_medias', action='store_true', help="Hide all tweet medias")
    parser.add_argument('-ss', '--show-share', dest='show_share', action='store_true', help="Show the share button (hidden by default)")
    parser.add_argument('-kt', '--keep-translation', dest='keep_translation', action='store_true', help="Logged in (cookies): keep X's automatic translation instead of the original text")
    parser.add_argument('-hb', '--hide-bookmark', dest='hide_bookmark', action='store_true', help="Hide the bookmark button")

    parser.add_argument('--overwrite', dest='overwrite', action='store_true', help="Overwrite output file if exists")
    parser.add_argument('-d', '--debug', dest='debug', action='store_true', help="Debug mode")
    parser.add_argument('--gui', dest='gui', action='store_true', help="GUI mode, open browser window")
    parser.add_argument('--cookies', type=str, help="Set cookies cookie1=value1;cookie2=value2", default="")
    parser.add_argument('-j', '--jobs', type=int, default=4, help="How many tweets to capture at the same time (default 4)")
    parser.add_argument('-v', '--version', action='version', version=f"%(prog)s {__version__}")
    parser.set_defaults(show_parent_limit=-1, show_parent_tweets=False, overwrite=False, debug=False, gui=False, hide_tweet_photos=False, hide_tweet_videos=False, hide_tweet_gifs=False, hide_tweet_quotes=False, hide_tweet_link_previews=False, hide_all_tweet_medias=False, show_share=False, hide_bookmark=False, keep_translation=False)

    return parser.parse_args(argv)


def parse_cookies(value):
    cookies = []
    for cookie in (value or "").split(";"):
        name, sep, val = cookie.strip().partition("=")
        if sep and name.strip():
            cookies.append({'name': name.strip(), 'value': val.strip()})
    return cookies


def build_capture(args):
    tweet = TweetCapture(args.mode, args.night_mode, show_parent_tweets=args.show_parent_tweets, parent_tweets_limit=args.show_parent_limit, show_mentions_count=args.show_mentions, overwrite=args.overwrite, radius=args.radius, scale=args.scale)
    tweet.set_lang(args.lang)
    tweet.set_wait_time(args.t)
    if args.hide_all_tweet_medias is True:
        tweet.hide_all_media()
    else:
        tweet.hide_media(args.hide_tweet_link_previews, args.hide_tweet_photos, args.hide_tweet_videos, args.hide_tweet_gifs, args.hide_tweet_quotes)
    tweet.hide_buttons(share=not args.show_share, bookmark=args.hide_bookmark)
    tweet.set_keep_translation(args.keep_translation)
    tweet.set_gui(args.gui)
    if len(args.chromedriver) > 0:
        print("Warning: --chromedriver is no longer needed and is ignored. Use --browser to choose a Chrome binary.", file=sys.stderr)
    if len(args.browser) > 0:
        tweet.set_browser_path(args.browser)
    if len(args.browser_channel) > 0:
        tweet.set_browser_channel(args.browser_channel)
    if len(args.timezone) > 0:
        tweet.set_timezone(args.timezone)
    if len(args.proxy) > 0:
        tweet.set_proxy(args.proxy)
    cookies = parse_cookies(args.cookies)
    if len(cookies) > 0:
        tweet.set_cookies(cookies)
    return tweet


def output_paths(urls, output, many=None):
    """Output path for every URL. With several URLs, output is a directory."""
    if not (len(urls) > 1 if many is None else many):
        return [output] * len(urls)
    paths = []
    for url in urls:
        name = get_tweet_file_name(url) if is_valid_tweet_url(url) else ""
        paths.append(os.path.join(output, name) if output and name else name)
    return paths


async def capture_all(tweet, urls, paths, debug=False, jobs=4):
    # Tweets share one browser and are captured in parallel tabs.
    limit = Semaphore(max(1, jobs))

    async def capture(url, path):
        async with limit:
            try:
                filename = await tweet.screenshot(url, path)
                print(f"Screenshot is saved: {filename}")
                return 0
            except Exception as error:
                prefix = f"{url}: " if len(urls) > 1 else ""
                if debug:
                    traceback.print_exc()
                else:
                    print(f"{prefix}{error}", file=sys.stderr)
                return 1

    async with tweet:
        results = await gather(*(capture(url, path) for url, path in zip(urls, paths)))
    return sum(results)


def main(argv=None):
    args = parse_args(argv)
    tweet = build_capture(args)
    invalid = [url for url in args.url if is_valid_tweet_url(url) is False]
    for url in invalid:
        print(f"{url}: Invalid tweet url" if len(args.url) > 1 else "Invalid tweet url", file=sys.stderr)
    urls = [url for url in args.url if url not in invalid]
    if not urls:
        return 1
    if len(args.url) > 1 and args.output:
        os.makedirs(args.output, exist_ok=True)
    paths = output_paths(urls, args.output, many=len(args.url) > 1)
    try:
        failures = run(capture_all(tweet, urls, paths, args.debug, args.jobs)) + len(invalid)
    except Exception as error:
        if args.debug:
            traceback.print_exc()
        else:
            print(str(error), file=sys.stderr)
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
