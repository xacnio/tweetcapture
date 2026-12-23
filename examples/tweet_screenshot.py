import asyncio

from tweetcapture import TweetCapture

URL = "https://x.com/elonmusk/status/1585841080431321088"


async def main():
    # Reuse one browser for several screenshots.
    async with TweetCapture(overwrite=True) as tweet:
        await tweet.screenshot(URL, "mode3.png", mode=3, night_mode=2)
        await tweet.screenshot(URL, "mode2.png", mode=2, night_mode=2)
        await tweet.screenshot(URL, "mode1.png", mode=1, night_mode=1)
        await tweet.screenshot(URL, "mode0.png", mode=0, night_mode=0)
        await tweet.screenshot(URL, "mode4.png", mode=4, night_mode=0)

    # A one-off screenshot starts and stops its own browser.
    await TweetCapture(overwrite=True).screenshot(URL, "single.png")


asyncio.run(main())
