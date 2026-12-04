# HANDOFF.md — Estado de relevo multiagente

- **Último checkpoint:** MVP v0.1.0 funcional, probado (31/31 tests + `ruff` limpio) y empaquetado portable para Windows x86-64 verificado.
- **Rama activa:** `develop`
- **Tarea actual:** MVP v0.1.0 técnicamente completado en `develop`.
- **Siguiente tarea prioritaria:**
  1. Confirmar cambio de repositorio GitHub a **Privado** por parte del dueño.
  2. Ejecutar `.github/workflows/build.yml` en GitHub Actions para compilar y descargar el paquete nativo de macOS (ARM64/x86-64) y verificar en un Mac físico.
  3. Validar operativamente el flujo de compras y método de prorrateo con el dueño de La Matería antes de publicar el tag `v0.1.0` en `main`.

## Archivos relevantes
- Motor financiero y simulador: `src/cost_lite/domain/engine.py`, `src/cost_lite/domain/simulator.py`
- Persistencia y migraciones: `migrations/001_initial.sql`, `src/cost_lite/persistence/database.py`, `src/cost_lite/persistence/repositories.py`
- Servicios Excel y respaldos: `src/cost_lite/services/excel_service.py`, `src/cost_lite/services/backup_service.py`
- Interfaz PySide6: `src/cost_lite/ui/main_window.py`, `src/cost_lite/ui/purchase_view.py`, `src/cost_lite/ui/history_view.py`, `src/cost_lite/ui/catalog_view.py`, `src/cost_lite/ui/settings_view.py`, `src/cost_lite/ui/dialogs.py`
- Empaquetado y CI/CD: `packaging/LaMateriaCostLite.spec`, `scripts/build_windows.ps1`, `scripts/build_macos.sh`, `.github/workflows/ci.yml`, `.github/workflows/build.yml`

## Pruebas realizadas
- `.venv\Scripts\ruff.exe check src tests` -> `All checks passed!`
- `.venv\Scripts\pytest.exe -v` -> `31 passed in 1.80s` (engine, simulator, persistence, backup, excel, pytest-qt UI)
- Build Windows portable (`.\scripts\build_windows.ps1`): generado `dist\LaMateriaCostLite-0.1.0-windows-x86_64-portable.zip` (46,27 MB) y verificado arranque real de `LaMateriaCostLite.exe` (`EXIT_CODE=0`, creación automática de `data\cost_lite.sqlite3` y `data\backups\auto_backup_*.sqlite3` en modo portable).

## Errores o alertas pendientes
- **Privacidad de GitHub**: `https://github.com/Monttgrell/la-materia-cost-lite` figuraba público al momento de inicialización. No subir datos reales hasta cambiarlo a privado.
- **macOS**: compilación nativa preparada en `scripts/build_macos.sh` y `.github/workflows/build.yml`, pendiente de verificación binaria en hardware/runner macOS.

## Comandos para continuar
```powershell
git status
.venv\Scripts\ruff.exe check src tests
.venv\Scripts\pytest.exe -v
.venv\Scripts\python.exe -m cost_lite
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```
