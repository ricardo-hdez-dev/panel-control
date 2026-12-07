"""Widgets visuales del panel."""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")

from gi.repository import (  # noqa: E402
    Gdk,
    GdkPixbuf,
    GLib,
    Gtk,
    Pango,
    PangoCairo,
)


def _rounded_rect(cr, x, y, width, height, radius):
    radius = min(radius, width / 2, height / 2)
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Artwork(Gtk.DrawingArea):
    def __init__(self, size=64):
        super().__init__()
        self.set_size_request(size, size)
        self._pixbuf = None
        self._playing = False
        self._size = size
        self.connect("draw", self._draw)

    def set_media(self, pixbuf, playing):
        self._pixbuf = pixbuf
        self._playing = bool(playing)
        self.queue_draw()

    def _draw(self, widget, cr):
        alloc = widget.get_allocation()
        width, height = alloc.width, alloc.height
        radius = 6
        _rounded_rect(cr, 0.5, 0.5, width - 1, height - 1, radius)
        cr.clip()
        if self._pixbuf is not None:
            pixbuf = self._pixbuf
            pw, ph = pixbuf.get_width(), pixbuf.get_height()
            scale = max(width / pw, height / ph)
            dw, dh = pw * scale, ph * scale
            cr.save()
            cr.translate((width - dw) / 2, (height - dh) / 2)
            Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
            gradient = False
        else:
            gradient = True
        if gradient:
            start = Gdk.RGBA()
            end = Gdk.RGBA()
            if self._playing:
                start.parse("#DE1965")
                end.parse("#F963A2")
            else:
                start.parse("#2F1A31")
                end.parse("#6A304D")
            linear = cairo.LinearGradient(0, 0, width, height)
            linear.add_color_stop_rgba(0, start.red, start.green, start.blue, 1)
            linear.add_color_stop_rgba(1, end.red, end.green, end.blue, 1)
            cr.set_source(linear)
            cr.paint()
            layout = widget.create_pango_layout("♪")
            font = Pango.FontDescription("JetBrainsMono Nerd Font 22")
            layout.set_font_description(font)
            logical, _ = layout.get_pixel_extents()
            cr.set_source_rgba(1, 1, 1, 0.82)
            cr.move_to(
                (width - logical.width) / 2 - logical.x,
                (height - logical.height) / 2 - logical.y,
            )
            PangoCairo.show_layout(cr, layout)
        cr.reset_clip()
        cr.set_line_width(1)
        cr.set_source_rgba(0.416, 0.188, 0.302, 0.9)  # borde #6A304D
        _rounded_rect(cr, 0.5, 0.5, width - 1, height - 1, radius)
        cr.stroke()


class Tile(Gtk.Box):
    def __init__(self, icon_name, title, allow_expand=False):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.get_style_context().add_class("tile")
        self._active = False

        self.main_button = Gtk.Button()
        self.main_button.get_style_context().add_class("tile-main")
        self.main_button.set_relief(Gtk.ReliefStyle.NONE)
        self.main_button.set_can_focus(False)
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        content.set_border_width(0)
        content.set_halign(Gtk.Align.FILL)
        content.set_valign(Gtk.Align.CENTER)

        self.icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
        self.icon.set_pixel_size(22)
        self.icon.set_valign(Gtk.Align.CENTER)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text.set_valign(Gtk.Align.CENTER)
        text.set_hexpand(True)
        self.title = Gtk.Label(label=title)
        self.title.set_xalign(0)
        self.title.get_style_context().add_class("tile-title")
        self.subtitle = Gtk.Label(label="")
        self.subtitle.set_xalign(0)
        self.subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        self.subtitle.set_max_width_chars(18)
        self.subtitle.get_style_context().add_class("tile-subtitle")
        text.pack_start(self.title, False, False, 0)
        text.pack_start(self.subtitle, False, False, 0)

        content.pack_start(self.icon, False, False, 0)
        content.pack_start(text, True, True, 0)
        self.main_button.add(content)
        self.pack_start(self.main_button, True, True, 0)

        self.arrow = None
        if allow_expand:
            self.arrow = Gtk.Button()
            self.arrow.get_style_context().add_class("tile-arrow")
            self.arrow.set_relief(Gtk.ReliefStyle.NONE)
            self.arrow.set_can_focus(False)
            arrow_image = Gtk.Image.new_from_icon_name(
                "go-next-symbolic", Gtk.IconSize.BUTTON
            )
            arrow_image.set_pixel_size(14)
            self.arrow.add(arrow_image)
            self.pack_end(self.arrow, False, False, 0)

    def set_state(self, subtitle, active, icon_name=None):
        self.clear_error()
        self.subtitle.set_text(subtitle or "")
        self.set_active(active)
        if icon_name:
            self.icon.set_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
            self.icon.set_pixel_size(22)

    def set_error(self, message):
        self.subtitle.set_text(message or "Error")
        self.get_style_context().add_class("error")

    def clear_error(self):
        self.get_style_context().remove_class("error")

    def set_busy(self, busy):
        self.main_button.set_sensitive(not busy)
        if self.arrow is not None:
            self.arrow.set_sensitive(not busy)

    def set_active(self, active):
        self._active = bool(active)
        context = self.get_style_context()
        if self._active:
            context.add_class("active")
        else:
            context.remove_class("active")


