# Requisitos — La Matería Cost Lite (MVP v0.1.0)

Especificación de requisitos funcionales y no funcionales derivada de la directiva maestra de ingeniería.

## Propósito y filosofía
- Herramienta de escritorio offline, sencilla y exacta para determinar el costo unitario real de productos comprados en viajes de abastecimiento (compras directas) o importaciones externas, distribuyendo gastos adicionales.
- Principios: simple por defecto, cálculos automáticos en vivo, pocos campos obligatorios, identificación principal por nombre, SKU opcional, sin Internet, persistencia local SQLite, portable en Windows y macOS, exactitud financiera con `Decimal`.

## Requisitos funcionales

### RF-01 — Modalidades de compra
- **Compra directa / Viaje de abastecimiento**: nombre, fecha, destino o país, moneda principal, tipo de cambio (si corresponde), productos, gastos asociados, observaciones opcionales. Sin exigir proveedor, SKU, factura ni lote.
- **Importación externa**: nombre, fecha, proveedor opcional, país de origen opcional, moneda principal, tipo de cambio, productos, gastos de importación, observaciones opcionales.
- Ambas modalidades usan el mismo motor financiero y se almacenan en un historial común.

### RF-02 — Registro rápido de productos
- Campos mínimos por línea: nombre del producto, cantidad, precio unitario o precio total de línea, moneda.
- Campos opcionales: SKU, proveedor, categoría, unidad de medida, peso unitario, volumen unitario, observaciones.
- No exige creación previa en catálogo. Cada producto posee identificador interno estable (UUID/ID).
- SKU opcional y único cuando se informa; múltiples productos sin SKU permitidos.
- Autocompletado por nombre basado en compras previas; advertencia ante nombres similares sin fusión automática.
- Agregar, editar, duplicar y eliminar líneas en borrador; pegado de múltiples filas desde Excel (TSV/portapapeles).

### RF-03 — Gastos asociados
- Categorías rápidas en compra directa: `Bencina / combustible`, `Peajes`, `Alojamiento`, `Alimentación`, `Estacionamiento`, `Transporte`, `Aduanas`, `Otros`.
- Categorías rápidas en importación externa: `Flete`, `Seguro`, `Aduanas`, `Impuestos`, `Transporte`, `Otros`.
- Cada gasto admite: categoría, monto, moneda, tipo de cambio (si corresponde), descripción opcional, inclusión/exclusión del costo, porcentaje imputable opcional (0%–100%), método de reparto avanzado opcional.
- Múltiples gastos por categoría permitidos. Mostrar diferencia entre gastos totales y gastos imputables. Gastos excluidos se conservan en historial sin alterar el costo de productos.

### RF-04 — Monedas y tipos de cambio
- Moneda base: `CLP` (tipo de cambio = `1`).
- Principales: `CLP`, `ARS`, `USD`, más monedas manuales personalizadas.
- Moneda y tipo de cambio general por compra, con override opcional en cada producto y gasto.
- Calculadora de tipo de cambio: `tipo_cambio = CLP_entregados / unidades_extranjeras_recibidas`.
- Siempre explícito en `CLP por 1 unidad de moneda extranjera`. Validar `> 0`. Conservar el tipo de cambio aplicado en cada compra guardada. Sin conexión a APIs de divisas.

### RF-05 — Prorrateo automático
- Todos los gastos imputables se distribuyen automáticamente.
- Método global predeterminado: proporcional al **valor de adquisición**.
- Métodos disponibles: `Valor de adquisición`, `Cantidad de unidades`, `Peso total` (avanzado), `Volumen total` (avanzado). Override opcional por gasto individual.
- Fórmulas:
  - `valor_linea_clp = cantidad * precio_unitario_origen * tipo_cambio`
  - `gasto_imputable_clp = monto * tipo_cambio * (porcentaje_imputable / 100)`
  - `gasto_asignado = gasto_imputable * base_linea / suma_bases_elegibles`
  - `costo_total_linea = valor_linea + gastos_asignados`
  - `costo_unitario_real = costo_total_linea / cantidad`
- Reglas: `Decimal` exclusivamente, cantidad `> 0`, precios/gastos `>= 0`, sin división por cero, sin reemplazo silencioso de datos faltantes, no repartir por cantidad si las unidades de medida son incompatibles, exigir peso/volumen cuando se seleccionen, redondeo por mayores restos con desempate determinista garantizando suma exacta, suficiente precisión interna en costo unitario, actualización automática sin botón de cálculo.

### RF-06 — Resultados de costos
- Mostrar en la misma pantalla: total productos, total gastos, total gastos imputables, costo total de adquisición, y por producto: precio original, subtotal CLP, gastos asignados, costo total y costo unitario real.
- Desglose detallado de gastos por línea bajo solicitud.
- Indicación clara de errores o datos incompletos; no mostrar cálculos inválidos como definitivos.

### RF-07 — Simulador de precios
- Accesible desde resultados de compra y catálogo.
- Entradas: precio de venta neto, margen objetivo o markup objetivo.
- Salidas: costo unitario real, precio sugerido, ganancia bruta unitaria, margen bruto y markup.
- Fórmulas: `ganancia_bruta = precio_neto - costo`; `margen = ganancia_bruta / precio_neto`; `markup = ganancia_bruta / costo`; `precio_margen = costo / (1 - margen)`; `precio_markup = costo * (1 + markup)`.
- Diferenciar margen vs markup; no presentar utilidad bruta como utilidad neta; no alterar el costo histórico.

### RF-08 — Historial de compras
- Persistente con: fecha, nombre, modalidad, destino/proveedor, costo productos, gastos, costo total.
- Búsqueda por nombre y producto, filtros por fecha y modalidad, consulta, duplicación como nuevo borrador, exportación Excel y edición/corrección guardando revisiones (`purchase_revisions`), fechas de creación y modificación.
- Archivado o eliminación controlada con confirmación explícita.

### RF-09 — Catálogo simple
- Productos registrados con nombre, SKU opcional, categoría opcional, último costo conocido y fecha, historial de compras relacionadas.
- Edición descriptiva sin alterar snapshots históricos de compras guardadas. Sin inventario ni stock.

### RF-10 — Importación y exportación Excel (.xlsx)
- Descargar plantilla mínima (nombre, cantidad, precio; SKU opcional).
- Importar productos al catálogo y líneas a una compra con vista previa, validación por fila y atomicidad total (sin cambios parciales ante error).
- Exportar: compra completa, costos unitarios, gastos y prorrateos, historial de compras y catálogo.
- No ejecutar macros/fórmulas; neutralizar fórmulas peligrosas en celdas de texto exportadas; formatos monetarios claros y totales conciliados.

### RF-11 — Configuración y respaldos
- Configurar moneda predeterminada, método de prorrateo predeterminado, directorio de almacenamiento y preferencias de visualización.
- Respaldo manual, respaldo automático diario al iniciar/ejecutar, exportación consistente y restauración validada usando `sqlite3.Connection.backup`.

## Exclusiones explícitas del MVP
Sin usuarios/roles, comparador de cotizaciones, ERP, inventario/stock, facturación electrónica, Facto, AWS, servidores, microservicios, app móvil, OCR, IA integrada, sincronización remota, contabilidad formal, cálculo automático de impuestos, tipos de cambio online ni auditoría empresarial compleja.
