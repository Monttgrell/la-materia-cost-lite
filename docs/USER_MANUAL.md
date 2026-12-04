# Manual de Usuario — La Matería Cost Lite

Guía práctica para el uso cotidiano de **La Matería Cost Lite** (v0.1.0).

## 1. Pantallas principales
- **Nueva compra**: pantalla inicial para registrar compras directas / viajes de abastecimiento o importaciones externas con cálculo automático en tiempo real.
- **Historial**: consultar, buscar, filtrar, duplicar, corregir, exportar o archivar compras guardadas.
- **Productos**: catálogo automático de productos registrados, último costo conocido e historial de compras.
- **Configuración**: moneda y prorrateo predeterminados, ubicación de datos y respaldos.

## 2. Registrar una compra directa o importación
1. Selecciona la modalidad (**Compra directa / Viaje** o **Importación externa**).
2. Completa un **Nombre** (ej. *"Viaje Mendoza Abril"*), la **Fecha**, **Moneda principal** y **Tipo de cambio** (si no es CLP).
   - Si no sabes el tipo de cambio exacto, pulsa **Calcular TC**, ingresa cuánto pagaste en CLP y cuánto recibiste en moneda extranjera.
3. En **Productos**, escribe el nombre, cantidad y precio unitario (o el precio total de línea).
   - Puedes pegar filas directamente desde Excel con **Pegar desde Excel** o importar un archivo `.xlsx`.
   - El SKU es completamente opcional.
4. En **Gastos asociados**, agrega combustible, peajes, flete, aduanas, etc.
   - Desmarca **Incluir** en gastos personales que quieras recordar pero no cargar al costo de los productos.
   - Usa **% Imputable** si solo una parte corresponde al negocio.
5. Revisa **Resultados automáticos** al instante (costo total y costo unitario real por producto).
6. Pulsa **Guardar compra**, **Simular precios** o **Exportar Excel**.

## 3. Simulador de precios
Desde los resultados de una compra (o desde Productos), abre el **Simulador de precios** para probar un precio de venta neto, un margen bruto objetivo o un markup objetivo. El simulador no modifica el costo guardado de tus compras.

## 4. Respaldos y traslado entre equipos
- La aplicación realiza un **respaldo automático diario** mientras está en uso.
- En **Configuración -> Respaldos**, puedes crear un respaldo manual, exportarlo a un pendrive o restaurar un respaldo anterior de forma segura.
- **Importante**: no abras la misma base de datos simultáneamente desde dos computadores (por ejemplo en una carpeta sincronizada en la nube). Usa respaldos para trasladar información entre equipos.
