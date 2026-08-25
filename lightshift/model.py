"""The QML-facing model.

Holds pending edits separately from what is on disk, so the window can show
you what a change will do before you commit it, and so Revert is meaningful.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Property, Signal, Slot

from . import config
from .bridge import Cycle, NightLight, read_schedule
from .curve import curve_points, temperature_at


def _parse_coord(text: str, current: float, limit: float) -> float:
    """Parse a typed coordinate, keeping `current` when the text is unusable.

    Two things this has to avoid. Unparseable input must not silently become
    zero, which would move the user to the equator without telling them. And
    text that merely round-trips the displayed form must leave the stored
    value alone, or focusing a field and tabbing away would quietly discard
    the precision below five decimal places.
    """
    try:
        value = float(text.strip())
    except (TypeError, ValueError):
        return current
    if value != value or abs(value) > limit:      # NaN, or off the globe
        return current
    if _coord_text(current) == _coord_text(value):
        return current
    return value


def _coord_text(value: float) -> str:
    """The displayed form of a coordinate."""
    return f"{value:.5f}"


def _hhmm(value: str) -> str:
    """HH:MM:SS -> HH:MM for display."""
    parts = value.split(":")
    return f"{parts[0]}:{parts[1]}" if len(parts) >= 2 else value


class LightShiftModel(QObject):
    settingsChanged = Signal()
    scheduleChanged = Signal()
    saved = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._saved = config.load()
        self._pending = self._saved
        self._schedule = read_schedule()
        self._nightlight = NightLight(self)
        self._nightlight.changed.connect(self.settingsChanged)

    # ---- wiring -----------------------------------------------------------

    @Property(QObject, constant=True)
    def nightlight(self) -> QObject:
        return self._nightlight

    def _edit(self, **kwargs) -> None:
        updated = replace(self._pending, **kwargs)
        if updated != self._pending:
            self._pending = updated
            self.settingsChanged.emit()
            self.scheduleChanged.emit()

    # ---- state ------------------------------------------------------------

    @Property(bool, notify=settingsChanged)
    def dirty(self) -> bool:
        return self._pending != self._saved

    @Property(bool, notify=settingsChanged)
    def active(self) -> bool:
        return self._pending.active

    @active.setter
    def active(self, value: bool) -> None:
        self._edit(active=bool(value))

    @Property(int, notify=settingsChanged)
    def dayTemp(self) -> int:
        return self._pending.day_temp

    @dayTemp.setter
    def dayTemp(self, value: int) -> None:
        self._edit(day_temp=int(value))

    @Property(int, notify=settingsChanged)
    def nightTemp(self) -> int:
        return self._pending.night_temp

    @nightTemp.setter
    def nightTemp(self, value: int) -> None:
        self._edit(night_temp=int(value))

    @Property(bool, notify=settingsChanged)
    def constantMode(self) -> bool:
        """True when KWin is holding one temperature instead of scheduling.

        Set by System Settings' "Always on". The schedule below is inert in
        this mode, so the interface has to say so rather than draw a curve
        that will never run.
        """
        return self._pending.mode == config.MODE_CONSTANT

    @Property(bool, notify=settingsChanged)
    def useCustomTimes(self) -> bool:
        return self._pending.uses_custom_times

    @useCustomTimes.setter
    def useCustomTimes(self, value: bool) -> None:
        self._edit(source=config.SOURCE_TIMES if value else config.SOURCE_LOCATION)

    @Property(bool, notify=settingsChanged)
    def autoLocation(self) -> bool:
        return self._pending.auto_location

    @autoLocation.setter
    def autoLocation(self, value: bool) -> None:
        self._edit(auto_location=bool(value))

    @Property(str, notify=settingsChanged)
    def latitudeText(self) -> str:
        return _coord_text(self._pending.latitude)

    @latitudeText.setter
    def latitudeText(self, value: str) -> None:
        self._edit(latitude=_parse_coord(value, self._pending.latitude, 90.0))

    @Property(str, notify=settingsChanged)
    def longitudeText(self) -> str:
        return _coord_text(self._pending.longitude)

    @longitudeText.setter
    def longitudeText(self, value: str) -> None:
        self._edit(longitude=_parse_coord(value, self._pending.longitude, 180.0))

    @Property(str, notify=settingsChanged)
    def sunsetStart(self) -> str:
        return _hhmm(self._pending.sunset_start)

    @sunsetStart.setter
    def sunsetStart(self, value: str) -> None:
        # Normalise on the way in: the getter emits HH:MM, so storing the raw
        # value would leave pending != saved after a focus-out that changed
        # nothing, and the window would claim unapplied changes.
        self._edit(sunset_start=config.normalise_time(value, self._pending.sunset_start))

    @Property(str, notify=settingsChanged)
    def sunriseStart(self) -> str:
        return _hhmm(self._pending.sunrise_start)

    @sunriseStart.setter
    def sunriseStart(self, value: str) -> None:
        self._edit(sunrise_start=config.normalise_time(value, self._pending.sunrise_start))

    @Property(int, notify=settingsChanged)
    def transitionMinutes(self) -> int:
        return self._pending.transition_minutes

    @transitionMinutes.setter
    def transitionMinutes(self, value: int) -> None:
        self._edit(transition_seconds=int(value) * 60)

    # ---- derived schedule -------------------------------------------------

    def _effective_cycle(self) -> Cycle | None:
        """The cycle the pending settings would produce.

        In custom-times mode we build it ourselves, because knighttimed has not
        been told about the edit yet and would still report the old schedule.
        """
        now = datetime.now()
        if not self._pending.uses_custom_times:
            return self._schedule.cycle_for(now)

        s = self._pending.normalised()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        span = timedelta(seconds=s.transition_seconds)

        def at(text: str) -> datetime:
            h, m, sec = (int(p) for p in text.split(":"))
            return midnight + timedelta(hours=h, minutes=m, seconds=sec)

        morning = at(s.sunrise_start)
        evening = at(s.sunset_start)
        return Cycle(
            noon=midnight + timedelta(hours=12),
            morning_start=morning, morning_end=morning + span,
            evening_start=evening, evening_end=evening + span,
        )

    @Property(list, notify=scheduleChanged)
    def curve(self) -> list:
        """[{x: hour, y: kelvin}] for the chart."""
        cycle = self._effective_cycle()
        if cycle is None:
            return []
        s = self._pending.normalised()
        return curve_points(cycle, s.day_temp, s.night_temp)

    @Property(float, notify=scheduleChanged)
    def nowHour(self) -> float:
        now = datetime.now()
        return now.hour + now.minute / 60 + now.second / 3600

    @Property(int, notify=scheduleChanged)
    def projectedTemperature(self) -> int:
        """What the pending settings imply for right now."""
        cycle = self._effective_cycle()
        if cycle is None:
            return config.NEUTRAL
        s = self._pending.normalised()
        return round(temperature_at(datetime.now(), cycle, s.day_temp, s.night_temp))

    @Property(str, notify=scheduleChanged)
    def scheduleSummary(self) -> str:
        cycle = self._effective_cycle()
        if cycle is None:
            return "No schedule available"
        warm = f"{cycle.evening_start:%H:%M} → {cycle.evening_end:%H:%M}"
        cool = f"{cycle.morning_start:%H:%M} → {cycle.morning_end:%H:%M}"
        mins = round(cycle.transition_seconds / 60)
        return f"Warms {warm} · cools {cool} · {mins} min ramp"

    @Property(str, notify=scheduleChanged)
    def sourceSummary(self) -> str:
        if self._pending.uses_custom_times:
            return "Times you choose"
        if self._pending.auto_location:
            return "Sunrise and sunset, located automatically"
        return (f"Sunrise and sunset at "
                f"{self._pending.latitude:.3f}, {self._pending.longitude:.3f}")

    # ---- actions ----------------------------------------------------------

    @Slot()
    def apply(self) -> None:
        self._saved = config.save(self._pending)
        self._pending = self._saved
        self._schedule = read_schedule()
        self.settingsChanged.emit()
        self.scheduleChanged.emit()
        self.saved.emit()

    @Slot()
    def useSchedule(self) -> None:
        """Leave Constant mode so the configured schedule actually runs."""
        self._edit(mode=config.MODE_DARKLIGHT)

    @Slot()
    def revert(self) -> None:
        self._pending = self._saved
        self.settingsChanged.emit()
        self.scheduleChanged.emit()

    @Slot()
    def reload(self) -> None:
        self._saved = config.load()
        self._pending = self._saved
        self._schedule = read_schedule()
        self.settingsChanged.emit()
        self.scheduleChanged.emit()

    @Slot()
    def tick(self) -> None:
        """Advance the 'now' marker on the chart."""
        self.scheduleChanged.emit()

    @Slot(int)
    def preview(self, kelvin: int) -> None:
        self._nightlight.preview(kelvin)
