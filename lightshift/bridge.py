"""Live session state, read over D-Bus.

Two services:

  org.kde.KWin        /org/kde/KWin/NightLight    what the screen is doing now
  org.kde.NightTime   /org/kde/NightTime/Manager  the day/night schedule

The NightLight properties are all read-only, so this is observation plus the
`preview` method. Actual control happens through config (see config.py).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer
from PySide6.QtDBus import (QDBusConnection, QDBusInterface, QDBusMessage,
                            QDBusPendingCallWatcher)

from .config import NEUTRAL

NIGHTLIGHT_SERVICE = "org.kde.KWin"
NIGHTLIGHT_PATH = "/org/kde/KWin/NightLight"
NIGHTLIGHT_IFACE = "org.kde.KWin.NightLight"

NIGHTTIME_SERVICE = "org.kde.NightTime"
NIGHTTIME_PATH = "/org/kde/NightTime/Manager"
NIGHTTIME_IFACE = "org.kde.NightTime.Manager"


@dataclass
class Cycle:
    """One day of the schedule, as knighttimed computed it."""

    noon: datetime
    morning_start: datetime
    morning_end: datetime
    evening_start: datetime
    evening_end: datetime

    @property
    def transition_seconds(self) -> float:
        return (self.evening_end - self.evening_start).total_seconds()


@dataclass
class Schedule:
    cycles: list[Cycle] = field(default_factory=list)

    def cycle_for(self, when: datetime) -> Cycle | None:
        """The cycle whose day contains `when`, else the nearest one."""
        if not self.cycles:
            return None
        same_day = [c for c in self.cycles if c.noon.date() == when.date()]
        if same_day:
            return same_day[0]
        return min(self.cycles, key=lambda c: abs((c.noon - when).total_seconds()))


def read_schedule() -> Schedule:
    """Fetch the schedule via busctl.

    Deliberately shelling out rather than using QtDBus: the payload is a
    `(sv)` wrapping `a(xxxxx)`, and demarshalling nested variant-of-struct
    through PySide6's QDBusArgument is far more fragile than parsing the
    well-defined text form. This is called on startup and on Refreshed, so
    the subprocess cost is irrelevant.
    """
    try:
        out = subprocess.run(
            ["busctl", "--user", "call", NIGHTTIME_SERVICE, NIGHTTIME_PATH,
             NIGHTTIME_IFACE, "Subscribe", "a{sv}", "0"],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return Schedule()

    stamps = [int(n) for n in re.findall(r"\b(\d{13})\b", out)]

    cookie = re.search(r'"Cookie"\s+u\s+(\d+)', out)
    if cookie:
        # We only wanted a snapshot; don't leave a subscription behind.
        subprocess.run(
            ["busctl", "--user", "call", NIGHTTIME_SERVICE, NIGHTTIME_PATH,
             NIGHTTIME_IFACE, "Unsubscribe", "u", cookie.group(1)],
            capture_output=True, timeout=5, check=False,
        )

    ts = datetime.fromtimestamp
    cycles = [
        Cycle(ts(g[0] / 1000), ts(g[1] / 1000), ts(g[2] / 1000),
              ts(g[3] / 1000), ts(g[4] / 1000))
        for g in (stamps[i:i + 5] for i in range(0, len(stamps) - 4, 5))
    ]
    return Schedule(cycles=cycles)


class NightLight(QObject):
    """Live view of KWin's Night Light temperature.

    Every call is asynchronous. A blocking read here would tie the window's
    event loop to KWin's responsiveness, so a compositor busy with anything
    else would freeze the interface once per poll.
    """

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._temperature = NEUTRAL
        self._connected = False
        self._inflight = False

        bus = QDBusConnection.sessionBus()
        self._props = QDBusInterface(
            NIGHTLIGHT_SERVICE, NIGHTLIGHT_PATH,
            "org.freedesktop.DBus.Properties", bus, self)
        self._iface = QDBusInterface(
            NIGHTLIGHT_SERVICE, NIGHTLIGHT_PATH, NIGHTLIGHT_IFACE, bus, self)

        # KWin emits PropertiesChanged, but wiring a Python slot to it through
        # PySide6 needs a SLOT() string and the payload arrives as a
        # QDBusArgument anyway. A poll is simpler and, now that it costs
        # nothing on the UI thread, cheap enough.
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        if not self._props.isValid():
            self._update(self._temperature, connected=False)
            return
        # One request in flight at a time: if KWin is slow to answer, skip
        # this tick rather than queueing calls that all land together.
        if self._inflight:
            return
        self._inflight = True
        watcher = QDBusPendingCallWatcher(
            self._props.asyncCallWithArgumentList(
                "Get", [NIGHTLIGHT_IFACE, "currentTemperature"]),
            self)
        watcher.finished.connect(self._on_reply)

    def _on_reply(self, watcher: QDBusPendingCallWatcher) -> None:
        self._inflight = False
        message = watcher.reply()
        watcher.deleteLater()

        if message.type() == QDBusMessage.MessageType.ErrorMessage:
            self._update(self._temperature, connected=False)
            return

        arguments = message.arguments()
        raw = arguments[0] if arguments else None
        value = raw.variant() if hasattr(raw, "variant") else raw
        try:
            self._update(int(value), connected=True)
        except (TypeError, ValueError):
            self._update(self._temperature, connected=False)

    def _update(self, temperature: int, connected: bool) -> None:
        if (temperature, connected) != (self._temperature, self._connected):
            self._temperature = temperature
            self._connected = connected
            self.changed.emit()

    @Property(bool, notify=changed)
    def connected(self) -> bool:
        """Whether we are actually talking to KWin. False means the readout
        is meaningless and the UI should say so."""
        return self._connected

    @Property(int, notify=changed)
    def currentTemperature(self) -> int:
        return self._temperature

    @Slot(int)
    def preview(self, kelvin: int) -> None:
        """Show a temperature for ~15 s, then KWin eases back on its own.

        Shelling out because preview takes a uint32 and PySide6 marshals a
        Python int as int32; the signatures do not match and KWin answers
        UnknownMethod. QDBusArgument cannot express an unsigned basic type
        from Python, so dbus-send does the typing for us.

        `--print-reply` is load-bearing: without it dbus-send exits before
        the message is delivered and the preview silently never happens.
        Popen rather than run() so dbus-send does that waiting in its own
        process instead of stalling ours.
        """
        try:
            subprocess.Popen(
                ["dbus-send", "--session", "--print-reply",
                 f"--dest={NIGHTLIGHT_SERVICE}", NIGHTLIGHT_PATH,
                 f"{NIGHTLIGHT_IFACE}.preview", f"uint32:{int(kelvin)}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            pass
