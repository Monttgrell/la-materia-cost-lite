"""End-to-end PySide6 desktop UI tests using pytest-qt."""

from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QMessageBox

from cost_lite.domain import AllocationMethod, PurchaseType
from cost_lite.services import AppContext
from cost_lite.ui.dialogs import ExchangeRateCalculatorDialog, PriceSimulatorDialog
from cost_lite.ui.main_window import MainWindow
from cost_lite.ui.purchase_view import (
    COL_CURRENCY,
    COL_NAME,
    COL_QTY,
    COL_UNIT_PRICE,
    ECOL_AMOUNT,
    ECOL_CURRENCY,
    ECOL_METHOD,
)


def test_direct_purchase_live_calculation_and_save_flow(qtbot, tmp_path: Path, monkeypatch) -> None:
    """Verify live automatic calculation of Case 1 in the UI, saving, and history/catalog sync."""
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: QMessageBox.StandardButton.Ok)

    ctx = AppContext(override_data_dir=tmp_path / "data", run_auto_backup=False)
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    # App must open directly on "Nueva compra"
    assert win.stack.currentIndex() == 0

    pv = win.purchase_view
    pv.name_edit.setText("Viaje Mendoza Prueba")
    pv.destination_edit.setText("Mendoza")

    # Fill 3 products from Mandatory Case 1
    rows_data = [
        ("Producto A", "100", "2000"),
        ("Producto B", "50", "4000"),
        ("Producto C", "200", "500"),
    ]
    for idx, (name, qty, price) in enumerate(rows_data):
        if idx >= pv.products_table.rowCount():
            pv.add_empty_product_row()
        pv.products_table.item(idx, COL_NAME).setText(name)
        pv.products_table.item(idx, COL_QTY).setText(qty)
        pv.products_table.item(idx, COL_UNIT_PRICE).setText(price)

    # Add expenses: Bencina 80.000, Peajes 20.000
    r0 = pv.add_expense_row("Bencina / combustible")
    pv.expenses_table.item(r0, ECOL_AMOUNT).setText("80000")
    r1 = pv.add_expense_row("Peajes")
    pv.expenses_table.item(r1, ECOL_AMOUNT).setText("20000")

    # Live automatic calculation must be valid and exact without clicking any calculate button
    assert pv._last_calc is not None
    assert pv._last_calc.is_valid
    assert pv._last_calc.total_acquisition_cost_clp == Decimal("600000")
    assert pv.kpi_total.value_label.text() == "$ 600.000"
    assert pv.results_table.rowCount() == 3

    # Save purchase and verify History + Catalog reflect it immediately
    assert pv.save_purchase()
    win.switch_to_page(1)
    assert win.history_view.table.rowCount() == 1
    assert win.history_view.table.item(0, 1).text() == "Viaje Mendoza Prueba"

    win.switch_to_page(2)
    assert win.catalog_view.table.rowCount() == 3


def test_external_import_mixed_allocation_in_ui(qtbot, tmp_path: Path) -> None:
    """Verify Mandatory Case 2 (USD import with value + quantity allocation) in the UI."""
    ctx = AppContext(override_data_dir=tmp_path / "data_imp", run_auto_backup=False)
    win = MainWindow(ctx)
    qtbot.addWidget(win)

    pv = win.purchase_view
    pv._set_purchase_type(PurchaseType.IMPORT)
    pv.name_edit.setText("Importación USD")
    pv.currency_combo.setCurrentText("USD")
    pv.rate_edit.setText("900")

    pv.products_table.item(0, COL_NAME).setText("Producto A")
    pv.products_table.item(0, COL_QTY).setText("10")
    pv.products_table.item(0, COL_UNIT_PRICE).setText("5")
    pv.products_table.item(0, COL_CURRENCY).setText("USD")

    r_prod = pv.add_empty_product_row()
    pv.products_table.item(r_prod, COL_NAME).setText("Producto B")
    pv.products_table.item(r_prod, COL_QTY).setText("20")
    pv.products_table.item(r_prod, COL_UNIT_PRICE).setText("10")
    pv.products_table.item(r_prod, COL_CURRENCY).setText("USD")

    e0 = pv.add_expense_row("Flete")
    pv.expenses_table.item(e0, ECOL_AMOUNT).setText("25000")
    pv.expenses_table.item(e0, ECOL_CURRENCY).setText("CLP")

    e1 = pv.add_expense_row("Transporte")
    pv.expenses_table.item(e1, ECOL_AMOUNT).setText("9000")
    pv.expenses_table.item(e1, ECOL_CURRENCY).setText("CLP")
    combo = pv.expenses_table.cellWidget(e1, ECOL_METHOD)
    assert isinstance(combo, QComboBox)
    qty_idx = combo.findData(AllocationMethod.QUANTITY.value)
    combo.setCurrentIndex(qty_idx)

    assert pv._last_calc is not None
    assert pv._last_calc.is_valid
    assert pv._last_calc.total_acquisition_cost_clp == Decimal("259000")
    assert pv._last_calc.lines[0].unit_cost_clp == Decimal("5300.000000")
    assert pv._last_calc.lines[1].unit_cost_clp == Decimal("10300.000000")
    pv._dirty = False


def test_similarity_warning_and_dialogs(qtbot, tmp_path: Path) -> None:
    """Verify similar name warning, exchange rate calculator, and price simulator dialogs."""
    ctx = AppContext(override_data_dir=tmp_path / "data_dlg", run_auto_backup=False)
    ctx.products.create("Aceite de Oliva Virgen")

    win = MainWindow(ctx)
    qtbot.addWidget(win)
    pv = win.purchase_view

    # Typing a close variant triggers amber similarity warning without auto-merging
    pv.products_table.item(0, COL_NAME).setText("Aceite de Oliva Virge")
    assert not pv.similarity_banner.isHidden()
    assert "Aceite de Oliva Virgen" in pv.similarity_banner.text()

    # Exchange rate calculator dialog
    rate_dlg = ExchangeRateCalculatorDialog("ARS")
    qtbot.addWidget(rate_dlg)
    rate_dlg.clp_input.setText("80000")
    rate_dlg.foreign_input.setText("100000")
    assert rate_dlg.calculated_rate == Decimal("0.800000")
    assert rate_dlg.ok_btn.isEnabled()

    # Price simulator dialog (margin vs markup)
    sim_dlg = PriceSimulatorDialog([("Producto A", Decimal("2400"), None)])
    qtbot.addWidget(sim_dlg)
    sim_dlg.rb_margin.setChecked(True)
    sim_dlg.value_input.setText("40")
    assert sim_dlg.current_result is not None
    assert sim_dlg.current_result.net_sale_price_clp == Decimal("4000.00")
    assert sim_dlg.current_result.markup_percent == Decimal("66.67")

    # Switch to settings page cleanly
    win.switch_to_page(3)
    assert win.stack.currentIndex() == 3
    assert win.settings_view.currency_combo.count() >= 3
    assert win.nav_buttons[3].property("active") is True
    assert Qt.AlignmentFlag.AlignRight is not None
    pv._dirty = False
