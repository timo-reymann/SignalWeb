# Spike 001: signal-desktop under wland (Wayland-in-WASM) instead of noVNC.
#
#   docker build -t signal-web-wland-spike -f spikes/001-wland/Dockerfile .
#   docker run --rm -p 127.0.0.1:8080:8080 signal-web-wland-spike
#   open http://localhost:8080
#
# Differences vs the production Dockerfile (root of this repo):
# - debian:trixie-slim base instead of jlesage/baseimage-gui: no Xvfb, no
#   x11vnc, no noVNC, no self-signed cert. One static relay binary serves
#   the page and the websocket.
# - signal-desktop talks *native Wayland* (ozone) to wlandr; the compositor
#   is a ~65kB wasm module in the browser tab (or in the relay,
#   --profile session, so apps survive reloads).
# - /config volume + jlesage env (LANG/TZ/DARK_MODE/...) are NOT ported yet;
#   this spike only answers "does signal-desktop render and take input".
#
# amd64 only (signal-desktop's apt repo ships no arm64 debs), same as prod.

FROM docker.io/library/node:26-trixie-slim AS wland-dist
ARG WLAND_VERSION=0.1.0-261208-e72f4c9
RUN apt-get update \
 && apt-get install -y --no-install-recommends brotli ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*
# The npm package ships the static wlandr relay brotli'd + the page assets.
# ADD fetch: the registry serves the tarball directly over HTTPS (verified
# 200, no redirects). A non-spike build should pin the tarball's checksum.
ADD https://registry.npmjs.org/wland/-/wland-${WLAND_VERSION}.tgz /tmp/wland.tgz
RUN mkdir /tmp/wland && tar -xzf /tmp/wland.tgz -C /tmp/wland \
 && mkdir -p /out/web \
 && brotli -dc /tmp/wland/package/dist/wlandr-linux-x64.br > /out/wlandr \
 && chmod 0755 /out/wlandr \
 && cp /tmp/wland/package/dist/index.html /tmp/wland/package/dist/wland.wasm /tmp/wland/package/dist/*.mjs /out/web/ \
 && rm /out/web/cli.mjs /out/web/index.mjs /out/web/headless.mjs

FROM docker.io/library/debian:trixie-slim
ARG signal_version="8.36.0"

RUN set -e \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg2 \
 && curl -fsS https://updates.signal.org/desktop/apt/keys.asc | gpg --dearmor > /usr/share/keyrings/signal-desktop-keyring.gpg \
 && echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/signal-desktop-keyring.gpg] https://updates.signal.org/desktop/apt xenial main' \
      > /etc/apt/sources.list.d/signal-xenial.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      dbus-x11 \
      ffmpeg \
      fonts-dejavu-core \
      foot \
      pcmanfm \
      pulseaudio \
      pulseaudio-utils \
      python3 \
      "signal-desktop=${signal_version}" \
 && apt-get purge -y curl gnupg2 \
 && apt-get autoremove --yes \
 && apt-get clean autoclean \
 && rm -rf /var/lib/apt/lists/* /var/cache/debconf/*-old /var/log/apt/* /var/log/dpkg.log \
 && (getent group messagebus || groupadd -r messagebus)

# foot is the typing/input test target (signal's onboarding screen has no
# text field to type into until the device is linked)

COPY --from=wland-dist /out/wlandr /usr/local/bin/wlandr
COPY --from=wland-dist /out/web /usr/local/share/wland/web
# the kiosk page replaces the bundled one (same dir: the SDK modules it
# imports live there); services: upload hook for DnD + PCM audio stream
COPY --chmod=0644 spikes/001-wland/index.html /usr/local/share/wland/web/index.html
COPY --chmod=0755 spikes/001-wland/spike-services.py /usr/local/bin/spike-services
COPY spikes/001-wland/entrypoint.sh /usr/local/bin/spike-entrypoint
# signal-desktop refuses to run as root
RUN chmod 0755 /usr/local/bin/spike-entrypoint \
 && useradd --uid 1000 --create-home --shell /bin/bash signal \
 && mkdir -p /var/spool/signal-drop && chown 1000 /var/spool/signal-drop
USER 1000
WORKDIR /home/signal

ENV LANG=C.UTF-8 \
    ELECTRON_OZONE_PLATFORM_HINT=wayland \
    XDG_SESSION_TYPE=wayland \
    GDK_BACKEND=wayland \
    WLAND_PROFILE=session

EXPOSE 8080 8081
ENTRYPOINT ["/usr/local/bin/spike-entrypoint"]
