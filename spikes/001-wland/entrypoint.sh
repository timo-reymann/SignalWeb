#!/bin/sh
# Spike entrypoint: wlandr relay + one signal-desktop client, spike-simple.
# Adapted from wland's demo docker/entrypoint.sh (session profile only).
set -eu

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/runtime-$(id -u)}"
mkdir -p -m 0700 "$XDG_RUNTIME_DIR"
export WAYLAND_DISPLAY=wayland-0
unset DISPLAY
ulimit -c 0

# audio + upload services (page DnD hook and WebAudio stream)
python3 /usr/local/bin/spike-services &

# pulseaudio before the app: signal-desktop plays through the null sink and
# the page streams the monitor (see spike-services.py GET /audio)
pulseaudio --start --exit-idle-time=-1 --daemonize \
  --log-target=stderr 2>>"$XDG_RUNTIME_DIR/pulseaudio.log" \
  || echo "spike: pulseaudio failed to start, audio stays down" >&2

wlandr --profile "${WLAND_PROFILE:-session}" --host 0.0.0.0 \
  --port "${WLAND_PORT:-8080}" --display "$WAYLAND_DISPLAY" \
  --xwayland off --web-root /usr/local/share/wland/web &
RELAY=$!

i=0
until [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; do
  i=$((i + 1))
  [ "$i" -lt 100 ] || { echo "spike: no wayland socket after 10s" >&2; exit 1; }
  sleep 0.1
done

# signal-desktop needs a session bus (single-instance + web services);
# restart it if it crashes — this is a spike, keep-alive is not the question.
while :; do
  dbus-run-session -- signal-desktop \
    --ozone-platform=wayland --no-sandbox --disable-gpu --disable-dev-shm-usage \
    || true
  echo "spike: signal-desktop exited, restarting in 5s" >&2
  sleep 5
done &
APP=$!

trap 'kill -TERM $RELAY $APP 2>/dev/null; pkill -f spike-services 2>/dev/null; pulseaudio --kill 2>/dev/null || true' TERM INT HUP
wait $RELAY
