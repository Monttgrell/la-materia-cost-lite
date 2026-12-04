# Estrategia y Registro de Pruebas

## Ejecución
```powershell
.venv\Scripts\pytest.exe
.venv\Scripts\ruff.exe check src tests
```

## Cobertura objetivo
1. **Pruebas financieras obligatorias (`tests/test_engine.py`)**:
   - Caso 1: Compra directa CLP ($500.000 mercancías + $100.000 gastos = $600.000).
   - Caso 2: Importación externa USD con reparto mixto (valor + cantidad) = $259.000 ($5.300 y $10.300 unitarios).
   - Caso 3: Compra extranjera ARS con TC ficticio 0,8 CLP/ARS = $10.000 ($1.000 unitario).
   - Gastos excluidos, parcialmente imputables, redondeos por mayores restos, desempate determinista, denominadores cero/inválidos, tipos de cambio inválidos, monedas múltiples, reparto por cantidad/peso/volumen, unidades incompatibles, calculadora de TC.
2. **Simulador de precios (`tests/test_simulator.py`)**:
   - Precio neto -> ganancia bruta, margen, markup.
   - Margen objetivo -> precio sugerido y error si margen >= 100%.
   - Markup objetivo -> precio sugerido.
3. **Persistencia y migraciones (`tests/test_persistence.py`)**:
   - Migraciones idempotentes, FK activas, productos sin SKU y múltiples sin SKU, unicidad de SKU informado, historial, revisiones al editar compras, persistencia tras cerrar/reabrir conexión, inmutabilidad de compras guardadas al editar el catálogo.
4. **Excel (`tests/test_excel.py`)**:
   - Plantilla mínima, importación válida e inválida con errores por fila y atomicidad, neutralización de inyección de fórmulas (`=`, `+`, `-`, `@`), exportaciones completas con totales conciliados.
5. **Respaldos (`tests/test_backup.py`)**:
   - Respaldo manual consistente, respaldo diario automático, restauración validada y rechazo de archivos corruptos/no SQLite.
6. **Interfaz gráfica (`tests/test_ui.py`)**:
   - Pruebas `pytest-qt` sobre flujo de compra directa, importación externa, cálculo automático en vivo, guardado, historial, catálogo y simulador.

*(Los resultados exactos de ejecución se actualizarán al completar cada fase.)*
