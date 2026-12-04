"""Backup and validated restore tests (RF-11)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from cost_lite.domain import (
    PurchaseCalculationInput,
    PurchaseLineInput,
    PurchaseType,
    calculate_purchase,
)
from cost_lite.persistence import (
    Database,
    ProductRepository,
    PurchaseRecord,
    PurchaseRepository,
    SettingsRepository,
)
from cost_lite.services import BackupService


def test_manual_backup_daily_auto_backup_and_validated_restore(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.sqlite3")
    db.apply_migrations()
    settings = SettingsRepository(db)
    products = ProductRepository(db)
    purchases = PurchaseRepository(db)
    backups = BackupService(db, settings, tmp_path / "backups")

    # Add initial data and take a manual backup
    p1 = products.create("Producto Inicial", sku="INI-01")
    lines = [PurchaseLineInput(0, "Producto Inicial", Decimal("5"), Decimal("1000"), "CLP")]
    calc = calculate_purchase(PurchaseCalculationInput(PurchaseType.DIRECT, lines=lines))
    purchases.save_purchase(
        PurchaseRecord(None, PurchaseType.DIRECT, "Compra 1", "2026-04-01", lines=lines),
        calc,
    )

    backup_file = backups.create_manual_backup()
    assert backup_file.is_file()
    ok, _ = backups.validate_backup(backup_file)
    assert ok

    # Daily automatic backup runs once per day
    auto1 = backups.ensure_daily_auto_backup(today=date(2026, 4, 2))
    auto2 = backups.ensure_daily_auto_backup(today=date(2026, 4, 2))
    assert auto1 is not None and auto1.is_file()
    assert auto2 is None

    # Mutate database after backup
    products.create("Producto Posterior", sku="POST-02")
    assert len(products.list_catalog()) == 2

    # Restore backup => state reverts cleanly and safety backup is created
    safety = backups.restore_backup(backup_file)
    assert safety is not None and safety.is_file()
    catalog_after = products.list_catalog()
    assert len(catalog_after) == 1
    assert catalog_after[0].id == p1.id


def test_reject_invalid_or_corrupt_backup_files(tmp_path: Path) -> None:
    db = Database(tmp_path / "app.sqlite3")
    db.apply_migrations()
    settings = SettingsRepository(db)
    backups = BackupService(db, settings, tmp_path / "backups")

    fake = tmp_path / "not_a_db.sqlite3"
    fake.write_text("esto no es sqlite", encoding="utf-8")

    ok, msg = backups.validate_backup(fake)
    assert not ok
    assert "sqlite" in msg.lower()

    with pytest.raises(ValueError):
        backups.restore_backup(fake)
