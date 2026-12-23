FROM ubuntu:26.04

LABEL org.opencontainers.image.source="https://github.com/Xacnio/tweetcapture" \
      org.opencontainers.image.description="Take clean screenshots of tweets (X posts)" \
      org.opencontainers.image.licenses="MIT"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    HOME=/tmp

WORKDIR /opt/tweetcapture

# Only what Chromium's headless shell links against (no X server, no GTK),
# plus fonts for non-Latin scripts (Arabic, Devanagari, Tamil, Thai, CJK)
# and emoji. libatomic1 is needed by Playwright's driver.
COPY requirements.txt .
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-venv libatomic1 tzdata ca-certificates \
        libnss3 libnspr4 libatk1.0-0t64 libatk-bridge2.0-0t64 libatspi2.0-0t64 libdbus-1-3 libdrm2 libgbm1 \
        libasound2t64 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libxi6 libxrender1 \
        fontconfig fonts-liberation fonts-freefont-ttf fonts-noto-color-emoji fonts-ipafont-gothic \
        fonts-wqy-zenhei fonts-tlwg-loma-otf \
    # libgbm1 pulls in Mesa's GPU drivers and LLVM (~200 MB). Chromium only
    # needs libgbm itself and renders with its bundled SwiftShader.
    && dpkg -r --force-depends $(dpkg-query -W -f='${Package}\n' | grep -E '^(mesa-libgallium|libllvm|libz3)') \
    && python3 -m venv /opt/venv \
    && pip install -r requirements.txt \
    && playwright install --only-shell chromium \
    && rm -rf /var/lib/apt/lists/* /ms-playwright/ffmpeg-* /tmp/* \
    && chmod -R a+rX /ms-playwright

COPY . .
RUN pip install --no-deps . && cd / && rm -rf /opt/tweetcapture

WORKDIR /app

ENTRYPOINT ["tweetcapture"]
