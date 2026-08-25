"""Read and write the KDE config that governs Night Light.

Two files are involved, owned by two different components:

  ~/.config/kwinrc        [NightColor]  -> KWin: what colour
  ~/.config/knighttimerc  [General]/[Times]/[Location] -> knighttimed: when

Writes go through `kwriteconfig6 --notify`. The `--notify` flag is not optional:
both daemons watch for the org.kde.kconfig.notify D-Bus signal rather than for
file changes, so a write without it lands on disk and is ignored by the running
session. See docs/FINDINGS.md.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, replace

KWINRC = "kwinrc"
KNIGHTTIMERC = "knighttimerc"

# KWin clamps outside this range; 6500 K is neutral (no tint).
TEMP_MIN = 1000
TEMP_MAX = 6500
NEUTRAL = 6500

SOURCE_LOCATION = "Location"
SOURCE_TIMES = "Times"

DEFAULT_SUNRISE = "06:00:00"
DEFAULT_SUNSET = "18:00:00"

MODE_CONSTANT = "Constant"
MODE_DARKLIGHT = "DarkLight"


def _read(file: str, group: str, key: str, default: str) -> str:
    """Read one key, falling back to `default` if unset."""
    try:
        out = subprocess.run(
            # `--default=<value>` rather than `--default <value>`: a negative
            # number such as -76.8 is otherwise parsed as a command-line option.
            ["kreadconfig6", "--file", file, "--group", group,
             "--key", key, f"--default={default}"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        value = out.stdout.strip()
        if not value or value.startswith("Usage:"):
            return default
        return value
    except (OSError, subprocess.SubprocessError):
        return default


def _write(file: str, group: str, key: str, value: str) -> None:
    """Write one key and notify the running session.

    Always writes an explicit value. Never deletes a key to restore a default:
    a deleted key leaves the daemon holding its cached value, so the on-disk
    file and the live behaviour silently diverge.

    The `--` matters: a negative longitude such as -76.8 is otherwise parsed
    as a command-line option and the write is silently dropped.
    """
    subprocess.run(
        ["kwriteconfig6", "--file", file, "--group", group,
         "--key", key, "--notify", "--", value],
        capture_output=True, timeout=5, check=False,
    )


def _read_int(file: str, group: str, key: str, default: int) -> int:
    """Read an integer key, falling back to `default` if it is unset or junk.

    Config files are hand-editable, so a malformed value must not be fatal.
    """
    try:
        return int(_read(file, group, key, str(default)))
    except ValueError:
        return default


def _read_float(file: str, group: str, key: str, default: float) -> float:
    """Read a float key, falling back to `default` if it is unset or junk."""
    try:
        return float(_read(file, group, key, repr(default)))
    except ValueError:
        return default


def _as_bool(text: str) -> bool:
    return text.strip().lower() in ("true", "1", "yes", "on")


def _clamp_temp(kelvin: int) -> int:
    return max(TEMP_MIN, min(TEMP_MAX, int(kelvin)))


@dataclass(frozen=True)
class Settings:
    """The complete user-facing state, spanning both config files."""

    # kwinrc [NightColor]
    active: bool = False
    mode: str = MODE_DARKLIGHT
    day_temp: int = 6500
    night_temp: int = 4500

    # knighttimerc [General]
    source: str = SOURCE_LOCATION

    # knighttimerc [Location]
    auto_location: bool = True
    latitude: float = 0.0
    longitude: float = 0.0

    # knighttimerc [Times]
    sunrise_start: str = DEFAULT_SUNRISE
    sunset_start: str = DEFAULT_SUNSET
    transition_seconds: int = 1800

    @property
    def uses_custom_times(self) -> bool:
        return self.source == SOURCE_TIMES

    @property
    def transition_minutes(self) -> int:
        return round(self.transition_seconds / 60)

    def normalised(self) -> "Settings":
        """Coerce to values KWin and knighttimed will actually accept."""
        return replace(
            self,
            day_temp=_clamp_temp(self.day_temp),
            night_temp=_clamp_temp(self.night_temp),
            # A zero-length transition makes the curve degenerate; KDE treats
            # the ramp as [start, start+duration] so keep at least a minute.
            transition_seconds=max(60, min(6 * 3600, int(self.transition_seconds))),
            sunrise_start=normalise_time(self.sunrise_start, DEFAULT_SUNRISE),
            sunset_start=normalise_time(self.sunset_start, DEFAULT_SUNSET),
        )


def normalise_time(value: str, fallback: str = DEFAULT_SUNSET) -> str:
    """Accept HH:MM or HH:MM:SS, always emit HH:MM:SS.

    `fallback` is returned for anything unparseable, and callers must pass one
    that suits the field: a garbled sunrise defaulting to the evening default
    would silently schedule the morning ramp for 6pm.
    """
    parts = str(value).strip().split(":")
    try:
        nums = [int(p) for p in parts[:3]]
    except ValueError:
        return fallback
    while len(nums) < 3:
        nums.append(0)
    h = max(0, min(23, nums[0]))
    m = max(0, min(59, nums[1]))
    s = max(0, min(59, nums[2]))
    return f"{h:02d}:{m:02d}:{s:02d}"


def load() -> Settings:
    """Read current state from both config files.

    Normalised on the way out, so an out-of-range value in a hand-edited file
    cannot reach the interface and leave the chart, the slider and the readout
    disagreeing about what the temperature is.
    """
    return Settings(
        active=_as_bool(_read(KWINRC, "NightColor", "Active", "false")),
        mode=_read(KWINRC, "NightColor", "Mode", MODE_DARKLIGHT),
        day_temp=_read_int(KWINRC, "NightColor", "DayTemperature", 6500),
        night_temp=_read_int(KWINRC, "NightColor", "NightTemperature", 4500),
        source=_read(KNIGHTTIMERC, "General", "Source", SOURCE_LOCATION),
        auto_location=_as_bool(_read(KNIGHTTIMERC, "Location", "Automatic", "true")),
        latitude=_read_float(KNIGHTTIMERC, "Location", "Latitude", 0.0),
        longitude=_read_float(KNIGHTTIMERC, "Location", "Longitude", 0.0),
        sunrise_start=_read(KNIGHTTIMERC, "Times", "SunriseStart", DEFAULT_SUNRISE),
        sunset_start=_read(KNIGHTTIMERC, "Times", "SunsetStart", DEFAULT_SUNSET),
        transition_seconds=_read_int(KNIGHTTIMERC, "Times", "TransitionDuration", 1800),
    ).normalised()


def save(settings: Settings) -> Settings:
    """Write every key explicitly and notify both daemons.

    Returns the normalised settings that were actually written.
    """
    s = settings.normalised()

    _write(KWINRC, "NightColor", "DayTemperature", str(s.day_temp))
    _write(KWINRC, "NightColor", "NightTemperature", str(s.night_temp))
    _write(KWINRC, "NightColor", "Mode", s.mode)
    # Active last: it is the switch that makes the rest take visible effect.
    _write(KWINRC, "NightColor", "Active", "true" if s.active else "false")

    _write(KNIGHTTIMERC, "Times", "SunriseStart", s.sunrise_start)
    _write(KNIGHTTIMERC, "Times", "SunsetStart", s.sunset_start)
    _write(KNIGHTTIMERC, "Times", "TransitionDuration", str(s.transition_seconds))
    _write(KNIGHTTIMERC, "Location", "Automatic", "true" if s.auto_location else "false")
    if not s.auto_location:
        _write(KNIGHTTIMERC, "Location", "Latitude", repr(s.latitude))
        _write(KNIGHTTIMERC, "Location", "Longitude", repr(s.longitude))
    # Source last: it selects which of the above knighttimed will consult.
    _write(KNIGHTTIMERC, "General", "Source", s.source)

    return s
