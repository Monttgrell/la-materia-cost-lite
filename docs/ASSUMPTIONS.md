# Supuestos y Decisiones Técnicas

1. **Redondeo en moneda base (CLP)**:
   - Los totales monetarios asignados en CLP (valor de línea CLP, gasto imputable CLP, gasto asignado por línea) se redondean a pesos enteros (`Decimal("1")`, `ROUND_HALF_UP`) cuando la moneda base es CLP, usando el algoritmo de mayores restos (*largest remainder*) con desempate determinista por índice de línea para garantizar conciliación exacta: `sum(gasto_asignado_i) == round(gasto_imputable_clp)`.
   - Los costos unitarios reales conservan alta precisión interna (`6` decimales redondeados al presentar según preferencia de usuario, predeterminado `2` decimales o entero cuando es exacto) para evitar errores acumulados en la simulación de precios.
2. **Compatibilidad de unidades en reparto por cantidad**:
   - Cada línea tiene una unidad opcional (por defecto `unidad`). Si todas las líneas comparten la misma unidad normalizada (ignorando mayúsculas/espacios), el reparto por cantidad es válido. Si existen unidades distintas entre líneas (ej. `kg` y `unidad`), el motor bloquea el reparto por cantidad y entrega un mensaje comprensible.
3. **Precio unitario vs precio total de línea**:
   - En la UI el usuario puede editar el precio unitario o ingresar el total de línea; el campo complementario se deriva automáticamente usando `Decimal` exacto antes de calcular.
4. **Privacidad de repositorio**:
   - El repositorio GitHub configurado es público al momento de inicialización; toda la base de código y pruebas usan exclusivamente datos genéricos y ficticios.
5. **Empaquetado prioritario**:
   - Se prioriza PyInstaller `--onedir` (carpeta autocontenida en ZIP) por fiabilidad de inicio, menor falsos positivos de antivirus y cumplimiento sencillo de LGPLv3 de PySide6.
