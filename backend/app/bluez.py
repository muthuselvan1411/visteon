"""BlueZ system-bus peripheral. Imported only in hardware mode."""
import asyncio
import os
import re
import time
from contextlib import suppress

from dbus_next import BusType, DBusError
from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.service import ServiceInterface, dbus_property, method

from .models import VehicleState
from .protocol import (
    ACK_UUID, NAVIGATION_UUID, SERVICE_UUID, TELEMETRY_UUID, TRIP_STATUS_UUID, VERSION_UUID,
    NavigationDecoder, encode_ack, encode_telemetry, encode_trip_status,
)

ROOT = "/org/visteon/cluster"
SERVICE = ROOT + "/service0"
ADVERTISEMENT = "/org/visteon/advertisement"
NAME = "Visteon"


class Service(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.GattService1")

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> 's':
        return SERVICE_UUID

    @dbus_property(access=PropertyAccess.READ)
    def Primary(self) -> 'b':
        return True


class Advertisement(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.LEAdvertisement1")

    @dbus_property(access=PropertyAccess.READ)
    def Type(self) -> 's':
        return "peripheral"

    @dbus_property(access=PropertyAccess.READ)
    def ServiceUUIDs(self) -> 'as':
        return [SERVICE_UUID]

    @dbus_property(access=PropertyAccess.READ)
    def LocalName(self) -> 's':
        return NAME

    @method()
    def Release(self):
        pass


class Characteristic(ServiceInterface):
    def __init__(self, uuid, flags, value=b""):
        super().__init__("org.bluez.GattCharacteristic1")
        self.uuid, self.flags, self.value = uuid, flags, value
        self.notifying = False

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> 's':
        return self.uuid

    @dbus_property(access=PropertyAccess.READ)
    def Service(self) -> 'o':
        return SERVICE

    @dbus_property(access=PropertyAccess.READ)
    def Flags(self) -> 'as':
        return self.flags

    @dbus_property(access=PropertyAccess.READ)
    def Value(self) -> 'ay':
        return self.value

    @dbus_property(access=PropertyAccess.READ)
    def Notifying(self) -> 'b':
        return self.notifying

    @method()
    def ReadValue(self, options: 'a{sv}') -> 'ay':
        if "read" not in self.flags:
            raise DBusError("org.bluez.Error.NotPermitted", "Characteristic is not readable")
        offset = options["offset"].value if "offset" in options else 0
        if offset > len(self.value):
            raise DBusError("org.bluez.Error.InvalidOffset", "Read past characteristic")
        return self.value[offset:]

    @method()
    def StartNotify(self):
        if "notify" not in self.flags:
            raise DBusError("org.bluez.Error.NotSupported", "Characteristic does not notify")
        self.notifying = True
        self.emit_properties_changed({"Notifying": True, "Value": self.value})

    @method()
    def StopNotify(self):
        self.notifying = False
        self.emit_properties_changed({"Notifying": False})

    def publish(self, value):
        self.value = value
        if self.notifying:
            self.emit_properties_changed({"Value": value})


class NavigationWrite(Characteristic):
    def __init__(self, peer, store, acknowledgement):
        super().__init__(NAVIGATION_UUID, ["write", "encrypt-write"])
        self.peer, self.store, self.acknowledgement = peer, store, acknowledgement
        self.decoder = NavigationDecoder()

    @method()
    async def WriteValue(self, value: 'ay', options: 'a{sv}'):
        device = options.get("device")
        if device is None or device.value != self.peer:
            raise DBusError("org.bluez.Error.NotAuthorized", "Central is not allowlisted")
        if "offset" in options and options["offset"].value:
            raise DBusError("org.bluez.Error.InvalidOffset", "Use application fragments")
        if options.get("prepare-authorize") and options["prepare-authorize"].value:
            raise DBusError("org.bluez.Error.NotSupported", "Use write requests")
        try:
            guidance = self.decoder.feed(bytes(value))
        except ValueError as error:
            if len(value) >= 3:
                self.acknowledgement.publish(encode_ack(int.from_bytes(value[1:3], "little"), 1))
            raise DBusError("org.bluez.Error.Failed", str(error)) from error
        if guidance is not None:
            await self.store.set_navigation(guidance)
            self.acknowledgement.publish(encode_ack(guidance.sequence))


async def peripheral(store, ready, *, allow_simulation=False):
    peer = os.getenv("VISTEON_BLE_PEER_ADDRESS", "").upper()
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", peer):
        raise RuntimeError("Set VISTEON_BLE_PEER_ADDRESS to the paired phone identity address")
    adapter = os.getenv("VISTEON_BLUEZ_ADAPTER", "hci0")
    if not re.fullmatch(r"hci[0-9]+", adapter):
        raise ValueError("VISTEON_BLUEZ_ADAPTER must be hci followed by digits")
    path = f"/org/bluez/{adapter}"
    peer_path = path + "/dev_" + peer.replace(":", "_")
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    registered = advertising = False
    try:
        proxy = bus.get_proxy_object("org.bluez", path, await bus.introspect("org.bluez", path))
        gatt = proxy.get_interface("org.bluez.GattManager1")
        advertiser = proxy.get_interface("org.bluez.LEAdvertisingManager1")
        peer_proxy = bus.get_proxy_object(
            "org.bluez", peer_path, await bus.introspect("org.bluez", peer_path)
        )
        device = peer_proxy.get_interface("org.bluez.Device1")
        if not await device.get_paired():
            raise RuntimeError("The configured BLE peer must already be paired")
        telemetry = Characteristic(TELEMETRY_UUID, ["read", "notify"], encode_telemetry(VehicleState(), 0))
        trips = Characteristic(TRIP_STATUS_UUID, ["read", "notify"], encode_trip_status(None))
        ack = Characteristic(ACK_UUID, ["read", "notify"])
        navigation = NavigationWrite(peer_path, store, ack)
        peer_connected = await device.get_connected()

        def peer_changed(interface, changed, invalidated):
            nonlocal peer_connected
            if interface != "org.bluez.Device1":
                return
            if "Connected" in changed:
                peer_connected = changed["Connected"].value
            elif "Connected" in invalidated:
                peer_connected = None
            if not peer_connected:
                navigation.decoder = NavigationDecoder()

        peer_proxy.get_interface("org.freedesktop.DBus.Properties").on_properties_changed(peer_changed)
        bus.export(SERVICE, Service())
        for index, characteristic in enumerate((
            telemetry, navigation, ack,
            Characteristic(VERSION_UUID, ["read"], b"\x01\x03"),
            trips,
        )):
            bus.export(f"{SERVICE}/char{index}", characteristic)
        bus.export(ADVERTISEMENT, Advertisement())
        await gatt.call_register_application(ROOT, {})
        registered = True
        await advertiser.call_register_advertisement(ADVERTISEMENT, {})
        advertising = True
        ready.set()
        previous = None
        last_sent = 0.0
        last_trip_sent = 0.0
        while True:
            if not bus.connected:
                raise RuntimeError("BlueZ D-Bus connection lost")
            await store.set_ble_connected(peer_connected)
            state = await store.snapshot()
            unavailable = (
                (state.telemetry_source == "simulated" and not allow_simulation)
                or state.sequence == 0 or time.time() - state.updated_at.timestamp() > 3
            )
            trip_packet = encode_trip_status(None if unavailable else state)
            if trip_packet != trips.value or (time.monotonic() - last_trip_sent >= 1):
                trips.publish(trip_packet)
                last_trip_sent = time.monotonic()
            if unavailable:
                state = VehicleState()
            now = time.monotonic()
            packet = encode_telemetry(state, int(now * 1000))
            if packet[:12] != previous or now - last_sent >= 1:
                telemetry.publish(packet)
                previous, last_sent = packet[:12], now
            await asyncio.sleep(0.1)
    finally:
        await store.set_ble_connected(None)
        if advertising:
            with suppress(DBusError, OSError, asyncio.TimeoutError):
                await asyncio.wait_for(advertiser.call_unregister_advertisement(ADVERTISEMENT), 2)
        if registered:
            with suppress(DBusError, OSError, asyncio.TimeoutError):
                await asyncio.wait_for(gatt.call_unregister_application(ROOT), 2)
        bus.disconnect()
