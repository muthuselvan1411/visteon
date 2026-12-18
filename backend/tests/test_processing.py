from app.hardware import Calibration, Processor, RawSample
from app.models import DrivingMode


def test_processing_calibration_hysteresis_and_missing_values():
    fixture = Calibration(
        fuel_min=0, fuel_max=1023, battery_ratio=4, battery_offset=0,
        ambient_min=0, ambient_max=100, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0.05, smoothing=1,
    )
    processor = Processor(fixture)
    first = processor.update(RawSample(0, 3, 70, False, False), 0)
    assert first.fuel_percent == 0
    assert first.battery_voltage == 12
    assert first.display_theme == "day"
    processor.update(RawSample(512, 3, 40, True, False), 0.1)
    middle = processor.update(RawSample(512, 3, 40, True, True), 0.2)
    assert middle.display_theme == "day"
    assert middle.accelerator_pressed
    assert middle.simulated_speed_kmh > 0
    last = processor.update(RawSample(None, float("nan"), 10, None, True), 0.3)
    assert last.display_theme == "night"
    assert last.driving_mode == DrivingMode.SPORT
    assert last.fuel_percent is None and last.battery_voltage is None
    assert last.simulated_speed_kmh is None


def test_inverted_ldr_selects_night_in_darkness_and_when_missing():
    processor = Processor(Calibration(
        fuel_min=0, fuel_max=3.3, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=3.3, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0.05, smoothing=1,
        ambient_inverted=True,
    ))

    def read(volts, now):
        return processor.update(RawSample(None, None, volts, False, False), now)

    assert (read(3.2, 0.0).display_theme, read(3.2, 0.1).ambient_light_condition) == ("night", "dark")
    assert read(0.2, 0.2).display_theme == "day"
    assert read(1.7, 0.3).display_theme == "day"
    missing = read(None, 0.4)
    assert (missing.display_theme, missing.ambient_light_condition) == ("night", "unavailable")


