# La Matería Cost Lite

**Versión objetivo:** MVP `v0.1.0`

Aplicación de escritorio sencilla, exacta y offline para calcular el costo real de productos adquiridos mediante viajes de abastecimiento (compras directas) o importaciones externas, distribuyendo automáticamente los gastos asociados.

## Características principales
- **Dos modalidades**: Compra directa / viaje de abastecimiento e Importación externa, en un historial común.
- **Registro rápido de productos**: Identificación por nombre, SKU opcional, autocompletado y advertencia de nombres similares.
- **Gastos asociados y multimoneda**: CLP (moneda base), ARS, USD y monedas manuales; calculadora de tipo de cambio; gastos imputables, parciales o excluidos.
- **Prorrateo automático exacto**: `Decimal` sin pérdida de precisión, reparto por valor (predeterminado), cantidad, peso o volumen, con conciliación exacta por mayores restos.
- **Simulador de precios**: Precio neto, margen bruto y markup claramente diferenciados.
- **Excel y respaldos**: Importación/exportación `.xlsx` segura y respaldos consistentes mediante la API de backup de SQLite.
- **Portable y local**: Sin Internet, sin instalación obligatoria, compatible con Windows (x86-64) y macOS (ARM64/x86-64).

## Inicio rápido (desarrollo)
```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt
.venv/Scripts/python.exe -m cost_lite
```

## Pruebas y linting
```bash
.venv/Scripts/pytest.exe
.venv/Scripts/ruff.exe check src tests
```

## Documentación
- [Requisitos completos](docs/REQUIREMENTS.md)
- [Arquitectura](docs/ARCHITECTURE.md)
- [Supuestos y decisiones](docs/ASSUMPTIONS.md)
- [Pruebas](docs/TESTING.md)
- [Compilación y distribución](docs/BUILD.md)
- [Manual de usuario](docs/USER_MANUAL.md)
- [Limitaciones conocidas](docs/KNOWN_LIMITATIONS.md)
- [Licencias de terceros](THIRD_PARTY_LICENSES.md)
