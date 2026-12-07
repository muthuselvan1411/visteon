"""Raw ADS1115 reader shared by standalone and Visteon modes."""
import time


class SMBusADS1115:
    """Lightweight pure-Python ADS1115 driver over standard Linux smbus/smbus2."""

    def __init__(self, bus_num: int, address: int):
        try:
            import smbus2 as smbus
        except ImportError:
            import smbus
        self.bus = smbus.SMBus(bus_num)
        self.address = address

    def read_voltage(self, channel: int) -> float:
        # Single-shot, +/-4.096V PGA (001), 128 SPS, comparator disabled
        config = 0x8000 | ((0x04 + channel) << 12) | 0x0200 | 0x0100 | 0x0080 | 0x0003
        self.bus.write_i2c_block_data(self.address, 0x01, [(config >> 8) & 0xFF, config & 0xFF])
        deadline = time.monotonic() + 0.05
        while time.monotonic() < deadline:
            time.sleep(0.002)
            status = self.bus.read_i2c_block_data(self.address, 0x01, 2)
            if status[0] & 0x80:
                break
        else:
            raise TimeoutError(f"ADS1115 channel {channel} conversion did not complete")
        data = self.bus.read_i2c_block_data(self.address, 0x00, 2)
        raw = (data[0] << 8) | data[1]
        if raw > 0x7FFF:
            raw -= 0x10000
        return raw * (4.096 / 32768.0)

    def close(self):
        self.bus.close()
