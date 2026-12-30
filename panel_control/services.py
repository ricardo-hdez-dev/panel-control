"""Servicios del sistema: WiFi, Bluetooth, audio, brillo y MPRIS."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Optional

import dbus
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_PATH = "/org/mpris/MediaPlayer2"
MPRIS_PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

CACHE_DIR = os.path.join(GLib.get_user_cache_dir(), "android-panel")
ART_CACHE_DIR = os.path.join(CACHE_DIR, "art")


def run_cmd(args, timeout=6):
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=dict(os.environ),
        )
        return proc.returncode == 0, proc.stdout or "", proc.stderr or ""
    except Exception as exc:  # noqa: BLE001
        return False, "", str(exc)


def run_async(func, callback):
    """Ejecuta func en un hilo y entrega el resultado en el hilo de GTK."""

    def worker():
        try:
            result = func()
        except Exception as exc:  # noqa: BLE001
            result = exc
        GLib.idle_add(callback, result)

    threading.Thread(target=worker, daemon=True).start()


def _nmcli_records(output: str):
    records = []
    current = {}
    for raw in output.splitlines():
        line = raw.rstrip()
        if not line:
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key == "IN-USE" and current.get("SSID") is not None:
            records.append(current)
            current = {}
        current[key] = value
    if current:
        records.append(current)
    return records


@dataclass
class Network:
    ssid: str
    signal: int
    security: str
    active: bool


@dataclass
class WifiState:
    enabled: bool = False
    ssid: Optional[str] = None
    signal: int = 0
    networks: list = field(default_factory=list)


class WifiService:
    def __init__(self):
        self._state = WifiState()

    @property
    def state(self):
        return self._state

    def refresh(self):
        ok, out, _ = run_cmd(["nmcli", "-t", "radio", "wifi"], timeout=3)
        enabled = ok and out.strip() == "enabled"
        networks = []
        connected = None
        signal = 0
        if enabled:
            ok, out, _ = run_cmd(
                [
                    "nmcli",
                    "-m",
                    "multiline",
                    "-f",
                    "IN-USE,SSID,SIGNAL,SECURITY",
                    "device",
                    "wifi",
                    "list",
                ],
                timeout=8,
            )
            if ok:
                best = {}
                for rec in _nmcli_records(out):
                    ssid = (rec.get("SSID") or "").strip()
                    if not ssid:
                        continue
                    try:
                        strength = int(rec.get("SIGNAL") or 0)
                    except ValueError:
                        strength = 0
                    security = (rec.get("SECURITY") or "").strip()
                    if security in ("--", ""):
                        security = ""
                    active = (rec.get("IN-USE") or "").strip() == "*"
                    previous = best.get(ssid)
                    if previous is None or strength > previous.signal or active:
                        best[ssid] = Network(ssid, strength, security, active)
                    if active:
                        connected = ssid
                        signal = strength
                networks = sorted(
                    best.values(), key=lambda n: (not n.active, -n.signal, n.ssid.lower())
                )
        self._state = WifiState(enabled, connected, signal, networks)
        return self._state

    def set_enabled(self, enabled, callback):
        run_async(
            lambda: run_cmd(
                ["nmcli", "radio", "wifi", "on" if enabled else "off"], timeout=10
            ),
            callback,
        )

    def connect(self, ssid, password, callback):
        args = ["nmcli", "device", "wifi", "connect", ssid]
        if password:
            args += ["password", password]
        run_async(lambda: run_cmd(args, timeout=35), callback)

    def disconnect(self, callback):
        _, out, _ = run_cmd(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"], timeout=3)
        device = None
        for line in out.splitlines():
            parts = line.split(":")
            if len(parts) >= 2 and parts[1] == "wifi":
                device = parts[0]
                break
        if not device:
            callback((False, "", "Sin dispositivo Wi-Fi"))
            return
        run_async(
            lambda: run_cmd(["nmcli", "device", "disconnect", device], timeout=12),
            callback,
        )


@dataclass
class BluetoothState:
    available: bool = False
    powered: bool = False
    name: str = ""
    connected: list = field(default_factory=list)


class BluetoothService:
    def __init__(self):
        self._state = BluetoothState()

    @property
    def state(self):
        return self._state

    def refresh(self):
        ok, out, _ = run_cmd(["bluetoothctl", "show"], timeout=4)
        if not ok or "Controller" not in out:
            self._state = BluetoothState(False, False, "", [])
            return self._state
        powered = False
        name = ""
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("Powered:"):
                powered = line.split(":", 1)[1].strip() == "yes"
            elif line.startswith("Alias:") and not name:
                name = line.split(":", 1)[1].strip()
            elif line.startswith("Name:") and not name:
                name = line.split(":", 1)[1].strip()
        connected = []
        if powered:
            ok, out, _ = run_cmd(["bluetoothctl", "devices", "Connected"], timeout=4)
            if ok:
                for line in out.splitlines():
                    parts = line.split(" ", 2)
                    if len(parts) >= 3 and parts[0] == "Device":
                        connected.append(parts[2].strip())
        self._state = BluetoothState(True, powered, name, connected)
        return self._state

    def set_powered(self, powered, callback):
        run_async(
            lambda: run_cmd(
                ["bluetoothctl", "power", "on" if powered else "off"], timeout=12
            ),
            callback,
        )


def resolve_output_sink() -> str:
    """Salida donde el volumen tiene efecto real.

    Con Easy Effects activo, la salida predeterminada es su bocina virtual
    (``easyeffects_sink``), cuyo volumen no se aplica al audio procesado
    (``monitor.channel-volumes = false``). En ese caso se devuelve el
    dispositivo físico al que Easy Effects envía el audio. Si no está sonando
    nada, Easy Effects se desconecta; entonces se elige la salida física de
    mayor prioridad (Bluetooth > USB > analógica > resto), igual que él.
    """
    ok, out, _ = run_cmd(["pactl", "get-default-sink"], timeout=3)
    sink = out.strip() if ok else ""
    if sink != "easyeffects_sink":
        return sink or "@DEFAULT_SINK@"
    ok, out, _ = run_cmd(["pw-link", "-l"], timeout=3)
    if ok:
        lines = out.splitlines()
        for i, line in enumerate(lines[:-1]):
            if line.strip() == "ee_soe_output_level:output_FL":
                target = lines[i + 1].strip().lstrip("|<>- ").strip()
                if target.endswith(":playback_FL"):
                    return target.rsplit(":", 1)[0]
    ok, out, _ = run_cmd(["pactl", "list", "sinks", "short"], timeout=3)
    if ok:
        names = [line.split("\t")[1] for line in out.splitlines() if "\t" in line]
        for prefix in ("bluez_output.", "alsa_output.usb-"):
            for name in names:
                if name.startswith(prefix):
                    return name
        for name in names:
            if name.startswith("alsa_output.") and "analog" in name:
                return name
        for name in names:
            if name.startswith("alsa_output."):
                return name
    return sink


@dataclass
class AudioState:
    volume: int = 0
    muted: bool = False
    sink: str = ""


class AudioService:
    def __init__(self, on_external_change: Optional[Callable] = None):
        self._state = AudioState()
        self.on_external_change = on_external_change
        self._monitor_thread = None
        self._stop = False

    @property
    def state(self):
        return self._state

    def refresh(self):
        sink = resolve_output_sink()
        volume = 0
        ok, out, _ = run_cmd(
            ["pactl", "--format=json", "get-sink-volume", sink], timeout=3
        )
        if ok:
            try:
                data = json.loads(out)
                levels = []
                for channel in data.get("volume", {}).values():
                    pct = str(channel.get("value_percent", "0%")).rstrip("%")
                    levels.append(int(float(pct)))
                if levels:
                    volume = max(levels)
            except Exception:  # noqa: BLE001
                volume = 0
        else:
            ok, out, _ = run_cmd(["pactl", "get-sink-volume", sink], timeout=3)
            if ok and "%" in out:
                try:
                    volume = int(out.split("%")[0].split()[-1])
                except Exception:  # noqa: BLE001
                    volume = 0
        muted = False
        ok, out, _ = run_cmd(["pactl", "get-sink-mute", sink], timeout=3)
        if ok:
            muted = out.strip().lower().endswith("yes")
        self._state = AudioState(volume, muted, sink)
        return self._state

    def set_volume(self, percent):
        run_cmd(
            [
                "pactl",
                "set-sink-volume",
                self._state.sink or resolve_output_sink(),
                f"{max(0, min(100, int(percent)))}%",
            ],
            timeout=3,
        )

    def toggle_mute(self, callback=None):
        run_async(
            lambda: run_cmd(
                ["pactl", "set-sink-mute", self._state.sink or resolve_output_sink(), "toggle"], timeout=3
            ),
            callback or (lambda _result: None),
        )

    def start_monitor(self):
        if self._monitor_thread is not None:
            return
        self._stop = False

        def monitor():
            while not self._stop:
                try:
                    proc = subprocess.Popen(
                        ["pactl", "subscribe"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        text=True,
                    )
                except Exception:  # noqa: BLE001
                    return
                if proc.stdout is None:
                    return
                for line in proc.stdout:
                    if self._stop:
                        break
                    if "on sink" in line or "on server" in line or "on sink-input" in line:
                        if self.on_external_change:
                            GLib.idle_add(self.on_external_change)
                try:
                    proc.terminate()
                except Exception:  # noqa: BLE001
                    pass
                if self._stop:
                    return
                import time

                time.sleep(2)

        self._monitor_thread = threading.Thread(target=monitor, daemon=True)
        self._monitor_thread.start()

    def stop_monitor(self):
        self._stop = True


class BrightnessService:
    def __init__(self):
        self.device = None
        self.max_value = 0
        self._last_write = 0
        self._session = None
        self._find_device()

    def _find_device(self):
        base = "/sys/class/backlight"
        try:
            names = sorted(os.listdir(base))
        except OSError:
            return
        for name in names:
            try:
                with open(os.path.join(base, name, "max_brightness")) as handle:
                    maximum = int(handle.read().strip())
            except Exception:  # noqa: BLE001
                continue
            if maximum <= 0:
                continue
            self.device = name
            self.max_value = maximum
            break
        if self.device:
            self._connect_logind()

    def _connect_logind(self):
        try:
            bus = dbus.SystemBus()
            manager = bus.get_object(
                "org.freedesktop.login1", "/org/freedesktop/login1"
            )
            path = None
            session_id = os.environ.get("XDG_SESSION_ID")
            if session_id:
                try:
                    path = manager.GetSession(
                        session_id,
                        dbus_interface="org.freedesktop.login1.Manager",
                    )
                except Exception:  # noqa: BLE001
                    path = None
            if path is None:
                path = manager.GetSessionByPID(
                    dbus.UInt32(os.getpid()),
                    dbus_interface="org.freedesktop.login1.Manager",
                )
            self._session = dbus.Interface(
                bus.get_object("org.freedesktop.login1", path),
                "org.freedesktop.login1.Session",
            )
        except Exception:  # noqa: BLE001
            self._session = None

    @property
    def available(self):
        return self.device is not None and self.max_value > 0

    def get_percent(self):
        if not self.available:
            return 0
        try:
            with open(
                os.path.join("/sys/class/backlight", self.device, "brightness")
            ) as handle:
                current = int(handle.read().strip())
            return max(0, min(100, round(current * 100 / self.max_value)))
        except Exception:  # noqa: BLE001
            return 0

    def set_percent(self, percent):
        if not self.available:
            return
        value = max(1, min(self.max_value, round(percent / 100 * self.max_value)))
        now = GLib.get_monotonic_time()
        if now - self._last_write < 20000:
            return
        self._last_write = now
        if self._session is not None:
            try:
                self._session.SetBrightness(
                    "backlight", self.device, dbus.UInt32(value)
                )
                return
            except Exception:  # noqa: BLE001
                self._session = None
        try:
            with open(
                os.path.join("/sys/class/backlight", self.device, "brightness"),
                "w",
            ) as handle:
                handle.write(str(value))
        except Exception:  # noqa: BLE001
            pass


@dataclass
class MediaState:
    available: bool = False
    playing: bool = False
    status: str = ""
    title: str = ""
    artist: str = ""
    art_url: str = ""
    length_us: int = 0
    position_us: int = 0
    track_id: str = ""
    player_name: str = ""
    player_label: str = ""
    can_seek: bool = True
    can_go_next: bool = True
    can_go_previous: bool = True


PLAYER_LABELS = {
    "spotify": "Spotify",
    "brave": "Brave",
    "firefox": "Firefox",
    "chromium": "Chromium",
    "chrome": "Chrome",
    "vlc": "VLC",
    "mpv": "mpv",
    "rhythmbox": "Rhythmbox",
    "elisa": "Elisa",
    "audacious": "Audacious",
    "amberol": "Amberol",
    "celluloid": "Celluloid",
}


def _player_label(bus_name: str) -> str:
    name = bus_name[len(MPRIS_PREFIX):] if bus_name.startswith(MPRIS_PREFIX) else bus_name
    name = name.split(".instance")[0]
    return PLAYER_LABELS.get(name.lower(), name.replace("_", " ").title())


def _text(value) -> str:
    try:
        return str(value)
    except Exception:  # noqa: BLE001
        return ""


def _artists(value) -> str:
    try:
        return ", ".join(_text(item) for item in value)
    except Exception:  # noqa: BLE001
        return _text(value)


class MediaService:
    def __init__(self, on_change: Callable):
        self._bus = None
        self._on_change = on_change
        self._state = MediaState()
        self._subscribed = set()
        self._refresh_pending = False
        self._selected = None
        self._art_cache = {}
        self._art_lock = threading.Lock()
        try:
            self._bus = dbus.SessionBus()
            self._install_global_signals()
        except Exception:  # noqa: BLE001
            self._bus = None

    @property
    def state(self):
        return self._state

    @property
    def player_count(self):
        return len(self._player_names())

    def _player_names(self):
        names = []
        try:
            for name in self._bus.list_names():
                name = str(name)
                if name.startswith(MPRIS_PREFIX) and "playerctld" not in name:
                    names.append(name)
        except Exception:  # noqa: BLE001
            pass
        return names

    def _install_global_signals(self):
        try:
            self._bus.add_signal_receiver(
                self._name_owner_changed,
                signal_name="NameOwnerChanged",
                dbus_interface="org.freedesktop.DBus",
                bus_name="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
            )
        except Exception:  # noqa: BLE001
            pass

    def _name_owner_changed(self, name, old_owner, new_owner):
        name = str(name)
        if name.startswith(MPRIS_PREFIX):
            self._schedule_refresh()

    def _subscribe_player(self, name):
        if name in self._subscribed:
            return
        try:
            self._bus.add_signal_receiver(
                self._properties_changed,
                signal_name="PropertiesChanged",
                dbus_interface=PROPS_IFACE,
                path=MPRIS_PATH,
                bus_name=name,
            )
            self._subscribed.add(name)
        except Exception:  # noqa: BLE001
            pass

    def _properties_changed(self, interface, changed, invalidated):
        if str(interface) == MPRIS_PLAYER:
            self._schedule_refresh()

    def _schedule_refresh(self):
        if self._refresh_pending:
            return
        self._refresh_pending = True

        def run():
            self._refresh_pending = False
            self.refresh()
            self._on_change()
            return False

        GLib.timeout_add(120, run)

    def _get_props(self, name):
        obj = self._bus.get_object(name, MPRIS_PATH)
        props = dbus.Interface(obj, PROPS_IFACE)
        return props, dbus.Interface(obj, MPRIS_PLAYER)

    def _status_of(self, name):
        try:
            props, _ = self._get_props(name)
            return _text(props.Get(MPRIS_PLAYER, "PlaybackStatus"))
        except Exception:  # noqa: BLE001
            return ""

    def cycle_player(self):
        names = self._player_names()
        if len(names) <= 1:
            return
        names.sort()
        if self._selected in names:
            index = (names.index(self._selected) + 1) % len(names)
            self._selected = names[index]
        else:
            self._selected = names[0]
        self.refresh()
        self._on_change()

    def select(self, name):
        if name in self._player_names():
            self._selected = name
            self.refresh()
            self._on_change()

    def refresh(self):
        if self._bus is None:
            self._state = MediaState()
            return self._state
        names = self._player_names()
        if not names:
            self._state = MediaState()
            return self._state
        for name in names:
            self._subscribe_player(name)
        statuses = {name: self._status_of(name) for name in names}
        playing = [name for name, status in statuses.items() if status == "Playing"]
        if self._selected in names and self._selected not in playing and playing:
            self._selected = playing[0]
        if self._selected not in names:
            self._selected = playing[0] if playing else names[0]
        name = self._selected
        try:
            props, player = self._get_props(name)
            all_props = props.GetAll(MPRIS_PLAYER)
            meta = all_props.get("Metadata") or {}
            meta = dict(meta)
            length = int(meta.get("mpris:length", 0) or 0)
            track_id = _text(meta.get("mpris:trackid", ""))
            position = 0
            try:
                position = int(props.Get(MPRIS_PLAYER, "Position") or 0)
            except Exception:  # noqa: BLE001
                position = 0
            self._state = MediaState(
                available=True,
                playing=_text(all_props.get("PlaybackStatus")) == "Playing",
                status=_text(all_props.get("PlaybackStatus")),
                title=_text(meta.get("xesam:title", "")),
                artist=_artists(meta.get("xesam:artist", "")),
                art_url=_text(meta.get("mpris:artUrl", "")),
                length_us=length,
                position_us=max(0, position),
                track_id=track_id,
                player_name=name,
                player_label=_player_label(name),
                can_seek=bool(all_props.get("CanSeek", True)),
                can_go_next=bool(all_props.get("CanGoNext", True)),
                can_go_previous=bool(all_props.get("CanGoPrevious", True)),
            )
        except Exception:  # noqa: BLE001
            self._state = MediaState(
                available=False,
                player_name=name,
                player_label=_player_label(name),
            )
        return self._state

    def get_position(self):
        if not self._state.available or not self._state.player_name:
            return None
        try:
            props, _ = self._get_props(self._state.player_name)
            return int(props.Get(MPRIS_PLAYER, "Position") or 0)
        except Exception:  # noqa: BLE001
            return None

    def _call(self, method, *args):
        if not self._state.available or not self._state.player_name:
            return
        try:
            _, player = self._get_props(self._state.player_name)
            getattr(player, method)(*args)
            self._schedule_refresh()
        except Exception:  # noqa: BLE001
            pass

    def play_pause(self):
        self._call("PlayPause")

    def next(self):
        self._call("Next")

    def previous(self):
        self._call("Previous")

    def seek(self, position_us):
        if not self._state.available:
            return
        try:
            _, player = self._get_props(self._state.player_name)
            player.SetPosition(
                dbus.ObjectPath(self._state.track_id), dbus.Int64(int(position_us))
            )
            self._schedule_refresh()
        except Exception:  # noqa: BLE001
            pass

    def artwork_async(self, url, callback):
        if not url:
            callback(None)
            return
        with self._art_lock:
            cached = self._art_cache.get(url)
        if cached is not None:
            callback(cached)
            return

        def load():
            path = None
            data = None
            try:
                if url.startswith("file://"):
                    from urllib.parse import unquote, urlparse

                    path = unquote(urlparse(url).path)
                elif url.startswith("http://") or url.startswith("https://"):
                    os.makedirs(ART_CACHE_DIR, exist_ok=True)
                    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
                    path = os.path.join(ART_CACHE_DIR, digest)
                    if not os.path.exists(path):
                        request = urllib.request.Request(
                            url, headers={"User-Agent": "android-panel/1.0"}
                        )
                        with urllib.request.urlopen(request, timeout=6) as response:
                            data = response.read(4 * 1024 * 1024)
                        with open(path, "wb") as handle:
                            handle.write(data)
                elif url.startswith("/"):
                    path = url
                if path is None:
                    return None
                loader = GdkPixbuf.PixbufLoader()
                with open(path, "rb") as handle:
                    loader.write(handle.read())
                loader.close()
                pixbuf = loader.get_pixbuf()
                if pixbuf is None:
                    return None
                pixbuf = pixbuf.scale_simple(
                    96, 96, GdkPixbuf.InterpType.BILINEAR
                )
                with self._art_lock:
                    if len(self._art_cache) > 40:
                        self._art_cache.clear()
                    self._art_cache[url] = pixbuf
                return pixbuf
            except Exception:  # noqa: BLE001
                return None

        run_async(load, callback)