class SliderCard(Gtk.Box):
    def __init__(self, icon_name, title, on_change, muted_click=None, muted_icon=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.get_style_context().add_class("card")
        self._on_change = on_change
        self._updating = False
        self._pending = None
        self._flush_timeout = 0

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        self.icon.set_pixel_size(18)
        self.icon.get_style_context().add_class("card-icon")
        title_label = Gtk.Label(label=title)
        title_label.set_xalign(0)
        title_label.get_style_context().add_class("card-title")
        header.pack_start(self.icon, False, False, 0)
        header.pack_start(title_label, True, True, 0)

        self.value_label = Gtk.Label(label="0%")
        self.value_label.get_style_context().add_class("value-label")
        header.pack_end(self.value_label, False, False, 0)

        self.mute_button = None
        if muted_click is not None:
            self.mute_button = Gtk.Button()
            self.mute_button.get_style_context().add_class("mute-button")
            self.mute_button.set_relief(Gtk.ReliefStyle.NONE)
            self.mute_button.set_can_focus(False)
            self.mute_button.set_tooltip_text("Silenciar")
            self._muted_icon = muted_icon or "audio-volume-muted-symbolic"
            self._normal_icon = icon_name
            image = Gtk.Image.new_from_icon_name(
                self._normal_icon, Gtk.IconSize.BUTTON
            )
            image.set_pixel_size(16)
            self.mute_button.set_image(image)
            self.mute_button.connect("clicked", lambda _b: muted_click())
            header.pack_end(self.mute_button, False, False, 2)

        self.pack_start(header, False, False, 0)

        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.set_increments(2, 8)
        self.scale.get_style_context().add_class("value-scale")
        self.scale.connect("value-changed", self._on_value_changed)
        self.pack_start(self.scale, False, False, 0)

    def _on_value_changed(self, scale):
        if self._updating:
            return
        value = int(round(scale.get_value()))
        self._pending = value
        self.value_label.set_text(f"{value}%")
        if not self._flush_timeout:
            self._flush_timeout = GLib.timeout_add(45, self._flush)

    def _flush(self):
        self._flush_timeout = 0
        if self._pending is not None:
            value = self._pending
            self._pending = None
            self._on_change(value)
        return False

    def set_value(self, value, muted=False):
        if self._flush_timeout:
            GLib.source_remove(self._flush_timeout)
            self._flush_timeout = 0
        self._pending = None
        value = max(0, min(100, int(value)))
        self._updating = True
        self.scale.set_value(value)
        self._updating = False
        self.value_label.set_text(f"{value}%")
        if self.mute_button is not None:
            image = Gtk.Image.new_from_icon_name(
                self._muted_icon if muted else self._normal_icon,
                Gtk.IconSize.BUTTON,
            )
            image.set_pixel_size(16)
            self.mute_button.set_image(image)
            context = self.mute_button.get_style_context()
            if muted:
                context.add_class("muted")
                self.mute_button.set_tooltip_text("Activar sonido")
            else:
                context.remove_class("muted")
                self.mute_button.set_tooltip_text("Silenciar")

    def set_icon(self, icon_name):
        self.icon.set_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        self.icon.set_pixel_size(18)


def format_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


class MediaCard(Gtk.Box):
    def __init__(self, on_toggle, on_next, on_previous, on_seek, on_cycle):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("media-card")
        self._on_seek = on_seek
        self._on_cycle = on_cycle
        self._dragging = False
        self._updating = False
        self._art_url = None
        self._art_token = 0
        self._state = None

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=11)
        self.artwork = Artwork(64)
        top.pack_start(self.artwork, False, False, 0)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_valign(Gtk.Align.CENTER)
        info.set_hexpand(True)
        self.title = Gtk.Label(label="Sin reproducción")
        self.title.set_xalign(0)
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        self.title.set_max_width_chars(18)
        self.title.get_style_context().add_class("media-title")
        self.artist = Gtk.Label(label="Abre Spotify o un reproductor")
        self.artist.set_xalign(0)
        self.artist.set_ellipsize(Pango.EllipsizeMode.END)
        self.artist.set_max_width_chars(20)
        self.artist.get_style_context().add_class("media-artist")
        self.source = Gtk.Button(label="")
        self.source.set_relief(Gtk.ReliefStyle.NONE)
        self.source.set_can_focus(False)
        self.source.set_halign(Gtk.Align.START)
        self.source.get_style_context().add_class("media-source")
        self.source.connect("clicked", lambda _b: self._on_cycle())
        info.pack_start(self.title, False, False, 0)
        info.pack_start(self.artist, False, False, 0)
        info.pack_start(self.source, False, False, 0)
        top.pack_start(info, True, True, 0)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        controls.set_valign(Gtk.Align.CENTER)
        self.previous_button = self._icon_button(
            "media-skip-backward-symbolic", 16, "Anterior"
        )
        self.previous_button.connect("clicked", lambda _b: on_previous())
        self.play_button = Gtk.Button()
        self.play_button.set_relief(Gtk.ReliefStyle.NONE)
        self.play_button.set_can_focus(False)
        self.play_button.set_tooltip_text("Reproducir / Pausar")
        self.play_button.get_style_context().add_class("play-button")
        play_image = Gtk.Image.new_from_icon_name(
            "media-playback-start-symbolic", Gtk.IconSize.BUTTON
        )
        play_image.set_pixel_size(18)
        self.play_button.set_image(play_image)
        self.play_button.connect("clicked", lambda _b: on_toggle())
        self.next_button = self._icon_button("media-skip-forward-symbolic", 16, "Siguiente")
        self.next_button.connect("clicked", lambda _b: on_next())
        controls.pack_start(self.previous_button, False, False, 0)
        controls.pack_start(self.play_button, False, False, 0)
        controls.pack_start(self.next_button, False, False, 0)
        top.pack_start(controls, False, False, 0)
        self.pack_start(top, False, False, 0)

        seek_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        self.elapsed = Gtk.Label(label="0:00")
        self.elapsed.get_style_context().add_class("media-time")
        self.elapsed.set_width_chars(4)
        self.duration = Gtk.Label(label="0:00")
        self.duration.get_style_context().add_class("media-time")
        self.duration.set_width_chars(4)
        self.seek = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self.seek.set_draw_value(False)
        self.seek.set_hexpand(True)
        self.seek.set_increments(5, 30)
        self.seek.set_sensitive(False)
        self.seek.get_style_context().add_class("seek-scale")
        self.seek.connect("value-changed", self._on_seek_value_changed)
        self.seek.connect("button-release-event", self._on_seek_release)
        seek_row.pack_start(self.elapsed, False, False, 0)
        seek_row.pack_start(self.seek, True, True, 0)
        seek_row.pack_end(self.duration, False, False, 0)
        self.pack_start(seek_row, False, False, 0)

        self._set_controls_sensitive(False)

    def _icon_button(self, icon_name, size, tooltip):
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_can_focus(False)
        button.set_tooltip_text(tooltip)
        button.get_style_context().add_class("icon-button")
        image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        image.set_pixel_size(size)
        button.set_image(image)
        return button

    def _set_controls_sensitive(self, sensitive):
        self.play_button.set_sensitive(sensitive)
        self.previous_button.set_sensitive(sensitive)
        self.next_button.set_sensitive(sensitive)

    def _on_seek_value_changed(self, scale):
        if self._updating:
            return
        self._dragging = True
        self.elapsed.set_text(format_time(scale.get_value()))

    def _on_seek_release(self, scale, event):
        if self._dragging:
            self._dragging = False
            self._on_seek(scale.get_value())
        return False

    def update_state(self, state, artwork_loader):
        self._state = state
        available = state is not None and state.available
        if not available:
            self.title.set_text("Sin reproducción")
            self.artist.set_text("Abre Spotify o un reproductor")
            self.source.set_visible(False)
            self._set_controls_sensitive(False)
            self.seek.set_sensitive(False)
            self.seek.set_range(0, 1)
            self._updating = True
            self.seek.set_value(0)
            self._updating = False
            self.elapsed.set_text("0:00")
            self.duration.set_text("0:00")
            self._art_url = None
            self.artwork.set_media(None, False)
            play_image = Gtk.Image.new_from_icon_name(
                "media-playback-start-symbolic", Gtk.IconSize.BUTTON
            )
            play_image.set_pixel_size(18)
            self.play_button.set_image(play_image)
            return

        self.title.set_text(state.title or "Sin título")
        self.artist.set_text(state.artist or state.player_label or "")
        self.source.set_label(state.player_label or "")
        self.source.set_visible(bool(state.player_label))
        self.source.set_tooltip_text("Cambiar reproductor")
        self._set_controls_sensitive(True)
        self.previous_button.set_sensitive(state.can_go_previous)
        self.next_button.set_sensitive(state.can_go_next)

        play_image = Gtk.Image.new_from_icon_name(
            "media-playback-pause-symbolic"
            if state.playing
            else "media-playback-start-symbolic",
            Gtk.IconSize.BUTTON,
        )
        play_image.set_pixel_size(18)
        self.play_button.set_image(play_image)
        context = self.play_button.get_style_context()
        if state.playing:
            context.add_class("playing")
        else:
            context.remove_class("playing")

        length = max(0, state.length_us) / 1_000_000
        if length > 0:
            self.seek.set_range(0, length)
            self.seek.set_sensitive(bool(state.can_seek))
            self.duration.set_text(format_time(length))
        else:
            self.seek.set_range(0, 1)
            self.seek.set_sensitive(False)
            self.duration.set_text("0:00")

        if not self._dragging:
            position = max(0, state.position_us) / 1_000_000
            if length > 0:
                position = min(position, length)
            self._updating = True
            self.seek.set_value(position)
            self._updating = False
            self.elapsed.set_text(format_time(position))

        if state.art_url and state.art_url != self._art_url:
            self._art_url = state.art_url
            self._art_token += 1
            token = self._art_token

            def loaded(pixbuf):
                if token == self._art_token:
                    self.artwork.set_media(pixbuf, state.playing)

            artwork_loader(state.art_url, loaded)
        elif not state.art_url:
            self._art_url = None
            self.artwork.set_media(None, state.playing)
        else:
            self.artwork.set_media(self.artwork._pixbuf, state.playing)

    def update_position(self, position_us):
        if not self._state or not self._state.available or self._dragging:
            return
        length = max(0, self._state.length_us) / 1_000_000
        if length <= 0:
            return
        position = min(max(0, position_us) / 1_000_000, length)
        self._updating = True
        self.seek.set_value(position)
        self._updating = False
        self.elapsed.set_text(format_time(position))


