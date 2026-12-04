# Estrategia y Registro de Pruebas

## Comandos de ejecución
```powershell
.venv\Scripts\ruff.exe check src tests
.venv\Scripts\pytest.exe -v
```

## Resultados verificados (MVP v0.1.0 — Windows 11 x86-64, Python 3.12.16)
- **Ruff lint**: `All checks passed!` (0 errores).
- **Pytest + pytest-qt**: **31 passed** (`0 failed`).
  - `tests/test_engine.py` (12 pruebas): Casos obligatorios 1, 2 y 3; gastos excluidos y parcialmente imputables; redondeo por mayores restos y desempate determinista; conciliación total; reparto por peso y volumen; rechazo de peso/volumen faltante; rechazo de unidades incompatibles en reparto por cantidad; denominadores inválidos y tipos de cambio inválidos; multimoneda simultánea; helpers de tipo de cambio y parseo decimal.
  - `tests/test_simulator.py` (4 pruebas): Precio neto, margen bruto objetivo, markup objetivo y validaciones límite (`margen >= 100%`, negativos).
  - `tests/test_persistence.py` (6 pruebas): Idempotencia de migraciones y `PRAGMA foreign_keys = ON`; múltiples productos sin SKU y unicidad de SKU informado; persistencia tras reinicio y revisiones históricas; inmutabilidad de snapshots al editar catálogo; búsqueda por nombre y producto, filtros, duplicación y archivado; escenarios y configuración.
  - `tests/test_backup.py` (2 pruebas): Respaldo manual, respaldo automático diario (una vez por día), restauración validada con copia de seguridad previa; rechazo de archivos corruptos o no SQLite.
  - `tests/test_excel.py` (4 pruebas): Plantilla `.xlsx` e importación mínima 3 columnas; reporte de errores por fila y bloqueo de fórmulas; atomicidad total al fallar importación de catálogo; exportaciones completas/parciales con totales conciliados y neutralización de inyección de fórmulas (`=`, `+`, `@`).
  - `tests/test_ui.py` (3 pruebas `pytest-qt`): Flujo completo compra directa Caso 1 con cálculo en vivo y guardado; importación externa Caso 2 con prorrateo mixto; advertencia de nombres similares y diálogos de calculadora TC y simulador de precios.
- **Smoke test binario Windows (`LaMateriaCostLite.exe`)**:
  - Compilado con `.\scripts\build_windows.ps1` (`PyInstaller 6.22.3`, modo `--onedir`, ZIP portable de **46,27 MB**).
  - Arranque real verificado (`EXIT_CODE=0`), creación automática de `data\cost_lite.sqlite3` y `data\backups\auto_backup_20261203.sqlite3` en modo portable.
- **macOS**: pendiente de verificación binaria en runner/equipo macOS (configurado en `.github/workflows/ci.yml` y `.github/workflows/build.yml`).
