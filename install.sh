#!/usr/bin/env bash
# Instala Panel Control: entrada en el menú + inicio automático en segundo plano.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="$HOME/.local/share/applications"
AUTOSTART="$HOME/.config/autostart"

chmod +x "$DIR/run.py" "$DIR/toggle.sh"
mkdir -p "$APPS" "$AUTOSTART"

cat >"$APPS/panel-control.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Panel Control
Name[es]=Centro de control
Comment=Android-style quick settings panel
Comment[es]=Panel de ajustes rápidos estilo Android
Exec=$DIR/toggle.sh
Icon=$DIR/assets/panel-control.svg
Terminal=false
Categories=Utility;Settings;
StartupNotify=false
StartupWMClass=panel-control
DESKTOP

cat >"$AUTOSTART/panel-control.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Panel Control (background)
Exec=/usr/bin/python3 $DIR/run.py --background
Icon=$DIR/assets/panel-control.svg
Terminal=false
NoDisplay=true
DESKTOP

command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" >/dev/null 2>&1 || true

echo "Instalado / Installed:"
echo "  $APPS/panel-control.desktop"
echo "  $AUTOSTART/panel-control.desktop"
echo
echo "Abrir/cerrar · Toggle:  $DIR/toggle.sh"
echo "Asígnalo a una tecla o a un botón de tu barra · Bind it to a key or a bar button."
