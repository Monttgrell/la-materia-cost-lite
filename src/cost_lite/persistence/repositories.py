"""SQLite repositories for products, purchases, revisions, scenarios, and settings."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from cost_lite.domain import (
    AllocationMethod,
    CalculationResult,
    ExpenseAllocationBreakdown,
    ExpenseCalculationResult,
    ExpenseInput,
    LineCalculationResult,
    PriceSimulationResult,
    PurchaseLineInput,
    PurchaseType,
)
from cost_lite.persistence.database import Database, utc_now_iso


def _new_id() -> str:
    return str(uuid.uuid4())


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _dec_to_str(val: Decimal | None) -> str | None:
    return None if val is None else str(val)


def _str_to_dec(val: str | None) -> Decimal | None:
    if val is None or val == "":
        return None
    return Decimal(val)


@dataclass
class ProductRecord:
    id: str
    name: str
    sku: str | None = None
    category: str = ""
    default_supplier: str = ""
    default_unit: str = "unidad"
    default_unit_weight: Decimal | None = None
    default_unit_volume: Decimal | None = None
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    last_unit_cost_clp: Decimal | None = None
    last_purchase_date: str | None = None
    purchase_count: int = 0


@dataclass
class ProductHistoryEntry:
    purchase_id: str
    purchase_name: str
    purchase_date: str
    purchase_type: PurchaseType
    product_name_snapshot: str
    quantity: Decimal
    unit: str
    unit_price_original: Decimal
    currency: str
    allocated_expenses_clp: Decimal
    unit_cost_clp: Decimal


@dataclass
class PurchaseRecord:
    id: str | None
    purchase_type: PurchaseType
    name: str
    purchase_date: str  # YYYY-MM-DD
    destination_or_origin: str = ""
    supplier: str = ""
    default_currency: str = "CLP"
    default_exchange_rate: Decimal = Decimal("1")
    default_allocation_method: AllocationMethod = AllocationMethod.VALUE
    notes: str = ""
    status: str = "saved"
    current_revision: int = 1
    created_at: str = ""
    updated_at: str = ""
    lines: list[PurchaseLineInput] = field(default_factory=list)
    expenses: list[ExpenseInput] = field(default_factory=list)
    calculation: CalculationResult | None = None


@dataclass
class PurchaseSummary:
    id: str
    purchase_type: PurchaseType
    name: str
    purchase_date: str
    destination_or_origin: str
    supplier: str
    default_currency: str
    status: str
    current_revision: int
    total_products_clp: Decimal
    total_expenses_clp: Decimal
    total_imputable_expenses_clp: Decimal
    total_acquisition_cost_clp: Decimal
    line_count: int
    created_at: str
    updated_at: str


@dataclass
class PurchaseRevisionInfo:
    id: str
    purchase_id: str
    revision_number: int
    change_note: str
    snapshot_json: str
    created_at: str


@dataclass
class SalesScenarioRecord:
    id: str
    purchase_id: str | None
    product_id: str | None
    product_name: str
    unit_cost_clp: Decimal
    mode: str
    net_sale_price_clp: Decimal
    gross_profit_clp: Decimal
    gross_margin_percent: Decimal | None
    markup_percent: Decimal | None
    notes: str
    created_at: str


def _serialize_line_results(lines: list[LineCalculationResult]) -> str:
    payload = []
    for line in lines:
        payload.append(
            {
                "line_index": line.line_index,
                "line_id": line.line_id,
                "product_id": line.product_id,
                "product_name": line.product_name,
                "quantity": str(line.quantity),
                "unit": line.unit,
                "unit_price_original": str(line.unit_price_original),
                "currency": line.currency,
                "exchange_rate": str(line.exchange_rate),
                "subtotal_original": str(line.subtotal_original),
                "subtotal_clp": str(line.subtotal_clp),
                "allocated_expenses_clp": str(line.allocated_expenses_clp),
                "total_cost_clp": str(line.total_cost_clp),
                "unit_cost_clp": str(line.unit_cost_clp),
                "expense_breakdowns": [
                    {
                        "expense_index": b.expense_index,
                        "category": b.category,
                        "description": b.description,
                        "allocation_method": b.allocation_method.value,
                        "allocated_clp": str(b.allocated_clp),
                    }
                    for b in line.expense_breakdowns
                ],
            }
        )
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_line_results(raw: str) -> list[LineCalculationResult]:
    items = json.loads(raw)
    result: list[LineCalculationResult] = []
    for item in items:
        breakdowns = [
            ExpenseAllocationBreakdown(
                expense_index=int(b["expense_index"]),
                category=b["category"],
                description=b["description"],
                allocation_method=AllocationMethod(b["allocation_method"]),
                allocated_clp=Decimal(b["allocated_clp"]),
            )
            for b in item.get("expense_breakdowns", [])
        ]
        result.append(
            LineCalculationResult(
                line_index=int(item["line_index"]),
                line_id=item.get("line_id"),
                product_id=item.get("product_id"),
                product_name=item["product_name"],
                quantity=Decimal(item["quantity"]),
                unit=item.get("unit", "unidad"),
                unit_price_original=Decimal(item["unit_price_original"]),
                currency=item["currency"],
                exchange_rate=Decimal(item["exchange_rate"]),
                subtotal_original=Decimal(item["subtotal_original"]),
                subtotal_clp=Decimal(item["subtotal_clp"]),
                allocated_expenses_clp=Decimal(item["allocated_expenses_clp"]),
                total_cost_clp=Decimal(item["total_cost_clp"]),
                unit_cost_clp=Decimal(item["unit_cost_clp"]),
                expense_breakdowns=breakdowns,
            )
        )
    return result


def _serialize_expense_results(expenses: list[ExpenseCalculationResult]) -> str:
    payload = [
        {
            "expense_index": e.expense_index,
            "expense_id": e.expense_id,
            "category": e.category,
            "description": e.description,
            "original_amount": str(e.original_amount),
            "currency": e.currency,
            "exchange_rate": str(e.exchange_rate),
            "total_clp": str(e.total_clp),
            "included_in_cost": e.included_in_cost,
            "imputable_percent": str(e.imputable_percent),
            "imputable_clp": str(e.imputable_clp),
            "allocation_method": e.allocation_method.value,
        }
        for e in expenses
    ]
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_expense_results(raw: str) -> list[ExpenseCalculationResult]:
    items = json.loads(raw)
    return [
        ExpenseCalculationResult(
            expense_index=int(e["expense_index"]),
            expense_id=e.get("expense_id"),
            category=e["category"],
            description=e.get("description", ""),
            original_amount=Decimal(e["original_amount"]),
            currency=e["currency"],
            exchange_rate=Decimal(e["exchange_rate"]),
            total_clp=Decimal(e["total_clp"]),
            included_in_cost=bool(e["included_in_cost"]),
            imputable_percent=Decimal(e["imputable_percent"]),
            imputable_clp=Decimal(e["imputable_clp"]),
            allocation_method=AllocationMethod(e["allocation_method"]),
        )
        for e in items
    ]


class ProductRepository:
    """Repository for the simple product catalog (RF-02, RF-09)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create(
        self,
        name: str,
        sku: str | None = None,
        category: str = "",
        default_supplier: str = "",
        default_unit: str = "unidad",
        default_unit_weight: Decimal | None = None,
        default_unit_volume: Decimal | None = None,
        notes: str = "",
    ) -> ProductRecord:
        cleaned_name = (name or "").strip()
        if not cleaned_name:
            raise ValueError("El nombre del producto es obligatorio.")
        cleaned_sku = _clean_optional_str(sku)
        now = utc_now_iso()
        prod_id = _new_id()

        with self.db.transaction() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO products (
                        id, name, sku, category, default_supplier, default_unit,
                        default_unit_weight, default_unit_volume, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        prod_id,
                        cleaned_name,
                        cleaned_sku,
                        category.strip(),
                        default_supplier.strip(),
                        (default_unit or "unidad").strip() or "unidad",
                        _dec_to_str(default_unit_weight),
                        _dec_to_str(default_unit_volume),
                        notes.strip(),
                        now,
                        now,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Ya existe otro producto con el SKU '{cleaned_sku}'.") from exc

        return ProductRecord(
            id=prod_id,
            name=cleaned_name,
            sku=cleaned_sku,
            category=category.strip(),
            default_supplier=default_supplier.strip(),
            default_unit=(default_unit or "unidad").strip() or "unidad",
            default_unit_weight=default_unit_weight,
            default_unit_volume=default_unit_volume,
            notes=notes.strip(),
            created_at=now,
            updated_at=now,
        )

    def update(
        self,
        product_id: str,
        name: str,
        sku: str | None = None,
        category: str = "",
        default_supplier: str = "",
        default_unit: str = "unidad",
        default_unit_weight: Decimal | None = None,
        default_unit_volume: Decimal | None = None,
        notes: str = "",
    ) -> ProductRecord:
        """Update descriptive product fields without modifying historical purchase snapshots."""
        cleaned_name = (name or "").strip()
        if not cleaned_name:
            raise ValueError("El nombre del producto es obligatorio.")
        cleaned_sku = _clean_optional_str(sku)
        now = utc_now_iso()

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT created_at FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if not existing:
                raise ValueError("El producto indicado no existe.")
            try:
                conn.execute(
                    """
                    UPDATE products
                    SET name = ?, sku = ?, category = ?, default_supplier = ?,
                        default_unit = ?, default_unit_weight = ?, default_unit_volume = ?,
                        notes = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        cleaned_name,
                        cleaned_sku,
                        category.strip(),
                        default_supplier.strip(),
                        (default_unit or "unidad").strip() or "unidad",
                        _dec_to_str(default_unit_weight),
                        _dec_to_str(default_unit_volume),
                        notes.strip(),
                        now,
                        product_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Ya existe otro producto con el SKU '{cleaned_sku}'.") from exc

        return ProductRecord(
            id=product_id,
            name=cleaned_name,
            sku=cleaned_sku,
            category=category.strip(),
            default_supplier=default_supplier.strip(),
            default_unit=(default_unit or "unidad").strip() or "unidad",
            default_unit_weight=default_unit_weight,
            default_unit_volume=default_unit_volume,
            notes=notes.strip(),
            created_at=existing["created_at"],
            updated_at=now,
        )

    def delete(self, product_id: str) -> None:
        """Delete product from catalog (historical purchase lines keep snapshots via SET NULL)."""
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM products WHERE id = ?", (product_id,))

    def get_by_id(self, product_id: str) -> ProductRecord | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not row:
                return None
            return self._row_to_record(row)

    def get_by_sku(self, sku: str) -> ProductRecord | None:
        cleaned = _clean_optional_str(sku)
        if not cleaned:
            return None
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM products WHERE sku = ?", (cleaned,)).fetchone()
            return self._row_to_record(row) if row else None

    def list_all_names(self) -> list[str]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT name FROM products ORDER BY name COLLATE NOCASE ASC"
            ).fetchall()
            return [r["name"] for r in rows]

    def list_catalog(self, search: str = "") -> list[ProductRecord]:
        """Return catalog products enriched with last known unit cost and purchase date."""
        query = (
            "SELECT * FROM products "
            "WHERE (? = '' OR name LIKE ? OR COALESCE(sku, '') LIKE ? OR category LIKE ?) "
            "ORDER BY name COLLATE NOCASE ASC"
        )
        like = f"%{search.strip()}%"
        with self.db.transaction() as conn:
            rows = conn.execute(query, (search.strip(), like, like, like)).fetchall()
            products = [self._row_to_record(r) for r in rows]

            # Build last-cost index from saved non-archived purchases
            cost_rows = conn.execute(
                """
                SELECT p.purchase_date, p.updated_at, cr.line_results_json
                FROM purchases p
                JOIN calculation_results cr ON cr.purchase_id = p.id
                WHERE p.status = 'saved'
                ORDER BY p.purchase_date DESC, p.updated_at DESC
                """
            ).fetchall()

        last_cost_map: dict[str, tuple[Decimal, str]] = {}
        count_map: dict[str, int] = {}

        for crow in cost_rows:
            pdate = crow["purchase_date"]
            line_results = _deserialize_line_results(crow["line_results_json"])
            seen_in_purchase: set[str] = set()
            for lr in line_results:
                pid = lr.product_id
                if not pid:
                    continue
                if pid not in last_cost_map:
                    last_cost_map[pid] = (lr.unit_cost_clp, pdate)
                if pid not in seen_in_purchase:
                    count_map[pid] = count_map.get(pid, 0) + 1
                    seen_in_purchase.add(pid)

        for prod in products:
            if prod.id in last_cost_map:
                prod.last_unit_cost_clp, prod.last_purchase_date = last_cost_map[prod.id]
            prod.purchase_count = count_map.get(prod.id, 0)

        return products

    def get_purchase_history(self, product_id: str) -> list[ProductHistoryEntry]:
        """Return chronological history of saved purchases that included this product."""
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT p.id, p.name, p.purchase_date, p.purchase_type,
                                p.updated_at, cr.line_results_json
                FROM purchases p
                JOIN purchase_lines pl ON pl.purchase_id = p.id
                JOIN calculation_results cr ON cr.purchase_id = p.id
                WHERE pl.product_id = ? AND p.status != 'archived'
                ORDER BY p.purchase_date DESC, p.updated_at DESC
                """,
                (product_id,),
            ).fetchall()

        entries: list[ProductHistoryEntry] = []
        for row in rows:
            line_results = _deserialize_line_results(row["line_results_json"])
            for lr in line_results:
                if lr.product_id == product_id:
                    entries.append(
                        ProductHistoryEntry(
                            purchase_id=row["id"],
                            purchase_name=row["name"],
                            purchase_date=row["purchase_date"],
                            purchase_type=PurchaseType(row["purchase_type"]),
                            product_name_snapshot=lr.product_name,
                            quantity=lr.quantity,
                            unit=lr.unit,
                            unit_price_original=lr.unit_price_original,
                            currency=lr.currency,
                            allocated_expenses_clp=lr.allocated_expenses_clp,
                            unit_cost_clp=lr.unit_cost_clp,
                        )
                    )
        return entries

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> ProductRecord:
        return ProductRecord(
            id=row["id"],
            name=row["name"],
            sku=row["sku"],
            category=row["category"],
            default_supplier=row["default_supplier"],
            default_unit=row["default_unit"],
            default_unit_weight=_str_to_dec(row["default_unit_weight"]),
            default_unit_volume=_str_to_dec(row["default_unit_volume"]),
            notes=row["notes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PurchaseRepository:
    """Repository for purchases, lines, expenses, calculation results, and revisions (RF-08)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_purchase(
        self,
        record: PurchaseRecord,
        calc_result: CalculationResult,
        change_note: str = "",
    ) -> PurchaseRecord:
        """Persist a new or updated purchase atomically, auto-registering catalog products
        and recording an immutable revision snapshot."""
        if not calc_result.is_valid:
            raise ValueError(
                "No se puede guardar una compra con errores de cálculo: "
                + "; ".join(calc_result.errors)
            )
        if not record.name or not record.name.strip():
            raise ValueError("El nombre de la compra es obligatorio.")

        now = utc_now_iso()
        is_update = bool(record.id)
        purchase_id = record.id or _new_id()

        with self.db.transaction() as conn:
            if is_update:
                existing = conn.execute(
                    "SELECT current_revision, created_at FROM purchases WHERE id = ?",
                    (purchase_id,),
                ).fetchone()
                if not existing:
                    raise ValueError("La compra que intentas actualizar no existe.")
                revision_number = int(existing["current_revision"]) + 1
                created_at = existing["created_at"]
            else:
                revision_number = 1
                created_at = now

            # Resolve or auto-register catalog products for each line without merging similar names
            resolved_product_ids: dict[int, str] = {}
            for line in record.lines:
                pid = self._resolve_or_create_product(conn, line, now)
                resolved_product_ids[line.line_index] = pid

            if is_update:
                conn.execute(
                    """
                    UPDATE purchases
                    SET purchase_type = ?, name = ?, purchase_date = ?,
                        destination_or_origin = ?, supplier = ?,
                        default_currency = ?, default_exchange_rate = ?,
                        default_allocation_method = ?, notes = ?,
                        status = ?, current_revision = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        record.purchase_type.value,
                        record.name.strip(),
                        record.purchase_date,
                        record.destination_or_origin.strip(),
                        record.supplier.strip(),
                        record.default_currency.strip().upper(),
                        str(record.default_exchange_rate),
                        record.default_allocation_method.value,
                        record.notes.strip(),
                        record.status,
                        revision_number,
                        now,
                        purchase_id,
                    ),
                )
                conn.execute("DELETE FROM purchase_lines WHERE purchase_id = ?", (purchase_id,))
                conn.execute("DELETE FROM expenses WHERE purchase_id = ?", (purchase_id,))
                conn.execute(
                    "DELETE FROM calculation_results WHERE purchase_id = ?",
                    (purchase_id,),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO purchases (
                        id, purchase_type, name, purchase_date, destination_or_origin,
                        supplier, default_currency, default_exchange_rate,
                        default_allocation_method, notes, status, current_revision,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        purchase_id,
                        record.purchase_type.value,
                        record.name.strip(),
                        record.purchase_date,
                        record.destination_or_origin.strip(),
                        record.supplier.strip(),
                        record.default_currency.strip().upper(),
                        str(record.default_exchange_rate),
                        record.default_allocation_method.value,
                        record.notes.strip(),
                        record.status,
                        revision_number,
                        created_at,
                        now,
                    ),
                )

            # Insert purchase lines with immutable snapshots of product name/SKU/category/supplier
            updated_line_results: list[LineCalculationResult] = []
            line_id_map: dict[int, str] = {}
            for line in record.lines:
                lid = _new_id()
                pid = resolved_product_ids[line.line_index]
                line_id_map[line.line_index] = lid
                conn.execute(
                    """
                    INSERT INTO purchase_lines (
                        id, purchase_id, product_id, line_index,
                        product_name_snapshot, sku_snapshot, category_snapshot,
                        supplier_snapshot, quantity, unit, unit_price, currency,
                        exchange_rate, unit_weight, unit_volume, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lid,
                        purchase_id,
                        pid,
                        line.line_index,
                        line.product_name.strip(),
                        _clean_optional_str(line.sku),
                        (line.category or "").strip(),
                        (line.supplier or "").strip(),
                        str(line.quantity),
                        (line.unit or "unidad").strip() or "unidad",
                        str(line.unit_price),
                        line.currency.strip().upper(),
                        _dec_to_str(line.exchange_rate),
                        _dec_to_str(line.unit_weight),
                        _dec_to_str(line.unit_volume),
                        line.notes.strip(),
                    ),
                )

            # Bind resolved product_ids & line_ids into stored line calculation results
            for lr in calc_result.lines:
                updated_line_results.append(
                    LineCalculationResult(
                        line_index=lr.line_index,
                        line_id=line_id_map.get(lr.line_index),
                        product_id=resolved_product_ids.get(lr.line_index),
                        product_name=lr.product_name,
                        quantity=lr.quantity,
                        unit=lr.unit,
                        unit_price_original=lr.unit_price_original,
                        currency=lr.currency,
                        exchange_rate=lr.exchange_rate,
                        subtotal_original=lr.subtotal_original,
                        subtotal_clp=lr.subtotal_clp,
                        allocated_expenses_clp=lr.allocated_expenses_clp,
                        total_cost_clp=lr.total_cost_clp,
                        unit_cost_clp=lr.unit_cost_clp,
                        expense_breakdowns=lr.expense_breakdowns,
                    )
                )

            for exp in record.expenses:
                eid = _new_id()
                conn.execute(
                    """
                    INSERT INTO expenses (
                        id, purchase_id, expense_index, category, amount, currency,
                        exchange_rate, description, included_in_cost, imputable_percent,
                        allocation_method
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        eid,
                        purchase_id,
                        exp.expense_index,
                        exp.category.strip(),
                        str(exp.amount),
                        exp.currency.strip().upper(),
                        _dec_to_str(exp.exchange_rate),
                        exp.description.strip(),
                        1 if exp.included_in_cost else 0,
                        str(exp.imputable_percent),
                        exp.allocation_method.value if exp.allocation_method else None,
                    ),
                )

            line_results_json = _serialize_line_results(updated_line_results)
            expense_results_json = _serialize_expense_results(calc_result.expenses)

            conn.execute(
                """
                INSERT INTO calculation_results (
                    id, purchase_id, revision_number, total_products_clp,
                    total_expenses_clp, total_imputable_expenses_clp,
                    total_excluded_expenses_clp, total_acquisition_cost_clp,
                    line_results_json, expense_results_json, calculated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _new_id(),
                    purchase_id,
                    revision_number,
                    str(calc_result.total_products_clp),
                    str(calc_result.total_expenses_clp),
                    str(calc_result.total_imputable_expenses_clp),
                    str(calc_result.total_excluded_expenses_clp),
                    str(calc_result.total_acquisition_cost_clp),
                    line_results_json,
                    expense_results_json,
                    now,
                ),
            )

            # Save immutable revision snapshot (RF-08)
            snapshot_payload = {
                "purchase_id": purchase_id,
                "revision_number": revision_number,
                "purchase_type": record.purchase_type.value,
                "name": record.name.strip(),
                "purchase_date": record.purchase_date,
                "destination_or_origin": record.destination_or_origin.strip(),
                "supplier": record.supplier.strip(),
                "default_currency": record.default_currency.strip().upper(),
                "default_exchange_rate": str(record.default_exchange_rate),
                "default_allocation_method": record.default_allocation_method.value,
                "notes": record.notes.strip(),
                "totals": {
                    "total_products_clp": str(calc_result.total_products_clp),
                    "total_expenses_clp": str(calc_result.total_expenses_clp),
                    "total_imputable_expenses_clp": str(calc_result.total_imputable_expenses_clp),
                    "total_excluded_expenses_clp": str(calc_result.total_excluded_expenses_clp),
                    "total_acquisition_cost_clp": str(calc_result.total_acquisition_cost_clp),
                },
                "lines": json.loads(line_results_json),
                "expenses": json.loads(expense_results_json),
            }
            conn.execute(
                """
                INSERT INTO purchase_revisions (
                    id, purchase_id, revision_number, change_note, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _new_id(),
                    purchase_id,
                    revision_number,
                    change_note.strip()
                    or ("Registro inicial" if revision_number == 1 else "Corrección guardada"),
                    json.dumps(snapshot_payload, ensure_ascii=False),
                    now,
                ),
            )

        saved = self.get_purchase(purchase_id)
        assert saved is not None
        return saved

    @staticmethod
    def _resolve_or_create_product(
        conn: sqlite3.Connection,
        line: PurchaseLineInput,
        now: str,
    ) -> str:
        """Resolve an existing product by id/SKU or create a new catalog entry."""
        cleaned_sku = _clean_optional_str(line.sku)
        cleaned_name = line.product_name.strip()

        if line.product_id:
            row = conn.execute(
                "SELECT id FROM products WHERE id = ?", (line.product_id,)
            ).fetchone()
            if row:
                return str(row["id"])

        if cleaned_sku:
            row = conn.execute("SELECT id FROM products WHERE sku = ?", (cleaned_sku,)).fetchone()
            if row:
                return str(row["id"])

        # Exact case-insensitive name match only if neither product has a conflicting SKU
        row = conn.execute(
            "SELECT id, sku FROM products WHERE LOWER(name) = LOWER(?) ORDER BY created_at ASC",
            (cleaned_name,),
        ).fetchone()
        if row:
            existing_sku = row["sku"]
            if cleaned_sku is None or existing_sku == cleaned_sku:
                return str(row["id"])

        # Create new product automatically (RF-02: no prior catalog creation required)
        new_pid = _new_id()
        try:
            conn.execute(
                """
                INSERT INTO products (
                    id, name, sku, category, default_supplier, default_unit,
                    default_unit_weight, default_unit_volume, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_pid,
                    cleaned_name,
                    cleaned_sku,
                    (line.category or "").strip(),
                    (line.supplier or "").strip(),
                    (line.unit or "unidad").strip() or "unidad",
                    _dec_to_str(line.unit_weight),
                    _dec_to_str(line.unit_volume),
                    "",
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"El SKU '{cleaned_sku}' ya está asignado a otro producto.") from exc
        return new_pid

    def get_purchase(self, purchase_id: str) -> PurchaseRecord | None:
        with self.db.transaction() as conn:
            prow = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
            if not prow:
                return None

            line_rows = conn.execute(
                "SELECT * FROM purchase_lines WHERE purchase_id = ? ORDER BY line_index ASC",
                (purchase_id,),
            ).fetchall()
            exp_rows = conn.execute(
                "SELECT * FROM expenses WHERE purchase_id = ? ORDER BY expense_index ASC",
                (purchase_id,),
            ).fetchall()
            calc_row = conn.execute(
                "SELECT * FROM calculation_results WHERE purchase_id = ?",
                (purchase_id,),
            ).fetchone()

        lines = [
            PurchaseLineInput(
                line_index=int(r["line_index"]),
                line_id=r["id"],
                product_id=r["product_id"],
                product_name=r["product_name_snapshot"],
                sku=r["sku_snapshot"],
                category=r["category_snapshot"],
                supplier=r["supplier_snapshot"],
                quantity=Decimal(r["quantity"]),
                unit=r["unit"],
                unit_price=Decimal(r["unit_price"]),
                currency=r["currency"],
                exchange_rate=_str_to_dec(r["exchange_rate"]),
                unit_weight=_str_to_dec(r["unit_weight"]),
                unit_volume=_str_to_dec(r["unit_volume"]),
                notes=r["notes"],
            )
            for r in line_rows
        ]
        expenses = [
            ExpenseInput(
                expense_index=int(r["expense_index"]),
                expense_id=r["id"],
                category=r["category"],
                amount=Decimal(r["amount"]),
                currency=r["currency"],
                exchange_rate=_str_to_dec(r["exchange_rate"]),
                description=r["description"],
                included_in_cost=bool(r["included_in_cost"]),
                imputable_percent=Decimal(r["imputable_percent"]),
                allocation_method=(
                    AllocationMethod(r["allocation_method"]) if r["allocation_method"] else None
                ),
            )
            for r in exp_rows
        ]

        calculation: CalculationResult | None = None
        if calc_row:
            calculation = CalculationResult(
                is_valid=True,
                errors=[],
                warnings=[],
                total_products_clp=Decimal(calc_row["total_products_clp"]),
                total_expenses_clp=Decimal(calc_row["total_expenses_clp"]),
                total_imputable_expenses_clp=Decimal(calc_row["total_imputable_expenses_clp"]),
                total_excluded_expenses_clp=Decimal(calc_row["total_excluded_expenses_clp"]),
                total_acquisition_cost_clp=Decimal(calc_row["total_acquisition_cost_clp"]),
                lines=_deserialize_line_results(calc_row["line_results_json"]),
                expenses=_deserialize_expense_results(calc_row["expense_results_json"]),
            )

        return PurchaseRecord(
            id=prow["id"],
            purchase_type=PurchaseType(prow["purchase_type"]),
            name=prow["name"],
            purchase_date=prow["purchase_date"],
            destination_or_origin=prow["destination_or_origin"],
            supplier=prow["supplier"],
            default_currency=prow["default_currency"],
            default_exchange_rate=Decimal(prow["default_exchange_rate"]),
            default_allocation_method=AllocationMethod(prow["default_allocation_method"]),
            notes=prow["notes"],
            status=prow["status"],
            current_revision=int(prow["current_revision"]),
            created_at=prow["created_at"],
            updated_at=prow["updated_at"],
            lines=lines,
            expenses=expenses,
            calculation=calculation,
        )

    def list_purchases(
        self,
        search: str = "",
        purchase_type: PurchaseType | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        include_archived: bool = False,
    ) -> list[PurchaseSummary]:
        """List purchases filtered by name/product search, modality, date, and archive state."""
        clauses: list[str] = []
        params: list[object] = []

        if not include_archived:
            clauses.append("p.status != 'archived'")
        if purchase_type is not None:
            clauses.append("p.purchase_type = ?")
            params.append(purchase_type.value)
        if date_from:
            clauses.append("p.purchase_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("p.purchase_date <= ?")
            params.append(date_to)
        if search and search.strip():
            like = f"%{search.strip()}%"
            clauses.append(
                """(
                    p.name LIKE ?
                    OR p.destination_or_origin LIKE ?
                    OR p.supplier LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM purchase_lines pl2
                        WHERE pl2.purchase_id = p.id
                          AND (
                              pl2.product_name_snapshot LIKE ?
                              OR COALESCE(pl2.sku_snapshot, '') LIKE ?
                          )
                    )
                )"""
            )
            params.extend([like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT
                p.*,
                COALESCE(cr.total_products_clp, '0') AS total_products_clp,
                COALESCE(cr.total_expenses_clp, '0') AS total_expenses_clp,
                COALESCE(cr.total_imputable_expenses_clp, '0') AS total_imputable_expenses_clp,
                COALESCE(cr.total_acquisition_cost_clp, '0') AS total_acquisition_cost_clp,
                (SELECT COUNT(*) FROM purchase_lines pl WHERE pl.purchase_id = p.id) AS line_count
            FROM purchases p
            LEFT JOIN calculation_results cr ON cr.purchase_id = p.id
            {where_sql}
            ORDER BY p.purchase_date DESC, p.updated_at DESC
        """

        with self.db.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [
            PurchaseSummary(
                id=r["id"],
                purchase_type=PurchaseType(r["purchase_type"]),
                name=r["name"],
                purchase_date=r["purchase_date"],
                destination_or_origin=r["destination_or_origin"],
                supplier=r["supplier"],
                default_currency=r["default_currency"],
                status=r["status"],
                current_revision=int(r["current_revision"]),
                total_products_clp=Decimal(r["total_products_clp"]),
                total_expenses_clp=Decimal(r["total_expenses_clp"]),
                total_imputable_expenses_clp=Decimal(r["total_imputable_expenses_clp"]),
                total_acquisition_cost_clp=Decimal(r["total_acquisition_cost_clp"]),
                line_count=int(r["line_count"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def duplicate_as_draft(self, purchase_id: str) -> PurchaseRecord:
        """Create an unsaved copy of an existing purchase ready for editing (RF-08)."""
        original = self.get_purchase(purchase_id)
        if not original:
            raise ValueError("No se encontró la compra para duplicar.")

        return PurchaseRecord(
            id=None,
            purchase_type=original.purchase_type,
            name=f"{original.name} (Copia)",
            purchase_date=original.purchase_date,
            destination_or_origin=original.destination_or_origin,
            supplier=original.supplier,
            default_currency=original.default_currency,
            default_exchange_rate=original.default_exchange_rate,
            default_allocation_method=original.default_allocation_method,
            notes=original.notes,
            status="saved",
            current_revision=1,
            lines=[
                PurchaseLineInput(
                    line_index=idx,
                    product_id=line.product_id,
                    product_name=line.product_name,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    currency=line.currency,
                    exchange_rate=line.exchange_rate,
                    unit=line.unit,
                    sku=line.sku,
                    supplier=line.supplier,
                    category=line.category,
                    unit_weight=line.unit_weight,
                    unit_volume=line.unit_volume,
                    notes=line.notes,
                )
                for idx, line in enumerate(original.lines)
            ],
            expenses=[
                ExpenseInput(
                    expense_index=idx,
                    category=exp.category,
                    amount=exp.amount,
                    currency=exp.currency,
                    exchange_rate=exp.exchange_rate,
                    description=exp.description,
                    included_in_cost=exp.included_in_cost,
                    imputable_percent=exp.imputable_percent,
                    allocation_method=exp.allocation_method,
                )
                for idx, exp in enumerate(original.expenses)
            ],
        )

    def archive_purchase(self, purchase_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE purchases SET status = 'archived', updated_at = ? WHERE id = ?",
                (utc_now_iso(), purchase_id),
            )

    def unarchive_purchase(self, purchase_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE purchases SET status = 'saved', updated_at = ? WHERE id = ?",
                (utc_now_iso(), purchase_id),
            )

    def delete_purchase(self, purchase_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM purchases WHERE id = ?", (purchase_id,))

    def list_revisions(self, purchase_id: str) -> list[PurchaseRevisionInfo]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM purchase_revisions
                WHERE purchase_id = ?
                ORDER BY revision_number DESC
                """,
                (purchase_id,),
            ).fetchall()
        return [
            PurchaseRevisionInfo(
                id=r["id"],
                purchase_id=r["purchase_id"],
                revision_number=int(r["revision_number"]),
                change_note=r["change_note"],
                snapshot_json=r["snapshot_json"],
                created_at=r["created_at"],
            )
            for r in rows
        ]


class ScenarioRepository:
    """Repository for saved price simulation scenarios (RF-07)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save(
        self,
        product_name: str,
        simulation: PriceSimulationResult,
        purchase_id: str | None = None,
        product_id: str | None = None,
        notes: str = "",
    ) -> SalesScenarioRecord:
        sid = _new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO sales_scenarios (
                    id, purchase_id, product_id, product_name, unit_cost_clp,
                    mode, net_sale_price_clp, gross_profit_clp,
                    gross_margin_percent, markup_percent, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    purchase_id,
                    product_id,
                    product_name.strip(),
                    str(simulation.unit_cost_clp),
                    simulation.mode,
                    str(simulation.net_sale_price_clp),
                    str(simulation.gross_profit_clp),
                    _dec_to_str(simulation.gross_margin_percent),
                    _dec_to_str(simulation.markup_percent),
                    notes.strip(),
                    now,
                ),
            )
        return SalesScenarioRecord(
            id=sid,
            purchase_id=purchase_id,
            product_id=product_id,
            product_name=product_name.strip(),
            unit_cost_clp=simulation.unit_cost_clp,
            mode=simulation.mode,
            net_sale_price_clp=simulation.net_sale_price_clp,
            gross_profit_clp=simulation.gross_profit_clp,
            gross_margin_percent=simulation.gross_margin_percent,
            markup_percent=simulation.markup_percent,
            notes=notes.strip(),
            created_at=now,
        )

    def list_recent(
        self,
        product_id: str | None = None,
        purchase_id: str | None = None,
        limit: int = 50,
    ) -> list[SalesScenarioRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if product_id:
            clauses.append("product_id = ?")
            params.append(product_id)
        if purchase_id:
            clauses.append("purchase_id = ?")
            params.append(purchase_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self.db.transaction() as conn:
            rows = conn.execute(
                f"SELECT * FROM sales_scenarios {where_sql} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            SalesScenarioRecord(
                id=r["id"],
                purchase_id=r["purchase_id"],
                product_id=r["product_id"],
                product_name=r["product_name"],
                unit_cost_clp=Decimal(r["unit_cost_clp"]),
                mode=r["mode"],
                net_sale_price_clp=Decimal(r["net_sale_price_clp"]),
                gross_profit_clp=Decimal(r["gross_profit_clp"]),
                gross_margin_percent=_str_to_dec(r["gross_margin_percent"]),
                markup_percent=_str_to_dec(r["markup_percent"]),
                notes=r["notes"],
                created_at=r["created_at"],
            )
            for r in rows
        ]


class SettingsRepository:
    """Key-value application settings repository (RF-11)."""

    DEFAULTS: dict[str, str] = {
        "default_currency": "CLP",
        "default_allocation_method": AllocationMethod.VALUE.value,
        "unit_cost_decimals": "2",
        "custom_currencies": "",
        "auto_backup_enabled": "1",
        "last_auto_backup_date": "",
        "backup_retention_count": "30",
    }

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str, default: str | None = None) -> str:
        fallback = self.DEFAULTS.get(key, "") if default is None else default
        with self.db.transaction() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else fallback

    def set(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )

    def get_all(self) -> dict[str, str]:
        result = dict(self.DEFAULTS)
        with self.db.transaction() as conn:
            for row in conn.execute("SELECT key, value FROM settings").fetchall():
                result[row["key"]] = row["value"]
        return result

    def get_available_currencies(self) -> list[str]:
        base = ["CLP", "ARS", "USD"]
        raw = self.get("custom_currencies", "")
        for token in raw.split(","):
            code = token.strip().upper()
            if code and code not in base:
                base.append(code)
        return base
