"""Application entry point for La Matería Cost Lite."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from cost_lite import APP_NAME, __version__
from cost_lite.services import AppContext
from cost_lite.ui.main_window import MainWindow
from cost_lite.ui.styles import APP_STYLESHEET


def main(override_data_dir: Path | None = None) -> int:
    """Launch the desktop Qt application."""
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("La Materia")
    app.setStyleSheet(APP_STYLESHEET)

    ctx = AppContext(override_data_dir=override_data_dir, run_auto_backup=True)
    window = MainWindow(ctx)
    window.show()

    smoke_ms = os.environ.get("COST_LITE_SMOKE_EXIT_MS", "").strip()
    if smoke_ms.isdigit() and int(smoke_ms) > 0:
        QTimer.singleShot(int(smoke_ms), app.quit)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
