# Changelog

Todos los cambios relevantes de **La Matería Cost Lite** se documentan en este archivo siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [0.1.0] - 2026-12-03
### Added
- Motor financiero puro en `Decimal` (`domain/engine.py`) con conversión multimoneda (CLP base, ARS, USD y manuales), prorrateo por valor, cantidad, peso y volumen, método de mayores restos con desempate determinista y calculadora de tipo de cambio.
- Simulador comercial de precios (`domain/simulator.py`) con cálculo desde precio neto, margen bruto objetivo y markup objetivo.
- Persistencia local SQLite (`migrations/001_initial.sql`, `persistence/`) con migraciones versionadas, `PRAGMA foreign_keys = ON`, SKU opcional único, snapshots inmutables y revisiones históricas de compras.
- Interfaz de escritorio PySide6 en español (`ui/`) con navegación de 4 vistas (`Nueva compra`, `Historial`, `Productos`, `Configuración`), tema claro minimalista con acentos verde oscuro, cálculo automático en vivo, autocompletado, advertencia de nombres similares y pegado desde Excel.
- Servicio Excel `.xlsx` (`services/excel_service.py`) con plantilla mínima, vista previa y validación atómica por fila, exportaciones conciliadas y neutralización contra inyección de fórmulas.
- Respaldos manuales y automáticos diarios con restauración validada mediante `sqlite3.Connection.backup` (`services/backup_service.py`) y soporte de modo local y portable (`utils/paths.py`).
- Suite de 31 pruebas automatizadas (`pytest` + `pytest-qt`) y linting (`ruff`).
- Empaquetado portable PyInstaller para Windows x86-64 (verificado con smoke test) y scripts/workflows GitHub Actions para CI y compilación Windows/macOS.