def test_processing_parking_brake_gear_selector_and_trip_button():
    fixture = Calibration(
        fuel_min=0, fuel_max=100, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=100, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0.05, smoothing=1,
    )
    processor = Processor(fixture)
    # Engage parking brake in P, then try pressing accelerator -> speed stays 0 with warning
    processor.update(RawSample(50, 12, 80, True, False, parking_brake=True, trip_button=False, gear_p=True, gear_r=False, gear_n=False, gear_d=False), 0.0)
    guarded = processor.update(RawSample(50, 12, 80, True, False, parking_brake=True, trip_button=False, gear_p=True, gear_r=False, gear_n=False, gear_d=False), 0.2)
    assert guarded.parking_brake is True
    assert guarded.parking_warning is True
    assert guarded.gear == "P"
    assert guarded.simulated_speed_kmh == 0

    # Release parking brake and shift to D -> accelerates into D1
    processor.update(RawSample(50, 12, 80, True, False, parking_brake=False, trip_button=True, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 0.3)
    driving = processor.update(RawSample(50, 12, 80, True, False, parking_brake=False, trip_button=True, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 0.4)
    assert driving.parking_brake is False
    assert driving.parking_warning is False
    assert driving.gear == "D1"
    assert driving.simulated_speed_kmh > 0

    # Flipping trip_button toggle triggers "next" on state change, and holding True does not auto-reset
    processor.update(RawSample(50, 12, 80, False, False, parking_brake=False, trip_button=False, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 0.5)
    processor.update(RawSample(50, 12, 80, False, False, parking_brake=False, trip_button=False, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 0.6)
    assert processor.pending_trip_action == "next"

    # Mode toggle switch: True -> SPORT, False -> ECO
    processor.update(RawSample(50, 12, 80, False, True, parking_brake=False, trip_button=False, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 1.0)
    sport = processor.update(RawSample(50, 12, 80, False, True, parking_brake=False, trip_button=False, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 1.1)
    assert sport.driving_mode == DrivingMode.SPORT
    assert processor.pending_trip_action is None

    processor.update(RawSample(50, 12, 80, False, False, parking_brake=False, trip_button=True, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 2.7)
    eco = processor.update(RawSample(50, 12, 80, False, False, parking_brake=False, trip_button=True, gear_p=False, gear_r=False, gear_n=False, gear_d=True), 2.8)
    assert eco.driving_mode == DrivingMode.ECO
    assert processor.pending_trip_action == "next"


def test_ambiguous_gear_inputs_do_not_request_acceleration():
    processor = Processor(Calibration(
        fuel_min=0, fuel_max=100, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=100, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0, smoothing=1,
    ))
    drive = RawSample(50, 12, 80, True, False, gear_p=False, gear_d=True)
    processor.update(drive, 0.0)
    moving = processor.update(drive, 0.1)
    assert moving.simulated_speed_kmh > 0

    conflicting = RawSample(50, 12, 80, True, False, gear_p=True, gear_d=True)
    guarded = processor.update(conflicting, 0.2)
    assert guarded.gear == moving.gear
    assert guarded.simulated_speed_kmh < moving.simulated_speed_kmh


def test_fuel_filters_single_sample_spikes_and_clears_on_sensor_loss():
    processor = Processor(Calibration(
        fuel_min=0, fuel_max=3.3, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=3.3, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0, smoothing=1,
    ))

    def read(volts, now):
        return processor.update(RawSample(volts, None, None, False, False), now).fuel_percent

    assert read(1.65, 0.0) == 50
    assert read(1.65, 0.1) == 50
    assert read(3.3, 0.2) == 50
    assert read(None, 0.3) is None
    assert read(3.3, 0.4) == 100


def test_four_control_bench_toggles_on_press_and_keeps_fuel_independent():
    processor = Processor(Calibration(
        fuel_min=0, fuel_max=3.3, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=3.3, night_at=20, day_at=60,
        poll_seconds=0.02, debounce_seconds=0.02, smoothing=1,
        mode_button_momentary=True, trip_button_momentary=True,
    ))

    def sample(now, mode, trip, parking=False):
        return processor.update(RawSample(
            1.65, None, None, True, mode, parking_brake=parking, trip_button=trip,
        ), now)

    sample(0.0, False, False)
    sample(0.03, False, False)
    sample(0.06, True, True)
    pressed = sample(0.09, True, True)
    assert pressed.driving_mode == DrivingMode.SPORT
    assert pressed.fuel_percent == 50
    assert pressed.simulated_speed_kmh > 0
    assert processor.pending_trip_action is None

    sample(0.12, False, False, parking=True)
    released = sample(0.15, False, False, parking=True)
    assert released.driving_mode == DrivingMode.SPORT
    assert released.fuel_percent == 50
    assert released.parking_warning
    assert processor.pending_trip_action == "next"

    sample(0.18, True, False)
    assert sample(0.21, True, False).driving_mode == DrivingMode.ECO


def test_momentary_brake_stays_engaged_and_trip_hold_resets_once():
    processor = Processor(Calibration(
        fuel_min=0, fuel_max=3.3, battery_ratio=1, battery_offset=0,
        ambient_min=0, ambient_max=3.3, night_at=20, day_at=60,
        poll_seconds=0.1, debounce_seconds=0, smoothing=1,
        parking_brake_momentary=True, trip_button_momentary=True,
    ))

    def sample(now, brake, trip):
        return processor.update(RawSample(
            1.65, None, None, True, False, parking_brake=brake, trip_button=trip,
        ), now)

    sample(0, False, False)
    assert sample(0.1, True, True).parking_brake
    assert sample(1.7, False, True).parking_brake
    assert processor.pending_trip_action == "reset"
    sample(1.8, False, True)
    assert processor.pending_trip_action is None
    assert sample(1.9, True, False).parking_brake is False
    assert processor.pending_trip_action is None
