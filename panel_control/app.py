"""Aplicación GTK3 que muestra el centro de control estilo Android."""

from __future__ import annotations

import os
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .services import (
    AudioService,
    BluetoothService,
    BrightnessService,
    MediaService,
    WifiService,
    run_async,
)
from .widgets import MediaCard, NetworkPopover, SliderCard, Tile

APP_ID = "io.github.ricardo_hdez_dev.PanelControl"
WINDOW_WIDTH = 372
EDGE_MARGIN = 6
OPEN_ANIMATION_MS = 190   # despliegue hacia abajo
CLOSE_ANIMATION_MS = 140  # contracción hacia arriba


def _clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def _audio_icon(volume, muted):
    if muted or volume <= 0:
        return "audio-volume-muted-symbolic"
    if volume < 34:
        return "audio-volume-low-symbolic"
    if volume < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"


class ControlWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.set_application(app)
        self.set_title("Centro de control")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_default_size(WINDOW_WIDTH, -1)
        self.get_style_context().add_class("panel-window")
        self.connect("delete-event", self._on_delete)
        self.connect("focus-out-event", self._on_focus_out)
        self.connect("key-press-event", self._on_key_press)
        self._hide_timeout = 0
        self._closing = False
        self._tick_timeout = 0
        self._tick_count = 0
        self._ignore_focus_out = False
        self._wifi_busy = False
        self._bt_busy = False
        self._audio_busy = False
        self._media_pending = False

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)

        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        outer = Gtk.Box()
        outer.get_style_context().add_class("panel-outer")
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("panel-card")
        self.card = card
        # Animación de despliegue/contracción: el Revealer cambia la altura de
        # la ventana en cada fotograma (60 fps); picom ajusta desenfoque,
        # sombra y esquinas al tamaño real, así todo se mueve junto.
        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_reveal_child(False)
        self.revealer.connect("notify::child-revealed", self._on_child_revealed)
        self.revealer.add(card)
        outer.pack_start(self.revealer, True, True, 0)
        self.add(outer)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.get_style_context().add_class("panel-header")
        title = Gtk.Label(label="Centro de control")
        title.set_xalign(0)
        title.get_style_context().add_class("panel-title")
        header.pack_start(title, True, True, 0)

        self.clock = Gtk.Label(label="")
        self.clock.get_style_context().add_class("panel-clock")
        header.pack_end(self.clock, False, False, 2)

        close_button = Gtk.Button()
        close_button.set_relief(Gtk.ReliefStyle.NONE)
        close_button.set_can_focus(False)
        close_button.set_tooltip_text("Cerrar")
        close_button.get_style_context().add_class("close-button")
        close_image = Gtk.Image.new_from_icon_name(
            "window-close-symbolic", Gtk.IconSize.BUTTON
        )
        close_image.set_pixel_size(15)
        close_button.set_image(close_image)
        close_button.connect("clicked", lambda _b: self.hide_now())
        header.pack_end(close_button, False, False, 0)
        card.pack_start(header, False, False, 0)

        tiles = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.wifi_tile = Tile("network-wireless-symbolic", "Wi-Fi", allow_expand=True)
        self.wifi_tile.main_button.connect("clicked", self._toggle_wifi)
        self.wifi_tile.arrow.connect("clicked", self._open_networks)
        self.bt_tile = Tile("bluetooth-symbolic", "Bluetooth")
        self.bt_tile.main_button.connect("clicked", self._toggle_bluetooth)
        tiles.pack_start(self.wifi_tile, True, True, 0)
        tiles.pack_start(self.bt_tile, True, True, 0)
        card.pack_start(tiles, False, False, 0)

        self.network_popover = NetworkPopover(self.app.wifi, self._wifi_connected)
        self.network_popover.set_relative_to(self.wifi_tile.arrow)

        self.volume_card = SliderCard(
            "audio-volume-high-symbolic",
            "Volumen",
            self._set_volume,
            muted_click=self._toggle_mute,
            muted_icon="audio-volume-muted-symbolic",
        )
        card.pack_start(self.volume_card, False, False, 0)

        self.brightness_card = None
        if self.app.brightness.available:
            self.brightness_card = SliderCard(
                "display-brightness-symbolic", "Brillo", self._set_brightness
            )
            card.pack_start(self.brightness_card, False, False, 0)
            self.brightness_card.set_value(self.app.brightness.get_percent())

        self.media_card = MediaCard(
            on_toggle=self.app.media.play_pause,
            on_next=self.app.media.next,
            on_previous=self.app.media.previous,
            on_seek=lambda seconds: self.app.media.seek(int(seconds * 1_000_000)),
            on_cycle=self.app.media.cycle_player,
        )
        card.pack_start(self.media_card, False, False, 0)

        self.clock.set_text(GLib.DateTime.new_now_local().format("%H:%M"))

    # ------------------------------------------------------------ ventana
    def _on_delete(self, *_args):
        self.hide_now()
        return True

    def _on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_now()
            return True
        return False

    def _on_focus_out(self, _widget, _event):
        if self._ignore_focus_out or self.network_popover.get_visible():
            return False
        self.schedule_hide(160)
        return False

    def schedule_hide(self, delay=160):
        if self._hide_timeout:
            return
        self._hide_timeout = GLib.timeout_add(delay, self._hidden_by_timeout)

    def _hidden_by_timeout(self):
        self._hide_timeout = 0
        self.hide_now()
        return False

    def _cancel_hide(self):
        if self._hide_timeout:
            GLib.source_remove(self._hide_timeout)
            self._hide_timeout = 0

    def hide_now(self):
        # Contraer hacia arriba; la ventana se oculta al terminar la animación.
        self._cancel_hide()
        self.network_popover.hide()
        self._stop_tick()
        if self.get_visible() and not self._closing:
            self._closing = True
            self.revealer.set_transition_duration(CLOSE_ANIMATION_MS)
            self.revealer.set_reveal_child(False)

    def _on_child_revealed(self, revealer, _pspec):
        if self._closing and not revealer.get_child_revealed():
            self._closing = False
            self.hide()

    def _cancel_closing(self):
        self._closing = False

    def show_popup(self):
        self._cancel_hide()
        self._cancel_closing()
        self.clock.set_text(GLib.DateTime.new_now_local().format("%H:%M"))
        # Posicionar ANTES de mapear; luego desplegar hacia abajo.
        self.get_child().show_all()
        self.media_card.update_state(
            self.app.media.state, self.app.media.artwork_async
        )
        self._position_window()
        self.show()
        self.present()
        self.revealer.set_transition_duration(OPEN_ANIMATION_MS)
        self.revealer.set_reveal_child(True)
        self._refresh_all()
        self._ignore_focus_out = True
        GLib.timeout_add(280, self._allow_focus_out)
        self._start_tick()

    def _allow_focus_out(self):
        self._ignore_focus_out = False
        return False

    def _position_window(self):
        display = Gdk.Display.get_default()
        if display is None:
            return
        seat = display.get_default_seat()
        pointer = seat.get_pointer() if seat is not None else None
        if pointer is not None:
            _screen, px, py = pointer.get_position()
        else:
            px, py = display.get_primary_monitor().get_geometry().width // 2, 0

        monitor = display.get_monitor_at_point(px, py)
        geometry = monitor.get_geometry()
        workarea = monitor.get_workarea()

        # Altura final = la del contenido desplegado (el Revealer puede estar
        # cerrado en este momento).
        _min_h, height = self.card.get_preferred_height_for_width(WINDOW_WIDTH)
        width = WINDOW_WIDTH

        distances = {
            "top": abs(py - geometry.y),
            "bottom": abs(geometry.y + geometry.height - py),
            "left": abs(px - geometry.x),
            "right": abs(geometry.x + geometry.width - px),
        }
        edge = min(distances, key=distances.get)

        if edge in ("top", "bottom"):
            x = _clamp(
                px - width // 2,
                workarea.x + EDGE_MARGIN,
                workarea.x + workarea.width - width - EDGE_MARGIN,
            )
            if edge == "top":
                y = workarea.y + EDGE_MARGIN
            else:
                y = workarea.y + workarea.height - height - EDGE_MARGIN
        else:
            y = _clamp(
                py - height // 2,
                workarea.y + EDGE_MARGIN,
                workarea.y + workarea.height - height - EDGE_MARGIN,
            )
            if edge == "left":
                x = workarea.x + EDGE_MARGIN
            else:
                x = workarea.x + workarea.width - width - EDGE_MARGIN

        self.move(int(x), int(y))

    # --------------------------------------------------------------- tick
    def _start_tick(self):
        if self._tick_timeout:
            return
        self._tick_count = 0
        self._tick_timeout = GLib.timeout_add(1000, self._tick)

    def _stop_tick(self):
        if self._tick_timeout:
            GLib.source_remove(self._tick_timeout)
            self._tick_timeout = 0

    def _tick(self):
        if not self.get_visible():
            self._tick_timeout = 0
            return False
        self._tick_count += 1
        self.clock.set_text(GLib.DateTime.new_now_local().format("%H:%M"))
        position = self.app.media.get_position()
        if position is not None:
            self.media_card.update_position(position)
        if self._tick_count % 4 == 0:
            self._refresh_wifi()
            self._refresh_bluetooth()
            self._refresh_audio()
            self._refresh_brightness()
        elif self._tick_count % 2 == 0:
            self._refresh_audio()
        return True

    # --------------------------------------------------------- refrescos
    def _refresh_all(self):
        self._refresh_wifi()
        self._refresh_bluetooth()
        self._refresh_audio()
        self._refresh_brightness()
        self._refresh_media()

    def _refresh_wifi(self):
        if self._wifi_busy:
            return
        self._wifi_busy = True

        def done(state):
            self._wifi_busy = False
            self._apply_wifi(state)

        run_async(self.app.wifi.refresh, done)

    def _apply_wifi(self, state):
        if not state.enabled:
            self.wifi_tile.set_state("Desactivado", False)
            self.wifi_tile.icon.set_from_icon_name(
                "network-wireless-offline-symbolic", Gtk.IconSize.DIALOG
            )
            self.wifi_tile.icon.set_pixel_size(22)
        else:
            if state.ssid:
                subtitle = state.ssid
            else:
                subtitle = "Activado"
            self.wifi_tile.set_state(subtitle, True)
            self.wifi_tile.icon.set_from_icon_name(
                "network-wireless-symbolic", Gtk.IconSize.DIALOG
            )
            self.wifi_tile.icon.set_pixel_size(22)
        if self.network_popover.get_visible():
            self.network_popover.set_state(state)

    def _refresh_bluetooth(self):
        if self._bt_busy:
            return
        self._bt_busy = True

        def done(state):
            self._bt_busy = False
            self._apply_bluetooth(state)

        run_async(self.app.bluetooth.refresh, done)

    def _apply_bluetooth(self, state):
        if not state.available:
            self.bt_tile.set_state("No disponible", False)
            self.bt_tile.icon.set_from_icon_name(
                "bluetooth-disabled-symbolic", Gtk.IconSize.DIALOG
            )
            self.bt_tile.icon.set_pixel_size(22)
            return
        if not state.powered:
            self.bt_tile.set_state("Desactivado", False)
            self.bt_tile.icon.set_from_icon_name(
                "bluetooth-disabled-symbolic", Gtk.IconSize.DIALOG
            )
            self.bt_tile.icon.set_pixel_size(22)
            return
        self.bt_tile.icon.set_from_icon_name(
            "bluetooth-symbolic", Gtk.IconSize.DIALOG
        )
        self.bt_tile.icon.set_pixel_size(22)
        if state.connected:
            if len(state.connected) == 1:
                subtitle = state.connected[0]
            else:
                subtitle = f"{len(state.connected)} dispositivos"
        else:
            subtitle = "Activado"
        self.bt_tile.set_state(subtitle, True)

    def _refresh_audio(self):
        if self._audio_busy:
            return
        self._audio_busy = True

        def done(state):
            self._audio_busy = False
            self._apply_audio(state)

        run_async(self.app.audio.refresh, done)

    def _apply_audio(self, state):
        self.volume_card.set_value(state.volume, state.muted)
        self.volume_card.set_icon(_audio_icon(state.volume, state.muted))

    def _refresh_brightness(self):
        if self.brightness_card is not None:
            self.brightness_card.set_value(self.app.brightness.get_percent())

    def _refresh_media(self):
        if self._media_pending:
            return
        self._media_pending = True

        def done(state):
            self._media_pending = False
            self.media_card.update_state(state, self.app.media.artwork_async)

        run_async(self.app.media.refresh, done)

    def on_media_changed(self):
        self._refresh_media()

    def on_audio_external_change(self):
        self._refresh_audio()

    # ----------------------------------------------------------- acciones
    def _toggle_wifi(self, _button):
        enabled = not self.app.wifi.state.enabled
        self.wifi_tile.set_active(enabled)
        self.wifi_tile.set_state(
            self.app.wifi.state.ssid if enabled else "Desactivado", enabled
        )
        self.wifi_tile.set_busy(True)

        def done(result):
            self.wifi_tile.set_busy(False)
            self._handle_toggle_result(
                self.wifi_tile, result, self._recover_wifi
            )

        self.app.wifi.set_enabled(enabled, done)

    def _recover_wifi(self):
        self.wifi_tile.clear_error()
        self._refresh_wifi()
        return False

    def _open_networks(self, _button):
        if self.network_popover.get_visible():
            self.network_popover.hide()
        else:
            self.network_popover.popup()

    def _wifi_connected(self):
        self._refresh_wifi()

    def _toggle_bluetooth(self, _button):
        powered = not self.app.bluetooth.state.powered
        self.bt_tile.set_active(powered)
        self.bt_tile.set_state("Activando…" if powered else "Desactivando…", powered)
        self.bt_tile.set_busy(True)

        def done(result):
            self.bt_tile.set_busy(False)
            self._handle_toggle_result(
                self.bt_tile, result, self._recover_bluetooth
            )

        self.app.bluetooth.set_powered(powered, done)

    def _recover_bluetooth(self):
        self.bt_tile.clear_error()
        self._refresh_bluetooth()
        return False

    def _handle_toggle_result(self, tile, result, recover):
        ok = isinstance(result, tuple) and bool(result[0])
        if ok:
            if tile is self.wifi_tile:
                self._refresh_wifi()
            else:
                self._refresh_bluetooth()
            return
        message = ""
        if isinstance(result, tuple) and len(result) >= 3:
            lines = (result[2] or result[1] or "").strip().splitlines()
            if lines:
                message = lines[-1]
        tile.set_error(message or "No se pudo cambiar")
        GLib.timeout_add_seconds(3, recover)

    def _set_volume(self, value):
        self.app.audio.set_volume(value)
        state = self.app.audio.state
        state.volume = value
        self.volume_card.set_icon(_audio_icon(state.volume, state.muted))

    def _toggle_mute(self):
        state = self.app.audio.state
        state.muted = not state.muted
        self._apply_audio(state)

        def done(_result):
            self._refresh_audio()

        self.app.audio.toggle_mute(done)

    def _set_brightness(self, value):
        self.app.brightness.set_percent(value)
        icon = (
            "display-brightness-high-symbolic"
            if value >= 55
            else "display-brightness-low-symbolic"
        )
        if self.brightness_card is not None:
            self.brightness_card.set_icon(icon)


class PanelControlApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None
        self.wifi = None
        self.bluetooth = None
        self.audio = None
        self.brightness = None
        self.media = None
        # --background: arrancar oculto (al iniciar sesión) para que el
        # primer clic en la barra abra el panel al instante.
        self.start_hidden = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self._load_css()
        self.wifi = WifiService()
        self.bluetooth = BluetoothService()
        self.audio = AudioService()
        self.brightness = BrightnessService()
        self.media = MediaService(self._on_media_change)
        self.audio.on_external_change = self._on_audio_external
        self.audio.start_monitor()
        self.window = ControlWindow(self)
        # Consultar el estado desde el arranque para que el primer clic ya
        # muestre Wi-Fi, Bluetooth, audio y música sin esperar.
        self.window._refresh_all()

    def _load_css(self):
        css_path = os.path.join(os.path.dirname(__file__), "style.css")
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(css_path)
            screen = Gdk.Screen.get_default()
            if screen is not None:
                Gtk.StyleContext.add_provider_for_screen(
                    screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
        except Exception as exc:  # noqa: BLE001
            print(f"panel-control: no se pudo cargar el CSS: {exc}")
        self._load_color_override()

    # Colores opcionales del usuario (p. ej. escritos por carrusel-wallpaper):
    # ~/.config/panel-control/colores.css con @define-color bg/rosa/...
    # Tiene más prioridad que style.css y se recarga en vivo al cambiar.
    def _load_color_override(self):
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        path = os.path.join(base, "panel-control", "colores.css")
        self._colors_provider = Gtk.CssProvider()
        screen = Gdk.Screen.get_default()
        if screen is None:
            return
        Gtk.StyleContext.add_provider_for_screen(
            screen, self._colors_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )
        self._colors_path = path
        self._reload_colors()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._colors_monitor = Gio.File.new_for_path(path).monitor_file(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self._colors_monitor.connect("changed", self._on_colors_changed)

    def _on_colors_changed(self, *_args):
        # El reemplazo atómico genera eventos distintos; se agrupan en una recarga.
        if not getattr(self, "_colors_pending", False):
            self._colors_pending = True
            GLib.timeout_add(150, self._reload_colors)

    def _reload_colors(self):
        self._colors_pending = False
        try:
            if os.path.isfile(self._colors_path):
                self._colors_provider.load_from_path(self._colors_path)
            else:
                self._colors_provider.load_from_data(b"")
        except Exception as exc:  # noqa: BLE001
            print(f"panel-control: colores.css inválido: {exc}")
        return False

    def _on_media_change(self):
        if self.window is not None:
            GLib.idle_add(self._media_change_idle)

    def _media_change_idle(self):
        self.window.on_media_changed()
        return False

    def _on_audio_external(self):
        GLib.idle_add(self._audio_change_idle)

    def _audio_change_idle(self):
        self.window.on_audio_external_change()
        return False

    def do_activate(self):
        if self.window is None:
            return
        if self.start_hidden:
            self.start_hidden = False
            return
        if self.window._closing:
            self.window.show_popup()
        elif self.window.get_visible() or self.window._hide_timeout:
            self.window.hide_now()
        else:
            self.window.show_popup()

    def do_shutdown(self):
        if self.audio is not None:
            self.audio.stop_monitor()
        Gtk.Application.do_shutdown(self)


def main():
    GLib.set_prgname("panel-control")
    GLib.set_application_name("Centro de control")
    app = PanelControlApp()
    app.start_hidden = "--background" in sys.argv[1:]
    return app.run(None)
