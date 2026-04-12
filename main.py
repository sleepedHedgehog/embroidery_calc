"""
Точка входа приложения «Вышивка роспись».

Создаёт QApplication и главное окно MainWindow.
"""

import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow


def main() -> int:
    """Запускает приложение и возвращает код выхода."""
    app = QApplication(sys.argv)
    app.setApplicationName("Вышивка роспись")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("EmbroideryByAI")

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
