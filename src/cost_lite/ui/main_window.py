"""Main application window with 4-section sidebar navigation."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from cost_lite import APP_NAME, __version__
from cost_lite.services import AppContext
from cost_lite.ui.catalog_view import CatalogView
from cost_lite.ui.history_view import HistoryView
from cost_lite.ui.purchase_view import PurchaseView
from cost_lite.ui.settings_view import SettingsView
from cost_lite.utils.paths import get_resource_root


class MainWindow(QMainWindow):
    """Top-level desktop window for La Matería Cost Lite."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.resize(1240, 820)
        self.setMinimumSize(980, 660)

        icon_path = get_resource_root() / "assets" / "app_icon.svg"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        central = QWidget()
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left navigation sidebar
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(215)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 18, 14, 16)
        side_layout.setSpacing(6)

        brand = QLabel("La Matería")
        brand.setObjectName("BrandTitle")
        sub = QLabel(f"Cost Lite · v{__version__}")
        sub.setObjectName("BrandSubtitle")
        side_layout.addWidget(brand)
        side_layout.addWidget(sub)
        side_layout.addSpacing(18)

        self.nav_buttons: list[QPushButton] = []
        nav_labels = [
            "Nueva compra",
            "Historial",
            "Productos",
            "Configuración",
        ]
        for idx, text in enumerate(nav_labels):
            btn = QPushButton(text)
            btn.setProperty("nav", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self.switch_to_page(i))
            self.nav_buttons.append(btn)
            side_layout.addWidget(btn)

        side_layout.addStretch(1)

        mode_hint = QLabel(f"Almacenamiento: {self.ctx.paths.mode.capitalize()}\nOffline · CLP")
        mode_hint.setObjectName("BrandSubtitle")
        side_layout.addWidget(mode_hint)

        # Main stacked views
        self.stack = QStackedWidget()
        self.purchase_view = PurchaseView(self.ctx)
        self.history_view = HistoryView(self.ctx)
        self.catalog_view = CatalogView(self.ctx)
        self.settings_view = SettingsView(self.ctx)

        self.stack.addWidget(self.purchase_view)
        self.stack.addWidget(self.history_view)
        self.stack.addWidget(self.catalog_view)
        self.stack.addWidget(self.settings_view)

        # Cross-view signals
        self.purchase_view.purchase_saved.connect(self._on_purchase_saved)
        self.history_view.open_purchase_requested.connect(self._on_open_purchase_from_history)
        self.catalog_view.catalog_changed.connect(self.purchase_view.refresh_reference_data)
        self.settings_view.settings_changed.connect(self._on_settings_changed)
        self.settings_view.database_restored.connect(self._on_database_restored)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        # Start immediately on "Nueva compra" (Section 18 requirement)
        self.switch_to_page(0)

    def switch_to_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if index == 1:
            self.history_view.refresh()
        elif index == 2:
            self.catalog_view.refresh()
        elif index == 3:
            self.settings_view.refresh()

    def _on_purchase_saved(self, _purchase_id: str) -> None:
        self.history_view.refresh()
        self.catalog_view.refresh()

    def _on_open_purchase_from_history(self, purchase_id: str, as_draft: bool) -> None:
        if self.purchase_view.is_dirty():
            ans = QMessageBox.question(
                self,
                "Cambios sin guardar",
                "Hay cambios sin guardar en 'Nueva compra'. ¿Deseas reemplazarlos?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        record = (
            self.ctx.purchases.duplicate_as_draft(purchase_id)
            if as_draft
            else (self.ctx.purchases.get_purchase(purchase_id))
        )
        if not record:
            QMessageBox.warning(self, "No encontrada", "No se pudo cargar la compra seleccionada.")
            return
        self.purchase_view.load_purchase(record, as_draft=as_draft)
        self.switch_to_page(0)

    def _on_settings_changed(self) -> None:
        self.purchase_view.refresh_reference_data()
        self.purchase_view.recalculate()
        self.catalog_view.refresh()

    def _on_database_restored(self) -> None:
        self.purchase_view.refresh_reference_data()
        self.purchase_view.reset_form()
        self.history_view.refresh()
        self.catalog_view.refresh()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.purchase_view.is_dirty():
            ans = QMessageBox.question(
                self,
                "Salir con cambios sin guardar",
                "Tienes cambios sin guardar en la compra actual. ¿Seguro que deseas salir?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        event.accept()
