#!/usr/bin/env bash
# Build portable macOS (.app + ZIP) distribution for La Materia Cost Lite
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="0.1.0"
ARCH="$(uname -m)"
STAGE_DIR="$ROOT/dist/LaMateriaCostLite-macos-${ARCH}"
ZIP_PATH="$ROOT/dist/LaMateriaCostLite-${VERSION}-macos-${ARCH}-portable.zip"

cd "$ROOT"
pyinstaller --noconfirm --clean packaging/LaMateriaCostLite.spec

rm -rf "$STAGE_DIR" "$ZIP_PATH"
mkdir -p "$STAGE_DIR/data"
cp -R "$ROOT/dist/LaMateriaCostLite.app" "$STAGE_DIR/"
echo "Elimina este archivo para usar ~/Library/Application Support/LaMateriaCostLite" > "$STAGE_DIR/portable.mode"
cp "$ROOT/THIRD_PARTY_LICENSES.md" "$STAGE_DIR/"
cp "$ROOT/docs/USER_MANUAL.md" "$STAGE_DIR/"

(cd "$ROOT/dist" && zip -qry "$ZIP_PATH" "$(basename "$STAGE_DIR")")
echo "Compilacion macOS ($ARCH) completada:"
echo "  Bundle: $STAGE_DIR/LaMateriaCostLite.app"
echo "  ZIP portable: $ZIP_PATH"
