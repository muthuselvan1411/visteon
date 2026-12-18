import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:visteon_app/app.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:visteon_app/shared/services/direct_backend.dart';

Widget testApp() => ProviderScope(
  overrides: [backendStateProvider.overrideWith((_) => const Stream.empty())],
  child: const VisteonApp(),
);

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('Home renders labeled simulation from the HTTP snapshot', (
    tester,
  ) async {
    appRouter.go('/');
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          backendStateProvider.overrideWith(
            (_) => Stream.value({
              'protocol_version': 1,
              'sequence': 4,
              'updated_at': DateTime.now().toUtc().toIso8601String(),
              'fuel_percent': 74,
              'battery_voltage': 1.65,
              'simulated_speed_kmh': 48,
              'telemetry_source': 'simulated',
            }),
          ),
        ],
        child: const VisteonApp(),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Backend connected'), findsOneWidget);
    expect(find.text('74%'), findsOneWidget);
    expect(find.text('50%'), findsOneWidget);
    expect(find.text('48 km/h'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Simulated (test)'), 250);
    expect(find.text('Simulated (test)'), findsOneWidget);
  });

  testWidgets('appearance menu overrides the device and saves the mode', (
    tester,
  ) async {
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('App appearance'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Dark mode'));
    await tester.pumpAndSettle();
    expect(
      Theme.of(tester.element(find.text('Vehicle overview'))).brightness,
      Brightness.dark,
    );
    expect(
      (await SharedPreferences.getInstance()).getString('app_theme'),
      'dark',
    );
  });
  testWidgets('navigation entry works without a cluster', (tester) async {
    appRouter.go('/');
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Navigation'));
    await tester.pumpAndSettle();
    expect(find.text('Cluster disconnected'), findsOneWidget);
    expect(find.byTooltip('Show current location'), findsOneWidget);
    appRouter.go('/');
    await tester.pumpAndSettle();
  });

  testWidgets('dark mode uses the black brand surface', (tester) async {
    tester.binding.platformDispatcher.platformBrightnessTestValue =
        Brightness.dark;
    addTearDown(
      tester.binding.platformDispatcher.clearPlatformBrightnessTestValue,
    );
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    final context = tester.element(find.text('Vehicle overview'));
    expect(Theme.of(context).scaffoldBackgroundColor, Colors.black);
  });

  testWidgets('disconnected home does not invent telemetry', (tester) async {
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    expect(find.text('Vehicle overview'), findsOneWidget);
    expect(find.text('Not connected'), findsOneWidget);
    expect(find.text('74%'), findsNothing);
    await tester.scrollUntilVisible(find.text('Connect device'), 300);
    expect(find.text('Connect device'), findsOneWidget);
  });
}
