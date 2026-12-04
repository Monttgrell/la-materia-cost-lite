# AGENTS.md — La Matería Cost Lite

Fuente principal de instrucciones permanentes para cualquier agente de desarrollo (Gemini Neon, Opus 5.5, GPT 6.2 Sol).

## 1. Proyecto y alcance
- **Nombre**: La Matería Cost Lite (`MVP v0.1.0`)
- **Repositorio**: `https://github.com/Monttgrell/la-materia-cost-lite`
- **Independencia**: Proyecto completamente independiente de *La Matería Cost Manager*. Nunca clonar, copiar ni modificar Cost Manager.
- **Idioma**: Código, identificadores técnicos y git commits en inglés; interfaz de usuario (UI) y manuales de usuario en español.

## 2. Protocolo multiagente obligatorio
1. Trabajar siempre en la rama `develop` (nunca force push ni reset destructivo).
2. Antes de iniciar: ejecutar `git status`, verificar remoto/rama, hacer `git pull --ff-only` si aplica y leer `AGENTS.md`, `HANDOFF.md` y `TASKS.md`.
3. Trabajar en unidades pequeñas, ejecutar pruebas específicas y luego pruebas integrales por hito.
4. Usar **Conventional Commits** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `build:`, `refactor:`).
5. Actualizar `PROGRESS.md`, `TASKS.md` y `HANDOFF.md` y hacer `git push origin develop` en cada checkpoint.
6. Nunca subir datos empresariales reales, credenciales, `.env` ni archivos `.sqlite`/`.db`.

## 3. Reglas de arquitectura y stack
- **Stack fijo**: Python 3.12+, PySide6 (Qt Widgets), `sqlite3`, `Decimal`, `openpyxl`, `pytest`, `pytest-qt`, `ruff`, `PyInstaller`.
- **Prohibido sin justificación documentada**: SQLAlchemy, Alembic, Pydantic, servidores HTTP, Docker, bases externas, integraciones de red.
- **Separación de capas**:
  - `src/cost_lite/domain/`: modelos y motor financiero puro (sin dependencias de Qt ni SQLite).
  - `src/cost_lite/persistence/`: conexión SQLite, migraciones versionadas (`migrations/`), repositorios y respaldos seguros (`sqlite3.Connection.backup`).
  - `src/cost_lite/services/`: casos de uso, Excel import/export, respaldos, configuración y catálogo.
  - `src/cost_lite/ui/`: pantallas Qt Widgets en español, tema claro minimalista con acentos verde oscuro.
  - `src/cost_lite/utils/`: helpers de formato, rutas portables/locales y sanitización.
- **No duplicar el motor financiero en la UI.**

## 4. Invariantes financieras y de datos
- Usar siempre `decimal.Decimal` (nunca `float`) para montos, cantidades, tipos de cambio y costos.
- Moneda base: `CLP`. Tipo de cambio explícito siempre en `CLP por 1 unidad de moneda extranjera` (`CLP = 1`).
- Prorrateo con método de mayores restos (largest remainder) y desempate determinista por índice de línea, asegurando reconciliación exacta con el gasto imputable redondeado.
- Validar cantidades `> 0`, precios/gastos `>= 0`, tipos de cambio `> 0`, y nunca dividir por cero ni reemplazar silenciosamente datos faltantes.
- Activar `PRAGMA foreign_keys = ON;` en cada conexión SQLite y usar consultas parametrizadas.
- Almacenar decimales como texto exacto en SQLite (`TEXT`) para evitar pérdida de precisión binaria.
- SKU opcional y único cuando se informa; múltiples productos sin SKU permitidos; el nombre nunca es clave primaria.
- Modificar el catálogo jamás debe alterar instantáneas históricas de compras guardadas.
- Neutralizar inyección de fórmulas Excel (`=`, `+`, `-`, `@`, `\t`, `\r`) al exportar textos.

## 5. Optimización de cuotas
- Leer solo los archivos relevantes para la tarea actual.
- Evitar reescribir módulos estables que ya pasan pruebas.
- Ejecutar `pytest` dirigido durante desarrollo y suite completa + `ruff check` antes de hitos.
- Consultar `docs/REQUIREMENTS.md` para detalles de requisitos funcionales.
