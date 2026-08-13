from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .database import Database
from .runtime import resource_path
from .ui import MainWindow
from .version import __version__


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("FocusFlow")
    app.setApplicationVersion(__version__)
    icon = QIcon(str(resource_path("assets/icon/focusflow.ico")))
    app.setWindowIcon(icon)
    # Hiding the main window for the tray does not close it. Keeping the normal
    # Qt default ensures an explicit tray exit terminates the process cleanly.
    app.setQuitOnLastWindowClosed(True)
    database = Database()
    window = MainWindow(database, icon=icon)
    window.show()
    result = app.exec()
    database.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
