# Licencias de Terceros y Obligaciones de Redistribución

Este documento registra las licencias de las dependencias utilizadas por **La Matería Cost Lite** y sus implicaciones para distribución portable (Windows y macOS).

| Componente | Versión fijada | Licencia | Obligaciones clave de redistribución |
|---|---|---|---|
| Python (CPython) | 3.12.x | PSF License v2 | Incluir aviso de copyright y licencia PSF al redistribuir el intérprete empaquetado. |
| PySide6 / shiboken6 | 6.12.1 | LGPLv3 (o comercial Qt) | Permitir reemplazo/re-enlazado de las bibliotecas compartidas Qt/PySide6 (la distribución en carpeta `--onedir` facilita el cumplimiento LGPLv3 al mantener DLLs/dylibs reemplazables); incluir texto de LGPLv3 y aviso de uso de Qt. |
| openpyxl | 3.1.5 | MIT | Incluir aviso de copyright y licencia MIT. |
| et-xmlfile | 2.0.0 | MIT | Incluir aviso de copyright y licencia MIT. |
| PyInstaller (solo build) | 6.22.3 | GPLv2 con excepción de bootloader | La excepción permite empaquetar aplicaciones comerciales o propietarias sin convertir el código propio en GPL. |
| pytest / pytest-qt / ruff (solo dev) | 9.2.0 / 4.5.0 / 0.17.6 | MIT | Solo desarrollo; no se distribuyen en el paquete final. |

> Nota: Por simplicidad y cumplimiento LGPLv3, la distribución oficial prioriza el modo **carpeta autocontenida (`--onedir`)** comprimida en ZIP.
