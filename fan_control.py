#!/usr/bin/env python3
"""NBFC Fan Control — Simple GTK3 app to toggle laptop fans via nbfc."""

import os
import subprocess
import threading
from dataclasses import dataclass
from typing import List, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

APP_ID = "nbfc-fan-control"
APP_TITLE = "NBFC Fan Control"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(BASE_DIR, "nbfc-fan-control.svg")
REFRESH_INTERVAL_MS = 2000

CSS = b"""
window {
    background-color: #0f172a;
    color: #e2e8f0;
}
headerbar {
    background-color: #1e293b;
    color: #f8fafc;
    border-bottom: 1px solid #334155;
}
.fan-card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 14px;
}
.fan-title {
    font-size: 15px;
    font-weight: bold;
    color: #f8fafc;
}
.temp-cool {
    color: #38bdf8;
    font-weight: bold;
    font-size: 14px;
}
.temp-warm {
    color: #fbbf24;
    font-weight: bold;
    font-size: 14px;
}
.temp-hot {
    color: #f87171;
    font-weight: bold;
    font-size: 14px;
}
.badge-auto {
    background-color: #065f46;
    color: #6ee7b7;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: bold;
}
.badge-manual {
    background-color: #1e40af;
    color: #93c5fd;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: bold;
}
.muted-label {
    color: #94a3b8;
    font-size: 12px;
}
progressbar trough {
    min-height: 10px;
    border-radius: 5px;
    background-color: #0f172a;
}
progressbar progress {
    min-height: 10px;
    border-radius: 5px;
    background-image: linear-gradient(to right, #06b6d4, #3b82f6);
}
.btn-max {
    background-image: linear-gradient(to right, #0284c7, #2563eb);
    color: #ffffff;
    font-weight: bold;
    font-size: 14px;
    border-radius: 10px;
    padding: 12px 16px;
    border: none;
}
.btn-max:hover {
    background-image: linear-gradient(to right, #0ea5e9, #3b82f6);
}
.btn-auto {
    background-image: linear-gradient(to right, #059669, #10b981);
    color: #ffffff;
    font-weight: bold;
    font-size: 14px;
    border-radius: 10px;
    padding: 12px 16px;
    border: none;
}
.btn-auto:hover {
    background-image: linear-gradient(to right, #10b981, #34d399);
}
.btn-secondary {
    background-color: #334155;
    color: #f1f5f9;
    font-weight: bold;
    border-radius: 8px;
    padding: 8px 14px;
    border: 1px solid #475569;
}
.btn-secondary:hover {
    background-color: #475569;
}
.status-bar {
    color: #94a3b8;
    font-size: 12px;
}
"""


@dataclass
class FanStatus:
    index: int
    name: str
    temperature: float
    critical_temp: float
    auto_control: bool
    current_speed: float
    target_speed: float


@dataclass
class NbfcStatus:
    config_name: str
    fans: List[FanStatus]
    error: Optional[str] = None


def parse_nbfc_status(raw: str) -> NbfcStatus:
    """Parse `nbfc status` text output into structured data."""
    config_name = "Desconhecido"
    fans: List[FanStatus] = []
    current: dict = {}

    def flush_fan() -> None:
        if not current:
            return
        fans.append(
            FanStatus(
                index=len(fans),
                name=current.get("Fan Display Name", f"Fan {len(fans)}"),
                temperature=float(current.get("Temperature", 0.0)),
                critical_temp=float(current.get("Critical Temperature", 95.0)),
                auto_control=current.get("Auto Control Enabled", "false").lower() == "true",
                current_speed=float(current.get("Current Fan Speed", 0.0)),
                target_speed=float(current.get("Target Fan Speed", 0.0)),
            )
        )
        current.clear()

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            if "Fan Display Name" in current:
                flush_fan()
            continue
        if ":" not in stripped:
            continue
        key, val = [part.strip() for part in stripped.split(":", 1)]
        if key == "Selected Config Name":
            config_name = val
        elif key == "Fan Display Name":
            if current:
                flush_fan()
            current[key] = val
        elif current or key in {
            "Temperature",
            "Critical Temperature",
            "Auto Control Enabled",
            "Critical Mode Enabled",
            "Current Fan Speed",
            "Target Fan Speed",
            "Fan Speed Steps",
        }:
            current[key] = val

    if "Fan Display Name" in current:
        flush_fan()

    return NbfcStatus(config_name=config_name, fans=fans)


