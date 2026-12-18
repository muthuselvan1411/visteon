import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/vehicle_state.dart';
import 'transport_mode.dart';

final directBackendProvider = Provider((ref) {
  final backend = DirectBackend();
  ref.onDispose(backend.close);
  return backend;
});

final backendStateProvider = StreamProvider.autoDispose<Map<String, dynamic>?>((
  ref,
) async* {
  final backend = ref.watch(directBackendProvider);
  if (!backend.enabled) return;
  while (true) {
    try {
      yield await backend.request('/api/v1/vehicle/state');
    } catch (_) {
      yield null;
    }
    await Future<void>.delayed(const Duration(seconds: 1));
  }
});

class DirectBackend {
  static const base = String.fromEnvironment(
    'CLUSTER_BACKEND_URL',
    defaultValue: 'http://localhost:8000',
  );
  final _client = HttpClient()..connectionTimeout = const Duration(seconds: 2);
  bool get enabled =>
      TransportMode.selected == TransportMode.http && base.isNotEmpty;

  Future<Map<String, dynamic>> request(
    String path, {
    Map<String, Object?>? body,
  }) async {
    final uri = Uri.parse(base).resolve(path);
    final request =
        await (body == null ? _client.getUrl(uri) : _client.postUrl(uri))
            .timeout(const Duration(seconds: 3));
    if (body != null) {
      request.headers.contentType = ContentType.json;
      request.write(jsonEncode(body));
    }
    final response = await request.close().timeout(const Duration(seconds: 3));
    final data = await response
        .transform(utf8.decoder)
        .join()
        .timeout(const Duration(seconds: 3));
    if (response.statusCode != 200) {
      throw HttpException('Cluster backend returned ${response.statusCode}');
    }
    return jsonDecode(data) as Map<String, dynamic>;
  }

  void close() => _client.close(force: true);
}

VehicleState backendTelemetry(Map<String, dynamic> payload) {
  final sequence = payload['sequence'];
  final timestamp = payload['updated_at'];
  final receivedAt = timestamp is String ? DateTime.tryParse(timestamp) : null;
  if (sequence is! int ||
      receivedAt == null ||
      payload['protocol_version'] != 1) {
    return VehicleState.unavailable;
  }
  double? reading(String key, double maximum) {
    final value = payload[key];
    return value is num && value >= 0 && value <= maximum
        ? value.toDouble()
        : null;
  }

  final fuel = reading('fuel_percent', 100);
  final battery = reading('battery_voltage', 60);
  if (sequence == 0 && fuel == null && battery == null) {
    return VehicleState.unavailable;
  }
  return VehicleState(
    protocolVersion: 1,
    sequence: sequence,
    receivedAt: receivedAt,
    fuelPercent: fuel,
    batteryVoltage: battery,
    tripStatus: TripStatus(
      tripAKm: reading('trip_a_km', double.maxFinite),
      tripBKm: reading('trip_b_km', double.maxFinite),
      activeTrip: switch (payload['active_trip']) {
        'A' => 'A',
        'B' => 'B',
        _ => null,
      },
      parkingBrake: switch (payload['parking_brake']) {
        final bool engaged => engaged,
        _ => null,
      },
      parkingWarning: payload['parking_warning'] == true,
    ),
    simulatedSpeedKmh: reading('simulated_speed_kmh', 300),
    drivingMode: switch (payload['driving_mode']) {
      'eco' => DrivingMode.eco,
      'sport' => DrivingMode.sport,
      _ => null,
    },
    acceleratorPressed: payload['accelerator_pressed'] is bool
        ? payload['accelerator_pressed'] as bool
        : null,
    lightCondition:
        LightCondition.values.asNameMap()[payload['ambient_light_condition']] ??
        LightCondition.unavailable,
    clusterTheme:
        ClusterTheme.values.asNameMap()[payload['display_theme']] ??
        ClusterTheme.unavailable,
  );
}
