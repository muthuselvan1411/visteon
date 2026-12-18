#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ]; then
    echo "Run as the Pi desktop user." >&2
    exit 2
fi

desktop=$(systemctl --user show-environment)
if [ -n "${WAYLAND_DISPLAY:-}" ] || printf '%s\n' "$desktop" | grep -q '^WAYLAND_DISPLAY=.'; then
    platform=wayland
elif [ -n "${DISPLAY:-}" ] || printf '%s\n' "$desktop" | grep -q '^DISPLAY=.'; then
    platform=xcb
else
    echo "Log into the Pi graphical desktop as $(id -un), then retry over SSH." >&2
    exit 1
fi

autostart=${1:-}
if [ "$autostart" != "--autostart" ] && ! systemctl is-active --quiet visteon.service; then
    sudo systemctl start visteon.service
fi
attempt=0
until curl -fs --max-time 2 http://127.0.0.1:8000/api/v1/vehicle/state |
    /usr/bin/python3 -c 'import json, sys; v = json.loads(sys.stdin.read() or "{}"); sys.exit(v.get("telemetry_source") != "sensor" or not v.get("sequence"))'
do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        echo "Visteon hardware telemetry did not become ready." >&2
        if [ "$autostart" != "--autostart" ]; then
            sudo journalctl -u visteon.service -n 30 --no-pager >&2
        fi
        exit 1
    fi
    sleep 1
done

if ! systemctl --user is-active --quiet nexcluster-dashboard.service; then
    set -- --setenv="QT_QPA_PLATFORM=$platform"
    for name in WAYLAND_DISPLAY DISPLAY XAUTHORITY; do
        if printenv "$name" >/dev/null; then
            set -- "$@" --setenv="$name=$(printenv "$name")"
        fi
    done
    systemd-run --user --unit=nexcluster-dashboard --collect "$@" \
        /usr/bin/python3 "$HOME/visteon/NexCluster/main.py" --hardware-only --kiosk
fi
