"""SQLite persistence, migrations, catalog, and history revision tests."""

from decimal import Decimal
from pathlib import Path

import pytest

from cost_lite.domain import (
    AllocationMethod,
    ExpenseInput,
    PurchaseCalculationInput,
    PurchaseLineInput,
    PurchaseType,
    calculate_purchase,
    simulate_from_target_margin,
)
from cost_lite.persistence import (
    Database,
    ProductRepository,
    PurchaseRecord,
    PurchaseRepository,
    ScenarioRepository,
    SettingsRepository,
)


def _make_sample_purchase(name: str = "Viaje Mendoza") -> tuple[PurchaseRecord, object]:
    lines = [
        PurchaseLineInput(0, "Aceite de oliva", Decimal("10"), Decimal("2000"), "CLP"),
        PurchaseLineInput(1, "Vino Malbec", Decimal("20"), Decimal("4000"), "CLP"),
    ]
    expenses = [
        ExpenseInput(0, "Bencina / combustible", Decimal("20000"), "CLP"),
    ]
    calc = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.DIRECT,
            lines=lines,
            expenses=expenses,
        )
    )
    record = PurchaseRecord(
        id=None,
        purchase_type=PurchaseType.DIRECT,
        name=name,
        purchase_date="2026-04-15",
        destination_or_origin="Mendoza, Argentina",
        default_currency="CLP",
        default_exchange_rate=Decimal("1"),
        default_allocation_method=AllocationMethod.VALUE,
        lines=lines,
        expenses=expenses,
    )
    return record, calc


def test_migrations_idempotent_and_foreign_keys_enabled(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.sqlite3")
    first = db.apply_migrations()
    second = db.apply_migrations()

    assert first == ["001_initial.sql"]
    assert second == []
    assert db.get_applied_migrations() == ["001_initial.sql"]

    with db.transaction() as conn:
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk == 1


def test_products_without_sku_and_unique_sku_enforcement(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.sqlite3")
    db.apply_migrations()
    repo = ProductRepository(db)

    # Multiple products without SKU must be allowed (RF-02)
    p1 = repo.create("Mate artesanal", sku=None)
    p2 = repo.create("Bombilla acero", sku="")
    p3 = repo.create("Termo clásico", sku="   ")
    assert p1.sku is None and p2.sku is None and p3.sku is None

    # Non-empty SKU must be unique
    p4 = repo.create("Yerba 1kg", sku="YER-001")
    assert p4.sku == "YER-001"
    with pytest.raises(ValueError, match="YER-001"):
        repo.create("Otra yerba", sku="YER-001")


def test_purchase_persistence_across_restart_and_revisions(tmp_path: Path) -> None:
    db_path = tmp_path / "persist.sqlite3"
    db1 = Database(db_path)
    db1.apply_migrations()
    purchase_repo = PurchaseRepository(db1)

    record, calc = _make_sample_purchase("Viaje Abril")
    saved = purchase_repo.save_purchase(record, calc)
    assert saved.id is not None
    assert saved.current_revision == 1
    assert saved.calculation is not None
    assert saved.calculation.total_acquisition_cost_clp == Decimal("120000")

    # Edit purchase (correction) => creates revision 2 without losing revision 1
    updated_expenses = [ExpenseInput(0, "Bencina / combustible", Decimal("30000"), "CLP")]
    updated_calc = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.DIRECT,
            lines=saved.lines,
            expenses=updated_expenses,
        )
    )
    saved.expenses = updated_expenses
    updated = purchase_repo.save_purchase(saved, updated_calc, change_note="Ajuste boleta bencina")
    assert updated.current_revision == 2
    assert updated.calculation is not None
    assert updated.calculation.total_acquisition_cost_clp == Decimal("130000")

    # Simulate application restart with a fresh Database instance
    db2 = Database(db_path)
    purchase_repo2 = PurchaseRepository(db2)
    reloaded = purchase_repo2.get_purchase(updated.id)
    assert reloaded is not None
    assert reloaded.name == "Viaje Abril"
    assert reloaded.current_revision == 2
    assert reloaded.calculation is not None
    assert reloaded.calculation.total_acquisition_cost_clp == Decimal("130000")

    revisions = purchase_repo2.list_revisions(updated.id)
    assert len(revisions) == 2
    assert [r.revision_number for r in revisions] == [2, 1]
    assert revisions[0].change_note == "Ajuste boleta bencina"


