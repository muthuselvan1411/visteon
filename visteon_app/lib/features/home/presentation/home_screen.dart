import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/widgets/app_shell.dart';
import '../../../core/theme/theme_preference.dart';
import '../../../shared/models/vehicle_state.dart';
import '../../../shared/services/cluster_telemetry.dart';
import '../../bluetooth/presentation/bluetooth_controller.dart';
import 'fuel_gauge.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final telemetry = ref.watch(clusterTelemetryProvider);
    final direct = telemetry.direct;
    final now = telemetry.connected
        ? ref.watch(telemetryClockProvider).valueOrNull ?? DateTime.now()
        : DateTime.now();
    final simulated = telemetry.simulated;
    final current = telemetry.vehicle;
    final live = current.freshness(now) == DataFreshness.live
        ? current
        : VehicleState.unavailable;
    final trips = live.tripStatus;
    String? tripKm(double? km) =>
        km == null ? null : '${km.toStringAsFixed(1)} km';
    return AppShell(
      index: 0,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
        children: [
          Row(
            children: [
              Image.asset(
                'assets/visteon-wordmark.png',
                width: 116,
                semanticLabel: 'Visteon',
              ),
              const Spacer(),
              Flexible(
                child: ActionChip(
                  avatar: Icon(
                    direct
                        ? Icons.lan_outlined
                        : telemetry.connected
                        ? Icons.bluetooth_connected
                        : Icons.bluetooth_disabled,
                    size: 18,
                  ),
                  label: Text(
                    direct
                        ? 'Backend connected'
                        : telemetry.connected
                        ? 'Connected'
                        : 'Not connected',
                  ),
                  onPressed: () => context.push('/connection'),
                ),
              ),
              const ThemeMenu(),
            ],
          ),
          const SizedBox(height: 28),
          Text(
            'Vehicle overview',
            style: Theme.of(
              context,
            ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Row(
                children: [
                  FuelGauge(value: live.fuelPercent),
                  const SizedBox(width: 20),
                  Expanded(
                    child: Column(
                      children: [
                        _Reading(
                          label: 'Battery',
                          value: switch (live.batteryPercent) {
                            final int charge => '$charge%',
                            null => 'Unavailable',
                          },
                        ),
                        const Divider(height: 28),
                        _Reading(
                          label: 'Speed',
                          detail: simulated && live.sequence >= 0
                              ? 'Simulated (test)'
                              : null,
                          value: live.simulatedSpeedKmh == null
                              ? '—'
                              : '${live.simulatedSpeedKmh!.round()} km/h',
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 28),
          Text(
            'Cluster status',
            style: Theme.of(
              context,
            ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          _StatusRow(
            Icons.directions_car_outlined,
            'Driving mode',
            live.drivingMode?.name,
          ),
          _StatusRow(
            Icons.speed_outlined,
            'Accelerator',
            live.acceleratorPressed == null
                ? null
                : (live.acceleratorPressed! ? 'Pressed' : 'Released'),
          ),
          _StatusRow(
            Icons.wb_sunny_outlined,
            'Ambient light',
            live.lightCondition == LightCondition.unavailable
                ? null
                : live.lightCondition.name,
          ),
          _StatusRow(
            Icons.contrast,
            'Cluster theme',
            live.clusterTheme == ClusterTheme.unavailable
                ? null
                : live.clusterTheme.name,
          ),
          _StatusRow(
            Icons.local_parking_outlined,
            'Parking brake',
            trips?.parkingWarning == true
                ? 'Release brake'
                : switch (trips?.parkingBrake) {
                    true => 'Engaged',
                    false => 'Released',
                    null => null,
                  },
          ),
          _StatusRow(
            Icons.route_outlined,
            trips?.activeTrip == 'A' ? 'Trip A (active)' : 'Trip A',
            tripKm(trips?.tripAKm),
          ),
          _StatusRow(
            Icons.route_outlined,
            trips?.activeTrip == 'B' ? 'Trip B (active)' : 'Trip B',
            tripKm(trips?.tripBKm),
          ),
          const SizedBox(height: 24),
          ListTile(
            leading: Icon(
              direct ? Icons.lan_outlined : Icons.bluetooth,
              color: Theme.of(context).colorScheme.secondary,
            ),
            title: const Text('Visteon Cluster'),
            subtitle: Text(
              telemetry.connected ? 'Manage connection' : 'Connect device',
            ),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.push('/connection'),
          ),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: () => context.go('/navigation'),
            icon: const Icon(Icons.navigation_outlined),
            label: const Text('Start navigation'),
            style: OutlinedButton.styleFrom(
              minimumSize: const Size.fromHeight(52),
            ),
          ),
        ],
      ),
    );
  }
}

class _Reading extends StatelessWidget {
  const _Reading({required this.label, required this.value, this.detail});
  final String label;
  final String value;
  final String? detail;
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        label,
        style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant),
      ),
      const SizedBox(height: 4),
      FittedBox(
        child: Text(
          value,
          style: const TextStyle(
            fontSize: 24,
            fontWeight: FontWeight.w700,
            fontFeatures: [FontFeature.tabularFigures()],
          ),
        ),
      ),
      if (detail case final String text)
        Text(text, style: Theme.of(context).textTheme.bodySmall),
    ],
  );
}

class _StatusRow extends StatelessWidget {
  const _StatusRow(this.icon, this.label, this.value);
  final IconData icon;
  final String label;
  final String? value;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(vertical: 15),
    decoration: BoxDecoration(
      border: Border(bottom: BorderSide(color: Theme.of(context).dividerColor)),
    ),
    child: Row(
      children: [
        Icon(icon, size: 19, color: Theme.of(context).colorScheme.secondary),
        const SizedBox(width: 12),
        Expanded(child: Text(label)),
        Text(
          value == null
              ? '—'
              : '${value![0].toUpperCase()}${value!.substring(1)}',
          style: TextStyle(
            fontWeight: FontWeight.w600,
            color: value == null
                ? Theme.of(context).colorScheme.onSurfaceVariant
                : null,
          ),
        ),
      ],
    ),
  );
}
