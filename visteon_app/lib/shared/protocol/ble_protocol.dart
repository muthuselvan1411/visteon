import 'dart:typed_data';

import '../models/vehicle_state.dart';

abstract final class BleProtocol {
  static const version = 1;
  static const serviceUuid = '7b110001-94b0-4c7d-aed1-2c616869636c';
  static const telemetryUuid = '7b110002-94b0-4c7d-aed1-2c616869636c';
  static const navigationWriteUuid = '7b110003-94b0-4c7d-aed1-2c616869636c';
  static const navigationAckUuid = '7b110004-94b0-4c7d-aed1-2c616869636c';
  static const protocolVersionUuid = '7b110005-94b0-4c7d-aed1-2c616869636c';
  static const tripStatusUuid = '7b110006-94b0-4c7d-aed1-2c616869636c';

  static TripStatus? decodeTripStatus(List<int> bytes) {
    if (bytes.length != 12 || bytes[0] != version) {
      throw const FormatException('Invalid trip status frame');
    }
    if (bytes[1] == 0) return null;
    if (bytes[1] > 2 || bytes[2] > 2 || bytes[3] > 1) {
      throw const FormatException('Invalid trip status values');
    }
    final data = ByteData.sublistView(Uint8List.fromList(bytes));
    return TripStatus(
      activeTrip: bytes[1] == 1 ? 'A' : 'B',
      parkingBrake: bytes[2] == 0 ? null : bytes[2] == 2,
      parkingWarning: bytes[3] == 1,
      tripAKm: data.getUint32(4, Endian.little) / 1000,
      tripBKm: data.getUint32(8, Endian.little) / 1000,
    );
  }

  static VehicleState decodeTelemetry(List<int> bytes, {DateTime? receivedAt}) {
    if (bytes.length != 16) {
      throw const FormatException('Invalid telemetry frame length');
    }
    final data = ByteData.sublistView(Uint8List.fromList(bytes));
    if (data.getUint8(0) != version) {
      throw const FormatException('Unsupported protocol version');
    }
    final flags = data.getUint8(3);
    double? scaled(int raw, double scale) => raw == 0xFFFF ? null : raw / scale;
    final fuel = scaled(data.getUint16(4, Endian.little), 100);
    final battery = scaled(data.getUint16(6, Endian.little), 1000);
    final speed = scaled(data.getUint16(8, Endian.little), 100);
    final light = data.getUint8(10);
    final theme = data.getUint8(11);
    if ((flags & 0xfc) != 0 ||
        (fuel ?? 0) > 100 ||
        (battery ?? 0) > 60 ||
        (speed ?? 0) > 300 ||
        light > 3 ||
        theme > 2) {
      throw const FormatException('Telemetry value outside protocol range');
    }
    return VehicleState(
      protocolVersion: data.getUint8(0),
      sequence: data.getUint16(1, Endian.little),
      receivedAt: receivedAt ?? DateTime.now(),
      fuelPercent: fuel,
      batteryVoltage: battery,
      simulatedSpeedKmh: speed,
      drivingMode: flags & 0x01 == 0 ? DrivingMode.eco : DrivingMode.sport,
      acceleratorPressed: speed == null ? null : flags & 0x02 != 0,
      lightCondition: LightCondition.values[light],
      clusterTheme: ClusterTheme.values[theme],
    );
  }
}
