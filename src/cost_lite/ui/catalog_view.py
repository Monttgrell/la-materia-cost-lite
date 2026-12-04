"""Simple product catalog screen (RF-09)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cost_lite.persistence import ProductRecord
from cost_lite.services import AppContext, ExcelService
from cost_lite.ui.dialogs import (
    ExcelImportPreviewDialog,
    PriceSimulatorDialog,
    ProductEditDialog,
)
from cost_lite.ui.styles import SectionCard
from cost_lite.utils.formatting import format_clp


class CatalogView(QWidget):
    """Simple product catalog showing last known cost and purchase history."""

    catalog_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._products: list[ProductRecord] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)

        # Header
        top = QHBoxLayout()
        title = QLabel("Productos (Catálogo simple)")
        title.setObjectName("PageTitle")

        btn_new = QPushButton("+ Nuevo producto")
        btn_new.setProperty("primary", True)
        btn_new.clicked.connect(self._create_product)

        btn_import = QPushButton("Importar Excel")
        btn_import.clicked.connect(self._import_catalog)

        btn_tpl = QPushButton("Plantilla Excel")
        btn_tpl.clicked.connect(self._download_template)

        btn_export = QPushButton("Exportar catálogo")
        btn_export.clicked.connect(self._export_catalog)

        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(btn_tpl)
        top.addWidget(btn_import)
        top.addWidget(btn_export)
        top.addWidget(btn_new)
        layout.addLayout(top)

        card = SectionCard(
            "",
            "Los productos se registran automáticamente al guardar compras. "
            "Editar aquí no altera compras históricas.",
        )

        # Search
        srow = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por nombre, SKU o categoría...")
        self.search_edit.textChanged.connect(self.refresh)
        srow.addWidget(self.search_edit)
        card.main_layout.addLayout(srow)

        self.empty_label = QLabel(
            "Aún no hay productos registrados. Aparecerán automáticamente "
            "al guardar tu primera compra."
        )
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setVisible(False)
        card.main_layout.addWidget(self.empty_label)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [
                "Nombre",
                "SKU",
                "Categoría",
                "Unidad",
                "Último costo unit. CLP",
                "Fecha último costo",
                "Compras",
            ]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self._edit_selected)
        self.table.itemSelectionChanged.connect(self._update_buttons)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, 7):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        card.main_layout.addWidget(self.table)

        # Row actions
        arow = QHBoxLayout()
        self.btn_edit = QPushButton("Editar / Ver historial")
        self.btn_edit.setProperty("primary", True)
        self.btn_edit.clicked.connect(self._edit_selected)

        self.btn_simulate = QPushButton("Simular precio")
        self.btn_simulate.clicked.connect(self._simulate_selected)

        self.btn_delete = QPushButton("Eliminar del catálogo")
        self.btn_delete.setProperty("danger", True)
        self.btn_delete.clicked.connect(self._delete_selected)

        arow.addWidget(self.btn_edit)
        arow.addWidget(self.btn_simulate)
        arow.addStretch(1)
        arow.addWidget(self.btn_delete)
        card.main_layout.addLayout(arow)

        layout.addWidget(card, 1)
        self._update_buttons()

    def refresh(self) -> None:
        self._products = self.ctx.products.list_catalog(self.search_edit.text().strip())
        self.table.setRowCount(len(self._products))
        self.empty_label.setVisible(len(self._products) == 0)

        try:
            unit_decimals = int(self.ctx.settings.get("unit_cost_decimals", "2"))
        except ValueError:
            unit_decimals = 2

        for idx, prod in enumerate(self._products):
            self.table.setItem(idx, 0, QTableWidgetItem(prod.name))
            self.table.setItem(idx, 1, QTableWidgetItem(prod.sku or "—"))
            self.table.setItem(idx, 2, QTableWidgetItem(prod.category or "—"))
            self.table.setItem(idx, 3, QTableWidgetItem(prod.default_unit))

            cost_str = (
                format_clp(prod.last_unit_cost_clp, unit_decimals)
                if prod.last_unit_cost_clp is not None
                else "Sin compras"
            )
            cost_item = QTableWidgetItem(cost_str)
            cost_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(idx, 4, cost_item)

            self.table.setItem(idx, 5, QTableWidgetItem(prod.last_purchase_date or "—"))
            cnt_item = QTableWidgetItem(str(prod.purchase_count))
            cnt_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(idx, 6, cnt_item)

        self._update_buttons()

    def _selected_product(self) -> ProductRecord | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._products):
            return self._products[row]
        return None

    def _update_buttons(self) -> None:
        sel = self._selected_product()
        self.btn_edit.setEnabled(sel is not None)
        self.btn_delete.setEnabled(sel is not None)
        self.btn_simulate.setEnabled(sel is not None and sel.last_unit_cost_clp is not None)

    def _create_product(self) -> None:
        dlg = ProductEditDialog(product=None, parent=self)
        if dlg.exec():
            try:
                self.ctx.products.create(
                    name=dlg.name_edit.text(),
                    sku=dlg.sku_edit.text(),
                    category=dlg.category_edit.text(),
                    default_supplier=dlg.supplier_edit.text(),
                    default_unit=dlg.unit_edit.text(),
                    default_unit_weight=dlg.parsed_weight,
                    default_unit_volume=dlg.parsed_volume,
                    notes=dlg.notes_edit.text(),
                )
            except ValueError as exc:
                QMessageBox.warning(self, "Error al crear producto", str(exc))
                return
            self.refresh()
            self.catalog_changed.emit()

    def _edit_selected(self) -> None:
        prod = self._selected_product()
        if not prod:
            return
        history = self.ctx.products.get_purchase_history(prod.id)
        dlg = ProductEditDialog(product=prod, history=history, parent=self)
        if dlg.exec():
            try:
                self.ctx.products.update(
                    product_id=prod.id,
                    name=dlg.name_edit.text(),
                    sku=dlg.sku_edit.text(),
                    category=dlg.category_edit.text(),
                    default_supplier=dlg.supplier_edit.text(),
                    default_unit=dlg.unit_edit.text(),
                    default_unit_weight=dlg.parsed_weight,
                    default_unit_volume=dlg.parsed_volume,
                    notes=dlg.notes_edit.text(),
                )
            except ValueError as exc:
                QMessageBox.warning(self, "Error al actualizar producto", str(exc))
                return
            self.refresh()
            self.catalog_changed.emit()

    def _simulate_selected(self) -> None:
        prod = self._selected_product()
        if not prod or prod.last_unit_cost_clp is None:
            return
        dlg = PriceSimulatorDialog(
            items=[(prod.name, prod.last_unit_cost_clp, prod.id)],
            scenario_repo=self.ctx.scenarios,
            parent=self,
        )
        dlg.exec()

    def _delete_selected(self) -> None:
        prod = self._selected_product()
        if not prod:
            return
        ans = QMessageBox.question(
            self,
            "Eliminar producto del catálogo",
            f"¿Eliminar '{prod.name}' del catálogo?\n"
            "Las compras históricas ya guardadas conservarán sus datos originales intactos.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.products.delete(prod.id)
        self.refresh()
        self.catalog_changed.emit()

    def _download_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar plantilla de productos",
            str(self.ctx.paths.exports_dir / "plantilla_productos.xlsx"),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            saved = ExcelService.create_products_template(Path(path))
            QMessageBox.information(self, "Plantilla guardada", f"Archivo creado en:\n{saved}")
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def _import_catalog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar productos al catálogo",
            str(self.ctx.paths.exports_dir),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            preview = ExcelService.preview_catalog_excel(Path(path), self.ctx.products)
        except Exception as exc:
            QMessageBox.critical(self, "Error al leer Excel", str(exc))
            return

        dlg = ExcelImportPreviewDialog(preview, self)
        if dlg.exec() and preview.is_valid:
            try:
                count = ExcelService.commit_catalog_import(preview, self.ctx.db)
            except Exception as exc:
                QMessageBox.critical(self, "Error en importación", str(exc))
                return
            self.refresh()
            self.catalog_changed.emit()
            QMessageBox.information(
                self,
                "Importación completada",
                f"Se importaron {count} productos al catálogo.",
            )

    def _export_catalog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar catálogo de productos",
            str(self.ctx.paths.exports_dir / "catalogo_productos.xlsx"),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            saved = ExcelService.export_catalog(self._products, Path(path))
            QMessageBox.information(
                self, "Exportación completada", f"Archivo guardado en:\n{saved}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al exportar", str(exc))
