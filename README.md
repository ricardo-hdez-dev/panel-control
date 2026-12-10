<div align="center">

# Panel Control

**Panel de ajustes rápidos estilo Android para XFCE / X11, hecho con Python y GTK 3.**

Español · [English](README.md)

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![GTK](https://img.shields.io/badge/GTK-3-7FE719?logo=gtk&logoColor=white)
![Plataforma](https://img.shields.io/badge/plataforma-Linux%20%2F%20X11-FCC624?logo=linux&logoColor=black)
![Licencia](https://img.shields.io/badge/licencia-MIT-F963A2)

<img src="docs/screenshot.png" alt="Captura del Panel Control" width="380">

</div>

## Características

- **Wi-Fi**: activar/desactivar, ver la red actual, buscar redes y conectarse (con contraseña) mediante NetworkManager.
- **Bluetooth**: encender/apagar y mostrar el dispositivo conectado.
- **Volumen**: control deslizante y silencio, sincronizado en vivo con `pactl subscribe` (los cambios hechos desde otro lugar se reflejan al instante). **Compatible con Easy Effects**: si su salida virtual es la predeterminada, el panel controla el dispositivo real y el volumen sigue funcionando.
- **Brillo**: control del brillo de la laptop a través de `systemd-logind`, sin root ni reglas udev.
- **Reproduciendo**: portada, canción, barra de progreso y controles para cualquier reproductor MPRIS (Spotify, navegadores, VLC…).
- **Apertura instantánea**: una sola instancia de `Gtk.Application`. `toggle.sh` la activa por D-Bus en ~10 ms en lugar de iniciar otro proceso de Python (~300 ms).
- **Animación fluida**: se despliega hacia abajo y se contrae hacia arriba a 60 fps con `Gtk.Revealer`, así el desenfoque y la sombra del compositor siguen el tamaño real de la ventana.
- **Posicionamiento inteligente**: se abre en el monitor donde está el ratón, alineado con la barra superior, y se cierra al perder el foco o con `Esc`.
- **Sin bloqueos**: todos los comandos del sistema corren fuera del hilo de la interfaz, así el panel nunca se congela.

## Requisitos

Arch Linux / CachyOS (los nombres pueden variar en otras distribuciones):

```bash
sudo pacman -S python python-gobject python-dbus gtk3 networkmanager bluez-utils libpulse
```

Sesión X11 (probado en XFCE 4.20). Se recomienda un compositor como `picom` para la transparencia y el desenfoque.

## Instalación

```bash
git clone https://github.com/ricardo-hdez-dev/panel-control.git
cd panel-control
./install.sh
```

Crea una entrada en el menú de aplicaciones y otra de inicio automático que deja el panel listo en segundo plano.

## Uso

| Comando | Acción |
|---|---|
| `./toggle.sh` | Abrir / cerrar el panel (asígnalo a una tecla o a un botón de la barra) |
| `./run.py` | Ejecutar en primer plano |
| `./run.py --background` | Iniciar oculto (se usa al iniciar sesión) |

Ejemplo para **Polybar**:

```ini
[module/control]
type = custom/text
format = 󱕂
click-left = /ruta/a/panel-control/toggle.sh &
```

## Estructura

```
panel_control/
├── app.py        # Gtk.Application, ventana, posición y animación
├── services.py   # Wi-Fi, Bluetooth, audio, brillo y MPRIS
├── widgets.py    # Botones, deslizadores, tarjeta multimedia y popover de redes
└── style.css     # Tema (paleta "Neón")
```

## Licencia

[MIT](LICENSE)
