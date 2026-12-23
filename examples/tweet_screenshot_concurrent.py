import asyncio

from tweetcapture import TweetCapture

TweetURLs = [
    "https://x.com/elonmusk/status/1585841080431321088",
    "https://x.com/X/status/1722695941348569464",
    "https://x.com/elonmusk/status/1587911540770222081",
]


async def main():
    # One shared browser, one isolated browser context per screenshot.
    async with TweetCapture(overwrite=True) as tweet:
        tasks = [asyncio.create_task(tweet.screenshot(url)) for url in TweetURLs]
        for task in asyncio.as_completed(tasks):
            print(await task)


asyncio.run(main())
