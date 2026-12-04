"""Reusable UI dialogs: exchange rate calculator, simulator, breakdowns, import, edits."""

from __future__ import annotations

import json
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cost_lite.domain import (
    CalculationResult,
    PriceSimulationResult,
    calculate_exchange_rate,
    parse_decimal,
    simulate_from_net_price,
    simulate_from_target_margin,
    simulate_from_target_markup,
)
from cost_lite.persistence import (
    ProductHistoryEntry,
    ProductRecord,
    PurchaseRevisionInfo,
    ScenarioRepository,
)
from cost_lite.services import CatalogImportPreview, PurchaseLineImportPreview
from cost_lite.utils.formatting import (
    format_clp,
    format_currency,
    format_decimal_es,
    format_percent,
)


class ExchangeRateCalculatorDialog(QDialog):
    """Calculate explicit CLP per 1 foreign currency unit from paid/received amounts (RF-04)."""

    def __init__(self, currency: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.currency = currency.strip().upper() or "USD"
        self.calculated_rate: Decimal | None = None

        self.setWindowTitle(f"Calculadora de tipo de cambio ({self.currency})")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        intro = QLabel(
            f"Ingresa cuánto pagaste en CLP y cuántas unidades de {self.currency} recibiste.\n"
            f"Fórmula: Tipo de cambio = CLP entregados / {self.currency} recibidos."
        )
        intro.setWordWrap(True)
        intro.setObjectName("MutedText")
        layout.addWidget(intro)

        form = QFormLayout()
        self.clp_input = QLineEdit()
        self.clp_input.setPlaceholderText("Ej: 80000")
        self.foreign_input = QLineEdit()
        self.foreign_input.setPlaceholderText(f"Ej: 100000 {self.currency}")
        form.addRow("Monto pagado (CLP):", self.clp_input)
        form.addRow(f"Monto recibido ({self.currency}):", self.foreign_input)
        layout.addLayout(form)

        self.result_label = QLabel("Tipo de cambio calculado: —")
        self.result_label.setStyleSheet("font-size: 14px; font-weight: 700; color: #1B4332;")
        layout.addWidget(self.result_label)

        self.error_label = QLabel("")
        self.error_label.setObjectName("ErrorBanner")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_btn.setText("Aplicar tipo de cambio")
        self.ok_btn.setProperty("primary", True)
        self.ok_btn.setEnabled(False)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.clp_input.textChanged.connect(self._recalculate)
        self.foreign_input.textChanged.connect(self._recalculate)

    def _recalculate(self) -> None:
        raw_clp = self.clp_input.text().strip()
        raw_for = self.foreign_input.text().strip()
        if not raw_clp or not raw_for:
            self.calculated_rate = None
            self.result_label.setText("Tipo de cambio calculado: —")
            self.error_label.setVisible(False)
            self.ok_btn.setEnabled(False)
            return

        try:
            clp_val = parse_decimal(raw_clp)
            for_val = parse_decimal(raw_for)
            assert clp_val is not None and for_val is not None
            rate = calculate_exchange_rate(clp_val, for_val)
        except ValueError as exc:
            self.calculated_rate = None
            self.result_label.setText("Tipo de cambio calculado: —")
            self.error_label.setText(str(exc))
            self.error_label.setVisible(True)
            self.ok_btn.setEnabled(False)
            return

        self.calculated_rate = rate
        self.error_label.setVisible(False)
        self.result_label.setText(
            f"Tipo de cambio: {format_decimal_es(rate, 6)} CLP por 1 {self.currency}"
        )
        self.ok_btn.setEnabled(True)


class ExpenseBreakdownDialog(QDialog):
    """Show detailed per-expense allocation breakdown for one or all lines (RF-06)."""

    def __init__(
        self,
        calc_result: CalculationResult,
        line_index: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Desglose de gastos asignados")
        self.resize(700, 420)

        layout = QVBoxLayout(self)
        lines = (
            [ln for ln in calc_result.lines if ln.line_index == line_index]
            if line_index is not None
            else calc_result.lines
        )

        header = QLabel(
            f"Detalle de distribución para: {lines[0].product_name}"
            if line_index is not None and lines
            else "Detalle completo de gastos asignados por producto"
        )
        header.setObjectName("SectionTitle")
        layout.addWidget(header)

        table = QTableWidget()
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(
            ["Producto", "Gasto", "Descripción", "Método de reparto", "Asignado CLP"]
        )
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)

        rows: list[tuple[str, str, str, str, Decimal]] = []
        total_alloc = Decimal("0")
        for ln in lines:
            for br in ln.expense_breakdowns:
                rows.append(
                    (
                        ln.product_name,
                        br.category,
                        br.description or "—",
                        br.allocation_method.label_es,
                        br.allocated_clp,
                    )
                )
                total_alloc += br.allocated_clp

        table.setRowCount(len(rows))
        for r_idx, (pname, cat, desc, method, alloc) in enumerate(rows):
            table.setItem(r_idx, 0, QTableWidgetItem(pname))
            table.setItem(r_idx, 1, QTableWidgetItem(cat))
            table.setItem(r_idx, 2, QTableWidgetItem(desc))
            table.setItem(r_idx, 3, QTableWidgetItem(method))
            amt_item = QTableWidgetItem(format_clp(alloc))
            amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(r_idx, 4, amt_item)

        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)

        summary = QLabel(f"Total gastos asignados mostrados: {format_clp(total_alloc)}")
        summary.setStyleSheet("font-weight: 700; color: #1B4332;")
        layout.addWidget(summary)

        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class PriceSimulatorDialog(QDialog):
    """Commercial price simulator clearly distinguishing gross margin and markup (RF-07)."""

    def __init__(
        self,
        items: list[tuple[str, Decimal, str | None]],
        scenario_repo: ScenarioRepository | None = None,
        purchase_id: str | None = None,
        initial_index: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.items = items  # list of (product_name, unit_cost_clp, product_id)
        self.scenario_repo = scenario_repo
        self.purchase_id = purchase_id
        self.current_result: PriceSimulationResult | None = None

        self.setWindowTitle("Simulador de precios comerciales")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        note = QLabel(
            "Simulación comercial referencial: calcula ganancia bruta, margen bruto (sobre venta) "
            "y markup (sobre costo). No modifica el costo histórico guardado."
        )
        note.setWordWrap(True)
        note.setObjectName("InfoBanner")
        layout.addWidget(note)

        # Product selector
        form_top = QFormLayout()
        self.product_combo = QComboBox()
        for name, cost, _ in items:
            self.product_combo.addItem(f"{name}  —  Costo unit.: {format_clp(cost, 2)}")
        if 0 <= initial_index < len(items):
            self.product_combo.setCurrentIndex(initial_index)
        form_top.addRow("Producto:", self.product_combo)

        self.unit_cost_label = QLabel("—")
        self.unit_cost_label.setStyleSheet("font-weight: 700; font-size: 14px; color: #111827;")
        form_top.addRow("Costo unitario real (CLP):", self.unit_cost_label)
        layout.addLayout(form_top)

        # Simulation mode radio buttons
        mode_card = QFrame()
        mode_card.setObjectName("Card")
        mode_layout = QVBoxLayout(mode_card)
        mode_layout.setContentsMargins(12, 10, 12, 10)

        self.rb_net_price = QRadioButton("Calcular desde precio de venta neto (CLP)")
        self.rb_margin = QRadioButton("Calcular precio desde margen bruto objetivo (%)")
        self.rb_markup = QRadioButton("Calcular precio desde markup objetivo (%)")
        self.rb_margin.setChecked(True)

        mode_layout.addWidget(self.rb_net_price)
        mode_layout.addWidget(self.rb_margin)
        mode_layout.addWidget(self.rb_markup)

        input_row = QHBoxLayout()
        self.input_label = QLabel("Margen objetivo (%):")
        self.value_input = QLineEdit("35")
        self.value_input.setPlaceholderText("Ingresa valor")
        input_row.addWidget(self.input_label)
        input_row.addWidget(self.value_input)
        mode_layout.addLayout(input_row)
        layout.addWidget(mode_card)

        # Results card
        res_card = QFrame()
        res_card.setObjectName("Card")
        res_form = QFormLayout(res_card)
        res_form.setContentsMargins(14, 12, 14, 12)
        res_form.setSpacing(8)

        self.out_price = QLabel("—")
        self.out_price.setStyleSheet("font-size: 16px; font-weight: 700; color: #1B4332;")
        self.out_profit = QLabel("—")
        self.out_profit.setStyleSheet("font-weight: 600;")
        self.out_margin = QLabel("—")
        self.out_markup = QLabel("—")

        res_form.addRow("Precio de venta neto sugerido:", self.out_price)
        res_form.addRow(
            "Ganancia bruta unitaria (antes de gastos fijos/impuestos):", self.out_profit
        )
        res_form.addRow("Margen bruto (ganancia / precio venta):", self.out_margin)
        res_form.addRow("Markup (ganancia / costo unitario):", self.out_markup)
        layout.addWidget(res_card)

        self.error_label = QLabel("")
        self.error_label.setObjectName("ErrorBanner")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        # Bottom actions
        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("Guardar escenario")
        self.save_btn.setProperty("primary", True)
        self.save_btn.setVisible(self.scenario_repo is not None)
        self.save_btn.clicked.connect(self._save_scenario)
        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.save_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.product_combo.currentIndexChanged.connect(self._on_mode_or_input_change)
        self.rb_net_price.toggled.connect(self._on_mode_changed)
        self.rb_margin.toggled.connect(self._on_mode_changed)
        self.rb_markup.toggled.connect(self._on_mode_changed)
        self.value_input.textChanged.connect(self._recalculate)

        self._on_mode_changed()

    def _current_item(self) -> tuple[str, Decimal, str | None]:
        idx = max(0, self.product_combo.currentIndex())
        return self.items[idx]

    def _on_mode_changed(self) -> None:
        if self.rb_net_price.isChecked():
            self.input_label.setText("Precio de venta neto (CLP):")
        elif self.rb_margin.isChecked():
            self.input_label.setText("Margen bruto objetivo (%):")
        else:
            self.input_label.setText("Markup objetivo (%):")
        self._recalculate()

    def _on_mode_or_input_change(self) -> None:
        self._recalculate()

    def _recalculate(self) -> None:
        if not self.items:
            return
        _, cost, _ = self._current_item()
        self.unit_cost_label.setText(format_clp(cost, 2))

        raw = self.value_input.text().strip()
        if not raw:
            self._clear_result("Ingresa un valor para simular.")
            return

        try:
            val = parse_decimal(raw)
            assert val is not None
            if self.rb_net_price.isChecked():
                sim = simulate_from_net_price(cost, val)
            elif self.rb_margin.isChecked():
                sim = simulate_from_target_margin(cost, val)
            else:
                sim = simulate_from_target_markup(cost, val)
        except ValueError as exc:
            self._clear_result(str(exc))
            return

        self.current_result = sim
        self.error_label.setVisible(False)
        self.out_price.setText(format_clp(sim.net_sale_price_clp, 2))
        self.out_profit.setText(format_clp(sim.gross_profit_clp, 2))
        self.out_margin.setText(format_percent(sim.gross_margin_percent))
        self.out_markup.setText(format_percent(sim.markup_percent))
        self.save_btn.setEnabled(True)

    def _clear_result(self, err_msg: str) -> None:
        self.current_result = None
        self.out_price.setText("—")
        self.out_profit.setText("—")
        self.out_margin.setText("—")
        self.out_markup.setText("—")
        self.error_label.setText(err_msg)
        self.error_label.setVisible(True)
        self.save_btn.setEnabled(False)

    def _save_scenario(self) -> None:
        if not self.scenario_repo or not self.current_result:
            return
        name, _, pid = self._current_item()
        self.scenario_repo.save(
            product_name=name,
            simulation=self.current_result,
            purchase_id=self.purchase_id,
            product_id=pid,
        )
        QMessageBox.information(
            self,
            "Escenario guardado",
            f"Se guardó el escenario comercial para '{name}'.",
        )


class ExcelImportPreviewDialog(QDialog):
    """Preview and confirm Excel import with row-level error reporting (RF-10)."""

    def __init__(
        self,
        preview: PurchaseLineImportPreview | CatalogImportPreview,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.preview = preview
        self.setWindowTitle("Vista previa de importación Excel")
        self.resize(760, 480)

        layout = QVBoxLayout(self)

        status = QLabel()
        if preview.is_valid:
            count = (
                len(preview.lines)
                if isinstance(preview, PurchaseLineImportPreview)
                else len(preview.rows)
            )
            status.setObjectName("InfoBanner")
            status.setText(
                f"Archivo válido: se importarán {count} filas desde '{preview.source_path.name}'."
            )
        else:
            status.setObjectName("ErrorBanner")
            status.setText(
                f"Se encontraron {len(preview.errors)} errores en '{preview.source_path.name}'. "
                "Corrige el archivo Excel antes de importar (no se aplican cambios parciales)."
            )
        status.setWordWrap(True)
        layout.addWidget(status)

        # Preview valid rows table
        table = QTableWidget()
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)

        if isinstance(preview, PurchaseLineImportPreview):
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels(
                ["Nombre", "Cantidad", "Precio unit.", "Moneda", "SKU", "Categoría"]
            )
            table.setRowCount(len(preview.lines))
            for idx, ln in enumerate(preview.lines):
                table.setItem(idx, 0, QTableWidgetItem(ln.product_name))
                table.setItem(idx, 1, QTableWidgetItem(format_decimal_es(ln.quantity, 4)))
                table.setItem(idx, 2, QTableWidgetItem(format_decimal_es(ln.unit_price, 4)))
                table.setItem(idx, 3, QTableWidgetItem(ln.currency))
                table.setItem(idx, 4, QTableWidgetItem(ln.sku or "—"))
                table.setItem(idx, 5, QTableWidgetItem(ln.category or "—"))
        else:
            table.setColumnCount(5)
            table.setHorizontalHeaderLabels(["Fila", "Nombre", "SKU", "Categoría", "Unidad"])
            table.setRowCount(len(preview.rows))
            for idx, row in enumerate(preview.rows):
                table.setItem(idx, 0, QTableWidgetItem(str(row.row_number)))
                table.setItem(idx, 1, QTableWidgetItem(row.name))
                table.setItem(idx, 2, QTableWidgetItem(row.sku or "—"))
                table.setItem(idx, 3, QTableWidgetItem(row.category or "—"))
                table.setItem(idx, 4, QTableWidgetItem(row.default_unit))

        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)

        if preview.errors:
            err_title = QLabel("Detalle de errores por fila:")
            err_title.setObjectName("SectionTitle")
            layout.addWidget(err_title)
            err_box = QPlainTextEdit()
            err_box.setReadOnly(True)
            err_box.setMaximumHeight(130)
            err_box.setPlainText(
                "\n".join(f"Fila {e.row_number}: {e.message}" for e in preview.errors)
            )
            layout.addWidget(err_box)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("Confirmar importación")
        ok_btn.setProperty("primary", True)
        ok_btn.setEnabled(preview.is_valid)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ProductEditDialog(QDialog):
    """Create or edit a catalog product and view its historical purchases (RF-09)."""

    def __init__(
        self,
        product: ProductRecord | None = None,
        history: list[ProductHistoryEntry] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.product = product
        self.setWindowTitle("Editar producto" if product else "Nuevo producto")
        self.resize(620, 480 if product else 340)

        layout = QVBoxLayout(self)

        if product:
            note = QLabel(
                "Editar estos datos actualiza el catálogo sin modificar los nombres ni "
                "costos históricos de compras ya guardadas."
            )
            note.setWordWrap(True)
            note.setObjectName("InfoBanner")
            layout.addWidget(note)

        form = QFormLayout()
        self.name_edit = QLineEdit(product.name if product else "")
        self.sku_edit = QLineEdit(product.sku or "" if product else "")
        self.sku_edit.setPlaceholderText("Opcional (debe ser único si se informa)")
        self.category_edit = QLineEdit(product.category if product else "")
        self.supplier_edit = QLineEdit(product.default_supplier if product else "")
        self.unit_edit = QLineEdit(product.default_unit if product else "unidad")
        self.weight_edit = QLineEdit(
            str(product.default_unit_weight)
            if product and product.default_unit_weight is not None
            else ""
        )
        self.volume_edit = QLineEdit(
            str(product.default_unit_volume)
            if product and product.default_unit_volume is not None
            else ""
        )
        self.notes_edit = QLineEdit(product.notes if product else "")

        form.addRow("Nombre *:", self.name_edit)
        form.addRow("SKU (opcional):", self.sku_edit)
        form.addRow("Categoría:", self.category_edit)
        form.addRow("Proveedor habitual:", self.supplier_edit)
        form.addRow("Unidad de medida:", self.unit_edit)
        form.addRow("Peso unitario (opcional):", self.weight_edit)
        form.addRow("Volumen unitario (opcional):", self.volume_edit)
        form.addRow("Observaciones:", self.notes_edit)
        layout.addLayout(form)

        if product is not None:
            hist_lbl = QLabel("Historial de compras relacionadas:")
            hist_lbl.setObjectName("SectionTitle")
            layout.addWidget(hist_lbl)

            hist_table = QTableWidget()
            hist_table.setColumnCount(6)
            hist_table.setHorizontalHeaderLabels(
                ["Fecha", "Compra", "Modalidad", "Cant.", "Precio orig.", "Costo unit. CLP"]
            )
            hist_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            hist_table.verticalHeader().setVisible(False)
            entries = history or []
            hist_table.setRowCount(len(entries))
            for idx, entry in enumerate(entries):
                hist_table.setItem(idx, 0, QTableWidgetItem(entry.purchase_date))
                hist_table.setItem(idx, 1, QTableWidgetItem(entry.purchase_name))
                hist_table.setItem(idx, 2, QTableWidgetItem(entry.purchase_type.label_es))
                hist_table.setItem(idx, 3, QTableWidgetItem(format_decimal_es(entry.quantity, 4)))
                hist_table.setItem(
                    idx,
                    4,
                    QTableWidgetItem(format_currency(entry.unit_price_original, entry.currency)),
                )
                hist_table.setItem(idx, 5, QTableWidgetItem(format_clp(entry.unit_cost_clp, 2)))
            hist_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            layout.addWidget(hist_table)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        save_btn.setText("Guardar")
        save_btn.setProperty("primary", True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.parsed_weight: Decimal | None = None
        self.parsed_volume: Decimal | None = None

    def _validate_and_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Dato requerido", "El nombre del producto es obligatorio.")
            return
        try:
            self.parsed_weight = parse_decimal(self.weight_edit.text(), allow_empty=True)
            if self.parsed_weight is not None and self.parsed_weight < 0:
                raise ValueError("El peso unitario no puede ser negativo.")
            self.parsed_volume = parse_decimal(self.volume_edit.text(), allow_empty=True)
            if self.parsed_volume is not None and self.parsed_volume < 0:
                raise ValueError("El volumen unitario no puede ser negativo.")
        except ValueError as exc:
            QMessageBox.warning(self, "Dato inválido", str(exc))
            return
        self.accept()


class RevisionsDialog(QDialog):
    """Display saved revision history for an audited purchase (RF-08)."""

    def __init__(
        self,
        purchase_name: str,
        revisions: list[PurchaseRevisionInfo],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Revisiones — {purchase_name}")
        self.resize(680, 380)

        layout = QVBoxLayout(self)
        title = QLabel(f"Historial de revisiones de '{purchase_name}'")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        table = QTableWidget()
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(
            ["Rev.", "Fecha registro (UTC)", "Nota de cambio", "Productos", "Gastos imp.", "Total"]
        )
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.setRowCount(len(revisions))
        for idx, rev in enumerate(revisions):
            snap = json.loads(rev.snapshot_json)
            totals = snap.get("totals", {})
            table.setItem(idx, 0, QTableWidgetItem(f"v{rev.revision_number}"))
            table.setItem(idx, 1, QTableWidgetItem(rev.created_at.replace("T", " ")))
            table.setItem(idx, 2, QTableWidgetItem(rev.change_note))
            table.setItem(
                idx, 3, QTableWidgetItem(format_clp(Decimal(totals.get("total_products_clp", "0"))))
            )
            table.setItem(
                idx,
                4,
                QTableWidgetItem(
                    format_clp(Decimal(totals.get("total_imputable_expenses_clp", "0")))
                ),
            )
            table.setItem(
                idx,
                5,
                QTableWidgetItem(
                    format_clp(Decimal(totals.get("total_acquisition_cost_clp", "0")))
                ),
            )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)

        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