class NetworkPopover(Gtk.Popover):
    def __init__(self, wifi_service, on_connected=None):
        super().__init__()
        self._wifi = wifi_service
        self._on_connected = on_connected
        self._ssid = None
        self._populating = False
        self.set_modal(False)
        self.set_position(Gtk.PositionType.BOTTOM)
        self.set_size_request(300, -1)
        self.set_constrain_to(Gtk.PopoverConstraint.NONE)
        self.get_style_context().add_class("net-popover")

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.add(self.stack)

        list_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        list_page.set_border_width(8)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label="Redes Wi-Fi")
        title.set_xalign(0)
        title.get_style_context().add_class("net-title")
        header.pack_start(title, True, True, 0)
        refresh = Gtk.Button()
        refresh.set_relief(Gtk.ReliefStyle.NONE)
        refresh.set_can_focus(False)
        refresh.set_tooltip_text("Actualizar")
        refresh.get_style_context().add_class("icon-button")
        refresh_image = Gtk.Image.new_from_icon_name(
            "view-refresh-symbolic", Gtk.IconSize.BUTTON
        )
        refresh_image.set_pixel_size(15)
        refresh.set_image(refresh_image)
        refresh.connect("clicked", lambda _b: self.request_refresh())
        header.pack_end(refresh, False, False, 0)
        list_page.pack_start(header, False, False, 0)

        self.status = Gtk.Label(label="")
        self.status.set_xalign(0)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.status.get_style_context().add_class("net-status")
        list_page.pack_start(self.status, False, False, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(80)
        scroller.set_max_content_height(250)
        scroller.set_propagate_natural_height(True)
        self.network_list = Gtk.ListBox()
        self.network_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.network_list.get_style_context().add_class("net-list")
        self.network_list.connect("row-activated", self._on_row_activated)
        scroller.add(self.network_list)
        list_page.pack_start(scroller, True, True, 0)
        self.stack.add_named(list_page, "list")

        form_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        form_page.set_border_width(10)
        form_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        back = Gtk.Button()
        back.set_relief(Gtk.ReliefStyle.NONE)
        back.set_can_focus(False)
        back.get_style_context().add_class("icon-button")
        back_image = Gtk.Image.new_from_icon_name(
            "go-previous-symbolic", Gtk.IconSize.BUTTON
        )
        back_image.set_pixel_size(15)
        back.set_image(back_image)
        back.connect("clicked", lambda _b: self.stack.set_visible_child_name("list"))
        self.form_title = Gtk.Label(label="")
        self.form_title.set_xalign(0)
        self.form_title.set_ellipsize(Pango.EllipsizeMode.END)
        self.form_title.get_style_context().add_class("net-title")
        form_header.pack_start(back, False, False, 0)
        form_header.pack_start(self.form_title, True, True, 0)
        form_page.pack_start(form_header, False, False, 0)

        self.password_entry = Gtk.Entry()
        self.password_entry.set_visibility(False)
        self.password_entry.set_placeholder_text("Contraseña")
        self.password_entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.password_entry.connect("activate", lambda _e: self._connect())
        form_page.pack_start(self.password_entry, False, False, 0)

        self.form_status = Gtk.Label(label="")
        self.form_status.set_xalign(0)
        self.form_status.set_line_wrap(True)
        self.form_status.get_style_context().add_class("net-status")
        form_page.pack_start(self.form_status, False, False, 0)

        connect_button = Gtk.Button(label="Conectar")
        connect_button.get_style_context().add_class("connect-button")
        connect_button.connect("clicked", lambda _b: self._connect())
        self.connect_button = connect_button
        form_page.pack_start(connect_button, False, False, 0)
        self.stack.add_named(form_page, "form")

        self.stack.show_all()
        self.connect("show", lambda _p: self.request_refresh())
        self._refresh_timeout = 0
        self.connect("notify::visible", self._on_visible_changed)

    def _on_visible_changed(self, *_args):
        if self.get_visible():
            if not self._refresh_timeout:
                self._refresh_timeout = GLib.timeout_add_seconds(
                    5, self._timed_refresh
                )
        elif self._refresh_timeout:
            GLib.source_remove(self._refresh_timeout)
            self._refresh_timeout = 0

    def _timed_refresh(self):
        if not self.get_visible():
            self._refresh_timeout = 0
            return False
        self.request_refresh()
        return True

    def request_refresh(self):
        if self._populating:
            return
        self._populating = True
        self.status.set_text("Actualizando…")

        def done(_state):
            self._populating = False
            self.set_state(self._wifi.state)

        from .services import run_async

        run_async(self._wifi.refresh, done)

    def set_state(self, state):
        for child in self.network_list.get_children():
            self.network_list.remove(child)
        if not state.enabled:
            self.status.set_text("Wi-Fi desactivado")
            return
        if not state.networks:
            self.status.set_text("No se encontraron redes")
            return
        self.status.set_text(f"{len(state.networks)} redes disponibles")
        for network in state.networks:
            row = self._make_row(network)
            self.network_list.add(row)
            row.show_all()

    def _make_row(self, network):
        row = Gtk.ListBoxRow()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        box.set_border_width(6)
        if network.active:
            box.get_style_context().add_class("active")
        icon_name = self._signal_icon(network.signal, network.active)
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        icon.set_pixel_size(18)
        icon.get_style_context().add_class("net-icon")
        box.pack_start(icon, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        name = Gtk.Label(label=network.ssid)
        name.set_xalign(0)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_max_width_chars(24)
        name.get_style_context().add_class("net-name")
        detail = Gtk.Label(
            label="Conectada" if network.active else ("Abierta" if not network.security else network.security)
        )
        detail.set_xalign(0)
        detail.get_style_context().add_class("net-detail")
        text.pack_start(name, False, False, 0)
        text.pack_start(detail, False, False, 0)
        box.pack_start(text, True, True, 0)
        if network.security:
            lock = Gtk.Image.new_from_icon_name(
                "channel-secure-symbolic", Gtk.IconSize.MENU
            )
            lock.set_pixel_size(12)
            lock.get_style_context().add_class("net-lock")
            box.pack_end(lock, False, False, 0)
        if network.active:
            check = Gtk.Image.new_from_icon_name(
                "object-select-symbolic", Gtk.IconSize.MENU
            )
            check.set_pixel_size(15)
            check.get_style_context().add_class("net-check")
            box.pack_end(check, False, False, 2)
        row.add(box)
        row.network = network
        return row

    def _signal_icon(self, signal, active):
        if active:
            return "network-wireless-signal-excellent-symbolic"
        if signal >= 75:
            return "network-wireless-signal-excellent-symbolic"
        if signal >= 50:
            return "network-wireless-signal-good-symbolic"
        if signal >= 25:
            return "network-wireless-signal-ok-symbolic"
        if signal > 0:
            return "network-wireless-signal-weak-symbolic"
        return "network-wireless-signal-none-symbolic"

    def _on_row_activated(self, _listbox, row):
        network = row.network
        if network.active:
            return
        self._ssid = network.ssid
        if not network.security:
            self._connect()
            return
        self.form_title.set_text(network.ssid)
        self.password_entry.set_text("")
        self.form_status.set_text("")
        self.connect_button.set_sensitive(True)
        self.stack.set_visible_child_name("form")

        def focus_entry():
            self.password_entry.grab_focus()
            return False

        GLib.idle_add(focus_entry)

    def _connect(self):
        if not self._ssid:
            return
        password = self.password_entry.get_text()
        self.connect_button.set_sensitive(False)
        self.form_status.set_text("Conectando…")
        self.password_entry.set_sensitive(False)

        def done(result):
            ok, out, err = result if isinstance(result, tuple) else (False, "", str(result))
            if ok:
                self.form_status.set_text("Conectado")
                self.hide()
                if self._on_connected:
                    self._on_connected()
            else:
                message = (err or out or "No se pudo conectar").strip().splitlines()
                self.form_status.set_text(message[-1] if message else "No se pudo conectar")
                self.connect_button.set_sensitive(True)
                self.password_entry.set_sensitive(True)

        self._wifi.connect(self._ssid, password, done)
