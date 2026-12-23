"""Deprecated: TweetCapture no longer uses Selenium/chromedriver.

The module is kept so that old imports keep working; the browser is now
managed by Playwright inside :class:`tweetcapture.TweetCapture`.
"""

import warnings

from .utils import get_chromedriver_default_path  # noqa: F401


async def get_driver(custom_options=None, driver_path=None, gui=False, scale=1.0):
    warnings.warn(
        "tweetcapture.utils.webdriver.get_driver() was removed: TweetCapture runs on Playwright now.",
        DeprecationWarning,
        stacklevel=2,
    )
    return None
