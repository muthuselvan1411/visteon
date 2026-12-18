#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ] || [ "$#" -ne 1 ]; then
    echo "Usage: Run sh install-update.sh ARCHIVE as the Pi desktop user." >&2
    exit 2
fi

staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT
tar -xzf "$1" -C "$staging"
test -f "$staging/backend/app/main.py"
test -f "$staging/NexCluster/main.py"
test -f "$staging/deployment/raspberry-pi/start-hardware.sh"
test -f "$staging/deployment/raspberry-pi/visteon.service"

if systemctl is-active --quiet visteon.service; then
    echo "Stop visteon.service before installing, then restart it if using hardware mode." >&2
    exit 1
fi
if systemctl --user is-active --quiet nexcluster-dashboard.service; then
    systemctl --user stop nexcluster-dashboard.service
fi
if systemctl is-active --quiet visteon-ble-bench.service; then
    sudo systemctl stop visteon-ble-bench.service
fi

sudo install -d /opt/visteon/backend/app /opt/visteon/NexCluster /opt/visteon/deployment/raspberry-pi
sudo cp -R "$staging/backend/app/." /opt/visteon/backend/app/
sudo install -m 644 "$staging/backend/requirements.txt" "$staging/backend/requirements-pi.txt" /opt/visteon/backend/
sudo cp -R "$staging/NexCluster/." /opt/visteon/NexCluster/
sudo install -m 755 "$staging/deployment/raspberry-pi/start-backend.sh" /opt/visteon/deployment/raspberry-pi/
sudo install -m 644 "$staging/deployment/raspberry-pi/hardware.toml.example" "$staging/deployment/raspberry-pi/visteon.env.example" /opt/visteon/deployment/raspberry-pi/
sudo rm -f -- /opt/visteon/deployment/raspberry-pi/start-bench.sh
sudo install -m 644 "$staging/deployment/raspberry-pi/visteon.service" /etc/systemd/system/visteon.service
sudo systemctl daemon-reload
mkdir -p "$HOME/visteon/NexCluster"
cp -R "$staging/NexCluster/." "$HOME/visteon/NexCluster/"
install -m 755 "$staging/deployment/raspberry-pi/start-hardware.sh" "$HOME/visteon/start-hardware.sh"
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
mkdir -p "$autostart"
printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Visteon Dashboard' \
    "Exec=/bin/sh \"$HOME/visteon/start-hardware.sh\" --autostart" \
    > "$autostart/visteon-dashboard.desktop"
sudo systemctl enable visteon.service
install -m 755 "$staging/deployment/raspberry-pi/connect-hotspot.sh" "$HOME/visteon/connect-hotspot.sh"
rm -f -- "$HOME/visteon/start-bench.sh"
echo "Pi code installed."
