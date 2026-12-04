"""Integrated 'Nueva compra' view supporting Direct purchases and External imports."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateEdit,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cost_lite.domain import (
    BASE_CURRENCY,
    AllocationMethod,
    CalculationResult,
    ExpenseInput,
    PurchaseCalculationInput,
    PurchaseLineInput,
    PurchaseType,
    calculate_purchase,
    normalize_currency,
    parse_decimal,
    unit_price_from_line_total,
)
from cost_lite.persistence import ProductRecord, PurchaseRecord
from cost_lite.services import AppContext, ExcelService
from cost_lite.ui.dialogs import (
    ExcelImportPreviewDialog,
    ExchangeRateCalculatorDialog,
    ExpenseBreakdownDialog,
    PriceSimulatorDialog,
)
from cost_lite.ui.styles import CollapsibleSection, KpiCard, SectionCard
from cost_lite.utils.formatting import (
    find_similar_names,
    format_clp,
    format_currency,
    format_decimal_es,
)

# Product table column indices
COL_NAME = 0
COL_QTY = 1
COL_UNIT_PRICE = 2
COL_LINE_TOTAL = 3
COL_CURRENCY = 4
COL_RATE = 5
COL_SKU = 6
COL_UNIT = 7
COL_CATEGORY = 8
COL_SUPPLIER = 9
COL_WEIGHT = 10
COL_VOLUME = 11
COL_NOTES = 12
PRODUCT_COLS = 13

ADVANCED_PRODUCT_COLS = (
    COL_SKU,
    COL_UNIT,
    COL_CATEGORY,
    COL_SUPPLIER,
    COL_WEIGHT,
    COL_VOLUME,
    COL_NOTES,
)

# Expense table column indices
ECOL_CATEGORY = 0
ECOL_AMOUNT = 1
ECOL_CURRENCY = 2
ECOL_RATE = 3
ECOL_INCLUDED = 4
ECOL_PERCENT = 5
ECOL_METHOD = 6
ECOL_DESC = 7
EXPENSE_COLS = 8


class ProductCompleterDelegate(QStyledItemDelegate):
    """Inline QLineEdit editor with autocomplete from existing catalog product names."""

    def __init__(self, get_names_fn, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._get_names_fn = get_names_fn

    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        completer = QCompleter(self._get_names_fn(), editor)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        editor.setCompleter(completer)
        return editor


class PurchaseView(QWidget):
    """Integrated screen for creating/editing Direct purchases and External imports."""

    purchase_saved = Signal(str)

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._syncing = False
        self._dirty = False
        self._editing_purchase_id: str | None = None
        self._editing_revision: int = 1
        self._current_type = PurchaseType.DIRECT
        self._last_calc: CalculationResult | None = None
        self._catalog_by_lower_name: dict[str, ProductRecord] = {}
        self._catalog_names: list[str] = []

        self._build_ui()
        self.refresh_reference_data()
        self.reset_form()

    def is_dirty(self) -> bool:
        return self._dirty

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 18, 20, 24)
        layout.setSpacing(14)

        # Page Header
        top_bar = QHBoxLayout()
        self.title_label = QLabel("Nueva compra")
        self.title_label.setObjectName("PageTitle")
        self.editing_badge = QLabel("")
        self.editing_badge.setObjectName("InfoBanner")
        self.editing_badge.setVisible(False)
        self.new_btn = QPushButton("Limpiar / Nueva compra")
        self.new_btn.clicked.connect(self._on_new_clicked)
        top_bar.addWidget(self.title_label)
        top_bar.addSpacing(10)
        top_bar.addWidget(self.editing_badge)
        top_bar.addStretch(1)
        top_bar.addWidget(self.new_btn)
        layout.addLayout(top_bar)

        # Section A: Información general
        self._build_general_section(layout)

        # Section B: Productos
        self._build_products_section(layout)

        # Section C: Gastos asociados
        self._build_expenses_section(layout)

        # Section D & E: Resultados automáticos y acciones
        self._build_results_section(layout)

        layout.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _build_general_section(self, parent_layout: QVBoxLayout) -> None:
        card = SectionCard("A. Información general", "Datos básicos de la compra o viaje")

        # Mode switcher
        mode_row = QHBoxLayout()
        self.btn_direct = QPushButton("Compra directa / Viaje de abastecimiento")
        self.btn_direct.setCheckable(True)
        self.btn_direct.setChecked(True)
        self.btn_direct.setProperty("modeTab", True)

        self.btn_import = QPushButton("Importación externa")
        self.btn_import.setCheckable(True)
        self.btn_import.setProperty("modeTab", True)

        self.btn_direct.clicked.connect(lambda: self._set_purchase_type(PurchaseType.DIRECT))
        self.btn_import.clicked.connect(lambda: self._set_purchase_type(PurchaseType.IMPORT))

        mode_row.addWidget(self.btn_direct)
        mode_row.addWidget(self.btn_import)
        mode_row.addStretch(1)
        card.main_layout.addLayout(mode_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ej: Viaje Mendoza abril / Importación proveedor X")
        self.name_edit.textChanged.connect(self._mark_dirty_and_recalc)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.dateChanged.connect(self._mark_dirty_and_recalc)

        self.destination_label = QLabel("Destino / País:")
        self.destination_edit = QLineEdit()
        self.destination_edit.setPlaceholderText("Ej: Mendoza, Argentina / Santiago")
        self.destination_edit.textChanged.connect(self._mark_dirty)

        self.supplier_label = QLabel("Proveedor (opcional):")
        self.supplier_edit = QLineEdit()
        self.supplier_edit.setPlaceholderText("Opcional")
        self.supplier_edit.textChanged.connect(self._mark_dirty)

        self.currency_combo = QComboBox()
        self.currency_combo.setEditable(True)
        self.currency_combo.currentTextChanged.connect(self._on_default_currency_changed)

        rate_box = QHBoxLayout()
        rate_box.setContentsMargins(0, 0, 0, 0)
        rate_box.setSpacing(6)
        self.rate_edit = QLineEdit("1")
        self.rate_edit.setPlaceholderText("CLP por 1 unidad")
        self.rate_edit.textChanged.connect(self._mark_dirty_and_recalc)
        self.calc_rate_btn = QPushButton("Calcular TC")
        self.calc_rate_btn.setToolTip("Calcular tipo de cambio desde monto en CLP y monto recibido")
        self.calc_rate_btn.clicked.connect(self._open_rate_calculator)
        rate_box.addWidget(self.rate_edit, 1)
        rate_box.addWidget(self.calc_rate_btn)

        grid.addWidget(QLabel("Nombre de la compra *:"), 0, 0)
        grid.addWidget(self.name_edit, 0, 1, 1, 3)
        grid.addWidget(QLabel("Fecha *:"), 0, 4)
        grid.addWidget(self.date_edit, 0, 5)

        grid.addWidget(self.destination_label, 1, 0)
        grid.addWidget(self.destination_edit, 1, 1)
        grid.addWidget(self.supplier_label, 1, 2)
        grid.addWidget(self.supplier_edit, 1, 3)
        grid.addWidget(QLabel("Moneda principal:"), 1, 4)
        grid.addWidget(self.currency_combo, 1, 5)

        grid.addWidget(QLabel("Tipo de cambio (CLP):"), 2, 4)
        grid.addLayout(rate_box, 2, 5)

        card.main_layout.addLayout(grid)

        # Collapsible advanced general options
        self.adv_general = CollapsibleSection("Opciones avanzadas (prorrateo y observaciones)")
        adv_grid = QGridLayout()
        adv_grid.setHorizontalSpacing(14)

        self.allocation_combo = QComboBox()
        for method in AllocationMethod:
            self.allocation_combo.addItem(method.label_es, method.value)
        self.allocation_combo.currentIndexChanged.connect(self._mark_dirty_and_recalc)

        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("Observaciones opcionales de la compra...")
        self.notes_edit.textChanged.connect(self._mark_dirty)

        adv_grid.addWidget(QLabel("Prorrateo predeterminado:"), 0, 0)
        adv_grid.addWidget(self.allocation_combo, 0, 1)
        adv_grid.addWidget(QLabel("Observaciones:"), 0, 2)
        adv_grid.addWidget(self.notes_edit, 0, 3)
        adv_grid.setColumnStretch(3, 1)
        self.adv_general.content_layout.addLayout(adv_grid)
        card.main_layout.addWidget(self.adv_general)

        parent_layout.addWidget(card)

    def _build_products_section(self, parent_layout: QVBoxLayout) -> None:
        card = SectionCard(
            "B. Productos comprados",
            "Identifica por nombre; SKU opcional. Puedes editar precio unitario o total de línea.",
        )

        # Toolbar
        bar = QHBoxLayout()
        btn_add = QPushButton("+ Agregar producto")
        btn_add.setProperty("primary", True)
        btn_add.clicked.connect(self.add_empty_product_row)

        btn_dup = QPushButton("Duplicar fila")
        btn_dup.clicked.connect(self._duplicate_selected_product)

        btn_del = QPushButton("Eliminar fila")
        btn_del.setProperty("danger", True)
        btn_del.clicked.connect(self._delete_selected_product)

        btn_paste = QPushButton("Pegar desde Excel")
        btn_paste.setToolTip("Pega filas copiadas desde Excel (Nombre, Cantidad, Precio)")
        btn_paste.clicked.connect(self._paste_products_from_clipboard)

        btn_import = QPushButton("Importar Excel")
        btn_import.clicked.connect(self._import_lines_from_excel)

        btn_tpl = QPushButton("Descargar plantilla")
        btn_tpl.clicked.connect(self._download_template)

        self.show_adv_cols_chk = QCheckBox("Columnas avanzadas (SKU, unidad, peso, volumen)")
        self.show_adv_cols_chk.toggled.connect(self._toggle_advanced_product_columns)

        bar.addWidget(btn_add)
        bar.addWidget(btn_dup)
        bar.addWidget(btn_del)
        bar.addSpacing(8)
        bar.addWidget(btn_paste)
        bar.addWidget(btn_import)
        bar.addWidget(btn_tpl)
        bar.addStretch(1)
        bar.addWidget(self.show_adv_cols_chk)
        card.main_layout.addLayout(bar)

        # Similarity warning banner
        self.similarity_banner = QLabel("")
        self.similarity_banner.setObjectName("WarningBanner")
        self.similarity_banner.setWordWrap(True)
        self.similarity_banner.setVisible(False)
        card.main_layout.addWidget(self.similarity_banner)

        # Editable products table
        self.products_table = QTableWidget(0, PRODUCT_COLS)
        self.products_table.setHorizontalHeaderLabels(
            [
                "Producto *",
                "Cantidad *",
                "Precio unit.",
                "Total línea",
                "Moneda",
                "TC (opc.)",
                "SKU (opc.)",
                "Unidad",
                "Categoría",
                "Proveedor",
                "Peso unit.",
                "Volumen unit.",
                "Obs.",
            ]
        )
        self.products_table.setAlternatingRowColors(True)
        self.products_table.verticalHeader().setVisible(False)
        self.products_table.setMinimumHeight(180)
        self.products_table.setItemDelegateForColumn(
            COL_NAME, ProductCompleterDelegate(lambda: self._catalog_names, self.products_table)
        )
        self.products_table.itemChanged.connect(self._on_product_item_changed)

        hdr = self.products_table.horizontalHeader()
        hdr.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        for col in range(1, PRODUCT_COLS):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        self.products_table.setColumnWidth(COL_QTY, 85)
        self.products_table.setColumnWidth(COL_UNIT_PRICE, 110)
        self.products_table.setColumnWidth(COL_LINE_TOTAL, 115)
        self.products_table.setColumnWidth(COL_CURRENCY, 78)
        self.products_table.setColumnWidth(COL_RATE, 85)

        self._toggle_advanced_product_columns(False)
        card.main_layout.addWidget(self.products_table)
        parent_layout.addWidget(card)

    def _build_expenses_section(self, parent_layout: QVBoxLayout) -> None:
        card = SectionCard(
            "C. Gastos asociados",
            "Agrega gastos del viaje o importación; puedes excluir gastos personales o imputar %.",
        )

        # Quick category chips container
        self.chips_layout = QHBoxLayout()
        self.chips_layout.setSpacing(6)
        card.main_layout.addLayout(self.chips_layout)

        # Toolbar
        bar = QHBoxLayout()
        btn_add = QPushButton("+ Agregar gasto")
        btn_add.clicked.connect(lambda: self.add_expense_row())
        btn_del = QPushButton("Eliminar gasto")
        btn_del.setProperty("danger", True)
        btn_del.clicked.connect(self._delete_selected_expense)
        self.expense_diff_label = QLabel(
            "Gastos totales: $ 0  |  Imputables: $ 0  |  Excluidos: $ 0"
        )
        self.expense_diff_label.setObjectName("MutedText")

        bar.addWidget(btn_add)
        bar.addWidget(btn_del)
        bar.addStretch(1)
        bar.addWidget(self.expense_diff_label)
        card.main_layout.addLayout(bar)

        self.expenses_table = QTableWidget(0, EXPENSE_COLS)
        self.expenses_table.setHorizontalHeaderLabels(
            [
                "Categoría *",
                "Monto *",
                "Moneda",
                "TC (opc.)",
                "Incluir",
                "% Imput.",
                "Método reparto",
                "Descripción (opc.)",
            ]
        )
        self.expenses_table.setAlternatingRowColors(True)
        self.expenses_table.verticalHeader().setVisible(False)
        self.expenses_table.setMinimumHeight(140)
        self.expenses_table.itemChanged.connect(self._on_expense_item_changed)

        ehdr = self.expenses_table.horizontalHeader()
        ehdr.setSectionResizeMode(ECOL_DESC, QHeaderView.ResizeMode.Stretch)
        self.expenses_table.setColumnWidth(ECOL_CATEGORY, 170)
        self.expenses_table.setColumnWidth(ECOL_AMOUNT, 110)
        self.expenses_table.setColumnWidth(ECOL_CURRENCY, 80)
        self.expenses_table.setColumnWidth(ECOL_RATE, 85)
        self.expenses_table.setColumnWidth(ECOL_INCLUDED, 65)
        self.expenses_table.setColumnWidth(ECOL_PERCENT, 80)
        self.expenses_table.setColumnWidth(ECOL_METHOD, 165)

        card.main_layout.addWidget(self.expenses_table)
        parent_layout.addWidget(card)

    def _build_results_section(self, parent_layout: QVBoxLayout) -> None:
        card = SectionCard(
            "D. Resultados automáticos",
            "Se actualizan al instante al modificar productos, gastos o tipos de cambio.",
        )

        # Validation error banner
        self.error_banner = QLabel("")
        self.error_banner.setObjectName("ErrorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.setVisible(False)
        card.main_layout.addWidget(self.error_banner)

        # KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_products = KpiCard("Total productos (CLP)")
        self.kpi_expenses = KpiCard("Gastos totales (CLP)")
        self.kpi_imputable = KpiCard("Gastos imputables (CLP)")
        self.kpi_total = KpiCard("Costo total adquisición (CLP)", accent=True)
        kpi_row.addWidget(self.kpi_products)
        kpi_row.addWidget(self.kpi_expenses)
        kpi_row.addWidget(self.kpi_imputable)
        kpi_row.addWidget(self.kpi_total)
        card.main_layout.addLayout(kpi_row)

        # Results table
        self.results_table = QTableWidget(0, 7)
        self.results_table.setHorizontalHeaderLabels(
            [
                "Producto",
                "Cantidad",
                "Precio origen",
                "Subtotal CLP",
                "Gastos asignados",
                "Costo total CLP",
                "Costo unitario real",
            ]
        )
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.setMinimumHeight(150)
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        card.main_layout.addWidget(self.results_table)

        # Section E: Primary Actions
        actions = QHBoxLayout()
        self.btn_breakdown = QPushButton("Ver desglose de gastos")
        self.btn_breakdown.clicked.connect(self._open_breakdown)

        self.btn_simulate = QPushButton("Simular precios")
        self.btn_simulate.clicked.connect(self._open_simulator)

        self.btn_export = QPushButton("Exportar Excel ▾")
        export_menu = QMenu(self)
        export_menu.addAction("Compra completa (.xlsx)", lambda: self._export_excel("complete"))
        export_menu.addAction("Solo costos unitarios (.xlsx)", lambda: self._export_excel("units"))
        export_menu.addAction("Gastos y prorrateos (.xlsx)", lambda: self._export_excel("expenses"))
        self.btn_export.setMenu(export_menu)

        self.btn_save = QPushButton("Guardar compra")
        self.btn_save.setProperty("primary", True)
        self.btn_save.clicked.connect(self.save_purchase)

        actions.addWidget(self.btn_breakdown)
        actions.addWidget(self.btn_simulate)
        actions.addWidget(self.btn_export)
        actions.addStretch(1)
        actions.addWidget(self.btn_save)
        card.main_layout.addLayout(actions)

        parent_layout.addWidget(card)

    # ------------------------------------------------------------------
    # State & Reference Data
    # ------------------------------------------------------------------
    def refresh_reference_data(self) -> None:
        """Reload catalog names and configured currencies."""
        catalog = self.ctx.products.list_catalog()
        self._catalog_names = [p.name for p in catalog]
        self._catalog_by_lower_name = {p.name.strip().lower(): p for p in catalog}

        current_cur = self.currency_combo.currentText().strip().upper()
        currencies = self.ctx.settings.get_available_currencies()
        self._syncing = True
        try:
            self.currency_combo.clear()
            self.currency_combo.addItems(currencies)
            if current_cur:
                self.currency_combo.setCurrentText(current_cur)
        finally:
            self._syncing = False

    def reset_form(self, purchase_type: PurchaseType | None = None) -> None:
        """Initialize a clean new purchase form using configured defaults."""
        self._syncing = True
        try:
            self._editing_purchase_id = None
            self._editing_revision = 1
            self.title_label.setText("Nueva compra")
            self.editing_badge.setVisible(False)
            self.btn_save.setText("Guardar compra")

            default_cur = self.ctx.settings.get("default_currency", BASE_CURRENCY)
            default_method_str = self.ctx.settings.get(
                "default_allocation_method", AllocationMethod.VALUE.value
            )
            try:
                default_method = AllocationMethod(default_method_str)
            except ValueError:
                default_method = AllocationMethod.VALUE

            self.name_edit.clear()
            self.date_edit.setDate(QDate.currentDate())
            self.destination_edit.clear()
            self.supplier_edit.clear()
            self.notes_edit.clear()
            self.currency_combo.setCurrentText(default_cur)
            self.rate_edit.setText("1" if default_cur == BASE_CURRENCY else "")
            self.rate_edit.setEnabled(default_cur != BASE_CURRENCY)
            self.calc_rate_btn.setEnabled(default_cur != BASE_CURRENCY)

            idx = self.allocation_combo.findData(default_method.value)
            if idx >= 0:
                self.allocation_combo.setCurrentIndex(idx)

            self.products_table.setRowCount(0)
            self.expenses_table.setRowCount(0)
            self.similarity_banner.setVisible(False)
        finally:
            self._syncing = False

        self._set_purchase_type(purchase_type or PurchaseType.DIRECT, clear_dirty=True)
        self.add_empty_product_row(mark_dirty=False)
        self._dirty = False
        self.recalculate()

    def load_purchase(self, record: PurchaseRecord, as_draft: bool = False) -> None:
        """Load an existing purchase for editing or as a duplicated draft."""
        self.refresh_reference_data()
        self._syncing = True
        try:
            self._editing_purchase_id = None if as_draft else record.id
            self._editing_revision = 1 if as_draft else record.current_revision

            if self._editing_purchase_id:
                self.title_label.setText("Corregir compra guardada")
                self.editing_badge.setText(
                    f"Editando: {record.name} (Rev. v{record.current_revision})"
                )
                self.editing_badge.setVisible(True)
                self.btn_save.setText("Guardar corrección")
            else:
                self.title_label.setText("Nueva compra (borrador duplicado)")
                self.editing_badge.setVisible(False)
                self.btn_save.setText("Guardar compra")

            self._set_purchase_type(record.purchase_type, clear_dirty=False)
            self.name_edit.setText(record.name)
            qdate = QDate.fromString(record.purchase_date, "yyyy-MM-dd")
            self.date_edit.setDate(qdate if qdate.isValid() else QDate.currentDate())
            self.destination_edit.setText(record.destination_or_origin)
            self.supplier_edit.setText(record.supplier)
            self.currency_combo.setCurrentText(record.default_currency)
            self.rate_edit.setText(str(record.default_exchange_rate))
            is_clp = normalize_currency(record.default_currency) == BASE_CURRENCY
            self.rate_edit.setEnabled(not is_clp)
            self.calc_rate_btn.setEnabled(not is_clp)
            self.notes_edit.setText(record.notes)

            idx = self.allocation_combo.findData(record.default_allocation_method.value)
            if idx >= 0:
                self.allocation_combo.setCurrentIndex(idx)

            self.products_table.setRowCount(0)
            has_adv = False
            for line in record.lines:
                if line.sku or line.unit_weight or line.unit_volume or line.unit != "unidad":
                    has_adv = True
                self._append_product_row(line)
            if has_adv:
                self.show_adv_cols_chk.setChecked(True)

            self.expenses_table.setRowCount(0)
            for exp in record.expenses:
                self._append_expense_row(exp)
        finally:
            self._syncing = False

        self._dirty = as_draft
        self.recalculate()

    def _set_purchase_type(self, ptype: PurchaseType, clear_dirty: bool = False) -> None:
        self._current_type = ptype
        self.btn_direct.setChecked(ptype is PurchaseType.DIRECT)
        self.btn_import.setChecked(ptype is PurchaseType.IMPORT)

        if ptype is PurchaseType.DIRECT:
            self.destination_label.setText("Destino / País:")
            self.destination_edit.setPlaceholderText("Ej: Mendoza, Argentina / Santiago")
            self.supplier_label.setText("Proveedor (opcional):")
        else:
            self.destination_label.setText("País de origen (opc.):")
            self.destination_edit.setPlaceholderText("Ej: China / Estados Unidos / Argentina")
            self.supplier_label.setText("Proveedor / Exportador:")

        self._rebuild_expense_chips()
        if not clear_dirty:
            self._mark_dirty_and_recalc()

    def _rebuild_expense_chips(self) -> None:
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        lbl = QLabel("Agregar rápido:")
        lbl.setObjectName("MutedText")
        self.chips_layout.addWidget(lbl)

        for category in self._current_type.expense_categories:
            btn = QPushButton(f"+ {category}")
            btn.setProperty("chip", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, c=category: self.add_expense_row(category=c))
            self.chips_layout.addWidget(btn)
        self.chips_layout.addStretch(1)

    def _toggle_advanced_product_columns(self, visible: bool) -> None:
        for col in ADVANCED_PRODUCT_COLS:
            self.products_table.setColumnHidden(col, not visible)

    # ------------------------------------------------------------------
    # Product Table Operations
    # ------------------------------------------------------------------
    def add_empty_product_row(self, mark_dirty: bool = True) -> int:
        default_cur = normalize_currency(self.currency_combo.currentText()) or BASE_CURRENCY
        row = self.products_table.rowCount()
        self._syncing = True
        try:
            self.products_table.insertRow(row)
            defaults = [
                "",
                "1",
                "",
                "",
                default_cur,
                "",
                "",
                "unidad",
                "",
                "",
                "",
                "",
                "",
            ]
            for col, text in enumerate(defaults):
                item = QTableWidgetItem(text)
                if col in (
                    COL_QTY,
                    COL_UNIT_PRICE,
                    COL_LINE_TOTAL,
                    COL_RATE,
                    COL_WEIGHT,
                    COL_VOLUME,
                ):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.products_table.setItem(row, col, item)
        finally:
            self._syncing = False

        if mark_dirty:
            self._dirty = True
            self.products_table.setCurrentCell(row, COL_NAME)
            self.recalculate()
        return row

    def _append_product_row(self, line: PurchaseLineInput) -> None:
        row = self.products_table.rowCount()
        self.products_table.insertRow(row)
        total_orig = line.quantity * line.unit_price
        values = [
            line.product_name,
            str(line.quantity),
            str(line.unit_price),
            str(total_orig.normalize())
            if total_orig == total_orig.to_integral_value()
            else str(total_orig),
            line.currency,
            "" if line.exchange_rate is None else str(line.exchange_rate),
            line.sku or "",
            line.unit or "unidad",
            line.category or "",
            line.supplier or "",
            "" if line.unit_weight is None else str(line.unit_weight),
            "" if line.unit_volume is None else str(line.unit_volume),
            line.notes or "",
        ]
        for col, text in enumerate(values):
            item = QTableWidgetItem(text)
            if col == COL_NAME and line.product_id:
                item.setData(Qt.ItemDataRole.UserRole, line.product_id)
            if col in (COL_QTY, COL_UNIT_PRICE, COL_LINE_TOTAL, COL_RATE, COL_WEIGHT, COL_VOLUME):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.products_table.setItem(row, col, item)

    def _duplicate_selected_product(self) -> None:
        row = self.products_table.currentRow()
        if row < 0:
            return
        self._syncing = True
        try:
            new_row = self.products_table.rowCount()
            self.products_table.insertRow(new_row)
            for col in range(PRODUCT_COLS):
                src = self.products_table.item(row, col)
                text = src.text() if src else ""
                if col == COL_SKU:
                    text = ""  # Avoid copying unique SKU automatically
                clone = QTableWidgetItem(text)
                if src:
                    clone.setTextAlignment(src.textAlignment())
                self.products_table.setItem(new_row, col, clone)
        finally:
            self._syncing = False
        self._mark_dirty_and_recalc()

    def _delete_selected_product(self) -> None:
        row = self.products_table.currentRow()
        if row < 0:
            return
        self.products_table.removeRow(row)
        self._update_similarity_warnings()
        self._mark_dirty_and_recalc()

    def _on_product_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing:
            return
        row = item.row()
        col = item.column()

        self._syncing = True
        try:
            if col == COL_NAME:
                typed = item.text().strip()
                matched = self._catalog_by_lower_name.get(typed.lower())
                if matched:
                    item.setData(Qt.ItemDataRole.UserRole, matched.id)
                    if not self._cell_text(self.products_table, row, COL_SKU) and matched.sku:
                        self._set_cell(self.products_table, row, COL_SKU, matched.sku)
                    if (
                        not self._cell_text(self.products_table, row, COL_CATEGORY)
                        and matched.category
                    ):
                        self._set_cell(self.products_table, row, COL_CATEGORY, matched.category)
                    if self._cell_text(self.products_table, row, COL_UNIT) in ("", "unidad"):
                        self._set_cell(self.products_table, row, COL_UNIT, matched.default_unit)
                    if (
                        not self._cell_text(self.products_table, row, COL_WEIGHT)
                        and matched.default_unit_weight is not None
                    ):
                        self._set_cell(
                            self.products_table, row, COL_WEIGHT, str(matched.default_unit_weight)
                        )
                    if (
                        not self._cell_text(self.products_table, row, COL_VOLUME)
                        and matched.default_unit_volume is not None
                    ):
                        self._set_cell(
                            self.products_table, row, COL_VOLUME, str(matched.default_unit_volume)
                        )
                else:
                    item.setData(Qt.ItemDataRole.UserRole, None)

            elif col in (COL_QTY, COL_UNIT_PRICE):
                qty_txt = self._cell_text(self.products_table, row, COL_QTY)
                price_txt = self._cell_text(self.products_table, row, COL_UNIT_PRICE)
                if qty_txt and price_txt:
                    try:
                        qty = parse_decimal(qty_txt)
                        up = parse_decimal(price_txt)
                        if qty is not None and up is not None and qty > 0 and up >= 0:
                            tot = qty * up
                            self._set_cell(self.products_table, row, COL_LINE_TOTAL, str(tot))
                    except ValueError:
                        pass

            elif col == COL_LINE_TOTAL:
                qty_txt = self._cell_text(self.products_table, row, COL_QTY)
                tot_txt = self._cell_text(self.products_table, row, COL_LINE_TOTAL)
                if qty_txt and tot_txt:
                    try:
                        qty = parse_decimal(qty_txt)
                        tot = parse_decimal(tot_txt)
                        if qty is not None and tot is not None and qty > 0 and tot >= 0:
                            up = unit_price_from_line_total(tot, qty)
                            self._set_cell(self.products_table, row, COL_UNIT_PRICE, str(up))
                    except ValueError:
                        pass
        finally:
            self._syncing = False

        if col == COL_NAME:
            self._update_similarity_warnings()
        self._mark_dirty_and_recalc()

    def _update_similarity_warnings(self) -> None:
        warnings: list[str] = []
        for row in range(self.products_table.rowCount()):
            name = self._cell_text(self.products_table, row, COL_NAME)
            if not name:
                continue
            matches = find_similar_names(name, self._catalog_names)
            if matches:
                warnings.append(f"'{name}' es similar a: {', '.join(matches)}")

        if warnings:
            self.similarity_banner.setText(
                "Posibles coincidencias en catálogo (no se fusionan automáticamente): "
                + " | ".join(warnings[:3])
            )
            self.similarity_banner.setVisible(True)
        else:
            self.similarity_banner.setVisible(False)

    def _paste_products_from_clipboard(self) -> None:
        """Paste multi-row TSV data copied from Excel (RF-02)."""
        text = QApplication.clipboard().text().strip()
        if not text:
            QMessageBox.information(
                self,
                "Portapapeles vacío",
                "Copia filas desde Excel (Nombre, Cantidad, Precio) y vuelve a intentarlo.",
            )
            return

        default_cur = normalize_currency(self.currency_combo.currentText()) or BASE_CURRENCY
        rows_added = 0
        self._syncing = True
        try:
            # Remove single initial blank row if empty
            if (
                self.products_table.rowCount() == 1
                and not self._cell_text(self.products_table, 0, COL_NAME)
                and not self._cell_text(self.products_table, 0, COL_UNIT_PRICE)
            ):
                self.products_table.removeRow(0)

            for raw_line in text.splitlines():
                parts = [p.strip() for p in raw_line.split("\t")]
                if not parts or not parts[0]:
                    continue
                # Skip header row if user copied headers
                if parts[0].lower() in ("nombre", "producto", "product"):
                    continue
                name = parts[0]
                qty_s = parts[1] if len(parts) > 1 and parts[1] else "1"
                price_s = parts[2] if len(parts) > 2 else ""
                cur_s = normalize_currency(parts[3]) if len(parts) > 3 and parts[3] else default_cur
                sku_s = parts[4] if len(parts) > 4 else ""

                try:
                    qty = parse_decimal(qty_s) or Decimal("1")
                    price = parse_decimal(price_s) if price_s else Decimal("0")
                    assert price is not None
                except ValueError:
                    continue

                self._append_product_row(
                    PurchaseLineInput(
                        line_index=self.products_table.rowCount(),
                        product_name=name,
                        quantity=qty,
                        unit_price=price,
                        currency=cur_s,
                        sku=sku_s or None,
                    )
                )
                rows_added += 1
        finally:
            self._syncing = False

        if rows_added == 0:
            QMessageBox.warning(
                self,
                "Sin filas válidas",
                "No se pudieron interpretar filas numéricas del portapapeles. "
                "Formato esperado por columnas: Nombre [Tab] Cantidad [Tab] Precio.",
            )
            return

        self._update_similarity_warnings()
        self._mark_dirty_and_recalc()

    # ------------------------------------------------------------------
    # Expense Table Operations
    # ------------------------------------------------------------------
    def add_expense_row(self, category: str | None = None) -> int:
        cat = category or self._current_type.expense_categories[0]
        row = self.expenses_table.rowCount()
        self._syncing = True
        try:
            self._append_expense_row(
                ExpenseInput(
                    expense_index=row,
                    category=cat,
                    amount=Decimal("0"),
                    currency=BASE_CURRENCY,
                    included_in_cost=True,
                    imputable_percent=Decimal("100"),
                ),
                blank_amount=True,
            )
        finally:
            self._syncing = False

        self.expenses_table.setCurrentCell(row, ECOL_AMOUNT)
        self._mark_dirty_and_recalc()
        return row

    def _append_expense_row(self, exp: ExpenseInput, blank_amount: bool = False) -> None:
        row = self.expenses_table.rowCount()
        self.expenses_table.insertRow(row)

        cat_combo = QComboBox()
        cat_combo.setEditable(True)
        cat_combo.addItems(list(self._current_type.expense_categories))
        cat_combo.setCurrentText(exp.category)
        cat_combo.currentTextChanged.connect(self._mark_dirty_and_recalc)
        self.expenses_table.setCellWidget(row, ECOL_CATEGORY, cat_combo)

        amt_item = QTableWidgetItem("" if blank_amount else str(exp.amount))
        amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.expenses_table.setItem(row, ECOL_AMOUNT, amt_item)

        cur_item = QTableWidgetItem(exp.currency or BASE_CURRENCY)
        self.expenses_table.setItem(row, ECOL_CURRENCY, cur_item)

        rate_item = QTableWidgetItem("" if exp.exchange_rate is None else str(exp.exchange_rate))
        rate_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.expenses_table.setItem(row, ECOL_RATE, rate_item)

        inc_item = QTableWidgetItem()
        inc_item.setFlags(
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsUserCheckable
        )
        inc_item.setCheckState(
            Qt.CheckState.Checked if exp.included_in_cost else Qt.CheckState.Unchecked
        )
        self.expenses_table.setItem(row, ECOL_INCLUDED, inc_item)

        pct_item = QTableWidgetItem(str(exp.imputable_percent))
        pct_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.expenses_table.setItem(row, ECOL_PERCENT, pct_item)

        method_combo = QComboBox()
        method_combo.addItem("Predeterminado", "")
        for m in AllocationMethod:
            method_combo.addItem(m.label_es, m.value)
        if exp.allocation_method is not None:
            idx = method_combo.findData(exp.allocation_method.value)
            if idx >= 0:
                method_combo.setCurrentIndex(idx)
        method_combo.currentIndexChanged.connect(self._mark_dirty_and_recalc)
        self.expenses_table.setCellWidget(row, ECOL_METHOD, method_combo)

        self.expenses_table.setItem(row, ECOL_DESC, QTableWidgetItem(exp.description))

    def _delete_selected_expense(self) -> None:
        row = self.expenses_table.currentRow()
        if row < 0:
            return
        self.expenses_table.removeRow(row)
        self._mark_dirty_and_recalc()

    def _on_expense_item_changed(self, _item: QTableWidgetItem) -> None:
        if self._syncing:
            return
        self._mark_dirty_and_recalc()

    # ------------------------------------------------------------------
    # Currency & Live Financial Calculation
    # ------------------------------------------------------------------
    def _on_default_currency_changed(self, text: str) -> None:
        if self._syncing:
            return
        cur = normalize_currency(text)
        is_clp = cur == BASE_CURRENCY
        self._syncing = True
        try:
            self.rate_edit.setEnabled(not is_clp)
            self.calc_rate_btn.setEnabled(not is_clp)
            if is_clp:
                self.rate_edit.setText("1")
            elif self.rate_edit.text().strip() == "1":
                self.rate_edit.clear()
        finally:
            self._syncing = False
        self._mark_dirty_and_recalc()

    def _open_rate_calculator(self) -> None:
        cur = normalize_currency(self.currency_combo.currentText()) or "USD"
        dlg = ExchangeRateCalculatorDialog(cur, self)
        if dlg.exec() and dlg.calculated_rate is not None:
            self.rate_edit.setText(str(dlg.calculated_rate))
            self._mark_dirty_and_recalc()

    def _mark_dirty(self) -> None:
        if not self._syncing:
            self._dirty = True

    def _mark_dirty_and_recalc(self) -> None:
        if self._syncing:
            return
        self._dirty = True
        self.recalculate()

    def _collect_inputs(self) -> tuple[PurchaseCalculationInput | None, list[str]]:
        """Parse UI tables strictly into domain Decimal inputs without duplicating math."""
        parse_errors: list[str] = []
        default_cur = normalize_currency(self.currency_combo.currentText()) or BASE_CURRENCY

        default_rate: Decimal = Decimal("1")
        if default_cur != BASE_CURRENCY:
            raw_rate = self.rate_edit.text().strip()
            if not raw_rate:
                parse_errors.append(
                    f"Ingresa el tipo de cambio general para {default_cur} (o usa 'Calcular TC')."
                )
            else:
                try:
                    parsed = parse_decimal(raw_rate)
                    assert parsed is not None
                    default_rate = parsed
                except ValueError:
                    parse_errors.append("El tipo de cambio general no es un número válido.")

        raw_default_method = self.allocation_combo.currentData()
        default_method = (
            AllocationMethod(raw_default_method)
            if raw_default_method
            else AllocationMethod.VALUE
        )

        lines: list[PurchaseLineInput] = []
        for row in range(self.products_table.rowCount()):
            name = self._cell_text(self.products_table, row, COL_NAME)
            qty_txt = self._cell_text(self.products_table, row, COL_QTY)
            price_txt = self._cell_text(self.products_table, row, COL_UNIT_PRICE)
            total_txt = self._cell_text(self.products_table, row, COL_LINE_TOTAL)

            # Ignore trailing completely empty placeholder rows
            if not name and not price_txt and not total_txt:
                continue

            row_label = f"Producto fila #{row + 1}"
            try:
                qty = parse_decimal(qty_txt)
                assert qty is not None
            except ValueError:
                parse_errors.append(f"{row_label}: cantidad inválida.")
                continue

            unit_price: Decimal | None = None
            if price_txt:
                try:
                    unit_price = parse_decimal(price_txt)
                except ValueError:
                    parse_errors.append(f"{row_label}: precio unitario inválido.")
                    continue
            elif total_txt:
                try:
                    tot = parse_decimal(total_txt)
                    assert tot is not None
                    unit_price = unit_price_from_line_total(tot, qty)
                except ValueError as exc:
                    parse_errors.append(f"{row_label}: {exc}")
                    continue
            else:
                parse_errors.append(f"{row_label}: ingresa precio unitario o total de línea.")
                continue

            line_cur = normalize_currency(self._cell_text(self.products_table, row, COL_CURRENCY))
            line_cur = line_cur or default_cur
            rate_txt = self._cell_text(self.products_table, row, COL_RATE)
            line_rate: Decimal | None = None
            if rate_txt:
                try:
                    line_rate = parse_decimal(rate_txt)
                except ValueError:
                    parse_errors.append(f"{row_label}: tipo de cambio inválido.")
                    continue

            weight_val: Decimal | None = None
            w_txt = self._cell_text(self.products_table, row, COL_WEIGHT)
            if w_txt:
                try:
                    weight_val = parse_decimal(w_txt)
                except ValueError:
                    parse_errors.append(f"{row_label}: peso unitario inválido.")
                    continue

            vol_val: Decimal | None = None
            v_txt = self._cell_text(self.products_table, row, COL_VOLUME)
            if v_txt:
                try:
                    vol_val = parse_decimal(v_txt)
                except ValueError:
                    parse_errors.append(f"{row_label}: volumen unitario inválido.")
                    continue

            name_item = self.products_table.item(row, COL_NAME)
            product_id = name_item.data(Qt.ItemDataRole.UserRole) if name_item else None

            assert unit_price is not None
            lines.append(
                PurchaseLineInput(
                    line_index=len(lines),
                    product_id=product_id,
                    product_name=name,
                    quantity=qty,
                    unit_price=unit_price,
                    currency=line_cur,
                    exchange_rate=line_rate,
                    sku=self._cell_text(self.products_table, row, COL_SKU) or None,
                    unit=self._cell_text(self.products_table, row, COL_UNIT) or "unidad",
                    category=self._cell_text(self.products_table, row, COL_CATEGORY) or None,
                    supplier=self._cell_text(self.products_table, row, COL_SUPPLIER) or None,
                    unit_weight=weight_val,
                    unit_volume=vol_val,
                    notes=self._cell_text(self.products_table, row, COL_NOTES),
                )
            )

        expenses: list[ExpenseInput] = []
        for row in range(self.expenses_table.rowCount()):
            cat_widget = self.expenses_table.cellWidget(row, ECOL_CATEGORY)
            category = cat_widget.currentText().strip() if isinstance(cat_widget, QComboBox) else ""
            amt_txt = self._cell_text(self.expenses_table, row, ECOL_AMOUNT)
            if not amt_txt:
                continue

            exp_label = f"Gasto fila #{row + 1} ({category or 'sin categoría'})"
            try:
                amount = parse_decimal(amt_txt)
                assert amount is not None
            except ValueError:
                parse_errors.append(f"{exp_label}: monto inválido.")
                continue

            exp_cur = normalize_currency(self._cell_text(self.expenses_table, row, ECOL_CURRENCY))
            exp_cur = exp_cur or BASE_CURRENCY
            exp_rate_txt = self._cell_text(self.expenses_table, row, ECOL_RATE)
            exp_rate: Decimal | None = None
            if exp_rate_txt:
                try:
                    exp_rate = parse_decimal(exp_rate_txt)
                except ValueError:
                    parse_errors.append(f"{exp_label}: tipo de cambio inválido.")
                    continue

            inc_item = self.expenses_table.item(row, ECOL_INCLUDED)
            included = inc_item.checkState() == Qt.CheckState.Checked if inc_item else True

            pct_txt = self._cell_text(self.expenses_table, row, ECOL_PERCENT) or "100"
            try:
                pct = parse_decimal(pct_txt)
                assert pct is not None
            except ValueError:
                parse_errors.append(f"{exp_label}: porcentaje imputable inválido.")
                continue

            m_widget = self.expenses_table.cellWidget(row, ECOL_METHOD)
            raw_override = m_widget.currentData() if isinstance(m_widget, QComboBox) else ""
            method_override = AllocationMethod(raw_override) if raw_override else None

            expenses.append(
                ExpenseInput(
                    expense_index=len(expenses),
                    category=category,
                    amount=amount,
                    currency=exp_cur,
                    exchange_rate=exp_rate,
                    description=self._cell_text(self.expenses_table, row, ECOL_DESC),
                    included_in_cost=included,
                    imputable_percent=pct,
                    allocation_method=method_override,
                )
            )

        if parse_errors:
            return None, parse_errors

        return (
            PurchaseCalculationInput(
                purchase_type=self._current_type,
                default_currency=default_cur,
                default_exchange_rate=default_rate,
                default_allocation_method=default_method,
                lines=lines,
                expenses=expenses,
            ),
            [],
        )

    def recalculate(self) -> None:
        """Run the isolated domain financial engine and update live result widgets."""
        calc_input, parse_errors = self._collect_inputs()
        if parse_errors or calc_input is None:
            self._render_invalid_state(parse_errors)
            return

        result = calculate_purchase(calc_input)
        if not result.is_valid:
            self._render_invalid_state(result.errors)
            return

        self._last_calc = result
        self.error_banner.setVisible(False)
        self.kpi_products.set_value(format_clp(result.total_products_clp))
        self.kpi_expenses.set_value(format_clp(result.total_expenses_clp))
        self.kpi_imputable.set_value(format_clp(result.total_imputable_expenses_clp))
        self.kpi_total.set_value(format_clp(result.total_acquisition_cost_clp))

        self.expense_diff_label.setText(
            f"Gastos totales: {format_clp(result.total_expenses_clp)}  |  "
            f"Imputables: {format_clp(result.total_imputable_expenses_clp)}  |  "
            f"Excluidos: {format_clp(result.total_excluded_expenses_clp)}"
        )

        try:
            unit_decimals = int(self.ctx.settings.get("unit_cost_decimals", "2"))
        except ValueError:
            unit_decimals = 2

        self.results_table.setRowCount(len(result.lines))
        for idx, lr in enumerate(result.lines):
            self.results_table.setItem(idx, 0, QTableWidgetItem(lr.product_name))
            qty_item = QTableWidgetItem(f"{format_decimal_es(lr.quantity, 4)} {lr.unit}")
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(idx, 1, qty_item)

            orig_item = QTableWidgetItem(format_currency(lr.unit_price_original, lr.currency, 2))
            orig_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(idx, 2, orig_item)

            sub_item = QTableWidgetItem(format_clp(lr.subtotal_clp))
            sub_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(idx, 3, sub_item)

            alloc_item = QTableWidgetItem(format_clp(lr.allocated_expenses_clp))
            alloc_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(idx, 4, alloc_item)

            tot_item = QTableWidgetItem(format_clp(lr.total_cost_clp))
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(idx, 5, tot_item)

            unit_item = QTableWidgetItem(format_clp(lr.unit_cost_clp, decimals=unit_decimals))
            unit_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            font = unit_item.font()
            font.setBold(True)
            unit_item.setFont(font)
            self.results_table.setItem(idx, 6, unit_item)

        self._set_result_actions_enabled(True)

    def _render_invalid_state(self, errors: list[str]) -> None:
        self._last_calc = None
        self.error_banner.setText(
            "Datos incompletos o inválidos (no se muestran costos definitivos):\n• "
            + "\n• ".join(errors)
        )
        self.error_banner.setVisible(True)
        self.kpi_products.set_value("—")
        self.kpi_expenses.set_value("—")
        self.kpi_imputable.set_value("—")
        self.kpi_total.set_value("—")
        self.results_table.setRowCount(0)
        self._set_result_actions_enabled(False)

    def _set_result_actions_enabled(self, enabled: bool) -> None:
        self.btn_breakdown.setEnabled(enabled)
        self.btn_simulate.setEnabled(enabled)
        self.btn_export.setEnabled(enabled)
        self.btn_save.setEnabled(enabled)

    # ------------------------------------------------------------------
    # Save, Breakdown, Simulator, Excel Actions
    # ------------------------------------------------------------------
    def _build_record_for_current_state(self) -> PurchaseRecord | None:
        calc_input, errors = self._collect_inputs()
        if errors or calc_input is None or self._last_calc is None or not self._last_calc.is_valid:
            return None
        return PurchaseRecord(
            id=self._editing_purchase_id,
            purchase_type=self._current_type,
            name=self.name_edit.text().strip() or "Compra sin título",
            purchase_date=self.date_edit.date().toString("yyyy-MM-dd"),
            destination_or_origin=self.destination_edit.text().strip(),
            supplier=self.supplier_edit.text().strip(),
            default_currency=calc_input.default_currency,
            default_exchange_rate=calc_input.default_exchange_rate,
            default_allocation_method=calc_input.default_allocation_method,
            notes=self.notes_edit.text().strip(),
            lines=calc_input.lines,
            expenses=calc_input.expenses,
            calculation=self._last_calc,
        )

    def save_purchase(self) -> bool:
        """Persist current valid purchase to SQLite, recording a revision snapshot."""
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(
                self,
                "Nombre requerido",
                "Ingresa un nombre para identificar esta compra antes de guardar.",
            )
            self.name_edit.setFocus()
            return False

        record = self._build_record_for_current_state()
        if record is None or self._last_calc is None:
            QMessageBox.warning(
                self,
                "Cálculo inválido",
                "Corrige los errores indicados antes de guardar la compra.",
            )
            return False

        change_note = ""
        if self._editing_purchase_id:
            note, ok = QInputDialog.getText(
                self,
                "Registrar revisión",
                "Motivo de la corrección (se conservará la versión anterior en el historial):",
                text="Ajuste de costos/gastos",
            )
            if not ok:
                return False
            change_note = note.strip()

        try:
            saved = self.ctx.purchases.save_purchase(
                record, self._last_calc, change_note=change_note
            )
        except ValueError as exc:
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return False

        self.refresh_reference_data()
        self.load_purchase(saved, as_draft=False)
        self._dirty = False
        assert saved.id is not None
        self.purchase_saved.emit(saved.id)
        QMessageBox.information(
            self,
            "Compra guardada",
            f"La compra '{saved.name}' se guardó correctamente "
            f"(Revisión v{saved.current_revision}).",
        )
        return True

    def _on_new_clicked(self) -> None:
        if self._dirty:
            ans = QMessageBox.question(
                self,
                "Descartar cambios",
                "Hay cambios sin guardar en la compra actual. ¿Deseas limpiar el formulario?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.reset_form()

    def _open_breakdown(self) -> None:
        if not self._last_calc or not self._last_calc.is_valid:
            return
        sel = self.results_table.currentRow()
        line_idx = (
            self._last_calc.lines[sel].line_index if 0 <= sel < len(self._last_calc.lines) else None
        )
        dlg = ExpenseBreakdownDialog(self._last_calc, line_index=line_idx, parent=self)
        dlg.exec()

    def _open_simulator(self) -> None:
        if not self._last_calc or not self._last_calc.is_valid or not self._last_calc.lines:
            return
        items = [(ln.product_name, ln.unit_cost_clp, ln.product_id) for ln in self._last_calc.lines]
        sel = max(0, self.results_table.currentRow())
        dlg = PriceSimulatorDialog(
            items=items,
            scenario_repo=self.ctx.scenarios,
            purchase_id=self._editing_purchase_id,
            initial_index=sel,
            parent=self,
        )
        dlg.exec()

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
            QMessageBox.information(self, "Plantilla creada", f"Plantilla guardada en:\n{saved}")
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo crear la plantilla:\n{exc}")

    def _import_lines_from_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar líneas de compra desde Excel",
            str(self.ctx.paths.exports_dir),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        default_cur = normalize_currency(self.currency_combo.currentText()) or BASE_CURRENCY
        try:
            preview = ExcelService.preview_purchase_lines_excel(Path(path), default_cur)
        except Exception as exc:
            QMessageBox.critical(self, "Error al leer Excel", str(exc))
            return

        dlg = ExcelImportPreviewDialog(preview, self)
        if dlg.exec() and preview.is_valid:
            self._syncing = True
            try:
                if (
                    self.products_table.rowCount() == 1
                    and not self._cell_text(self.products_table, 0, COL_NAME)
                    and not self._cell_text(self.products_table, 0, COL_UNIT_PRICE)
                ):
                    self.products_table.removeRow(0)
                for line in preview.lines:
                    self._append_product_row(line)
            finally:
                self._syncing = False
            self._update_similarity_warnings()
            self._mark_dirty_and_recalc()

    def _export_excel(self, kind: str) -> None:
        record = self._build_record_for_current_state()
        if record is None:
            return
        slug = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in record.name)[:40]
        default_name = f"{slug or 'compra'}_{kind}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar a Excel",
            str(self.ctx.paths.exports_dir / default_name),
            "Archivos Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            if kind == "complete":
                saved = ExcelService.export_purchase_complete(record, Path(path))
            elif kind == "units":
                saved = ExcelService.export_unit_costs(record, Path(path))
            else:
                saved = ExcelService.export_expenses_allocation(record, Path(path))
            QMessageBox.information(
                self, "Exportación completada", f"Archivo guardado en:\n{saved}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al exportar", str(exc))

    # ------------------------------------------------------------------
    # Table Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _cell_text(table: QTableWidget, row: int, col: int) -> str:
        item = table.item(row, col)
        return item.text().strip() if item else ""

    @staticmethod
    def _set_cell(table: QTableWidget, row: int, col: int, text: str) -> None:
        item = table.item(row, col)
        if item is None:
            item = QTableWidgetItem(text)
            table.setItem(row, col, item)
        else:
            item.setText(text)
