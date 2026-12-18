import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../shared/models/vehicle_state.dart';
import '../../../shared/protocol/ble_protocol.dart';

class BleRepository {
  BluetoothDevice? _device;
  BluetoothCharacteristic? _telemetry;
  BluetoothCharacteristic? navigation;
  BluetoothCharacteristic? navigationAck;
  bool supportsRoutePreview = false;
  bool supportsRouteProgress = false;

  Future<bool> requestPermissions() async {
    final sdk = Platform.isAndroid
        ? await const MethodChannel('visteon/android').invokeMethod<int>('sdk')
        : null;
    if (sdk != null && sdk < 31) {
      return (await Permission.locationWhenInUse.request()).isGranted;
    }
    final result = await [
      Permission.bluetoothScan,
      Permission.bluetoothConnect,
    ].request();
    return result.values.every((status) => status.isGranted);
  }

  Stream<List<ScanResult>> scan() async* {
    await FlutterBluePlus.stopScan();
    await FlutterBluePlus.startScan(
      withServices: [Guid(BleProtocol.serviceUuid)],
      timeout: const Duration(seconds: 12),
    );
    yield* FlutterBluePlus.scanResults.map(
      (results) => results
          .where(
            (r) => r.advertisementData.serviceUuids.contains(
              Guid(BleProtocol.serviceUuid),
            ),
          )
          .toList(growable: false),
    );
  }

  Future<Stream<VehicleState>> connect(BluetoothDevice device) async {
    await disconnect();
    _device = device;
    await device.connect(
      timeout: const Duration(seconds: 15),
      autoConnect: false,
    );
    final services = await device.discoverServices();
    final service = services
        .where((s) => s.uuid == Guid(BleProtocol.serviceUuid))
        .firstOrNull;
    if (service == null) {
      throw StateError(
        'This device does not provide the Visteon cluster service.',
      );
    }
    _telemetry = service.characteristics
        .where((c) => c.uuid == Guid(BleProtocol.telemetryUuid))
        .firstOrNull;
    if (_telemetry == null) {
      throw StateError('The telemetry channel is unavailable.');
    }
    navigation = service.characteristics
        .where(
          (c) =>
              c.uuid == Guid(BleProtocol.navigationWriteUuid) &&
              c.properties.write,
        )
        .firstOrNull;
    navigationAck = service.characteristics
        .where(
          (c) =>
              c.uuid == Guid(BleProtocol.navigationAckUuid) &&
              (c.properties.notify || c.properties.indicate),
        )
        .firstOrNull;
    if (navigationAck != null) await navigationAck!.setNotifyValue(true);
    final version = service.characteristics
        .where(
          (c) =>
              c.uuid == Guid(BleProtocol.protocolVersionUuid) &&
              c.properties.read,
        )
        .firstOrNull;
    if (version != null) {
      try {
        final value = await version.read(timeout: 3);
        supportsRoutePreview =
            value.length >= 2 && value[0] == 1 && (value[1] & 1) != 0;
        supportsRouteProgress =
            value.length >= 2 && value[0] == 1 && (value[1] & 2) != 0;
      } catch (_) {
        // Legacy peers can still receive normal turn instructions.
      }
    }
    final telemetry = _telemetry!;
    await telemetry.setNotifyValue(true);
    final frames = telemetry.lastValueStream
        .where((value) => value.isNotEmpty)
        .map(BleProtocol.decodeTelemetry);
    final trips = service.characteristics
        .where(
          (c) =>
              c.uuid == Guid(BleProtocol.tripStatusUuid) &&
              (c.properties.notify || c.properties.indicate),
        )
        .firstOrNull;
    if (trips == null) return frames;
    try {
      await trips.setNotifyValue(true);
    } catch (_) {
      return frames;
    }
    return Stream.multi((output) {
      VehicleState? latest;
      TripStatus? details;
      DateTime? detailsAt;

      void publish() {
        final state = latest;
        if (state == null) return;
        final age = detailsAt == null
            ? null
            : DateTime.now().difference(detailsAt!);
        output.add(
          state.withTripStatus(
            age != null && age <= const Duration(seconds: 3) ? details : null,
          ),
        );
      }

      final telemetrySubscription = frames.listen(
        (state) {
          latest = state;
          publish();
        },
        onError: output.addError,
        onDone: output.close,
      );
      final tripSubscription = trips.lastValueStream
          .where((value) => value.isNotEmpty)
          .map(BleProtocol.decodeTripStatus)
          .listen(
            (status) {
              details = status;
              detailsAt = DateTime.now();
              publish();
            },
            onError: (Object _) {
              details = null;
              publish();
            },
          );
      output.onCancel = () async {
        await Future.wait([
          telemetrySubscription.cancel(),
          tripSubscription.cancel(),
        ]);
      };
    });
  }

  Future<void> disconnect() async {
    final device = _device;
    _device = null;
    _telemetry = null;
    navigation = null;
    navigationAck = null;
    supportsRoutePreview = false;
    supportsRouteProgress = false;
    if (device != null) await device.disconnect();
  }

  void dispose() => unawaited(disconnect());
}
