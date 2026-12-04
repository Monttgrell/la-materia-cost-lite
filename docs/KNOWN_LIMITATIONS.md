# Limitaciones Conocidas — MVP v0.1.0

1. **Sin concurrencia multiusuario**: SQLite está diseñado para uso local individual; no se admite abrir la misma base de datos simultáneamente desde distintos computadores en red o carpetas sincronizadas.
2. **Sin tipos de cambio automáticos**: Los tipos de cambio se ingresan manualmente o mediante la calculadora CLP/moneda extranjera integrada (aplicación 100% offline).
3. **Compilación macOS no verificada localmente**: El entorno local de desarrollo es Windows x86-64. El empaquetado de Windows se compila y prueba localmente; la compilación de macOS cuenta con script dedicado (`scripts/build_macos.sh`) y workflow nativo en GitHub Actions (`.github/workflows/build.yml`), pero requiere ejecución en runner macOS para verificación binaria.
4. **Firma y notarización**: Los binarios generados en MVP no incluyen firma de código Authenticode (Windows) ni Apple Developer ID / notarización (macOS).
5. **Alcance funcional deliberadamente acotado**: No incluye control de stock/inventario, facturación electrónica, cálculo automático de IVA/impuestos aduaneros, usuarios/roles ni sincronización en la nube.
6. **Validación contable/comercial pendiente**: La exactitud matemática está cubierta por pruebas automatizadas, pero la metodología de imputación de gastos debe ser validada operativamente con el dueño de La Matería.
