FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    HOME=/tmp

WORKDIR /opt/tweetcapture

# Chromium (headless shell) with its system libraries. --with-deps also
# installs the fonts for non-Latin scripts (Arabic, Devanagari, Tamil,
# CJK, ...) and emoji. libatomic1 is needed by Playwright's driver.
COPY requirements.txt .
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv libatomic1 tzdata \
    && python3 -m venv /opt/venv \
    && pip install -r requirements.txt \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX /ms-playwright

COPY . .
RUN pip install --no-deps . && cd / && rm -rf /opt/tweetcapture

WORKDIR /app

ENTRYPOINT ["tweetcapture"]
