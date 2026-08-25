"""Application entry point."""

from __future__ import annotations

import signal
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from .model import LightShiftModel


def main() -> int:
    # Ctrl-C should kill the process rather than being swallowed by the Qt loop.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QGuiApplication(sys.argv)
    app.setApplicationName("LightShift")
    app.setDesktopFileName("org.kde.lightshift")
    app.setWindowIcon(QIcon.fromTheme("preferences-desktop-display-color"))

    # Match the rest of the desktop rather than Qt's default style.
    if not QQuickStyle.name():
        QQuickStyle.setStyle("org.kde.desktop")

    engine = QQmlApplicationEngine()
    model = LightShiftModel()
    engine.rootContext().setContextProperty("lightShift", model)

    qml_dir = Path(__file__).parent / "qml"
    engine.load(QUrl.fromLocalFile(str(qml_dir / "Main.qml")))

    if not engine.rootObjects():
        print("LightShift: failed to load QML interface", file=sys.stderr)
        return 1

    return app.exec()
