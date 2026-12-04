"""Application service container wiring persistence, backups, and Excel services."""

from __future__ import annotations

from pathlib import Path

from cost_lite.persistence.database import Database
from cost_lite.persistence.repositories import (
    ProductRepository,
    PurchaseRepository,
    ScenarioRepository,
    SettingsRepository,
)
from cost_lite.services.backup_service import BackupService
from cost_lite.services.excel_service import ExcelService
from cost_lite.utils.paths import AppPaths, resolve_app_paths


class AppContext:
    """Central runtime dependency container for the desktop application."""

    def __init__(self, override_data_dir: Path | None = None, run_auto_backup: bool = True) -> None:
        self.paths: AppPaths = resolve_app_paths(override_data_dir=override_data_dir)
        self.db = Database(self.paths.db_path)
        self.db.apply_migrations()

        self.products = ProductRepository(self.db)
        self.purchases = PurchaseRepository(self.db)
        self.scenarios = ScenarioRepository(self.db)
        self.settings = SettingsRepository(self.db)
        self.backups = BackupService(self.db, self.settings, self.paths.backups_dir)
        self.excel = ExcelService()

        if run_auto_backup:
            self.backups.ensure_daily_auto_backup()