def test_catalog_edit_does_not_alter_historical_purchase_snapshot(tmp_path: Path) -> None:
    """Editing a product name in catalog must keep the saved purchase snapshot intact (RF-09)."""
    db = Database(tmp_path / "snap.sqlite3")
    db.apply_migrations()
    prod_repo = ProductRepository(db)
    purch_repo = PurchaseRepository(db)

    record, calc = _make_sample_purchase("Viaje Histórico")
    saved = purch_repo.save_purchase(record, calc)
    assert saved.id is not None

    catalog = prod_repo.list_catalog()
    aceite = next(p for p in catalog if p.name == "Aceite de oliva")
    assert aceite.last_unit_cost_clp == Decimal("2400.000000")
    assert aceite.last_purchase_date == "2026-04-15"

    # Rename product in catalog
    prod_repo.update(aceite.id, name="Aceite Extra Virgen Premium", category="Gourmet")

    # Historical purchase snapshot must remain unchanged
    reloaded = purch_repo.get_purchase(saved.id)
    assert reloaded is not None
    assert reloaded.lines[0].product_name == "Aceite de oliva"
    assert reloaded.calculation is not None
    assert reloaded.calculation.lines[0].product_name == "Aceite de oliva"

    # Product purchase history still links correctly via internal product_id
    history = prod_repo.get_purchase_history(aceite.id)
    assert len(history) == 1
    assert history[0].product_name_snapshot == "Aceite de oliva"


def test_history_search_filters_duplicate_and_archive(tmp_path: Path) -> None:
    db = Database(tmp_path / "hist.sqlite3")
    db.apply_migrations()
    purch_repo = PurchaseRepository(db)

    rec1, calc1 = _make_sample_purchase("Compra Mendoza")
    saved1 = purch_repo.save_purchase(rec1, calc1)
    assert saved1.id is not None

    # Create an external import on another date
    imp_lines = [PurchaseLineInput(0, "Café en grano", Decimal("10"), Decimal("5"), "USD")]
    imp_calc = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.IMPORT,
            default_currency="USD",
            default_exchange_rate=Decimal("900"),
            lines=imp_lines,
        )
    )
    rec2 = PurchaseRecord(
        id=None,
        purchase_type=PurchaseType.IMPORT,
        name="Importación Colombia",
        purchase_date="2026-05-01",
        supplier="Proveedor Sur",
        default_currency="USD",
        default_exchange_rate=Decimal("900"),
        lines=imp_lines,
    )
    saved2 = purch_repo.save_purchase(rec2, imp_calc)
    assert saved2.id is not None

    # Search by product name finds purchase even when purchase name doesn't match
    by_prod = purch_repo.list_purchases(search="Malbec")
    assert len(by_prod) == 1
    assert by_prod[0].name == "Compra Mendoza"

    # Filter by type and date
    only_import = purch_repo.list_purchases(purchase_type=PurchaseType.IMPORT)
    assert len(only_import) == 1
    assert only_import[0].id == saved2.id

    may_only = purch_repo.list_purchases(date_from="2026-05-01", date_to="2026-05-31")
    assert len(may_only) == 1

    # Duplicate as draft
    draft = purch_repo.duplicate_as_draft(saved1.id)
    assert draft.id is None
    assert "(Copia)" in draft.name
    assert len(draft.lines) == 2

    # Archive hides from default listing
    purch_repo.archive_purchase(saved1.id)
    assert len(purch_repo.list_purchases()) == 1
    assert len(purch_repo.list_purchases(include_archived=True)) == 2


def test_scenarios_and_settings_persistence(tmp_path: Path) -> None:
    db = Database(tmp_path / "misc.sqlite3")
    db.apply_migrations()
    scen_repo = ScenarioRepository(db)
    settings_repo = SettingsRepository(db)

    sim = simulate_from_target_margin(Decimal("2400"), Decimal("40"))
    saved_scen = scen_repo.save("Producto A", sim, notes="Escenario minorista")
    recent = scen_repo.list_recent()
    assert len(recent) == 1
    assert recent[0].id == saved_scen.id
    assert recent[0].net_sale_price_clp == Decimal("4000.00")

    settings_repo.set("default_currency", "USD")
    settings_repo.set("custom_currencies", "EUR, BRL")
    assert settings_repo.get("default_currency") == "USD"
    assert settings_repo.get_available_currencies() == ["CLP", "ARS", "USD", "EUR", "BRL"]
