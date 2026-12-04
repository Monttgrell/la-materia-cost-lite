# Compilación y Empaquetado (Windows y macOS)

## Requisitos
- Python 3.12+
- Dependencias fijadas en `requirements-dev.txt` (incluye `PyInstaller==6.22.3`)

## Windows (x86-64) — Portable ZIP (`--onedir`)
```powershell
.\scripts\build_windows.ps1
```
Genera:
- `dist\LaMateriaCostLite\LaMateriaCostLite.exe` (carpeta autocontenida)
- `dist\LaMateriaCostLite-0.1.0-windows-x86_64-portable.zip` (incluye `portable.mode` y carpeta `data/` vacía opcional para modo portable)

## macOS (ARM64 / x86-64)
```bash
./scripts/build_macos.sh
```
Genera:
- `dist/LaMateriaCostLite.app`
- `dist/LaMateriaCostLite-0.1.0-macos-<arch>-portable.zip`

### Modo Local vs Modo Portable
- **Modo Portable**: coloque un archivo vacío `portable.mode` o una carpeta `data/` al lado de `LaMateriaCostLite.exe` (en Windows) o junto a `LaMateriaCostLite.app` (en macOS, **nunca** dentro del `.app`). Los datos se guardarán en esa carpeta `data/`.
- **Modo Local**: sin `portable.mode`, la base de datos y respaldos se guardan en `%LOCALAPPDATA%\LaMateriaCostLite` (Windows) o `~/Library/Application Support/LaMateriaCostLite` (macOS).

### Firma y notarización en macOS
- Las compilaciones generadas sin certificado Apple Developer ID no están firmadas ni notarizadas.
- Al abrir la aplicación por primera vez en macOS, Gatekeeper puede mostrar advertencia de desarrollador no verificado: usar clic derecho -> **Abrir** (o permitir en *Ajustes del Sistema -> Privacidad y Seguridad*).
- Para distribución corporativa sin advertencia en macOS se requiere un certificado `Developer ID Application` y notarización con `notarytool` (fuera del alcance del MVP sin cuenta Apple Developer configurada).
