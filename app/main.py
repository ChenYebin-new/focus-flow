from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .database import Database
from .ui import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("FocusFlow")
    database = Database()
    window = MainWindow(database)
    window.show()
    result = app.exec()
    database.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
