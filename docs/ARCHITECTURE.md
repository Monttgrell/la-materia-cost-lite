# Arquitectura — La Matería Cost Lite

Monolito modular ligero con separación estricta entre dominio financiero, persistencia SQLite, servicios de aplicación e interfaz gráfica PySide6.

```
src/cost_lite/
├── domain/          # Modelos inmutables/dataclasses, motor financiero puro y simulador (cero dependencias Qt/SQLite)
├── persistence/     # Conexión SQLite, runner de migraciones, repositorios y respaldos seguros
├── services/        # Casos de uso (compras, catálogo, Excel, respaldos, configuración)
├── ui/              # Qt Widgets en español (MainWindow, vistas, diálogos, estilos)
└── utils/           # Rutas local/portable, formateo Decimal/CLP, sanitización Excel
```

## Principios arquitectónicos
1. **Motor financiero aislado (`domain/engine.py`)**: recibe DTOs de dominio con `Decimal`, valida todas las reglas y devuelve un `CalculationResult` completo o errores estructurados. La UI nunca duplica fórmulas.
2. **Persistencia exacta (`persistence/`)**:
   - SQLite con `PRAGMA foreign_keys = ON` y `PRAGMA journal_mode = WAL` en cada conexión.
   - Importes y cantidades almacenados como `TEXT` exacto para preservar la precisión de `Decimal`.
   - Migraciones SQL versionadas en `migrations/` rastreadas mediante tabla `schema_migrations`.
   - Snapshots de compras guardadas en `purchase_lines`, `expenses`, `calculation_results` y `purchase_revisions` (JSON de snapshot completo) para garantizar inmutabilidad histórica al editar el catálogo.
3. **Almacenamiento Local vs Portable (`utils/paths.py`)**:
   - **Modo portable**: si existe una carpeta `data/` junto al ejecutable (o archivo marcador `portable.mode`, o variable `COST_LITE_DATA_DIR`), se almacenan ahí la base de datos y los respaldos. Nunca se escribe dentro del directorio temporal `_MEIPASS` de PyInstaller ni dentro del bundle `.app`.
   - **Modo local**: directorio estándar del SO (`%LOCALAPPDATA%\LaMateriaCostLite` en Windows; `~/Library/Application Support/LaMateriaCostLite` en macOS).
4. **Respaldos consistentes**: copia mediante `sqlite3.Connection.backup` + verificación `PRAGMA integrity_check` antes de reemplazar la base activa en una restauración.
