# Raspberry Pi hardware deployment

## Transfer the update and switch Wi-Fi

Turn on the Galaxy A56 hotspot. From Windows PowerShell in the project root, upload the package while the Pi is still on its existing network.

```powershell
scp .\visteon-pi-update.tar.gz .\deployment\raspberry-pi\install-update.sh nexcluster@10.31.83.57:~/
ssh nexcluster@10.31.83.57
```

On the Pi, stop any manually started Uvicorn process in its original terminal and run:

```sh
if systemctl is-active --quiet visteon.service; then sudo systemctl stop visteon.service; fi
sh ~/install-update.sh ~/visteon-pi-update.tar.gz
nmcli device wifi list ifname wlan0
sh ~/visteon/connect-hotspot.sh
```

Enter the hotspot password when NetworkManager prompts. SSH can disconnect as the Pi switches Wi-Fi. Connect Windows to the same hotspot, then use the Pi hostname or its new hotspot IPv4 address.

```powershell
$pi = 'nexcluster.local'
ssh "nexcluster@$pi"
# For future updates, use the same host or substitute the new IPv4 address.
scp .\visteon-pi-update.tar.gz .\deployment\raspberry-pi\install-update.sh "nexcluster@${pi}:~/"
```

If the hostname does not resolve, read the Pi's address from the hotspot's connected-device details or run `hostname -I` on the Pi with a local or Ethernet connection. If hotspot client isolation prevents SSH, use Ethernet for maintenance.

## Configure hardware once

Keep existing populated files in `/etc/visteon`. On a Pi that only ran the bench, install the hardware dependencies and create the service account.

```sh
sudo apt install bluez python3-venv python3-pyqt5 python3-gpiozero python3-smbus i2c-tools
getent passwd visteon >/dev/null || sudo useradd --system --user-group --no-create-home visteon
sudo usermod -aG gpio,i2c visteon
sudo raspi-config nonint do_i2c 0
sudo install -d -m 755 /etc/visteon
```

Use a virtual environment created with `--system-site-packages` so the service can import the OS GPIO and SMBus packages. For a new install, create it and install the Python requirements:

```sh
sudo python3 -m venv --system-site-packages /opt/visteon/.venv
sudo /opt/visteon/.venv/bin/pip install -r /opt/visteon/backend/requirements-pi.txt
```

The installer puts the configuration templates under `/opt/visteon/deployment/raspberry-pi`. Copy a template only when its destination is missing. Fill in the actual ADS1115 channels, GPIO BCM pin numbers, polarities, and measured ADC calibration with `sudoedit /etc/visteon/hardware.toml`. The four-control template uses GPIO 27 for mode, 23 for trip, 24 for parking brake, and 17 for accelerator. All four inputs use pull-ups and close to ground. Set `mode_button_momentary` and `trip_button_momentary` to `true` for push buttons that toggle on press. Set the corresponding option to `false` for a latching switch. Leave gear inputs unset when there is no physical selector.

```sh
templates=/opt/visteon/deployment/raspberry-pi
sudo test -f /etc/visteon/hardware.toml || sudo install -m 640 -g visteon "$templates/hardware.toml.example" /etc/visteon/hardware.toml
sudo test -f /etc/visteon/visteon.env || sudo install -m 600 "$templates/visteon.env.example" /etc/visteon/visteon.env
```

In `/etc/visteon/visteon.env`, set `VISTEON_BLE_PEER_ADDRESS` to the paired Android phone's **Bluetooth identity address** shown by `bluetoothctl paired-devices` or `bluetoothctl devices Paired`. Use the production BLE build. If BlueZ rejects GATT or advertising registration, check D-Bus access for the `visteon` account before changing service permissions.

## Start and test

The installer enables `visteon.service` at boot and adds a desktop autostart entry for the user running the installer. The dashboard opens as soon as the desktop session starts and hardware telemetry is ready. To open it without signing in after each boot, enable **Desktop Auto Login** for that same user in Raspberry Pi OS.

The NexCluster adapter defaults to `ambient_inverted = true` for the divider that reads high voltage in darkness. The dashboard uses night mode when the light reading is unavailable. An explicit `ambient_inverted = false` in the live hardware TOML selects the other divider polarity.

While the Pi graphical desktop is logged in as the SSH user, run:

```sh
sh ~/visteon/start-hardware.sh
curl -fsS http://127.0.0.1:8000/api/v1/vehicle/state
```

The launcher starts the hardware service and waits for sensor updates before starting the kiosk. Exercise each wired switch and compare the display, backend readings, and phone Bluetooth updates. Phone route guidance still goes to the shared backend over BLE. The hotspot carries the SSH connection. The Pi speed and RPM readings are derived from hardware inputs under the existing protocol.

For the fuel potentiometer, measure the wiper voltage relative to ADC ground at both physical stops. Set `fuel_min` and `fuel_max` to the measured low and high voltages and verify `fuel_adc_channel` matches the wiper connection. A reading that stays near 100% across the full sweep indicates that the selected input is near the configured upper bound. Check for the wiper wired to another input, a connection to the supply rail, or a missing common ground. A three-sample median removes isolated spikes before the existing smoothing.

With the potentiometer held at mid-travel, press the momentary mode button and check `sudo journalctl -u visteon.service --since "2 minutes ago" --no-pager`. Mode changes log the raw fuel ADC voltage and the filtered percentage before publication. Compare consecutive presses. If raw voltage changes when the button is pressed, measure the wiper-to-ADC-ground voltage while pressing the button and check the ground and the selected analog input. If the ADC reading is unavailable, look for the sensor read failure in the same journal.

The dashboard and phone show the battery input on a 0–3.3 V scale: 0 V is 0%, 1.65 V is 50%, and 3.3 V is 100%. For the A1 input to map directly to this scale, use `battery_ratio = 1.0` and `battery_offset = 0.0`. The percentage describes the bench input level. A missing reading displays as unavailable. On service startup or when a reading becomes unavailable or recovers, the backend logs the raw battery ADC voltage and the reported voltage.

The phone receives Trip A/B distances and parking-brake status through an optional BLE characteristic. Update both the Pi service and Android app, then reconnect. The existing 16-byte telemetry frame stays compatible.

If startup fails, inspect both logs:

```sh
sudo journalctl -u visteon.service -n 40 --no-pager
journalctl --user -u nexcluster-dashboard.service -n 40 --no-pager
```

If the user journal has no entries, check the current dashboard unit with `systemctl --user status nexcluster-dashboard.service --no-pager` and look in the system journal with `sudo journalctl -b _SYSTEMD_USER_UNIT=nexcluster-dashboard.service -n 40 --no-pager`. An empty journal alone does not determine whether the dashboard is running.
