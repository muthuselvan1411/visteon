enum DrivingMode { eco, sport }

enum LightCondition { bright, moderate, dark, unavailable }

enum ClusterTheme { day, night, unavailable }

enum DataFreshness { live, stale, unavailable }

class VehicleState {
  const VehicleState({
    required this.protocolVersion,
    required this.sequence,
    required this.receivedAt,
    this.fuelPercent,
    this.batteryVoltage,
    this.simulatedSpeedKmh,
    this.drivingMode,
    this.acceleratorPressed,
    this.lightCondition = LightCondition.unavailable,
    this.clusterTheme = ClusterTheme.unavailable,
  });
  final int protocolVersion;
  final int sequence;
  final DateTime receivedAt;
  final double? fuelPercent;
  final double? batteryVoltage;
  final double? simulatedSpeedKmh;
  final DrivingMode? drivingMode;
  final bool? acceleratorPressed;
  final LightCondition lightCondition;
  final ClusterTheme clusterTheme;

  // Approximate charge for a 12 V lead-acid battery at rest.
  int? get estimatedBatteryPercent {
    final volts = batteryVoltage;
    if (volts == null || !volts.isFinite || volts < 10 || volts > 13) {
      return null;
    }
    return ((volts - 11.8) / (12.7 - 11.8) * 100).clamp(0, 100).round();
  }

  DataFreshness freshness(DateTime now) => sequence < 0
      ? DataFreshness.unavailable
      : (now.difference(receivedAt) > const Duration(seconds: 3)
            ? DataFreshness.stale
            : DataFreshness.live);
  static VehicleState get unavailable => VehicleState(
    protocolVersion: 1,
    sequence: -1,
    receivedAt: DateTime.fromMillisecondsSinceEpoch(0),
  );
}
