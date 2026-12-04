# PROGRESS.md — Estado de avance

| Fase | Descripción | Estado | Notas |
|---|---|---|---|
| Fase 0 | Repositorio, requisitos, continuidad y dependencias | Completado | Entorno `.venv` Python 3.12.16 con dependencias fijadas; `main` y `develop` configuradas |
| Fase 1 | Motor financiero y pruebas | Completado | `domain/engine.py` + `domain/simulator.py` con `Decimal`, mayores restos y 16 pruebas unitarias |
| Fase 2 | SQLite, migraciones y persistencia | Completado | `migrations/001_initial.sql`, FK activas, repositorios con snapshots y revisiones |
| Fase 3 | Pantalla de compra directa | Completado | `ui/purchase_view.py` integrada con edición rápida, autocompletado, pegado Excel y cálculo en vivo |
| Fase 4 | Gastos y conversión monetaria | Completado | Chips rápidos, exclusión/imputación parcial, multimoneda y calculadora TC (`CLP / moneda`) |
| Fase 5 | Importación externa | Completado | Selector unificado de modalidad, categorías de importación y prorrateo mixto por gasto |
| Fase 6 | Historial y catálogo | Completado | `ui/history_view.py` (filtros, duplicar, revisiones, archivar) y `ui/catalog_view.py` |
| Fase 7 | Simulador de precios | Completado | `PriceSimulatorDialog` diferenciando margen bruto vs markup y guardado opcional de escenarios |
| Fase 8 | Excel import/export | Completado | Plantilla `.xlsx`, vista previa + errores por fila + atomicidad, exportaciones y anti-inyección |
| Fase 9 | Respaldos y configuración | Completado | Respaldo manual, respaldo automático diario, restauración validada (`sqlite3.backup`) y rutas local/portable |
| Fase 10 | Pruebas integrales y usabilidad | Completado | 31/31 pruebas pasando (`pytest` + `pytest-qt`) y `ruff check` sin errores |
| Fase 11 | Empaquetado Windows y macOS | Completado (Win verificado / macOS preparado) | Windows x86-64 compilado y verificado con smoke test (46,27 MB ZIP); macOS listo en script y GitHub Actions |
| Fase 12 | Documentación y entrega | Completado | Manual de usuario, arquitectura, build, pruebas, limitaciones y licencias actualizados |

## Alerta de seguridad del repositorio
- `https://github.com/Monttgrell/la-materia-cost-lite` respondió HTTP 200 sin autenticación al verificarse (repositorio **público**).
- Todo el código, pruebas y ejemplos usan únicamente datos ficticios. Cambiar el repositorio a **Privado** en GitHub antes de subir cualquier información empresarial real.
