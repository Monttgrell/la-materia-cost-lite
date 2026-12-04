"""Minimalist light theme stylesheet and reusable UI widgets for La Matería Cost Lite."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #F6F8F7;
    color: #1F2937;
    font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}

QWidget#Sidebar {
    background-color: #163327;
    border-right: 1px solid #0F241B;
}

QLabel#BrandTitle {
    color: #FFFFFF;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.2px;
}

QLabel#BrandSubtitle {
    color: #A7C4B5;
    font-size: 11px;
}

QPushButton[nav="true"] {
    background-color: transparent;
    color: #D8E6DF;
    border: none;
    border-radius: 6px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton[nav="true"]:hover {
    background-color: #214938;
    color: #FFFFFF;
}

QPushButton[nav="true"][active="true"] {
    background-color: #2D6A4F;
    color: #FFFFFF;
    font-weight: 600;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #DCE3DF;
    border-radius: 8px;
}

QFrame#KpiCard {
    background-color: #FFFFFF;
    border: 1px solid #DCE3DF;
    border-radius: 8px;
}

QFrame#KpiCardAccent {
    background-color: #1B4332;
    border: 1px solid #163327;
    border-radius: 8px;
}

QLabel#PageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #111827;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 700;
    color: #1B4332;
}

QLabel#MutedText {
    color: #6B7280;
    font-size: 12px;
}

QLabel#ErrorBanner {
    background-color: #FEF2F2;
    border: 1px solid #FCA5A5;
    border-radius: 6px;
    color: #991B1B;
    padding: 8px 12px;
    font-size: 12px;
}

QLabel#WarningBanner {
    background-color: #FFFBEB;
    border: 1px solid #FCD34D;
    border-radius: 6px;
    color: #92400E;
    padding: 8px 12px;
    font-size: 12px;
}

QLabel#InfoBanner {
    background-color: #ECFDF5;
    border: 1px solid #A7F3D0;
    border-radius: 6px;
    color: #065F46;
    padding: 8px 12px;
    font-size: 12px;
}

QPushButton {
    background-color: #FFFFFF;
    color: #1F2937;
    border: 1px solid #CBD5D0;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #F0F5F2;
    border-color: #1B4332;
}

QPushButton:disabled {
    background-color: #F3F4F6;
    color: #9CA3AF;
    border-color: #E5E7EB;
}

QPushButton[primary="true"] {
    background-color: #1B4332;
    color: #FFFFFF;
    border: 1px solid #163327;
    font-weight: 600;
    padding: 8px 16px;
}

QPushButton[primary="true"]:hover {
    background-color: #2D6A4F;
}

QPushButton[primary="true"]:disabled {
    background-color: #94A89E;
    border-color: #94A89E;
    color: #F3F4F6;
}

QPushButton[danger="true"] {
    background-color: #FFFFFF;
    color: #B91C1C;
    border: 1px solid #FCA5A5;
}

QPushButton[danger="true"]:hover {
    background-color: #FEF2F2;
    border-color: #DC2626;
}

QPushButton[chip="true"] {
    background-color: #EEF5F1;
    color: #1B4332;
    border: 1px solid #C9DCD2;
    border-radius: 14px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton[chip="true"]:hover {
    background-color: #D8EAE0;
    border-color: #1B4332;
}

QPushButton[modeTab="true"] {
    background-color: #EEF2F0;
    color: #374151;
    border: 1px solid #D1DBD5;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton[modeTab="true"]:checked {
    background-color: #1B4332;
    color: #FFFFFF;
    border-color: #1B4332;
}

QLineEdit, QComboBox, QDateEdit, QSpinBox, QPlainTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #CBD5D0;
    border-radius: 5px;
    padding: 5px 8px;
    color: #111827;
    selection-background-color: #2D6A4F;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border: 1px solid #1B4332;
}

QTableWidget, QTableView {
    background-color: #FFFFFF;
    alternate-background-color: #F9FBFA;
    border: 1px solid #DCE3DF;
    border-radius: 6px;
    gridline-color: #E5EAE7;
    selection-background-color: #E2F0E8;
    selection-color: #111827;
}

QHeaderView::section {
    background-color: #F1F5F3;
    color: #1B4332;
    font-weight: 600;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #D1DBD5;
    border-right: 1px solid #E5EAE7;
}

QScrollArea {
    border: none;
    background-color: transparent;
}
"""


class SectionCard(QFrame):
    """Rounded white card container with a consistent header and inner layout."""

    def __init__(self, title: str = "", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)

        if title:
            header = QHBoxLayout()
            header.setContentsMargins(0, 0, 0, 0)
            title_lbl = QLabel(title)
            title_lbl.setObjectName("SectionTitle")
            header.addWidget(title_lbl)
            if subtitle:
                sub_lbl = QLabel(subtitle)
                sub_lbl.setObjectName("MutedText")
                header.addWidget(sub_lbl)
            header.addStretch(1)
            self.header_layout = header
            self.main_layout.addLayout(header)


class KpiCard(QFrame):
    """Compact metric card for purchase cost totals."""

    def __init__(
        self,
        label: str,
        value: str = "$ 0",
        accent: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("KpiCardAccent" if accent else "KpiCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        self.title_label = QLabel(label)
        self.title_label.setStyleSheet(
            "color: #CBE0D5; font-size: 11px; font-weight: 600;"
            if accent
            else "color: #6B7280; font-size: 11px; font-weight: 600;"
        )
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet(
            "color: #FFFFFF; font-size: 18px; font-weight: 700;"
            if accent
            else "color: #111827; font-size: 18px; font-weight: 700;"
        )
        self.value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)


class CollapsibleSection(QWidget):
    """Simple collapsible container keeping advanced options hidden by default."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.toggle_btn = QPushButton(f"▸ {title}")
        self.toggle_btn.setStyleSheet(
            "QPushButton { border: none; background: transparent; color: #1B4332; "
            "font-weight: 600; text-align: left; padding: 2px 0; }"
            "QPushButton:hover { color: #2D6A4F; }"
        )
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title = title
        self.toggle_btn.clicked.connect(self.toggle)
        layout.addWidget(self.toggle_btn)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(8, 4, 0, 4)
        self.content_widget.setVisible(False)
        layout.addWidget(self.content_widget)

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self.content_widget.setVisible(expanded)
        prefix = "▾" if expanded else "▸"
        self.toggle_btn.setText(f"{prefix} {self._title}")
