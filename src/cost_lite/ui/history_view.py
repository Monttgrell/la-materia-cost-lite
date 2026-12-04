"""Purchase history screen with search, filtering, duplication, revisions, and export (RF-08)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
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

from cost_lite.domain import PurchaseType
from cost_lite.persistence import PurchaseSummary
from cost_lite.services import AppContext, ExcelService
from cost_lite.ui.dialogs import RevisionsDialog
from cost_lite.ui.styles import SectionCard
from cost_lite.utils.formatting import format_clp


class HistoryView(QWidget):
    """Searchable purchase history supporting direct purchases and external imports."""

    open_purchase_requested = Signal(str, bool)  # (purchase_id, as_draft)

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._summaries: list[PurchaseSummary] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)

        # Header
        top = QHBoxLayout()
        title = QLabel("Historial de compras")
        title.setObjectName("PageTitle")
        btn_export_hist = QPushButton("Exportar historial Excel")
        btn_export_hist.clicked.connect(self._export_history)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(btn_export_hist)
        layout.addLayout(top)

        # Filters card
        filter_card = SectionCard()
        frow = QHBoxLayout()
        frow.setSpacing(10)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(
            "Buscar por nombre de compra, producto, destino o proveedor..."
        )
        self.search_edit.textChanged.connect(self.refresh)

        self.type_combo = QComboBox()
        self.type_combo.addItem("Todas las modalidades", "")
        self.type_combo.addItem(PurchaseType.DIRECT.label_es, PurchaseType.DIRECT.value)
        self.type_combo.addItem(PurchaseType.IMPORT.label_es, PurchaseType.IMPORT.value)
        self.type_combo.currentIndexChanged.connect(self.refresh)

        self.use_dates_chk = QCheckBox("Filtrar fechas")
        self.use_dates_chk.toggled.connect(self._on_date_filter_toggled)

        self.date_from = QDateEdit(QDate.currentDate().addMonths(-3))
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_from.setEnabled(False)
        self.date_from.dateChanged.connect(self.refresh)

        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.setEnabled(False)
        self.date_to.dateChanged.connect(self.refresh)

        self.show_archived_chk = QCheckBox("Mostrar archivadas")
        self.show_archived_chk.toggled.connect(self.refresh)

        frow.addWidget(self.search_edit, 2)
        frow.addWidget(self.type_combo)
        frow.addWidget(self.use_dates_chk)
        frow.addWidget(self.date_from)
        frow.addWidget(QLabel("a"))
        frow.addWidget(self.date_to)
        frow.addWidget(self.show_archived_chk)
        filter_card.main_layout.addLayout(frow)
        layout.addWidget(filter_card)

        # Table card
        table_card = SectionCard()
        self.empty_label = QLabel(
            "Todavía no hay compras guardadas que coincidan con los filtros actuales."
        )
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setVisible(False)
        table_card.main_layout.addWidget(self.empty_label)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            [
                "Fecha",
                "Nombre",
                "Modalidad",
                "Destino / Proveedor",
                "Productos CLP",
                "Gastos (Imput.)",
                "Costo total CLP",
                "Rev.",
                "Estado",
            ]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self._open_selected)
        self.table.itemSelectionChanged.connect(self._update_action_buttons)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for c in (0, 2, 4, 5, 6, 7, 8):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        table_card.main_layout.addWidget(self.table)

        # Action buttons
        act_row = QHBoxLayout()
        self.btn_open = QPushButton("Abrir / Corregir")
        self.btn_open.setProperty("primary", True)
        self.btn_open.clicked.connect(self._open_selected)

        self.btn_duplicate = QPushButton("Duplicar como borrador")
        self.btn_duplicate.clicked.connect(self._duplicate_selected)

        self.btn_revisions = QPushButton("Ver revisiones")
        self.btn_revisions.clicked.connect(self._show_revisions)

        self.btn_export_one = QPushButton("Exportar Excel")
        self.btn_export_one.clicked.connect(self._export_selected)

        self.btn_archive = QPushButton("Archivar")
        self.btn_archive.clicked.connect(self._toggle_archive_selected)

        self.btn_delete = QPushButton("Eliminar")
        self.btn_delete.setProperty("danger", True)
        self.btn_delete.clicked.connect(self._delete_selected)

        act_row.addWidget(self.btn_open)
        act_row.addWidget(self.btn_duplicate)
        act_row.addWidget(self.btn_revisions)
        act_row.addWidget(self.btn_export_one)
        act_row.addStretch(1)
        act_row.addWidget(self.btn_archive)
        act_row.addWidget(self.btn_delete)
        table_card.main_layout.addLayout(act_row)

        layout.addWidget(table_card, 1)
        self._update_action_buttons()

    def _on_date_filter_toggled(self, enabled: bool) -> None:
        self.date_from.setEnabled(enabled)
        self.date_to.setEnabled(enabled)
        self.refresh()

    def refresh(self) -> None:
        raw_ptype = self.type_combo.currentData()
        ptype = PurchaseType(raw_ptype) if raw_ptype else None
        d_from = (
            self.date_from.date().toString("yyyy-MM-dd") if self.use_dates_chk.isChecked() else None
        )
        d_to = (
            self.date_to.date().toString("yyyy-MM-dd") if self.use_dates_chk.isChecked() else None
        )

        self._summaries = self.ctx.purchases.list_purchases(
            search=self.search_edit.text().strip(),
            purchase_type=ptype,
            date_from=d_from,
            date_to=d_to,
            include_archived=self.show_archived_chk.isChecked(),
        )

        self.table.setRowCount(len(self._summaries))
        self.empty_label.setVisible(len(self._summaries) == 0)

        for idx, item in enumerate(self._summaries):
            party = item.supplier or item.destination_or_origin or "—"
            if item.supplier and item.destination_or_origin:
                party = f"{item.supplier} ({item.destination_or_origin})"

            self.table.setItem(idx, 0, QTableWidgetItem(item.purchase_date))
            self.table.setItem(idx, 1, QTableWidgetItem(item.name))
            self.table.setItem(idx, 2, QTableWidgetItem(item.purchase_type.label_es))
            self.table.setItem(idx, 3, QTableWidgetItem(party))

            prod_it = QTableWidgetItem(format_clp(item.total_products_clp))
            prod_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(idx, 4, prod_it)

            exp_text = format_clp(item.total_imputable_expenses_clp)
            if item.total_expenses_clp != item.total_imputable_expenses_clp:
                exp_text += f" (tot. {format_clp(item.total_expenses_clp)})"
            exp_it = QTableWidgetItem(exp_text)
            exp_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(idx, 5, exp_it)

            tot_it = QTableWidgetItem(format_clp(item.total_acquisition_cost_clp))
            tot_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            font = tot_it.font()
            font.setBold(True)
            tot_it.setFont(font)
            self.table.setItem(idx, 6, tot_it)

            self.table.setItem(idx, 7, QTableWidgetItem(f"v{item.current_revision}"))
            self.table.setItem(
                idx,
                8,
                QTableWidgetItem("Archivada" if item.status == "archived" else "Guardada"),
            )

        self._update_action_buttons()

    def _selected_summary(self) -> PurchaseSummary | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._summaries):
            return self._summaries[row]
        return None

    def _update_action_buttons(self) -> None:
        sel = self._selected_summary()
        has_sel = sel is not None
        for btn in (
            self.btn_open,
            self.btn_duplicate,
            self.btn_revisions,
            self.btn_export_one,
            self.btn_archive,
            self.btn_delete,
        ):
            btn.setEnabled(has_sel)
        if sel:
            self.btn_archive.setText("Restaurar" if sel.status == "archived" else "Archivar")

    def _open_selected(self) -> None:
        sel = self._selected_summary()
        if sel:
            self.open_purchase_requested.emit(sel.id, False)

    def _duplicate_selected(self) -> None:
        sel = self._selected_summary()
        if sel:
            self.open_purchase_requested.emit(sel.id, True)

    def _show_revisions(self) -> None:
        sel = self._selected_summary()
        if not sel:
            return
        revs = self.ctx.purchases.list_revisions(sel.id)
        dlg = RevisionsDialog(sel.name, revs, self)
        dlg.exec()

    def _export_selected(self) -> None:
        sel = self._selected_summary()
        if not sel:
            return
        record = self.ctx.purchases.get_purchase(sel.id)
        if not record:
            return
        slug = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in record.name)[:40]
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar compra a Excel",
            str(self.ctx.paths.exports_dir / f"{slug or 'compra'}_completa.xlsx"),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            saved = ExcelService.export_purchase_complete(record, Path(path))
            QMessageBox.information(
                self, "Exportación completada", f"Archivo guardado en:\n{saved}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al exportar", str(exc))

    def _export_history(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar historial de compras",
            str(self.ctx.paths.exports_dir / "historial_compras.xlsx"),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            saved = ExcelService.export_history(self._summaries, Path(path))
            QMessageBox.information(
                self, "Exportación completada", f"Archivo guardado en:\n{saved}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al exportar", str(exc))

    def _toggle_archive_selected(self) -> None:
        sel = self._selected_summary()
        if not sel:
            return
        if sel.status == "archived":
            self.ctx.purchases.unarchive_purchase(sel.id)
        else:
            ans = QMessageBox.question(
                self,
                "Archivar compra",
                f"¿Deseas archivar la compra '{sel.name}'?\n"
                "Se ocultará del historial principal pero podrá consultarse "
                "marcando 'Mostrar archivadas'.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            self.ctx.purchases.archive_purchase(sel.id)
        self.refresh()

    def _delete_selected(self) -> None:
        sel = self._selected_summary()
        if not sel:
            return
        ans = QMessageBox.warning(
            self,
            "Confirmar eliminación definitiva",
            f"¿Eliminar definitivamente la compra '{sel.name}' y todas sus revisiones?\n"
            "Esta acción no se puede deshacer (puedes usar 'Archivar' para conservar el registro).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.purchases.delete_purchase(sel.id)
        self.refresh()
