import struct
import time
from .models import NavigationState, VehicleState

PROTOCOL_VERSION = 1
SERVICE_UUID = "7b110001-94b0-4c7d-aed1-2c616869636c"
TELEMETRY_UUID = "7b110002-94b0-4c7d-aed1-2c616869636c"
NAVIGATION_UUID = "7b110003-94b0-4c7d-aed1-2c616869636c"
ACK_UUID = "7b110004-94b0-4c7d-aed1-2c616869636c"
VERSION_UUID = "7b110005-94b0-4c7d-aed1-2c616869636c"
TRIP_STATUS_UUID = "7b110006-94b0-4c7d-aed1-2c616869636c"


class NavigationDecoder:
    """One bounded in-flight command for the authorized central."""

    def __init__(self):
        self.frame = None

    def feed(self, packet: bytes, now: float | None = None) -> NavigationState | None:
        now = time.monotonic() if now is None else now
        if not 6 <= len(packet) <= 20:
            raise ValueError("Invalid fragment length")
        version, sequence, index, count = struct.unpack_from("<BHBB", packet)
        if version != 1 or not 0 <= index < count <= 80 or (index < count - 1 and len(packet) != 20):
            raise ValueError("Invalid fragment header")
        if index == 0:
            self.frame = (sequence, count, now + 5, [])
        if self.frame is None:
            raise ValueError("Missing first fragment")
        expected, total, expires, parts = self.frame
        if sequence != expected or count != total or index != len(parts) or now >= expires:
            self.frame = None
            raise ValueError("Fragment out of order or expired")
        parts.append(packet[5:])
        if len(parts) < total:
            return None
        self.frame = None
        guidance = NavigationState.model_validate_json(b"".join(parts), strict=True)
        if guidance.sequence != sequence:
            raise ValueError("Navigation sequence mismatch")
        return guidance


def encode_ack(sequence: int, result: int = 0) -> bytes:
    return struct.pack("<BHB", PROTOCOL_VERSION, sequence, result)


def _scaled(value: float | None, scale: int) -> int:
    return 0xFFFF if value is None else max(0, min(0xFFFE, round(value * scale)))


def encode_telemetry(state: VehicleState, monotonic_ms: int) -> bytes:
    flags = (1 if state.driving_mode.value == "sport" else 0) | (2 if state.accelerator_pressed else 0)
    light = {"bright": 0, "moderate": 1, "dark": 2}.get(state.ambient_light_condition, 3)
    theme = {"day": 0, "night": 1}.get(state.display_theme, 2)
    return struct.pack("<BH B HHHBBI", PROTOCOL_VERSION, state.sequence & 0xFFFF, flags, _scaled(state.fuel_percent, 100), _scaled(state.battery_voltage, 1000), _scaled(state.simulated_speed_kmh, 100), light, theme, monotonic_ms & 0xFFFFFFFF)


def encode_trip_status(state: VehicleState | None) -> bytes:
    if state is None:
        return struct.pack("<BBBBII", 1, 0, 0, 0, 0, 0)
    brake = 0 if state.parking_brake is None else (2 if state.parking_brake else 1)
    return struct.pack(
        "<BBBBII", 1, 1 if state.active_trip == "A" else 2, brake, int(state.parking_warning),
        min(0xFFFFFFFF, max(0, round(state.trip_a_km * 1000))),
        min(0xFFFFFFFF, max(0, round(state.trip_b_km * 1000))),
    )
