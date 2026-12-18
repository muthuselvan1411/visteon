enum DrivingMode { eco, sport }

enum LightCondition { bright, moderate, dark, unavailable }

enum ClusterTheme { day, night, unavailable }

enum DataFreshness { live, stale, unavailable }

class TripStatus {
  const TripStatus({
    this.tripAKm,
    this.tripBKm,
    this.activeTrip,
    this.parkingBrake,
    this.parkingWarning = false,
  });
  final double? tripAKm;
  final double? tripBKm;
  final String? activeTrip;
  final bool? parkingBrake;
  final bool parkingWarning;
}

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
    this.tripStatus,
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
  final TripStatus? tripStatus;

  int? get batteryPercent {
    final volts = batteryVoltage;
    if (volts == null || !volts.isFinite) {
      return null;
    }
    return (volts / 3.3 * 100).clamp(0, 100).round();
  }

  VehicleState withTripStatus(TripStatus? details) => VehicleState(
    protocolVersion: protocolVersion,
    sequence: sequence,
    receivedAt: receivedAt,
    fuelPercent: fuelPercent,
    batteryVoltage: batteryVoltage,
    simulatedSpeedKmh: simulatedSpeedKmh,
    drivingMode: drivingMode,
    acceleratorPressed: acceleratorPressed,
    lightCondition: lightCondition,
    clusterTheme: clusterTheme,
    tripStatus: details,
  );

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
