"""Backup and restore service using SQLite's consistent backup API (RF-11)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from cost_lite.persistence.database import Database
from cost_lite.persistence.repositories import SettingsRepository


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    filename: str
    size_bytes: int
    modified_at: datetime
    is_auto: bool


class BackupService:
    """Manages manual backups, daily automatic backups, and validated restores."""

    def __init__(self, db: Database, settings: SettingsRepository, backups_dir: Path) -> None:
        self.db = db
        self.settings = settings
        self.backups_dir = Path(backups_dir)
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def create_manual_backup(self, destination_path: Path | None = None) -> Path:
        """Create a consistent manual SQLite backup."""
        if destination_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            destination_path = self.backups_dir / f"manual_backup_{stamp}.sqlite3"
        return self.db.backup_to(destination_path)

    def ensure_daily_auto_backup(self, today: date | None = None) -> Path | None:
        """Create a daily automatic backup once per day while the application runs."""
        if self.settings.get("auto_backup_enabled", "1") != "1":
            return None

        current_day = (today or date.today()).isoformat()
        last_day = self.settings.get("last_auto_backup_date", "")
        if last_day == current_day:
            return None

        target = self.backups_dir / f"auto_backup_{current_day.replace('-', '')}.sqlite3"
        created = self.db.backup_to(target)
        self.settings.set("last_auto_backup_date", current_day)
        self._prune_old_auto_backups()
        return created

    def _prune_old_auto_backups(self) -> None:
        try:
            retention = max(1, int(self.settings.get("backup_retention_count", "30")))
        except ValueError:
            retention = 30
        auto_files = sorted(
            self.backups_dir.glob("auto_backup_*.sqlite3"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in auto_files[retention:]:
            try:
                old_file.unlink()
            except OSError:
                pass

    def list_backups(self) -> list[BackupInfo]:
        """List existing backups in the configured backups folder, newest first."""
        if not self.backups_dir.exists():
            return []
        infos: list[BackupInfo] = []
        for path in self.backups_dir.glob("*.sqlite3"):
            stat = path.stat()
            infos.append(
                BackupInfo(
                    path=path,
                    filename=path.name,
                    size_bytes=stat.st_size,
                    modified_at=datetime.fromtimestamp(stat.st_mtime),
                    is_auto=path.name.startswith("auto_backup_"),
                )
            )
        infos.sort(key=lambda info: info.modified_at, reverse=True)
        return infos

    def validate_backup(self, backup_path: Path) -> tuple[bool, str]:
        return self.db.validate_backup_file(backup_path)

    def restore_backup(self, backup_path: Path) -> Path | None:
        """Validate and safely restore a backup, saving a pre-restore safety copy."""
        return self.db.restore_from(backup_path, safety_backup_dir=self.backups_dir)
