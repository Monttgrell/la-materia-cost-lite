"""SQLite database management, versioned migrations, and consistent backup/restore."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from cost_lite.utils.paths import get_migrations_dir

REQUIRED_TABLES = frozenset(
    {
        "products",
        "purchases",
        "purchase_lines",
        "expenses",
        "calculation_results",
        "purchase_revisions",
        "sales_scenarios",
        "settings",
    }
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class Database:
    """Lightweight SQLite wrapper enforcing foreign keys, transactions, and migrations."""

    def __init__(self, db_path: Path, migrations_dir: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.migrations_dir = Path(migrations_dir) if migrations_dir else get_migrations_dir()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        """Open a new SQLite connection with foreign keys and safe pragmas enabled."""
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager executing operations inside an atomic transaction."""
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def apply_migrations(self) -> list[str]:
        """Apply all pending versioned SQL migrations in lexical order."""
        applied_now: list[str] = []
        if not self.migrations_dir.is_dir():
            raise FileNotFoundError(
                f"No se encontró la carpeta de migraciones: {self.migrations_dir}"
            )

        migration_files = sorted(self.migrations_dir.glob("*.sql"))
        conn = self.connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

            existing = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }

            pending = [f for f in migration_files if f.name not in existing]
            if pending and existing and self.db_path.exists():
                # Create an automatic pre-migration safety backup when upgrading an existing DB.
                pre_dir = self.db_path.parent / "backups"
                pre_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                self.backup_to(pre_dir / f"pre_migration_{stamp}.sqlite3")

            for mig_file in pending:
                sql = mig_file.read_text(encoding="utf-8")
                with conn:
                    # executescript commits first, so execute statements sequentially inside tx
                    self._execute_sql_statements(conn, sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                        (mig_file.name, utc_now_iso()),
                    )
                applied_now.append(mig_file.name)
            return applied_now
        finally:
            conn.close()

    @staticmethod
    def _execute_sql_statements(conn: sqlite3.Connection, sql: str) -> None:
        """Execute a multi-statement SQL script while keeping foreign keys enabled."""
        buffer: list[str] = []
        for line in sql.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue
            buffer.append(line)
            statement = "\n".join(buffer)
            if sqlite3.complete_statement(statement):
                if not statement.strip().upper().startswith("PRAGMA "):
                    conn.execute(statement)
                buffer.clear()
        if buffer:
            rem = "\n".join(buffer).strip()
            if rem and not rem.upper().startswith("PRAGMA "):
                conn.execute(rem)

    def get_applied_migrations(self) -> list[str]:
        """Return ordered list of applied migration filenames."""
        with self.transaction() as conn:
            rows = conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version ASC"
            ).fetchall()
            return [row["version"] for row in rows]

    def backup_to(self, destination_path: Path) -> Path:
        """Create a consistent SQLite backup using sqlite3.Connection.backup (RF-11)."""
        dest = Path(destination_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file first and rename atomically to avoid partial files.
        temp_dest = dest.with_suffix(dest.suffix + ".tmp")
        if temp_dest.exists():
            temp_dest.unlink()

        src_conn = self.connect()
        try:
            dst_conn = sqlite3.connect(str(temp_dest))
            try:
                src_conn.backup(dst_conn)
                dst_conn.commit()
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        if dest.exists():
            dest.unlink()
        temp_dest.replace(dest)
        return dest

    @staticmethod
    def validate_backup_file(backup_path: Path) -> tuple[bool, str]:
        """Validate that a candidate backup is an intact SQLite DB with expected schema."""
        path = Path(backup_path)
        if not path.is_file():
            return False, "El archivo de respaldo no existe."
        if path.stat().st_size < 100:
            return False, "El archivo seleccionado no es una base de datos SQLite válida."

        # Check SQLite header magic bytes
        with path.open("rb") as fh:
            header = fh.read(16)
        if header != b"SQLite format 3\x00":
            return False, "El archivo no corresponde a una base de datos SQLite válida."

        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                integrity = conn.execute("PRAGMA integrity_check;").fetchone()
                if not integrity or str(integrity[0]).lower() != "ok":
                    return False, "La verificación de integridad del respaldo falló."

                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                missing = REQUIRED_TABLES - tables
                if missing:
                    return (
                        False,
                        f"El respaldo no contiene la estructura esperada (faltan: "
                        f"{', '.join(sorted(missing))}).",
                    )
            finally:
                conn.close()
        except sqlite3.DatabaseError as exc:
            return False, f"Error al leer el respaldo SQLite: {exc}"

        return True, "Respaldo válido e íntegro."

    def restore_from(self, backup_path: Path, safety_backup_dir: Path | None = None) -> Path | None:
        """Validate a backup and restore it safely via SQLite's backup API."""
        ok, message = self.validate_backup_file(backup_path)
        if not ok:
            raise ValueError(message)

        safety_path: Path | None = None
        if self.db_path.exists():
            backup_dir = safety_backup_dir or (self.db_path.parent / "backups")
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safety_path = self.backup_to(backup_dir / f"pre_restore_{stamp}.sqlite3")

        src_conn = sqlite3.connect(str(Path(backup_path).resolve()))
        try:
            dst_conn = self.connect()
            try:
                src_conn.backup(dst_conn)
                dst_conn.commit()
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        # Run any newer migrations if restoring an older backup version
        self.apply_migrations()
        return safety_path
