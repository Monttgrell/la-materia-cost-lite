"""Local and portable path resolution for Windows and macOS."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_FOLDER_NAME = "LaMateriaCostLite"
DB_FILENAME = "cost_lite.sqlite3"
PORTABLE_MARKER = "portable.mode"
BOOTSTRAP_CONFIG_FILENAME = "storage_location.txt"


@dataclass(frozen=True)
class AppPaths:
    """Resolved runtime directories for database, backups, and exports."""

    mode: str  # "portable" | "local" | "custom"
    data_dir: Path
    db_path: Path
    backups_dir: Path
    exports_dir: Path

    def ensure_exists(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)


def get_resource_root() -> Path:
    """Locate bundled assets/migrations directory for both dev and PyInstaller builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    # In dev mode: src/cost_lite/utils/paths.py -> repo root is 3 levels up from src/
    return Path(__file__).resolve().parents[3]


def get_migrations_dir() -> Path:
    """Return absolute path to the versioned SQL migrations folder."""
    return get_resource_root() / "migrations"


def get_executable_container_dir() -> Path:
    """Return the directory adjacent to the executable or macOS .app bundle.

    Never returns a directory inside PyInstaller's temporary _MEIPASS or inside a .app bundle.
    """
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        # macOS bundle layout: <container>/LaMateriaCostLite.app/Contents/MacOS/LaMateriaCostLite
        if (
            sys.platform == "darwin"
            and exe_path.parent.name == "MacOS"
            and exe_path.parent.parent.name == "Contents"
            and exe_path.parent.parent.parent.suffix == ".app"
        ):
            return exe_path.parent.parent.parent.parent
        return exe_path.parent
    return Path.cwd()


def get_default_local_data_dir() -> Path:
    """Return the OS-standard per-user data directory."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_FOLDER_NAME
        return Path.home() / "AppData" / "Local" / APP_FOLDER_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_FOLDER_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / APP_FOLDER_NAME
    return Path.home() / ".local" / "share" / APP_FOLDER_NAME


def _read_custom_storage_override(bootstrap_dir: Path) -> Path | None:
    cfg = bootstrap_dir / BOOTSTRAP_CONFIG_FILENAME
    if cfg.is_file():
        raw = cfg.read_text(encoding="utf-8").strip()
        if raw:
            return Path(raw).expanduser()
    return None


def save_custom_storage_override(new_data_dir: Path | None) -> None:
    """Persist a user-chosen storage directory override in the OS local bootstrap folder."""
    bootstrap_dir = get_default_local_data_dir()
    bootstrap_dir.mkdir(parents=True, exist_ok=True)
    cfg = bootstrap_dir / BOOTSTRAP_CONFIG_FILENAME
    if new_data_dir is None:
        if cfg.exists():
            cfg.unlink()
    else:
        cfg.write_text(str(new_data_dir.resolve()), encoding="utf-8")


def resolve_app_paths(override_data_dir: Path | None = None) -> AppPaths:
    """Determine runtime paths according to override, env var, portable mode, or OS local mode."""
    if override_data_dir is not None:
        data_dir = override_data_dir.resolve()
        mode = "custom"
    elif env_dir := os.environ.get("COST_LITE_DATA_DIR", "").strip():
        data_dir = Path(env_dir).expanduser().resolve()
        mode = "portable"
    else:
        container = get_executable_container_dir()
        portable_marker = container / PORTABLE_MARKER
        portable_data = container / "data"
        if portable_marker.exists() or (getattr(sys, "frozen", False) and portable_data.is_dir()):
            data_dir = portable_data.resolve()
            mode = "portable"
        else:
            local_base = get_default_local_data_dir()
            custom_dir = _read_custom_storage_override(local_base)
            if custom_dir is not None:
                data_dir = custom_dir.resolve()
                mode = "custom"
            else:
                data_dir = local_base.resolve()
                mode = "local"

    paths = AppPaths(
        mode=mode,
        data_dir=data_dir,
        db_path=data_dir / DB_FILENAME,
        backups_dir=data_dir / "backups",
        exports_dir=data_dir / "exports",
    )
    paths.ensure_exists()
    return paths
