import 'package:flutter_test/flutter_test.dart';
import 'package:visteon_app/shared/models/vehicle_state.dart';
import 'package:visteon_app/shared/protocol/ble_protocol.dart';

void main() {
  test('decodes trip meters and parking brake from the optional channel', () {
    final status = BleProtocol.decodeTripStatus([
      1,
      2,
      2,
      1,
      220,
      5,
      0,
      0,
      250,
      0,
      0,
      0,
    ]);
    expect(status?.activeTrip, 'B');
    expect(status?.tripAKm, 1.5);
    expect(status?.tripBKm, 0.25);
    expect(status?.parkingBrake, true);
    expect(status?.parkingWarning, true);
    expect(BleProtocol.decodeTripStatus([1, ...List.filled(11, 0)]), isNull);
  });
  test('decodes the shared telemetry test vector', () {
    final state = BleProtocol.decodeTelemetry([
      1,
      42,
      0,
      2,
      232,
      28,
      56,
      49,
      44,
      26,
      0,
      1,
      0,
      0,
      0,
      0,
    ]);
    expect(state.sequence, 42);
    expect(state.fuelPercent, 74);
    expect(state.batteryVoltage, 12.6);
    expect(state.simulatedSpeedKmh, 67);
    expect(state.drivingMode, DrivingMode.eco);
    expect(state.acceleratorPressed, isTrue);
    expect(state.clusterTheme, ClusterTheme.night);
  });

  test('rejects malformed frames', () {
    expect(() => BleProtocol.decodeTelemetry([1, 2]), throwsFormatException);
  });
}