def fetch_nbfc_status() -> NbfcStatus:
    """Execute `nbfc status` and return parsed status."""
    try:
        proc = subprocess.run(
            ["nbfc", "status"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode != 0:
            msg = proc.stderr.strip() or proc.stdout.strip() or f"Erro (código {proc.returncode})"
            return NbfcStatus(config_name="Erro", fans=[], error=msg)
        return parse_nbfc_status(proc.stdout)
    except FileNotFoundError:
        return NbfcStatus(config_name="Erro", fans=[], error="Comando 'nbfc' não encontrado.")
    except Exception as exc:  # noqa: BLE001
        return NbfcStatus(config_name="Erro", fans=[], error=str(exc))


class FanCard(Gtk.Box):
    """UI card displaying a single fan's temperature, mode, and speed."""

    def __init__(self, fan: FanStatus) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.get_style_context().add_class("fan-card")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.name_label = Gtk.Label(xalign=0)
        self.name_label.get_style_context().add_class("fan-title")

        self.badge_label = Gtk.Label()
        self.temp_label = Gtk.Label(xalign=1)

        top_row.pack_start(self.name_label, True, True, 0)
        top_row.pack_start(self.badge_label, False, False, 0)
        top_row.pack_start(self.temp_label, False, False, 4)

        self.progress = Gtk.ProgressBar()
        self.speed_label = Gtk.Label(xalign=0)
        self.speed_label.get_style_context().add_class("muted-label")

        self.pack_start(top_row, False, False, 0)
        self.pack_start(self.progress, False, False, 0)
        self.pack_start(self.speed_label, False, False, 0)

        self.update(fan)

    def update(self, fan: FanStatus) -> None:
        self.name_label.set_text(f"Fan {fan.index}: {fan.name}")

        badge_ctx = self.badge_label.get_style_context()
        badge_ctx.remove_class("badge-auto")
        badge_ctx.remove_class("badge-manual")
        if fan.auto_control:
            self.badge_label.set_text("AUTO")
            badge_ctx.add_class("badge-auto")
        else:
            self.badge_label.set_text("MANUAL")
            badge_ctx.add_class("badge-manual")

        temp_ctx = self.temp_label.get_style_context()
        temp_ctx.remove_class("temp-cool")
        temp_ctx.remove_class("temp-warm")
        temp_ctx.remove_class("temp-hot")
        if fan.temperature >= 75:
            temp_ctx.add_class("temp-hot")
        elif fan.temperature >= 60:
            temp_ctx.add_class("temp-warm")
        else:
            temp_ctx.add_class("temp-cool")
        self.temp_label.set_text(f"{fan.temperature:.1f} °C")

        fraction = max(0.0, min(1.0, fan.current_speed / 100.0))
        self.progress.set_fraction(fraction)
        self.speed_label.set_text(
            f"Velocidade atual: {fan.current_speed:.0f}%  •  Alvo: {fan.target_speed:.0f}%"
        )


class FanControlWindow(Gtk.Window):
    """Main application window for NBFC Fan Control."""

    def __init__(self) -> None:
        super().__init__(title=APP_TITLE)
        self.set_default_size(440, 420)
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_wmclass(APP_ID, APP_TITLE)

        if os.path.exists(ICON_PATH):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(ICON_PATH, 128, 128, True)
                self.set_icon(pixbuf)
            except Exception:  # noqa: BLE001
                pass

        self._apply_css()

        self.header = Gtk.HeaderBar()
        self.header.set_show_close_button(True)
        self.header.set_title(APP_TITLE)
        self.header.set_subtitle("Carregando perfil...")

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh_btn.set_tooltip_text("Atualizar status")
        refresh_btn.connect("clicked", lambda *_: self.refresh_async())
        self.header.pack_end(refresh_btn)
        self.set_titlebar(self.header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(16)
        root.set_margin_bottom(14)
        root.set_margin_start(16)
        root.set_margin_end(16)
        self.add(root)

        self.fans_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.pack_start(self.fans_box, False, False, 0)
        self.fan_cards: List[FanCard] = []

        # Main action buttons
        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        actions_box.set_homogeneous(True)

        self.btn_max = Gtk.Button(label="Ativar Ventoinhas (100%)")
        self.btn_max.get_style_context().add_class("btn-max")
        self.btn_max.connect("clicked", self.on_max_clicked)

        self.btn_auto = Gtk.Button(label="Modo Automático")
        self.btn_auto.get_style_context().add_class("btn-auto")
        self.btn_auto.connect("clicked", self.on_auto_clicked)

        actions_box.pack_start(self.btn_max, True, True, 0)
        actions_box.pack_start(self.btn_auto, True, True, 0)
        root.pack_start(actions_box, False, False, 0)

        # Custom speed slider section
        custom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        custom_box.get_style_context().add_class("fan-card")

        custom_title = Gtk.Label(label="Velocidade personalizada", xalign=0)
        custom_title.get_style_context().add_class("muted-label")
        custom_box.pack_start(custom_title, False, False, 0)

        slider_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.speed_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        self.speed_scale.set_value(100)
        self.speed_scale.set_digits(0)
        self.speed_scale.set_value_pos(Gtk.PositionType.RIGHT)

        self.btn_custom = Gtk.Button(label="Aplicar")
        self.btn_custom.get_style_context().add_class("btn-secondary")
        self.btn_custom.connect("clicked", self.on_custom_clicked)

        slider_row.pack_start(self.speed_scale, True, True, 0)
        slider_row.pack_start(self.btn_custom, False, False, 0)
        custom_box.pack_start(slider_row, False, False, 0)
        root.pack_start(custom_box, False, False, 0)

        self.status_label = Gtk.Label(label="Pronto", xalign=0)
        self.status_label.get_style_context().add_class("status-bar")
        self.status_label.set_line_wrap(True)
        root.pack_end(self.status_label, False, False, 0)

        self._busy = False
        self._fan_indices: List[int] = [0, 1]

        self.refresh_async()
        GLib.timeout_add(REFRESH_INTERVAL_MS, self._on_timer)

    def _apply_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

    def _set_buttons_sensitive(self, enabled: bool) -> None:
        self._busy = not enabled
        self.btn_max.set_sensitive(enabled)
        self.btn_auto.set_sensitive(enabled)
        self.btn_custom.set_sensitive(enabled)

    def _on_timer(self) -> bool:
        if not self._busy:
            self.refresh_async()
        return True

    def refresh_async(self) -> None:
        threading.Thread(target=self._refresh_worker, daemon=True).start()

    def _refresh_worker(self) -> None:
        status = fetch_nbfc_status()
        GLib.idle_add(self._apply_status, status)

    def _apply_status(self, status: NbfcStatus) -> bool:
        if status.error:
            self.header.set_subtitle("Serviço NBFC indisponível")
            self.status_label.set_text(f"Aviso: {status.error}")
            return False

        self.header.set_subtitle(status.config_name)
        if status.fans:
            self._fan_indices = [fan.index for fan in status.fans]

        if len(self.fan_cards) != len(status.fans):
            for child in self.fans_box.get_children():
                self.fans_box.remove(child)
            self.fan_cards = []
            for fan in status.fans:
                card = FanCard(fan)
                self.fan_cards.append(card)
                self.fans_box.pack_start(card, False, False, 0)
            self.fans_box.show_all()
        else:
            for card, fan in zip(self.fan_cards, status.fans):
                card.update(fan)

        return False

    def _run_privileged_command(self, shell_cmd: str, success_msg: str) -> None:
        self._set_buttons_sensitive(False)
        self.status_label.set_text("Aguardando autenticação / aplicando...")

        def worker() -> None:
            try:
                proc = subprocess.run(
                    ["pkexec", "sh", "-c", shell_cmd],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if proc.returncode == 0:
                    GLib.idle_add(self._on_command_done, True, success_msg)
                elif proc.returncode in (126, 127):
                    GLib.idle_add(self._on_command_done, False, "Autenticação cancelada.")
                else:
                    err = proc.stderr.strip() or proc.stdout.strip() or f"Erro ({proc.returncode})"
                    GLib.idle_add(self._on_command_done, False, err)
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._on_command_done, False, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_command_done(self, ok: bool, message: str) -> bool:
        self._set_buttons_sensitive(True)
        self.status_label.set_text(message if ok else f"Erro: {message}")
        self.refresh_async()
        return False

    def _build_set_speed_cmd(self, speed: int) -> str:
        indices = self._fan_indices or [0, 1]
        return " && ".join(f"nbfc set -f {idx} -s {speed}" for idx in indices)

    def on_max_clicked(self, _btn: Gtk.Button) -> None:
        self.speed_scale.set_value(100)
        cmd = self._build_set_speed_cmd(100)
        self._run_privileged_command(cmd, "Ventoinhas ativadas em 100%!")

    def on_auto_clicked(self, _btn: Gtk.Button) -> None:
        self._run_privileged_command("nbfc set -a", "Modo automático ativado!")

    def on_custom_clicked(self, _btn: Gtk.Button) -> None:
        speed = int(round(self.speed_scale.get_value()))
        cmd = self._build_set_speed_cmd(speed)
        self._run_privileged_command(cmd, f"Velocidade definida para {speed}%!")


def main() -> None:
    win = FanControlWindow()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
