"""NexCluster sensor bridge. Only instantiated in hardware mode."""
import asyncio
import logging
import os
import tomllib
from contextlib import ExitStack
from dataclasses import MISSING, fields
from pathlib import Path

from .hardware import Calibration, RawSample

LOGGER = logging.getLogger(__name__)
OPTIONAL_BUTTONS = ("parking_brake", "trip_button", "gear_p", "gear_r", "gear_n", "gear_d")


class NexClusterAdapter:
    def __init__(self, config, adc_factory, button_factory):
        config = {"ambient_inverted": True, **config}
        self.calibration = Calibration(**{
            field.name: config[field.name]
            for field in fields(Calibration)
            if field.default is MISSING or field.name in config
        })
        self.channels = tuple(config[key] for key in (
            "fuel_adc_channel", "battery_adc_channel", "ldr_adc_channel"
        ))
        if any(type(channel) is not int or not 0 <= channel <= 3 for channel in self.channels):
            raise ValueError("ADS1115 channels must be integers from 0 to 3")
        self._resources = ExitStack()
        self._lock = asyncio.Lock()
        try:
            self.adc = adc_factory(config["adc_bus"], config["adc_address"])
            self._resources.callback(self.adc.close)
            self.buttons = [
                self._make_button(config, button_factory, name, required=True)
                for name in ("accelerator", "mode_button")
            ]
            self.optional_buttons = {
                name: self._make_button(config, button_factory, name, required=False)
                for name in OPTIONAL_BUTTONS
            }
        except BaseException:
            self._resources.close()
            raise

    def _make_button(self, config, button_factory, name, *, required: bool):
        pin_key = f"{name}_bcm_gpio"
        if pin_key not in config or config[pin_key] is None:
            if required:
                raise KeyError(pin_key)
            return None
        active_high = config.get(f"{name}_active_high", False)
        if type(active_high) is not bool:
            raise ValueError(f"{name}_active_high must be a boolean")
        button = button_factory(config[pin_key], pull_up=not active_high)
        self._resources.callback(button.close)
        return button

    def _read(self, getter, source):
        try:
            return getter()
        except OSError:
            LOGGER.warning("NexCluster sensor read failed: %s", source, exc_info=True)
            return None

    def _sample_sync(self):
        volts = [
            self._read(lambda ch=channel: self.adc.read_voltage(ch), f"{name} ADC AIN{channel}")
            for name, channel in zip(("fuel", "battery", "ambient"), self.channels)
        ]
        buttons = [
            self._read(lambda b=button: b.is_pressed, name)
            for name, button in zip(("accelerator", "mode"), self.buttons)
        ]
        optional = {
            name: (None if button is None else self._read(lambda b=button: b.is_pressed, name))
            for name, button in self.optional_buttons.items()
        }
        return RawSample(*volts, *buttons, **optional)

    async def sample(self):
        async with self._lock:
            operation = asyncio.create_task(asyncio.to_thread(self._sample_sync))
            try:
                return await asyncio.shield(operation)
            except asyncio.CancelledError:
                await operation
                raise

    async def close(self):
        async with self._lock:
            await asyncio.to_thread(self._resources.close)


def create_adapter():
    from hal.ads1115 import SMBusADS1115
    from gpiozero import Button

    path = Path(os.environ["VISTEON_HARDWARE_CONFIG"])
    with path.open("rb") as source:
        config = tomllib.load(source)
    if config.get("adc_model") != "ADS1115" or config.get("adc_interface") != "I2C":
        raise ValueError("NexCluster adapter requires adc_model=ADS1115 and adc_interface=I2C")
    return NexClusterAdapter(config, SMBusADS1115, Button)
