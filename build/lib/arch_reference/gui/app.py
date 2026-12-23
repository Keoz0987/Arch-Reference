"""Ponto de entrada da interface gráfica."""

from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .window import MainWindow

STYLE = """
QMainWindow, QWidget { background: #f7f7f7; color: #263238; }
QLabel { color: #263238; }
QLineEdit {
    padding: 9px 10px; font-size: 11pt; background: white; color: #263238;
    border: 1px solid #cfd8dc; border-radius: 6px;
    selection-background-color: #bbdefb; selection-color: #0d47a1;
}
QLineEdit:focus { border: 1px solid #1565c0; }
QPushButton {
    padding: 8px 14px; border-radius: 6px; background: #1565c0;
    color: white; font-weight: 600; border: none;
}
QPushButton:hover { background: #0d47a1; }
QPushButton:disabled { background: #b0bec5; color: #eceff1; }
QTreeWidget {
    background: white; color: #263238; border: 1px solid #e0e0e0;
    font-size: 10pt; padding: 4px;
}
QTreeWidget::item { padding: 5px 2px; color: #263238; }
QTreeWidget::item:selected { background: #e3f2fd; color: #0d47a1; }
QTextBrowser {
    background: white; color: #263238; border: 1px solid #e0e0e0;
    padding: 10px; font-size: 10.5pt;
}
QSplitter::handle { background: #eceff1; width: 6px; }
QScrollBar:vertical { background: #f5f5f5; width: 12px; }
QScrollBar::handle:vertical { background: #cfd8dc; border-radius: 5px; min-height: 24px; }
"""


def _light_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#f7f7f7"))
    palette.setColor(QPalette.WindowText, QColor("#263238"))
    palette.setColor(QPalette.Base, QColor("#ffffff"))
    palette.setColor(QPalette.AlternateBase, QColor("#f5f5f5"))
    palette.setColor(QPalette.Text, QColor("#263238"))
    palette.setColor(QPalette.Button, QColor("#1565c0"))
    palette.setColor(QPalette.ButtonText, QColor("#ffffff"))
    palette.setColor(QPalette.Highlight, QColor("#1565c0"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipText, QColor("#263238"))
    return palette


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Arch Reference")
    app.setApplicationDisplayName("Arch Reference")
    app.setStyle("Fusion")
    app.setPalette(_light_palette())
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
