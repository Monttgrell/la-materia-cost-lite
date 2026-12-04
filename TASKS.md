# TASKS.md — Backlog priorizado (MVP v0.1.0)

## Fase 0 — Inicialización
- [x] Verificar carpeta, inicializar Git, configurar remoto `origin` y ramas `main` / `develop`
- [x] Crear `.venv` Python 3.12 e instalar dependencias con versiones fijadas
- [x] Crear estructura de carpetas, `.gitignore`, `pyproject.toml`, `requirements*.txt`
- [x] Crear archivos de continuidad (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `PROGRESS.md`, `TASKS.md`, `HANDOFF.md`) y `docs/*.md`
- [x] Primer checkpoint (`main` + `develop`) y push a `origin`

## Fase 1 — Motor financiero (RF-04, RF-05, RF-07)
- [x] Modelos de dominio (`PurchaseType`, `AllocationMethod`, `PurchaseLineInput`, `ExpenseInput`, `CalculationResult`, `PriceSimulationResult`)
- [x] Motor puro de conversión monetaria, prorrateo por valor/cantidad/peso/volumen, mayores restos con desempate determinista y validación estricta
- [x] Simulador comercial (precio neto, margen bruto, markup)
- [x] Pruebas unitarias obligatorias (Casos 1, 2, 3 + casos límite de redondeo, exclusiones, imputación parcial, denominadores inválidos, incompatibilidad de unidades)

## Fase 2 — Persistencia SQLite (RF-08, RF-09, RF-11)
- [x] Resolución de rutas modo local / modo portable / modo personalizado
- [x] Conexión SQLite con `PRAGMA foreign_keys = ON` y migraciones versionadas (`migrations/001_initial.sql`)
- [x] Repositorios para `products`, `purchases`, `purchase_lines`, `expenses`, `purchase_revisions`, `calculation_results`, `sales_scenarios`, `settings`
- [x] Pruebas de persistencia, SKU opcional único, revisiones históricas e inmutabilidad de snapshots

## Fase 3–5 — UI principal: Nueva compra (directa + importación + gastos + multimoneda)
- [x] Ventana principal minimalista (tema claro, acentos verde oscuro, navegación lateral de 4 secciones)
- [x] Pantalla integrada "Nueva compra" (Info general, tabla editable con autocompletado y pegado Excel, gastos con categorías rápidas y calculadora TC, resultados en vivo y desglose)
- [x] Soporte completo de Compra directa e Importación externa y edición con registro de revisiones

## Fase 6–7 — Historial, Catálogo y Simulador
- [x] Pantalla de Historial con búsqueda por nombre/producto, filtros por fecha y modalidad, consulta, duplicación, edición con historial de revisiones y archivado/eliminación confirmada
- [x] Pantalla de Productos (catálogo simple con último costo conocido, historial de compras y edición sin alterar snapshots)
- [x] Diálogo Simulador de precios accesible desde resultados de compra y productos

## Fase 8–9 — Excel, Respaldos y Configuración
- [x] Plantilla `.xlsx`, importación con vista previa, validación por fila y atomicidad, neutralización anti-fórmulas
- [x] Exportación `.xlsx` de compra completa, costos unitarios, gastos/prorrateos, historial y catálogo
- [x] Respaldo manual, respaldo automático diario al iniciar/ejecutar, restauración validada (`sqlite3.backup`), configuración persistente

## Fase 10–12 — Verificación, Empaquetado y Entrega
- [x] Pruebas de integración + `pytest-qt` de flujos principales + `ruff check` (31/31 OK)
- [x] Empaquetado Windows portable (`LaMateriaCostLite.exe` + ZIP 46,27 MB) y verificación con smoke test real
- [x] Spec/script macOS y workflows GitHub Actions (`ci.yml`, `build.yml`)
- [x] Actualización final de documentación

## Pendientes post-MVP (fuera de entorno actual / validación de negocio)
- [ ] Cambiar visibilidad del repositorio GitHub a **Privado** antes de cargar datos empresariales reales
- [ ] Ejecutar workflow `Build Portable Packages` en GitHub Actions para generar y probar el paquete binario nativo de macOS (ARM64 / x86-64)
- [ ] Revisar metodología de imputación de gastos en sesión operativa con el dueño de La Matería
- [ ] (Opcional) Mergear `develop` en `main` y crear tag `v0.1.0` tras validación del dueño
