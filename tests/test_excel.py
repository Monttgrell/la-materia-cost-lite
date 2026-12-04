"""Excel (.xlsx) import/export, validation, atomicity, and sanitization tests (RF-10)."""

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from cost_lite.domain import (
    ExpenseInput,
    PurchaseCalculationInput,
    PurchaseLineInput,
    PurchaseType,
    calculate_purchase,
)
from cost_lite.persistence import Database, ProductRepository, PurchaseRecord, PurchaseRepository
from cost_lite.services import ExcelService


def test_template_creation_and_minimal_import(tmp_path: Path) -> None:
    tpl = ExcelService.create_products_template(tmp_path / "plantilla.xlsx")
    assert tpl.is_file()

    preview = ExcelService.preview_purchase_lines_excel(tpl)
    assert preview.is_valid
    assert len(preview.lines) == 2
    assert preview.lines[0].sku is None
    assert preview.lines[1].sku == "SKU-EJ-01"

    # Minimal 3-column sheet (Nombre, Cantidad, Precio) without SKU
    minimal = tmp_path / "minimo.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "Cantidad", "Precio"])
    ws.append(["Miel orgánica", 12, 3500])
    ws.append(["Mermelada casera", 8, 2500])
    wb.save(minimal)

    min_preview = ExcelService.preview_purchase_lines_excel(minimal)
    assert min_preview.is_valid
    assert len(min_preview.lines) == 2
    assert min_preview.lines[0].quantity == Decimal("12")
    assert min_preview.lines[0].unit_price == Decimal("3500")
    assert min_preview.lines[0].sku is None


def test_invalid_excel_reports_row_errors_and_blocks_formulas(tmp_path: Path) -> None:
    bad_file = tmp_path / "invalido.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "Cantidad", "Precio"])
    ws.append(["Producto ok", 5, 1000])
    ws.append(["", 5, 1000])  # Row 3: missing name
    ws.append(["Cant cero", 0, 1000])  # Row 4: qty <= 0
    ws.append(["Formula peligrosa", 2, "=SUM(1,2)"])  # Row 5: formula rejected
    wb.save(bad_file)

    preview = ExcelService.preview_purchase_lines_excel(bad_file)
    assert not preview.is_valid
    error_rows = {err.row_number for err in preview.errors}
    assert error_rows == {3, 4, 5}


def test_catalog_import_is_atomic_on_error(tmp_path: Path) -> None:
    db = Database(tmp_path / "cat.sqlite3")
    db.apply_migrations()
    prod_repo = ProductRepository(db)
    prod_repo.create("Existente", sku="DUP-1")

    bad_cat = tmp_path / "cat_bad.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["Nombre", "SKU"])
    ws.append(["Nuevo sin SKU", ""])
    ws.append(["Conflicto SKU", "DUP-1"])
    wb.save(bad_cat)

    preview = ExcelService.preview_catalog_excel(bad_cat, prod_repo)
    assert not preview.is_valid
    with pytest.raises(ValueError):
        ExcelService.commit_catalog_import(preview, db)

    # Atomic: zero partial changes applied
    assert len(prod_repo.list_catalog()) == 1


def test_exports_reconcile_totals_and_neutralize_formula_injection(tmp_path: Path) -> None:
    db = Database(tmp_path / "exp.sqlite3")
    db.apply_migrations()
    purch_repo = PurchaseRepository(db)
    prod_repo = ProductRepository(db)

    # Include potentially active spreadsheet formula characters in product name & notes
    lines = [
        PurchaseLineInput(0, "=CMD|'/C calc'!A0", Decimal("10"), Decimal("2000"), "CLP"),
        PurchaseLineInput(1, "+Producto B", Decimal("5"), Decimal("4000"), "CLP"),
    ]
    expenses = [ExpenseInput(0, "Peajes", Decimal("10000"), "CLP", description="@nota")]
    calc = calculate_purchase(
        PurchaseCalculationInput(PurchaseType.DIRECT, lines=lines, expenses=expenses)
    )
    saved = purch_repo.save_purchase(
        PurchaseRecord(
            None,
            PurchaseType.DIRECT,
            "=Compra Test",
            "2026-04-20",
            lines=lines,
            expenses=expenses,
        ),
        calc,
    )

    complete_path = ExcelService.export_purchase_complete(saved, tmp_path / "completa.xlsx")
    wb = load_workbook(complete_path)
    assert wb.sheetnames == [
        "Resumen",
        "Costos unitarios",
        "Gastos y prorrateos",
        "Desglose de gastos",
    ]
    # Verify formula neutralization
    assert wb["Resumen"]["B3"].value == "'=Compra Test"
    assert wb["Costos unitarios"]["A2"].value == "'=CMD|'/C calc'!A0"
    assert wb["Costos unitarios"]["A3"].value == "'+Producto B"
    # Verify reconciled total row
    assert wb["Costos unitarios"]["G4"].value == 40000
    assert wb["Costos unitarios"]["H4"].value == 10000
    assert wb["Costos unitarios"]["I4"].value == 50000
    assert wb["Gastos y prorrateos"]["B2"].value == "'@nota"
    wb.close()

    # Also verify focused exports (unit costs, expenses, history, catalog)
    assert ExcelService.export_unit_costs(saved, tmp_path / "unit.xlsx").is_file()
    assert ExcelService.export_expenses_allocation(saved, tmp_path / "gastos.xlsx").is_file()
    assert ExcelService.export_history(
        purch_repo.list_purchases(), tmp_path / "hist.xlsx"
    ).is_file()
    assert ExcelService.export_catalog(
        prod_repo.list_catalog(), tmp_path / "catalogo.xlsx"
    ).is_file()
