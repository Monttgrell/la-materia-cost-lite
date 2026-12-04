"""Excel (.xlsx) import/export service with strict validation and formula neutralization (RF-10)."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from cost_lite.domain import (
    BASE_CURRENCY,
    PurchaseLineInput,
    normalize_currency,
    parse_decimal,
    unit_price_from_line_total,
)
from cost_lite.persistence.database import Database, utc_now_iso
from cost_lite.persistence.repositories import (
    ProductRecord,
    ProductRepository,
    PurchaseRecord,
    PurchaseSummary,
    _new_id,
)
from cost_lite.utils.formatting import sanitize_excel_text

# Styling palette matching the desktop UI (neutral light + dark green accent)
HEADER_FILL = PatternFill(start_color="1B4332", end_color="1B4332", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUBHEADER_FILL = PatternFill(start_color="E8F0EC", end_color="E8F0EC", fill_type="solid")
SUBHEADER_FONT = Font(name="Calibri", size=11, bold=True, color="1B4332")
TOTAL_FILL = PatternFill(start_color="F1F5F3", end_color="F1F5F3", fill_type="solid")
TOTAL_FONT = Font(name="Calibri", size=11, bold=True, color="111827")
BODY_FONT = Font(name="Calibri", size=10, color="1F2937")
THIN_BORDER_SIDE = Side(border_style="thin", color="D1D5DB")
CELL_BORDER = Border(
    left=THIN_BORDER_SIDE,
    right=THIN_BORDER_SIDE,
    top=THIN_BORDER_SIDE,
    bottom=THIN_BORDER_SIDE,
)

CLP_NUM_FMT = "#,##0"
DEC_NUM_FMT = "#,##0.00"
UNIT_COST_FMT = "#,##0.00"
PCT_NUM_FMT = "0.00%"


def _normalize_header(text: object) -> str:
    raw = str(text or "").strip().lower()
    normalized = unicodedata.normalize("NFKD", raw)
    no_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(no_accents.replace("_", " ").split())


HEADER_ALIASES: dict[str, set[str]] = {
    "name": {"nombre", "producto", "nombre del producto", "product", "product name", "descripcion"},
    "quantity": {"cantidad", "cant", "qty", "quantity", "unidades"},
    "unit_price": {"precio", "precio unitario", "precio unit", "valor unitario", "unit price"},
    "line_total": {"total", "precio total", "subtotal", "total linea", "line total"},
    "currency": {"moneda", "divisa", "currency"},
    "exchange_rate": {"tipo de cambio", "tc", "cambio", "exchange rate"},
    "sku": {"sku", "codigo", "code"},
    "unit": {"unidad", "unidad de medida", "um", "unit"},
    "category": {"categoria", "rubro", "category"},
    "supplier": {"proveedor", "supplier"},
    "unit_weight": {"peso", "peso unitario", "peso kg", "unit weight", "weight"},
    "unit_volume": {"volumen", "volumen unitario", "volumen m3", "unit volume", "volume"},
    "notes": {"observaciones", "notas", "notes"},
}


@dataclass
class ExcelRowError:
    row_number: int
    message: str


@dataclass
class PurchaseLineImportPreview:
    source_path: Path
    lines: list[PurchaseLineInput] = field(default_factory=list)
    errors: list[ExcelRowError] = field(default_factory=list)
    total_rows_read: int = 0

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0 and len(self.lines) > 0


@dataclass
class CatalogProductImportRow:
    row_number: int
    name: str
    sku: str | None
    category: str
    default_supplier: str
    default_unit: str
    default_unit_weight: Decimal | None
    default_unit_volume: Decimal | None
    notes: str


@dataclass
class CatalogImportPreview:
    source_path: Path
    rows: list[CatalogProductImportRow] = field(default_factory=list)
    errors: list[ExcelRowError] = field(default_factory=list)
    total_rows_read: int = 0

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0 and len(self.rows) > 0


def _ensure_xlsx_path(path: Path) -> None:
    if path.suffix.lower() != ".xlsx":
        raise ValueError(
            "Solo se admiten archivos Excel modernos (.xlsx) sin macros por seguridad."
        )


def _auto_fit_columns(ws) -> None:
    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in col_cells:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 45)


def _style_header_row(ws, row_idx: int, col_count: int) -> None:
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER
    ws.row_dimensions[row_idx].height = 24


def _map_headers(header_values: list[object]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, val in enumerate(header_values):
        norm = _normalize_header(val)
        if not norm:
            continue
        for canonical, aliases in HEADER_ALIASES.items():
            if norm in aliases and canonical not in mapping:
                mapping[canonical] = idx
    return mapping


def _check_no_formulas(
    raw_row: tuple[object, ...], row_num: int, errors: list[ExcelRowError]
) -> bool:
    for cell_val in raw_row:
        if isinstance(cell_val, str) and cell_val.strip().startswith("="):
            errors.append(
                ExcelRowError(
                    row_num,
                    "Contiene una fórmula Excel ('='). Por seguridad, importe solo valores fijos.",
                )
            )
            return False
    return True


def _cell_str(row: tuple[object, ...], idx: int | None) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).strip()


def _cell_raw(row: tuple[object, ...], idx: int | None) -> object:
    if idx is None or idx >= len(row):
        return None
    return row[idx]


class ExcelService:
    """Import/export operations for templates, purchases, history, and catalog."""

    @staticmethod
    def create_products_template(destination_path: Path) -> Path:
        """Create a minimal, user-friendly Excel template for importing products/lines."""
        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws = wb.active
        ws.title = "Productos"

        headers = [
            "Nombre",
            "Cantidad",
            "Precio",
            "Moneda",
            "Tipo de cambio",
            "SKU",
            "Unidad",
            "Categoría",
            "Proveedor",
            "Peso unitario",
            "Volumen unitario",
            "Observaciones",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        # Example rows with clearly fictional data
        examples = [
            ["Producto ejemplo A", 10, 2000, "CLP", 1, "", "unidad", "General", "", "", "", ""],
            [
                "Producto ejemplo B",
                5,
                10,
                "USD",
                900,
                "SKU-EJ-01",
                "unidad",
                "General",
                "",
                "",
                "",
                "",
            ],
        ]
        for r_idx, example in enumerate(examples, start=2):
            ws.append(example)
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = CELL_BORDER
        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)

        ws_help = wb.create_sheet("Instrucciones")
        help_rows = [
            ["La Matería Cost Lite — Instrucciones de plantilla"],
            [""],
            [
                "Columnas obligatorias para líneas de compra:",
                "Nombre, Cantidad y Precio (o Total).",
            ],
            ["Columnas obligatorias para catálogo:", "Nombre (SKU es completamente opcional)."],
            ["Moneda:", "Si se omite, se usa la moneda principal de la compra (por defecto CLP)."],
            ["SKU:", "Opcional. Si se informa, debe ser único."],
            ["Seguridad:", "No utilice fórmulas ni macros; ingrese valores directos."],
        ]
        for row in help_rows:
            ws_help.append(row)
        ws_help["A1"].font = SUBHEADER_FONT
        _auto_fit_columns(ws_help)

        wb.save(dest)
        return dest

    @staticmethod
    def preview_purchase_lines_excel(
        source_path: Path,
        default_currency: str = BASE_CURRENCY,
    ) -> PurchaseLineImportPreview:
        """Parse and validate purchase lines from an .xlsx file without mutating state."""
        path = Path(source_path)
        _ensure_xlsx_path(path)
        if not path.is_file():
            raise FileNotFoundError(f"No se encontró el archivo: {path}")

        preview = PurchaseLineImportPreview(source_path=path)
        wb_raw = load_workbook(filename=path, read_only=True, data_only=False)
        try:
            ws_raw = wb_raw.active
            raw_rows = list(ws_raw.iter_rows(values_only=True))
        finally:
            wb_raw.close()

        if not raw_rows:
            preview.errors.append(ExcelRowError(1, "El archivo Excel está vacío."))
            return preview

        header_map = _map_headers(list(raw_rows[0]))
        missing_required: list[str] = []
        if "name" not in header_map:
            missing_required.append("Nombre")
        if "quantity" not in header_map:
            missing_required.append("Cantidad")
        if "unit_price" not in header_map and "line_total" not in header_map:
            missing_required.append("Precio (o Total)")

        if missing_required:
            preview.errors.append(
                ExcelRowError(
                    1,
                    "Faltan encabezados obligatorios: " + ", ".join(missing_required) + ".",
                )
            )
            return preview

        seen_skus: set[str] = set()
        line_idx = 0
        for row_num, raw_row in enumerate(raw_rows[1:], start=2):
            if all(v is None or str(v).strip() == "" for v in raw_row):
                continue
            preview.total_rows_read += 1

            if not _check_no_formulas(raw_row, row_num, preview.errors):
                continue

            row_errors: list[str] = []
            name = _cell_str(raw_row, header_map.get("name"))
            if not name:
                row_errors.append("Falta el nombre del producto.")

            qty: Decimal | None = None
            try:
                qty = parse_decimal(str(_cell_raw(raw_row, header_map.get("quantity")) or ""))
                if qty is None or qty <= 0:
                    row_errors.append("La cantidad debe ser mayor que cero.")
            except ValueError:
                row_errors.append("Cantidad numérica inválida.")

            unit_price: Decimal | None = None
            raw_price = _cell_raw(raw_row, header_map.get("unit_price"))
            raw_total = _cell_raw(raw_row, header_map.get("line_total"))
            if raw_price is not None and str(raw_price).strip() != "":
                try:
                    unit_price = parse_decimal(str(raw_price))
                    if unit_price is None or unit_price < 0:
                        row_errors.append("El precio unitario no puede ser negativo.")
                except ValueError:
                    row_errors.append("Precio unitario inválido.")
            elif raw_total is not None and str(raw_total).strip() != "":
                try:
                    total_val = parse_decimal(str(raw_total))
                    if total_val is None or total_val < 0:
                        row_errors.append("El precio total no puede ser negativo.")
                    elif qty is not None and qty > 0:
                        unit_price = unit_price_from_line_total(total_val, qty)
                except ValueError:
                    row_errors.append("Precio total inválido.")
            else:
                row_errors.append("Debe informar Precio unitario o Total.")

            currency = normalize_currency(_cell_str(raw_row, header_map.get("currency"))) or (
                normalize_currency(default_currency) or BASE_CURRENCY
            )
            if len(currency) < 2 or len(currency) > 10 or not currency.isalnum():
                row_errors.append(f"Código de moneda inválido: '{currency}'.")

            rate: Decimal | None = None
            raw_rate = _cell_raw(raw_row, header_map.get("exchange_rate"))
            if raw_rate is not None and str(raw_rate).strip() != "":
                try:
                    rate = parse_decimal(str(raw_rate))
                    if rate is None or rate <= 0:
                        row_errors.append("El tipo de cambio debe ser mayor que cero.")
                    elif currency == BASE_CURRENCY and rate != Decimal("1"):
                        row_errors.append("Para CLP, el tipo de cambio debe ser 1.")
                except ValueError:
                    row_errors.append("Tipo de cambio inválido.")

            sku = _cell_str(raw_row, header_map.get("sku")) or None
            if sku:
                if sku in seen_skus:
                    row_errors.append(f"SKU duplicado dentro del archivo: '{sku}'.")
                seen_skus.add(sku)

            unit = _cell_str(raw_row, header_map.get("unit")) or "unidad"
            category = _cell_str(raw_row, header_map.get("category"))
            supplier = _cell_str(raw_row, header_map.get("supplier"))
            notes = _cell_str(raw_row, header_map.get("notes"))

            unit_weight: Decimal | None = None
            raw_w = _cell_raw(raw_row, header_map.get("unit_weight"))
            if raw_w is not None and str(raw_w).strip() != "":
                try:
                    unit_weight = parse_decimal(str(raw_w))
                    if unit_weight is not None and unit_weight < 0:
                        row_errors.append("El peso unitario no puede ser negativo.")
                except ValueError:
                    row_errors.append("Peso unitario inválido.")

            unit_volume: Decimal | None = None
            raw_v = _cell_raw(raw_row, header_map.get("unit_volume"))
            if raw_v is not None and str(raw_v).strip() != "":
                try:
                    unit_volume = parse_decimal(str(raw_v))
                    if unit_volume is not None and unit_volume < 0:
                        row_errors.append("El volumen unitario no puede ser negativo.")
                except ValueError:
                    row_errors.append("Volumen unitario inválido.")

            if row_errors:
                preview.errors.append(ExcelRowError(row_num, " ".join(row_errors)))
            else:
                assert qty is not None and unit_price is not None
                preview.lines.append(
                    PurchaseLineInput(
                        line_index=line_idx,
                        product_name=name,
                        quantity=qty,
                        unit_price=unit_price,
                        currency=currency,
                        exchange_rate=rate,
                        unit=unit,
                        sku=sku,
                        supplier=supplier or None,
                        category=category or None,
                        unit_weight=unit_weight,
                        unit_volume=unit_volume,
                        notes=notes,
                    )
                )
                line_idx += 1

        if preview.total_rows_read == 0 and not preview.errors:
            preview.errors.append(
                ExcelRowError(2, "No se encontraron filas de datos para importar.")
            )
        return preview

    @staticmethod
    def preview_catalog_excel(
        source_path: Path,
        product_repo: ProductRepository,
    ) -> CatalogImportPreview:
        """Preview and validate catalog products from an .xlsx file before atomic import."""
        path = Path(source_path)
        _ensure_xlsx_path(path)
        if not path.is_file():
            raise FileNotFoundError(f"No se encontró el archivo: {path}")

        preview = CatalogImportPreview(source_path=path)
        wb_raw = load_workbook(filename=path, read_only=True, data_only=False)
        try:
            ws_raw = wb_raw.active
            raw_rows = list(ws_raw.iter_rows(values_only=True))
        finally:
            wb_raw.close()

        if not raw_rows:
            preview.errors.append(ExcelRowError(1, "El archivo Excel está vacío."))
            return preview

        header_map = _map_headers(list(raw_rows[0]))
        if "name" not in header_map:
            preview.errors.append(ExcelRowError(1, "Falta el encabezado obligatorio: Nombre."))
            return preview

        existing_skus = {p.sku for p in product_repo.list_catalog() if p.sku}
        seen_skus: set[str] = set()

        for row_num, raw_row in enumerate(raw_rows[1:], start=2):
            if all(v is None or str(v).strip() == "" for v in raw_row):
                continue
            preview.total_rows_read += 1

            if not _check_no_formulas(raw_row, row_num, preview.errors):
                continue

            row_errors: list[str] = []
            name = _cell_str(raw_row, header_map.get("name"))
            if not name:
                row_errors.append("Falta el nombre del producto.")

            sku = _cell_str(raw_row, header_map.get("sku")) or None
            if sku:
                if sku in seen_skus:
                    row_errors.append(f"SKU duplicado en el archivo: '{sku}'.")
                elif sku in existing_skus:
                    row_errors.append(f"El SKU '{sku}' ya existe en el catálogo.")
                seen_skus.add(sku)

            unit_weight: Decimal | None = None
            raw_w = _cell_raw(raw_row, header_map.get("unit_weight"))
            if raw_w is not None and str(raw_w).strip() != "":
                try:
                    unit_weight = parse_decimal(str(raw_w))
                    if unit_weight is not None and unit_weight < 0:
                        row_errors.append("Peso unitario negativo.")
                except ValueError:
                    row_errors.append("Peso unitario inválido.")

            unit_volume: Decimal | None = None
            raw_v = _cell_raw(raw_row, header_map.get("unit_volume"))
            if raw_v is not None and str(raw_v).strip() != "":
                try:
                    unit_volume = parse_decimal(str(raw_v))
                    if unit_volume is not None and unit_volume < 0:
                        row_errors.append("Volumen unitario negativo.")
                except ValueError:
                    row_errors.append("Volumen unitario inválido.")

            if row_errors:
                preview.errors.append(ExcelRowError(row_num, " ".join(row_errors)))
            else:
                preview.rows.append(
                    CatalogProductImportRow(
                        row_number=row_num,
                        name=name,
                        sku=sku,
                        category=_cell_str(raw_row, header_map.get("category")),
                        default_supplier=_cell_str(raw_row, header_map.get("supplier")),
                        default_unit=_cell_str(raw_row, header_map.get("unit")) or "unidad",
                        default_unit_weight=unit_weight,
                        default_unit_volume=unit_volume,
                        notes=_cell_str(raw_row, header_map.get("notes")),
                    )
                )

        if preview.total_rows_read == 0 and not preview.errors:
            preview.errors.append(ExcelRowError(2, "No hay filas de productos para importar."))
        return preview

    @staticmethod
    def commit_catalog_import(preview: CatalogImportPreview, db: Database) -> int:
        """Commit a validated catalog preview in a single atomic transaction (all-or-nothing)."""
        if not preview.is_valid:
            raise ValueError(
                "No se puede importar el archivo porque contiene errores de validación."
            )

        now = utc_now_iso()
        with db.transaction() as conn:
            for row in preview.rows:
                conn.execute(
                    """
                    INSERT INTO products (
                        id, name, sku, category, default_supplier, default_unit,
                        default_unit_weight, default_unit_volume, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        _new_id(),
                        row.name,
                        row.sku,
                        row.category,
                        row.default_supplier,
                        row.default_unit,
                        str(row.default_unit_weight)
                        if row.default_unit_weight is not None
                        else None,
                        str(row.default_unit_volume)
                        if row.default_unit_volume is not None
                        else None,
                        row.notes,
                        now,
                        now,
                    ),
                )
        return len(preview.rows)

    @staticmethod
    def export_purchase_complete(purchase: PurchaseRecord, destination_path: Path) -> Path:
        """Export complete purchase: summary, unit costs, expenses, and per-line breakdown."""
        if not purchase.calculation or not purchase.calculation.is_valid:
            raise ValueError("La compra no tiene resultados de cálculo válidos para exportar.")

        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        calc = purchase.calculation
        wb = Workbook()

        # Sheet 1: Resumen
        ws_sum = wb.active
        ws_sum.title = "Resumen"
        ws_sum.append(["La Matería Cost Lite — Resumen de compra"])
        ws_sum["A1"].font = Font(name="Calibri", size=14, bold=True, color="1B4332")
        ws_sum.append([])
        summary_rows = [
            ("Nombre de compra", sanitize_excel_text(purchase.name)),
            ("Modalidad", purchase.purchase_type.label_es),
            ("Fecha", purchase.purchase_date),
            ("Destino / Origen", sanitize_excel_text(purchase.destination_or_origin)),
            ("Proveedor", sanitize_excel_text(purchase.supplier)),
            ("Moneda principal", purchase.default_currency),
            ("Tipo de cambio general (CLP)", float(purchase.default_exchange_rate)),
            ("Prorrateo predeterminado", purchase.default_allocation_method.label_es),
            ("Observaciones", sanitize_excel_text(purchase.notes)),
            ("", ""),
            ("Total productos (CLP)", int(calc.total_products_clp)),
            ("Total gastos registrados (CLP)", int(calc.total_expenses_clp)),
            ("Total gastos imputables (CLP)", int(calc.total_imputable_expenses_clp)),
            ("Total gastos excluidos (CLP)", int(calc.total_excluded_expenses_clp)),
            ("Costo total de adquisición (CLP)", int(calc.total_acquisition_cost_clp)),
        ]
        for r_idx, (label, val) in enumerate(summary_rows, start=3):
            ws_sum.append([label, val])
            c_lbl = ws_sum.cell(row=r_idx, column=1)
            c_val = ws_sum.cell(row=r_idx, column=2)
            if label:
                c_lbl.font = (
                    SUBHEADER_FONT if "Total" in label or "Costo total" in label else BODY_FONT
                )
                c_val.font = TOTAL_FONT if "Costo total" in label else BODY_FONT
                c_lbl.border = CELL_BORDER
                c_val.border = CELL_BORDER
                if isinstance(val, int):
                    c_val.number_format = CLP_NUM_FMT
                elif isinstance(val, float):
                    c_val.number_format = "#,##0.######"
        _auto_fit_columns(ws_sum)

        # Sheet 2: Costos unitarios
        ws_costs = wb.create_sheet("Costos unitarios")
        ExcelService._populate_unit_costs_sheet(ws_costs, purchase)

        # Sheet 3: Gastos y prorrateos
        ws_exp = wb.create_sheet("Gastos y prorrateos")
        ExcelService._populate_expenses_sheet(ws_exp, purchase)

        # Sheet 4: Desglose por producto
        ws_break = wb.create_sheet("Desglose de gastos")
        ExcelService._populate_breakdown_sheet(ws_break, purchase)

        wb.save(dest)
        return dest

    @staticmethod
    def export_unit_costs(purchase: PurchaseRecord, destination_path: Path) -> Path:
        """Export only the reconciled unit costs table of a purchase."""
        if not purchase.calculation or not purchase.calculation.is_valid:
            raise ValueError("No hay resultados válidos para exportar.")
        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws = wb.active
        ws.title = "Costos unitarios"
        ExcelService._populate_unit_costs_sheet(ws, purchase)
        wb.save(dest)
        return dest

    @staticmethod
    def export_expenses_allocation(purchase: PurchaseRecord, destination_path: Path) -> Path:
        """Export expenses summary and per-product allocation breakdown."""
        if not purchase.calculation or not purchase.calculation.is_valid:
            raise ValueError("No hay resultados válidos para exportar.")
        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws_exp = wb.active
        ws_exp.title = "Gastos y prorrateos"
        ExcelService._populate_expenses_sheet(ws_exp, purchase)

        ws_break = wb.create_sheet("Desglose de gastos")
        ExcelService._populate_breakdown_sheet(ws_break, purchase)
        wb.save(dest)
        return dest

    @staticmethod
    def _populate_unit_costs_sheet(ws, purchase: PurchaseRecord) -> None:
        assert purchase.calculation is not None
        calc = purchase.calculation
        headers = [
            "Producto",
            "Cantidad",
            "Unidad",
            "Moneda",
            "Precio unit. origen",
            "TC aplicado",
            "Subtotal CLP",
            "Gastos asignados CLP",
            "Costo total CLP",
            "Costo unitario real CLP",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        for r_idx, line in enumerate(calc.lines, start=2):
            ws.append(
                [
                    sanitize_excel_text(line.product_name),
                    float(line.quantity),
                    sanitize_excel_text(line.unit),
                    sanitize_excel_text(line.currency),
                    float(line.unit_price_original),
                    float(line.exchange_rate),
                    int(line.subtotal_clp),
                    int(line.allocated_expenses_clp),
                    int(line.total_cost_clp),
                    float(line.unit_cost_clp),
                ]
            )
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = CELL_BORDER
            ws.cell(row=r_idx, column=2).number_format = "#,##0.####"
            ws.cell(row=r_idx, column=5).number_format = DEC_NUM_FMT
            ws.cell(row=r_idx, column=6).number_format = "#,##0.######"
            ws.cell(row=r_idx, column=7).number_format = CLP_NUM_FMT
            ws.cell(row=r_idx, column=8).number_format = CLP_NUM_FMT
            ws.cell(row=r_idx, column=9).number_format = CLP_NUM_FMT
            ws.cell(row=r_idx, column=10).number_format = UNIT_COST_FMT

        total_row = len(calc.lines) + 2
        ws.append(
            [
                "TOTAL CONCILIADO",
                "",
                "",
                "",
                "",
                "",
                int(calc.total_products_clp),
                int(calc.total_imputable_expenses_clp),
                int(calc.total_acquisition_cost_clp),
                "",
            ]
        )
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=total_row, column=c_idx)
            cell.fill = TOTAL_FILL
            cell.font = TOTAL_FONT
            cell.border = CELL_BORDER
        for c_idx in (7, 8, 9):
            ws.cell(row=total_row, column=c_idx).number_format = CLP_NUM_FMT

        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)

    @staticmethod
    def _populate_expenses_sheet(ws, purchase: PurchaseRecord) -> None:
        assert purchase.calculation is not None
        calc = purchase.calculation
        headers = [
            "Categoría",
            "Descripción",
            "Moneda",
            "Monto origen",
            "TC aplicado",
            "Total CLP",
            "Incluido",
            "% Imputable",
            "Gasto imputable CLP",
            "Método de reparto",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        for r_idx, exp in enumerate(calc.expenses, start=2):
            ws.append(
                [
                    sanitize_excel_text(exp.category),
                    sanitize_excel_text(exp.description),
                    sanitize_excel_text(exp.currency),
                    float(exp.original_amount),
                    float(exp.exchange_rate),
                    int(exp.total_clp),
                    "Sí" if exp.included_in_cost else "No",
                    float(exp.imputable_percent / Decimal("100")),
                    int(exp.imputable_clp),
                    exp.allocation_method.label_es,
                ]
            )
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = CELL_BORDER
            ws.cell(row=r_idx, column=4).number_format = DEC_NUM_FMT
            ws.cell(row=r_idx, column=5).number_format = "#,##0.######"
            ws.cell(row=r_idx, column=6).number_format = CLP_NUM_FMT
            ws.cell(row=r_idx, column=8).number_format = PCT_NUM_FMT
            ws.cell(row=r_idx, column=9).number_format = CLP_NUM_FMT

        total_row = len(calc.expenses) + 2
        ws.append(
            [
                "TOTAL GASTOS",
                "",
                "",
                "",
                "",
                int(calc.total_expenses_clp),
                "",
                "",
                int(calc.total_imputable_expenses_clp),
                "",
            ]
        )
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=total_row, column=c_idx)
            cell.fill = TOTAL_FILL
            cell.font = TOTAL_FONT
            cell.border = CELL_BORDER
        ws.cell(row=total_row, column=6).number_format = CLP_NUM_FMT
        ws.cell(row=total_row, column=9).number_format = CLP_NUM_FMT

        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)

    @staticmethod
    def _populate_breakdown_sheet(ws, purchase: PurchaseRecord) -> None:
        assert purchase.calculation is not None
        calc = purchase.calculation
        headers = [
            "Producto",
            "Gasto",
            "Descripción",
            "Método aplicado",
            "Monto asignado CLP",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        r_idx = 2
        total_alloc = 0
        for line in calc.lines:
            for br in line.expense_breakdowns:
                ws.append(
                    [
                        sanitize_excel_text(line.product_name),
                        sanitize_excel_text(br.category),
                        sanitize_excel_text(br.description),
                        br.allocation_method.label_es,
                        int(br.allocated_clp),
                    ]
                )
                total_alloc += int(br.allocated_clp)
                for c_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=r_idx, column=c_idx)
                    cell.font = BODY_FONT
                    cell.border = CELL_BORDER
                ws.cell(row=r_idx, column=5).number_format = CLP_NUM_FMT
                r_idx += 1

        ws.append(["TOTAL ASIGNADO", "", "", "", total_alloc])
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.fill = TOTAL_FILL
            cell.font = TOTAL_FONT
            cell.border = CELL_BORDER
        ws.cell(row=r_idx, column=5).number_format = CLP_NUM_FMT
        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)

    @staticmethod
    def export_history(summaries: list[PurchaseSummary], destination_path: Path) -> Path:
        """Export purchase history table with reconciled totals."""
        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws = wb.active
        ws.title = "Historial de compras"
        headers = [
            "Fecha",
            "Nombre",
            "Modalidad",
            "Destino / Origen",
            "Proveedor",
            "Moneda",
            "Productos CLP",
            "Gastos totales CLP",
            "Gastos imputables CLP",
            "Costo total CLP",
            "Revisión",
            "Estado",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        tot_prod = Decimal("0")
        tot_exp = Decimal("0")
        tot_imp = Decimal("0")
        tot_all = Decimal("0")
        for r_idx, item in enumerate(summaries, start=2):
            tot_prod += item.total_products_clp
            tot_exp += item.total_expenses_clp
            tot_imp += item.total_imputable_expenses_clp
            tot_all += item.total_acquisition_cost_clp
            ws.append(
                [
                    item.purchase_date,
                    sanitize_excel_text(item.name),
                    item.purchase_type.label_es,
                    sanitize_excel_text(item.destination_or_origin),
                    sanitize_excel_text(item.supplier),
                    sanitize_excel_text(item.default_currency),
                    int(item.total_products_clp),
                    int(item.total_expenses_clp),
                    int(item.total_imputable_expenses_clp),
                    int(item.total_acquisition_cost_clp),
                    item.current_revision,
                    "Archivada" if item.status == "archived" else "Guardada",
                ]
            )
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = CELL_BORDER
            for c_idx in (7, 8, 9, 10):
                ws.cell(row=r_idx, column=c_idx).number_format = CLP_NUM_FMT

        total_row = len(summaries) + 2
        ws.append(
            [
                "TOTAL",
                "",
                "",
                "",
                "",
                "",
                int(tot_prod),
                int(tot_exp),
                int(tot_imp),
                int(tot_all),
                "",
                "",
            ]
        )
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=total_row, column=c_idx)
            cell.fill = TOTAL_FILL
            cell.font = TOTAL_FONT
            cell.border = CELL_BORDER
        for c_idx in (7, 8, 9, 10):
            ws.cell(row=total_row, column=c_idx).number_format = CLP_NUM_FMT

        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)
        wb.save(dest)
        return dest

    @staticmethod
    def export_catalog(products: list[ProductRecord], destination_path: Path) -> Path:
        """Export simple product catalog with last known cost and date."""
        dest = Path(destination_path)
        if dest.suffix.lower() != ".xlsx":
            dest = dest.with_suffix(".xlsx")
        dest.parent.mkdir(parents=True, exist_ok=True)

        wb = Workbook()
        ws = wb.active
        ws.title = "Catálogo de productos"
        headers = [
            "Nombre",
            "SKU",
            "Categoría",
            "Proveedor habitual",
            "Unidad",
            "Último costo unit. CLP",
            "Fecha último costo",
            "Compras registradas",
            "Observaciones",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers))

        for r_idx, prod in enumerate(products, start=2):
            ws.append(
                [
                    sanitize_excel_text(prod.name),
                    sanitize_excel_text(prod.sku or ""),
                    sanitize_excel_text(prod.category),
                    sanitize_excel_text(prod.default_supplier),
                    sanitize_excel_text(prod.default_unit),
                    float(prod.last_unit_cost_clp) if prod.last_unit_cost_clp is not None else "",
                    prod.last_purchase_date or "",
                    prod.purchase_count,
                    sanitize_excel_text(prod.notes),
                ]
            )
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = CELL_BORDER
            if prod.last_unit_cost_clp is not None:
                ws.cell(row=r_idx, column=6).number_format = UNIT_COST_FMT

        ws.freeze_panes = "A2"
        _auto_fit_columns(ws)
        wb.save(dest)
        return dest
