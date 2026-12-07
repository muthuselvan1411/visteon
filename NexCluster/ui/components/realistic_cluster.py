"""Native 800×480 Stitch cockpit, backed by the existing vehicle state."""

import math
from datetime import datetime

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient
from PyQt5.QtWidgets import QWidget

from config import settings
from core.vehicle_state import VehicleState
from ui.themes import get_cluster_theme

WIDTH, HEIGHT = 800, 480


class RealisticClusterWidget(QWidget):
    def __init__(self, state: VehicleState, parent=None, enable_startup_sweep=True):
        super().__init__(parent)
        self.state = state
        families = QFontDatabase().families()
        self._font_family = next(
            (name for name in ("Instrument Sans", "DejaVu Sans", "Segoe UI") if name in families),
            self.font().family(),
        )
        self.setMinimumSize(640, 384)
        self._boot_elapsed = 0.0 if enable_startup_sweep else 1.0
        self._blink = False
        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._toggle_blink)
        self._blink_timer.start(400)

    def _toggle_blink(self):
        self._blink = not self._blink
        self.update()

    def advance_animations(self, dt):
        self._boot_elapsed = min(1.0, self._boot_elapsed + dt)

    def _text(self, painter, rect, text, size, color, alignment=Qt.AlignCenter, weight=QFont.DemiBold):
        font = QFont(self._font_family)
        font.setPixelSize(size)
        font.setWeight(weight)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(rect, alignment, text)

    @staticmethod
    def _card(painter, rect, theme, radius=16):
        painter.setPen(QPen(theme.BEZEL_INNER, 1))
        painter.setBrush(theme.BG_PANEL)
        painter.drawRoundedRect(rect, radius, radius)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        self._paint_state(painter)
        painter.end()

    def _paint_state(self, painter):
        state = self.state
        night = state.day_night_mode != "DAY"
        sport = state.drive_mode == "SPORT"
        theme = get_cluster_theme(state.drive_mode, state.day_night_mode)
        mode_color = QColor(
            ("#FF7770" if night else "#B42318") if sport
            else ("#53DA88" if night else "#087C45")
        )
        track = QColor("#33373B" if night else "#DBE1DD")
        gradient = QLinearGradient(0, 0, WIDTH, HEIGHT)
        gradient.setColorAt(0, QColor("#1A0708" if sport else "#061A10") if night else QColor("#FFFFFF"))
        gradient.setColorAt(1, QColor("#000000") if night else QColor("#FEE8E7" if sport else "#E3FAEC"))
        painter.fillRect(self.rect(), theme.BG_HOOD)
        scale = min(self.width() / WIDTH, self.height() / HEIGHT)
        painter.translate((self.width() - WIDTH * scale) / 2, (self.height() - HEIGHT * scale) / 2)
        painter.scale(scale, scale)
        canvas = QRectF(0, 0, WIDTH, HEIGHT)
        painter.fillRect(canvas, gradient)
        wash = QRadialGradient(QPointF(400, 72), 465)
        glow = QColor("#EF4444" if sport else "#22C55E")
        glow.setAlpha(112 if night else 15)
        wash.setColorAt(0, glow)
        glow.setAlpha(0)
        wash.setColorAt(1, glow)
        painter.fillRect(canvas, wash)

        offline = state.external_speed_mode and not state.ws_connected
        stale = state.is_telemetry_stale()
        self._header(painter, theme, stale)
        self._gauge(painter, 139, None if stale else state.speed, 180,
                    (0, 60, 120, 180), "km/h", mode_color, track, theme)
        rpm = None if stale or state.speed is None else state.rpm / 1000
        self._gauge(painter, 661, rpm, 8, (0, 2, 4, 6, 8), "×1000 RPM",
                    mode_color, track, theme, tachometer=True)

        self._gear(painter, QRectF(88, 327, 102, 24), state.gear if not stale else None, theme, mode_color)
        nav_available = not offline and state.nav_status in ("ACTIVE", "ARRIVED")
        self._navigation(painter, theme, nav_available)
        fuel = None if stale else state.fuel_level
        battery = None if stale else state.battery_voltage
        charge = None
        if battery is not None and 10 <= battery <= 13:
            charge = max(0, min(100, math.floor((battery - 11.8) / (12.7 - 11.8) * 100 + 0.5)))
        fuel_color = theme.BATT_WARNING if fuel is not None and fuel <= settings.FUEL_LOW_WARNING else theme.BRAND
        batt_color = theme.BATT_WARNING if battery is not None and battery <= settings.BATTERY_LOW_WARNING else theme.NAV_ARROW
        self._reading(painter, QRectF(274, 381, 122, 46), "Fuel",
                      "—" if fuel is None else f"{fuel:.0f}%", None if fuel is None else fuel / 100,
                      fuel_color, track, theme)
        self._reading(painter, QRectF(404, 381, 122, 46), "Batt",
                      "No signal" if battery is None else (
                          "No estimate" if charge is None else f"≈{charge}%"
                      ),
                      None if charge is None else charge / 100, batt_color, track, theme)
        self._footer(painter, theme, mode_color, offline, stale)

    def _header(self, painter, theme, stale):
        state = self.state
        painter.setPen(QPen(theme.BEZEL_INNER, 1))
        painter.drawLine(QPointF(20, 46), QPointF(780, 46))
        for x, direction in ((28, "LEFT"), (772, "RIGHT")):
            active = self._blink and state.turn_signal in (direction, "HAZARD")
            self._draw_blinker_arrow(painter, x, 27, direction,
                                     theme.BLINKER_ON if active else theme.BEZEL_OUTER)
        ble = {True: "BLE connected", False: "BLE ready", None: "BLE —"}[state.ble_connected]
        painter.setPen(QPen(theme.NAV_ARROW if state.ble_connected else theme.TEXT_SECONDARY, 1.5))
        painter.drawPolyline(QPolygonF([
            QPointF(49, 22), QPointF(58, 31), QPointF(54, 35),
            QPointF(54, 17), QPointF(58, 21), QPointF(49, 30),
        ]))
        self._text(painter, QRectF(64, 13, 109, 28), ble, 13,
                   theme.NAV_ARROW if state.ble_connected else theme.TEXT_SECONDARY,
                   Qt.AlignLeft | Qt.AlignVCenter)
        if state.telemetry_source == "simulated":
            badge = QRectF(178, 17, 35, 20)
            self._card(painter, badge, theme, 6)
            self._text(painter, badge, "SIM", 10, theme.TEXT_SECONDARY)
        if not stale and state.parking_brake is not None:
            brake = theme.BATT_WARNING if state.parking_brake else theme.TEXT_SECONDARY
            painter.setPen(QPen(brake, 1.8))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(400, 26), 9, 9)
            self._text(painter, QRectF(391, 17, 18, 18), "P", 12, brake)
        self._text(painter, QRectF(674, 13, 72, 28), datetime.now().strftime("%H:%M"),
                   17, theme.TEXT_PRIMARY, Qt.AlignRight | Qt.AlignVCenter)

    def _gauge(self, painter, x, value, maximum, labels, unit, accent, track, theme, tachometer=False):
        y, radius = 235, 92
        halo = QRadialGradient(QPointF(x, y), 121)
        glow = QColor(accent)
        glow.setAlpha(58 if self.state.day_night_mode != "DAY" else 32)
        halo.setColorAt(0, glow)
        glow.setAlpha(0)
        halo.setColorAt(1, glow)
        painter.setPen(Qt.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(x, y), 121, 121)
        arc = QRectF(x - radius, y - radius, radius * 2, radius * 2)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(track, 6, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(arc, 210 * 16, -240 * 16)
        progress = 0 if value is None else min(1, max(0, value / maximum)) * self._boot_elapsed
        if progress:
            painter.setPen(QPen(accent, 6, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(arc, 210 * 16, -round(240 * 16 * progress))
        if tachometer:
            painter.setPen(QPen(theme.BATT_WARNING, 5, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(arc, 15 * 16, -45 * 16)
        for step in range(13):
            angle = math.radians(210 - 20 * step)
            major = step % 3 == 0
            inner = 79 if major else 83
            painter.setPen(QPen(theme.TICK_MINOR, 2 if major else 1))
            painter.drawLine(QPointF(x + inner * math.cos(angle), y - inner * math.sin(angle)),
                             QPointF(x + 88 * math.cos(angle), y - 88 * math.sin(angle)))
        for label in labels:
            angle = math.radians(210 - 240 * label / maximum)
            lx, ly = x + 105 * math.cos(angle), y - 105 * math.sin(angle)
            self._text(painter, QRectF(lx - 20, ly - 9, 40, 18), str(label), 11, theme.TEXT_SECONDARY)
        reading = "—" if value is None else (f"{value:.1f}" if tachometer else f"{value:.0f}")
        self._text(painter, QRectF(x - 75, y - 38, 150, 66), reading,
                   49 if tachometer else 62, theme.TEXT_PRIMARY, weight=QFont.Bold)
        self._text(painter, QRectF(x - 68, y + 28, 136, 21), unit, 13, theme.TEXT_SECONDARY)

    def _gear(self, painter, rect, gear, theme, accent):
        self._card(painter, rect, theme, 12)
        active = (gear or "")[:1]
        sport = self.state.drive_mode == "SPORT"
        if active in ("D", "S"):
            active = "S" if sport else "D"
        for index, letter in enumerate("PRNS" if sport else "PRND"):
            cell = QRectF(rect.x() + 7 + index * 22, rect.y(), 22, rect.height())
            self._text(painter, cell, letter, 13, accent if letter == active else theme.TEXT_SECONDARY)
        rect = QRectF(614, 327, 94, 24)
        self._card(painter, rect, theme, 12)
        self._text(painter, rect, f"GEAR  {gear or '—'}", 13, accent if gear else theme.TEXT_SECONDARY)

    def _navigation(self, painter, theme, available):
        panel = QRectF(274, 58, 252, 311)
        self._card(painter, panel, theme, 17)
        state = self.state
        if available:
            painter.save()
            painter.translate(309, 99)
            painter.scale(0.67, 0.67)
            self._draw_navigation_maneuver(painter, 0, 0, state.nav_icon, theme)
            painter.restore()
            self._text(painter, QRectF(346, 72, 166, 53), state.nav_distance, 36,
                       theme.TEXT_PRIMARY, Qt.AlignLeft | Qt.AlignVCenter, QFont.Bold)
        else:
            self._text(painter, QRectF(292, 74, 214, 36), "Navigation", 23,
                       theme.TEXT_PRIMARY, Qt.AlignLeft | Qt.AlignVCenter)

        preview = state.nav_route_preview if available else ()
        if preview:
            self._route_preview(painter, QRectF(291, 130, 218, 128), preview, theme)
        instruction = state.nav_road if available else "No active route"
        rect = QRectF(291, 261, 218, 39) if preview else QRectF(291, 186, 218, 76)
        painter.save()
        painter.setClipRect(rect)
        self._text(painter, rect, instruction, 14 if preview else 17, theme.TEXT_PRIMARY,
                   Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
        painter.restore()
        painter.setPen(QPen(theme.BEZEL_INNER, 1))
        painter.drawLine(QPointF(291, 323), QPointF(509, 323))
        if state.external_speed_mode and not state.ws_connected:
            status = "Backend offline"
        elif available:
            status = (
                "Arrived" if state.nav_status == "ARRIVED"
                else "Guidance active" if preview
                else "Guidance active · no route preview"
            )
        else:
            status = "Waiting for guidance"
        if available and (state.nav_eta or state.nav_remaining_km is not None):
            remaining = "" if state.nav_remaining_km is None else f"{state.nav_remaining_km:.1f} km left"
            eta = f"ETA {state.nav_eta}" if state.nav_eta else ""
            status = "  ·  ".join(part for part in (eta, remaining) if part)
        self._text(painter, QRectF(291, 301, 218, 20), status, 12,
                   theme.NAV_ARROW if available else theme.TEXT_SECONDARY, Qt.AlignLeft | Qt.AlignVCenter)
        self._trip_strip(painter, theme)

    def _trip_strip(self, painter, theme):
        state = self.state
        info = state.trip_info
        trip = info.get("active_trip") or "A"

        def number(key, unit, spec=".0f"):
            value = info.get(key)
            return "—" if value is None else f"{value:{spec}} {unit}"

        page = state.center_info_page
        if page == 0:
            left = "ODO " + number("odo_km", "km", ",.0f")
            right = "Range " + ("—" if state.is_telemetry_stale() else number("range_km", "km"))
        elif page == 1:
            left = "Avg " + number("average_speed_kmh", "km/h")
            seconds = info.get(f"trip_{trip.lower()}_seconds")
            minutes = None if seconds is None else int(seconds) // 60
            right = "Time —" if minutes is None else f"Time {minutes // 60:02d}:{minutes % 60:02d}"
        else:
            left = "Econ " + number("economy_km_per_l", "km/L", ".1f")
            right = f"Trip {trip} " + number(f"trip_{trip.lower()}_km", "km", ".1f")
        self._text(painter, QRectF(289, 328, 110, 26), left, 12, theme.TEXT_PRIMARY, Qt.AlignLeft | Qt.AlignVCenter)
        self._text(painter, QRectF(401, 328, 110, 26), right, 12, theme.TEXT_PRIMARY, Qt.AlignRight | Qt.AlignVCenter)

    def _route_preview(self, painter, rect, points, theme):
        self._card(painter, rect, theme, 12)
        painter.save()
        painter.setClipRect(rect.adjusted(2, 2, -2, -2))
        east, north = zip((0, 0), *points)
        left, right = min(east), max(east)
        bottom, top = min(north), max(north)
        scale = min((rect.width() - 48) / max(60, right - left),
                    (rect.height() - 42) / max(60, top - bottom))
        center_x, center_y = (left + right) / 2, (top + bottom) / 2

        def project(x, y):
            return QPointF(rect.center().x() + (x - center_x) * scale,
                           rect.center().y() - (y - center_y) * scale)

        painter.setBrush(Qt.NoBrush)
        route = QPolygonF([project(x, y) for x, y in points])
        painter.setPen(QPen(theme.NAV_ARROW_BG, 11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline(route)
        painter.setPen(QPen(theme.NAV_ARROW, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline(route)
        painter.setBrush(theme.NAV_ARROW)
        painter.setPen(QPen(theme.BG_DIAL, 2))
        painter.drawEllipse(project(0, 0), 6, 6)
        self._text(painter, QRectF(rect.right() - 25, rect.y() + 6, 18, 18),
                   "N", 11, theme.TEXT_SECONDARY)
        painter.restore()

    def _reading(self, painter, rect, label, reading, ratio, color, track, theme):
        self._card(painter, rect, theme, 12)
        text_rect = rect.adjusted(11, 5, -11, -18)
        self._text(painter, text_rect.adjusted(17, 0, 0, 0), label, 11,
                   theme.TEXT_SECONDARY, Qt.AlignLeft | Qt.AlignVCenter)
        self._text(painter, text_rect, reading, 11 if ratio is None else 15,
                   theme.TEXT_PRIMARY, Qt.AlignRight | Qt.AlignVCenter, QFont.Bold)
        x, y = text_rect.left(), text_rect.center().y()
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if label == "Fuel":
            painter.drawRoundedRect(QRectF(x + 1, y - 6, 8, 13), 1, 1)
            painter.drawLine(QPointF(x + 1, y - 1), QPointF(x + 9, y - 1))
            painter.drawPolyline(QPolygonF([
                QPointF(x + 9, y), QPointF(x + 13, y + 3), QPointF(x + 13, y - 3),
            ]))
        else:
            painter.drawRoundedRect(QRectF(x, y - 4, 12, 8), 1, 1)
            painter.drawLine(QPointF(x + 13, y - 1), QPointF(x + 13, y + 1))
            painter.drawLine(QPointF(x + 4, y), QPointF(x + 8, y))
        bar = QRectF(rect.x() + 11, rect.bottom() - 13, rect.width() - 22, 5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(bar, 2.5, 2.5)
        if ratio is not None and ratio > 0:
            bar.setWidth(bar.width() * min(1, ratio))
            painter.setBrush(color)
            painter.drawRoundedRect(bar, 2.5, 2.5)

    def _footer(self, painter, theme, accent, offline, stale):
        state = self.state
        painter.setPen(QPen(theme.BEZEL_INNER, 1))
        painter.drawLine(QPointF(20, 440), QPointF(780, 440))
        painter.setPen(Qt.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QPointF(24, 458), 3.5, 3.5)
        self._text(painter, QRectF(34, 445, 52, 26), "ECO", 14,
                   accent if state.drive_mode == "ECO" else theme.TEXT_SECONDARY, Qt.AlignLeft | Qt.AlignVCenter)
        self._text(painter, QRectF(84, 445, 72, 26), "/  SPORT", 14,
                   accent if state.drive_mode == "SPORT" else theme.TEXT_SECONDARY, Qt.AlignLeft | Qt.AlignVCenter)
        status = "Offline" if offline else ("Telemetry unavailable" if stale else state.day_night_mode)
        if not offline and not stale:
            trip = state.trip_info.get("active_trip")
            distance = state.trip_info.get(f"trip_{trip.lower()}_km") if trip in ("A", "B") else None
            if distance is not None:
                status = f"{status}  ·  TRIP {trip}  {distance:.1f} km"
        if not stale and state.parking_brake:
            brake = "RELEASE PARK BRAKE" if state.parking_warning else "(P)  PARK BRAKE"
            self._text(painter, QRectF(239, 445, 322, 26), brake, 16 if state.parking_warning else 13,
                       theme.BATT_WARNING, weight=QFont.Bold)
        self._text(painter, QRectF(540, 445, 240, 26), status, 13,
                   theme.BATT_WARNING if offline else theme.TEXT_SECONDARY, Qt.AlignRight | Qt.AlignVCenter)

    def _draw_navigation_maneuver(self, painter: QPainter, cx: float, cy: float, icon_type: str, theme):
        painter.save()
        icon = (icon_type or "straight").lower().strip()

        arrow_grad = QLinearGradient(cx, cy + 28, cx, cy - 30)
        arrow_grad.setColorAt(0.0, theme.NAV_ARROW)
        arrow_grad.setColorAt(1.0, theme.NAV_ARROW)

        if icon in ("turn_right", "right"):
            painter.setPen(QPen(theme.NAV_ARROW, 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(int(cx - 13), int(cy + 26), int(cx - 13), int(cy - 8))
            painter.drawLine(int(cx - 13), int(cy - 8), int(cx + 13), int(cy - 8))
            head = QPolygonF([
                QPointF(cx + 9, cy - 19),
                QPointF(cx + 28, cy - 8),
                QPointF(cx + 9, cy + 3),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(head)

        elif icon in ("turn_left", "left"):
            painter.setPen(QPen(theme.NAV_ARROW, 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(int(cx + 13), int(cy + 26), int(cx + 13), int(cy - 8))
            painter.drawLine(int(cx + 13), int(cy - 8), int(cx - 13), int(cy - 8))
            head = QPolygonF([
                QPointF(cx - 9, cy - 19),
                QPointF(cx - 28, cy - 8),
                QPointF(cx - 9, cy + 3),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(head)

        elif icon in ("slight_right",):
            painter.setPen(QPen(theme.NAV_ARROW, 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(int(cx - 8), int(cy + 26), int(cx - 8), int(cy + 2))
            painter.drawLine(int(cx - 8), int(cy + 2), int(cx + 13), int(cy - 17))
            head = QPolygonF([
                QPointF(cx + 2, cy - 21),
                QPointF(cx + 24, cy - 27),
                QPointF(cx + 18, cy - 5),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(head)

        elif icon in ("slight_left",):
            painter.setPen(QPen(theme.NAV_ARROW, 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(int(cx + 8), int(cy + 26), int(cx + 8), int(cy + 2))
            painter.drawLine(int(cx + 8), int(cy + 2), int(cx - 13), int(cy - 17))
            head = QPolygonF([
                QPointF(cx - 2, cy - 21),
                QPointF(cx - 24, cy - 27),
                QPointF(cx - 18, cy - 5),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(head)

        elif icon in ("uturn", "u_turn", "u-turn"):
            painter.setPen(QPen(theme.NAV_ARROW, 6.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(cx - 15, cy - 24, 30, 30), 0, 180 * 16)
            painter.drawLine(int(cx + 15), int(cy - 9), int(cx + 15), int(cy + 26))
            painter.drawLine(int(cx - 15), int(cy - 9), int(cx - 15), int(cy + 13))
            head = QPolygonF([
                QPointF(cx - 24, cy + 9),
                QPointF(cx - 15, cy + 26),
                QPointF(cx - 6, cy + 9),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(head)

        elif icon in ("arrive", "destination", "finish"):
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy - 9), 16, 16)
            pin_tip = QPolygonF([
                QPointF(cx - 14, cy - 2),
                QPointF(cx + 14, cy - 2),
                QPointF(cx, cy + 25),
            ])
            painter.drawPolygon(pin_tip)
            painter.setBrush(theme.BG_CLUSTER)
            painter.drawEllipse(QPointF(cx, cy - 9), 6.5, 6.5)

        else:  # "straight"
            arrow_head = QPolygonF([
                QPointF(cx - 24, cy - 7),
                QPointF(cx, cy - 31),
                QPointF(cx + 24, cy - 7),
                QPointF(cx + 10, cy - 7),
                QPointF(cx + 10, cy + 26),
                QPointF(cx - 10, cy + 26),
                QPointF(cx - 10, cy - 7),
            ])
            painter.setBrush(arrow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(arrow_head)

        painter.restore()

    def _draw_blinker_arrow(self, painter: QPainter, cx: int, cy: int, direction: str, color: QColor):
        painter.save()
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)

        arrow = QPolygonF()
        if direction == "LEFT":
            arrow.append(QPointF(cx - 11, cy))
            arrow.append(QPointF(cx - 1, cy - 8))
            arrow.append(QPointF(cx - 1, cy - 3))
            arrow.append(QPointF(cx + 10, cy - 3))
            arrow.append(QPointF(cx + 10, cy + 3))
            arrow.append(QPointF(cx - 1, cy + 3))
            arrow.append(QPointF(cx - 1, cy + 8))
        else:
            arrow.append(QPointF(cx + 11, cy))
            arrow.append(QPointF(cx + 1, cy - 8))
            arrow.append(QPointF(cx + 1, cy - 3))
            arrow.append(QPointF(cx - 10, cy - 3))
            arrow.append(QPointF(cx - 10, cy + 3))
            arrow.append(QPointF(cx + 1, cy + 3))
            arrow.append(QPointF(cx + 1, cy + 8))

        painter.drawPolygon(arrow)
        painter.restore()
