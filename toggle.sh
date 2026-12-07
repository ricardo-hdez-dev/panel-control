#!/bin/sh
# Abre/cierra el Centro de control al instante (~10 ms) avisando por D-Bus a la
# instancia que ya corre en segundo plano. Si no está corriendo, la arranca.
gdbus call --session --dest io.github.ricardo_hdez_dev.PanelControl \
  --object-path /io/github/ricardo_hdez_dev/PanelControl \
  --method org.gtk.Application.Activate "{}" >/dev/null 2>&1 \
  || exec python3 "$(dirname "$(readlink -f "$0")")/run.py"
