"""Configuration and consistent SQLite backup/restore screen (RF-11)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cost_lite.domain import AllocationMethod
from cost_lite.services import AppContext, BackupInfo
from cost_lite.ui.styles import SectionCard
from cost_lite.utils.paths import save_custom_storage_override


class SettingsView(QWidget):
    """Application preferences, storage location, and backup/restore management."""

    settings_changed = Signal()
    database_restored = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._backups: list[BackupInfo] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 18, 20, 24)
        layout.setSpacing(14)

        title = QLabel("Configuración y respaldos")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        # Card 1: General Preferences
        pref_card = SectionCard(
            "Preferencias generales",
            "Valores predeterminados para nuevas compras y visualización.",
        )
        form = QFormLayout()
        form.setSpacing(10)

        self.currency_combo = QComboBox()
        self.allocation_combo = QComboBox()
        for m in AllocationMethod:
            self.allocation_combo.addItem(m.label_es, m.value)

        self.decimals_spin = QSpinBox()
        self.decimals_spin.setRange(0, 4)

        self.custom_currencies_edit = QLineEdit()
        self.custom_currencies_edit.setPlaceholderText("Ej: EUR, BRL, PEN (separadas por coma)")

        self.auto_backup_chk = QCheckBox(
            "Crear respaldo automático diario al utilizar la aplicación"
        )

        form.addRow("Moneda predeterminada:", self.currency_combo)
        form.addRow("Prorrateo predeterminado:", self.allocation_combo)
        form.addRow("Decimales en costo unitario:", self.decimals_spin)
        form.addRow("Monedas adicionales:", self.custom_currencies_edit)
        form.addRow("", self.auto_backup_chk)
        pref_card.main_layout.addLayout(form)

        save_row = QHBoxLayout()
        btn_save_prefs = QPushButton("Guardar preferencias")
        btn_save_prefs.setProperty("primary", True)
        btn_save_prefs.clicked.connect(self._save_preferences)
        save_row.addStretch(1)
        save_row.addWidget(btn_save_prefs)
        pref_card.main_layout.addLayout(save_row)
        layout.addWidget(pref_card)

        # Card 2: Storage Location & Portability
        storage_card = SectionCard(
            "Almacenamiento de datos",
            "Modo local estándar o modo portable. No abrir la misma base desde dos PCs a la vez.",
        )
        self.mode_label = QLabel("")
        self.mode_label.setStyleSheet("font-weight: 600; color: #1B4332;")
        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        sbtn_row = QHBoxLayout()
        btn_open_dir = QPushButton("Abrir carpeta de datos")
        btn_open_dir.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ctx.paths.data_dir)))
        )
        btn_change_dir = QPushButton("Cambiar carpeta de almacenamiento...")
        btn_change_dir.clicked.connect(self._change_storage_directory)
        btn_reset_dir = QPushButton("Usar ubicación estándar")
        btn_reset_dir.clicked.connect(self._reset_storage_directory)

        sbtn_row.addWidget(btn_open_dir)
        sbtn_row.addWidget(btn_change_dir)
        sbtn_row.addWidget(btn_reset_dir)
        sbtn_row.addStretch(1)

        storage_card.main_layout.addWidget(self.mode_label)
        storage_card.main_layout.addWidget(self.path_label)
        storage_card.main_layout.addLayout(sbtn_row)
        layout.addWidget(storage_card)

        # Card 3: Backups & Validated Restore
        backup_card = SectionCard(
            "Respaldos y restauración",
            "Copias consistentes mediante la API oficial de respaldo de SQLite.",
        )

        bbar = QHBoxLayout()
        btn_backup_now = QPushButton("Crear respaldo manual ahora")
        btn_backup_now.setProperty("primary", True)
        btn_backup_now.clicked.connect(self._create_manual_backup)

        btn_export_backup = QPushButton("Exportar respaldo a archivo...")
        btn_export_backup.clicked.connect(self._export_backup_file)

        btn_restore_file = QPushButton("Restaurar desde archivo...")
        btn_restore_file.setProperty("danger", True)
        btn_restore_file.clicked.connect(self._restore_from_file)

        bbar.addWidget(btn_backup_now)
        bbar.addWidget(btn_export_backup)
        bbar.addStretch(1)
        bbar.addWidget(btn_restore_file)
        backup_card.main_layout.addLayout(bbar)

        self.backup_table = QTableWidget(0, 4)
        self.backup_table.setHorizontalHeaderLabels(["Archivo", "Tipo", "Fecha", "Tamaño"])
        self.backup_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.backup_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.backup_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.backup_table.verticalHeader().setVisible(False)
        self.backup_table.setMinimumHeight(160)
        hdr = self.backup_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in (1, 2, 3):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        backup_card.main_layout.addWidget(self.backup_table)

        brow2 = QHBoxLayout()
        self.btn_restore_selected = QPushButton("Restaurar respaldo seleccionado")
        self.btn_restore_selected.setProperty("danger", True)
        self.btn_restore_selected.clicked.connect(self._restore_selected_backup)
        brow2.addStretch(1)
        brow2.addWidget(self.btn_restore_selected)
        backup_card.main_layout.addLayout(brow2)

        layout.addWidget(backup_card)
        layout.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        settings = self.ctx.settings.get_all()
        currencies = self.ctx.settings.get_available_currencies()

        self.currency_combo.clear()
        self.currency_combo.addItems(currencies)
        self.currency_combo.setCurrentText(settings.get("default_currency", "CLP"))

        try:
            method = AllocationMethod(settings.get("default_allocation_method", "value"))
        except ValueError:
            method = AllocationMethod.VALUE
        idx = self.allocation_combo.findData(method.value)
        if idx >= 0:
            self.allocation_combo.setCurrentIndex(idx)

        try:
            self.decimals_spin.setValue(int(settings.get("unit_cost_decimals", "2")))
        except ValueError:
            self.decimals_spin.setValue(2)

        self.custom_currencies_edit.setText(settings.get("custom_currencies", ""))
        self.auto_backup_chk.setChecked(settings.get("auto_backup_enabled", "1") == "1")

        mode_names = {
            "portable": "Modo Portable (carpeta de datos externa al ejecutable)",
            "local": "Modo Local (directorio estándar del sistema operativo)",
            "custom": "Modo Personalizado (directorio definido por el usuario)",
        }
        self.mode_label.setText(mode_names.get(self.ctx.paths.mode, self.ctx.paths.mode))
        self.path_label.setText(f"Base de datos activa: {self.ctx.paths.db_path}")

        self._refresh_backups_list()

    def _refresh_backups_list(self) -> None:
        self._backups = self.ctx.backups.list_backups()
        self.backup_table.setRowCount(len(self._backups))
        for idx, info in enumerate(self._backups):
            self.backup_table.setItem(idx, 0, QTableWidgetItem(info.filename))
            self.backup_table.setItem(
                idx, 1, QTableWidgetItem("Automático" if info.is_auto else "Manual / Seguridad")
            )
            self.backup_table.setItem(
                idx, 2, QTableWidgetItem(info.modified_at.strftime("%Y-%m-%d %H:%M:%S"))
            )
            kb = max(1, info.size_bytes // 1024)
            self.backup_table.setItem(idx, 3, QTableWidgetItem(f"{kb} KB"))

    def _save_preferences(self) -> None:
        self.ctx.settings.set("default_currency", self.currency_combo.currentText().strip().upper())
        raw_method = self.allocation_combo.currentData()
        method = AllocationMethod(raw_method) if raw_method else AllocationMethod.VALUE
        self.ctx.settings.set("default_allocation_method", method.value)
        self.ctx.settings.set("unit_cost_decimals", str(self.decimals_spin.value()))
        self.ctx.settings.set("custom_currencies", self.custom_currencies_edit.text().strip())
        self.ctx.settings.set(
            "auto_backup_enabled", "1" if self.auto_backup_chk.isChecked() else "0"
        )

        self.refresh()
        self.settings_changed.emit()
        QMessageBox.information(
            self, "Preferencias guardadas", "La configuración se actualizó correctamente."
        )

    def _change_storage_directory(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta de almacenamiento",
            str(self.ctx.paths.data_dir),
        )
        if not chosen:
            return
        new_dir = Path(chosen)
        if new_dir.resolve() == self.ctx.paths.data_dir.resolve():
            return

        ans = QMessageBox.question(
            self,
            "Confirmar cambio de carpeta",
            f"Se configurará la nueva carpeta de datos:\n{new_dir}\n\n"
            "¿Deseas copiar también una copia consistente de tu base actual a la nueva carpeta?\n"
            "El cambio se aplicará completamente al reiniciar la aplicación.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Cancel:
            return
        if ans == QMessageBox.StandardButton.Yes:
            self.ctx.db.backup_to(new_dir / self.ctx.paths.db_path.name)

        save_custom_storage_override(new_dir)
        QMessageBox.information(
            self,
            "Carpeta configurada",
            "Reinicia La Matería Cost Lite para utilizar la nueva ubicación de datos.",
        )

    def _reset_storage_directory(self) -> None:
        save_custom_storage_override(None)
        QMessageBox.information(
            self,
            "Ubicación restablecida",
            "Se restableció el directorio estándar del sistema. "
            "Reinicia la aplicación para aplicarlo.",
        )

    def _create_manual_backup(self) -> None:
        try:
            dest = self.ctx.backups.create_manual_backup()
        except Exception as exc:
            QMessageBox.critical(self, "Error en respaldo", str(exc))
            return
        self._refresh_backups_list()
        QMessageBox.information(
            self, "Respaldo creado", f"Respaldo consistente guardado en:\n{dest}"
        )

    def _export_backup_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar respaldo consistente",
            str(self.ctx.paths.backups_dir / "respaldo_cost_lite.sqlite3"),
            "Respaldo SQLite (*.sqlite3 *.db)",
        )
        if not path:
            return
        try:
            dest = self.ctx.backups.create_manual_backup(Path(path))
            QMessageBox.information(
                self, "Respaldo exportado", f"Respaldo exportado correctamente en:\n{dest}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al exportar respaldo", str(exc))

    def _restore_from_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar respaldo SQLite para restaurar",
            str(self.ctx.paths.backups_dir),
            "Respaldo SQLite (*.sqlite3 *.db);;Todos los archivos (*)",
        )
        if path:
            self._perform_restore(Path(path))

    def _restore_selected_backup(self) -> None:
        row = self.backup_table.currentRow()
        if not (0 <= row < len(self._backups)):
            QMessageBox.information(
                self, "Selecciona un respaldo", "Selecciona un respaldo de la lista para restaurar."
            )
            return
        self._perform_restore(self._backups[row].path)

    def _perform_restore(self, backup_path: Path) -> None:
        ok, msg = self.ctx.backups.validate_backup(backup_path)
        if not ok:
            QMessageBox.critical(self, "Respaldo inválido", msg)
            return

        ans = QMessageBox.warning(
            self,
            "Confirmar restauración",
            f"¿Restaurar la base de datos desde:\n{backup_path.name}?\n\n"
            "Antes de restaurar se creará automáticamente una copia "
            "de seguridad de los datos actuales.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        try:
            safety = self.ctx.backups.restore_backup(backup_path)
        except Exception as exc:
            QMessageBox.critical(self, "Error al restaurar", str(exc))
            return

        self.refresh()
        self.database_restored.emit()
        QMessageBox.information(
            self,
            "Restauración completada",
            f"La base de datos fue restaurada correctamente.\n"
            f"Copia de seguridad previa: {safety.name if safety else 'N/A'}",
        )
