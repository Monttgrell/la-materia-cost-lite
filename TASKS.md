# TASKS.md — Backlog priorizado (MVP v0.1.0)

## Fase 0 — Inicialización
- [x] Verificar carpeta, inicializar Git, configurar remoto `origin` y ramas `main` / `develop`
- [x] Crear `.venv` Python 3.12 e instalar dependencias con versiones fijadas
- [x] Crear estructura de carpetas, `.gitignore`, `pyproject.toml`, `requirements*.txt`
- [x] Crear archivos de continuidad (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `PROGRESS.md`, `TASKS.md`, `HANDOFF.md`) y `docs/*.md`
- [ ] Primer checkpoint (`main` + `develop`) y push a `origin`

## Fase 1 — Motor financiero (RF-04, RF-05, RF-07)
- [ ] Modelos de dominio (`PurchaseType`, `AllocationMethod`, `LineInput`, `ExpenseInput`, `CalculationResult`, `PriceSimulation`)
- [ ] Motor puro de conversión monetaria, prorrateo por valor/cantidad/peso/volumen, mayores restos con desempate determinista y validación estricta
- [ ] Simulador comercial (precio neto, margen bruto, markup)
- [ ] Pruebas unitarias obligatorias (Casos 1, 2, 3 + edge cases de redondeo, exclusiones, imputación parcial, denominadores inválidos, incompatibilidad de unidades)

## Fase 2 — Persistencia SQLite (RF-08, RF-09, RF-11)
- [ ] Resolución de rutas modo local / modo portable
- [ ] Conexión SQLite con `PRAGMA foreign_keys = ON` y migraciones versionadas (`migrations/001_initial.sql`)
- [ ] Repositorios para `products`, `purchases`, `purchase_lines`, `expenses`, `purchase_revisions`, `calculation_results`, `sales_scenarios`, `settings`
- [ ] Pruebas de persistencia, SKU opcional único, revisiones históricas e inmutabilidad de snapshots

## Fase 3–5 — UI principal: Nueva compra (directa + importación + gastos + multimoneda)
- [ ] Ventana principal minimalista (tema claro, acentos verde oscuro, navegación lateral de 4 secciones)
- [ ] Pantalla integrada "Nueva compra" (Info general, tabla editable con autocompletado y pegado Excel, gastos con categorías rápidas y calculadora TC, resultados en vivo y desglose)
- [ ] Soporte completo de Compra directa e Importación externa y edición de compras existentes

## Fase 6–7 — Historial, Catálogo y Simulador
- [ ] Pantalla de Historial con búsqueda por nombre/producto, filtros por fecha y modalidad, consulta, duplicación, edición con historial de revisiones y archivado/eliminación confirmada
- [ ] Pantalla de Productos (catálogo simple con último costo conocido, historial de compras y edición sin alterar snapshots)
- [ ] Diálogo Simulador de precios accesible desde resultados de compra y productos

## Fase 8–9 — Excel, Respaldos y Configuración
- [ ] Plantilla `.xlsx`, importación con vista previa, validación por fila y atomicidad, neutralización anti-fórmulas
- [ ] Exportación `.xlsx` de compra completa, costos unitarios, gastos/prorrateos, historial y catálogo
- [ ] Respaldo manual, respaldo automático diario al iniciar/ejecutar, restauración validada (`sqlite3.backup`), configuración persistente

## Fase 10–12 — Verificación, Empaquetado y Entrega
- [ ] Pruebas de integración + `pytest-qt` de flujos principales + `ruff check`
- [ ] Empaquetado Windows portable (`LaMateriaCostLite.exe` en carpeta autocontenida + ZIP) y verificación en Windows
- [ ] Spec/script y workflow GitHub Actions para CI + build Windows y macOS
- [ ] Actualización final de `docs/USER_MANUAL.md`, `docs/BUILD.md`, `docs/TESTING.md`, `docs/KNOWN_LIMITATIONS.md`, `HANDOFF.md`
