"""Device-specific SpaceMouse 3-Axis 3D Controller editor inside OmniPad Next."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from direct_capture import ChordCapture
from ninekey_view import ACTIONS, format_qmk_code, short_qmk_label
from spacemouse import (
    APP_PROFILE_PRESETS,
    AXIS_COUNT,
    AXIS_MODES,
    AXIS_NAMES,
    BUTTON_COUNT,
    BUTTON_NAMES,
    LAYERS,
    LED_COUNT,
    NAV_MODES,
    OLED_PAGES,
    PROFILE_NAMES,
    PinTelemetry,
    RGB_EFFECTS,
    SpaceMouseClient,
    SpaceMouseError,
    SpaceMouseSnapshot,
    default_snapshot,
    export_config_json,
    hex_to_qmk_hs,
    import_config_json,
    qmk_hs_to_hex,
    qmk_hsv_to_rgb,
)

SPACEMOUSE = "SpaceMouse"

BG = "#111923"
PANEL = "#1A2734"
CARD = "#223344"
TEXT = "#F3F6F8"
MUTED = "#A3B5C4"
ACCENT = "#67B5A9"
WARN = "#FFD782"

SPACEMOUSE_SYSTEM_CODES = {
    "SpaceMouse: Nächstes Profil (SM_PROF_NEXT)": 0x7E00,
    "SpaceMouse: Nav-Modus wechseln (SM_NAV_NEXT)": 0x7E01,
    "SpaceMouse: OLED-Seite wechseln (SM_OLED_NEXT)": 0x7E02,
    "SpaceMouse: Mitte kalibrieren (SM_CAL_CENTER)": 0x7E03,
    "SpaceMouse: Auf RP2040 speichern (SM_SAVE_CFG)": 0x7E04,
}

SPACEMOUSE_SHORT_LABELS = {
    0x7E00: "PROF+",
    0x7E01: "NAV+",
    0x7E02: "OLED+",
    0x7E03: "CAL 0",
    0x7E04: "SAVE",
}

ALL_SM_ACTIONS: dict[str, int] = {**SPACEMOUSE_SYSTEM_CODES, **ACTIONS}


def sm_short_label(code: int) -> str:
    if code in SPACEMOUSE_SHORT_LABELS:
        return SPACEMOUSE_SHORT_LABELS[code]
    return short_qmk_label(code)


def sm_format_code(code: int) -> str:
    for label, val in SPACEMOUSE_SYSTEM_CODES.items():
        if val == code:
            return label
    return format_qmk_code(code)


class SpaceMouseView:
    def __init__(self, app):
        self.app = app
        self.snapshot: SpaceMouseSnapshot = default_snapshot()
        self.connected = False
        self.layer = 0
        self.selected_kind = "button"
        self.selected_index = 0
        self.live_active = False
        self.live_after = None
        self.last_live = None
        self.enc_total = 0
        self.cal_minmax_active = False
        self.cal_min = [1023, 1023, 1023]
        self.cal_max = [0, 0, 0]
        self.live_preview_rgb = False
        self.status_var = tk.StringVar(value="Bereit (Offline-Entwurf · USB nicht verbunden)")
        self.live_text_var = tk.StringVar(value="X: 0%  Y: 0%  Z: 0%  |  Taster: -----  |  Encoder: 0")
        self.pin_signal_var = tk.StringVar(value="Aktives Pin-Signal: – (Live-Tester starten)")
        self._tester_canvas: tk.Canvas | None = None
        self._pin_canvas: tk.Canvas | None = None
        self._pin_baseline_adc: dict[int, int] | None = None
        self._pin_baseline_gpio: dict[int, bool] | None = None
        self._oled_canvas: tk.Canvas | None = None
        self._led_canvas: tk.Canvas | None = None

    def choose(self, parent) -> None:
        bar = tk.Frame(parent, bg=CARD, padx=12, pady=8)
        bar.pack(fill="x", pady=(0, 12))
        self.app.text(bar, "Gerät:", color=MUTED, bold=True).pack(side="left", padx=(0, 8))
        for label, kind in (("OmniPad", "OmniPad"), ("9-Key Macro Master", "9-Key Macro Master"), ("SpaceMouse", SPACEMOUSE)):
            active = self.app.device_kind == kind
            tk.Button(
                bar,
                text=label,
                bd=0,
                padx=12,
                pady=5,
                bg=ACCENT if active else PANEL,
                fg=BG if active else TEXT,
                font=("Segoe UI", 10, "bold" if active else "normal"),
                command=lambda k=kind: self.app.switch_device(k, manual=True),
            ).pack(side="left", padx=4)
        auto_var = tk.BooleanVar(value=getattr(self.app, "auto_device", True))

        def _toggle_auto():
            self.app.auto_device = auto_var.get()

        ttk.Checkbutton(bar, text="Auto-Erkennung", variable=auto_var, command=_toggle_auto).pack(side="right")

    def stop_live(self) -> None:
        self.live_active = False
        if self.live_after is not None:
            try:
                self.app.root.after_cancel(self.live_after)
            except Exception:
                pass
            self.live_after = None

    def load(self) -> None:
        try:
            client = SpaceMouseClient.connect()
            try:
                self.snapshot = client.read_snapshot()
                self.connected = True
                self.layer = self.snapshot.state.active_profile % LAYERS
                self.status_var.set(
                    f"SpaceMouse verbunden · Proto v{self.snapshot.identity.protocol_version} · "
                    f"OLED {'OK' if self.snapshot.identity.oled_ready else 'nicht erkannt'}"
                )
            finally:
                client.close()
        except Exception as exc:
            self.connected = False
            self.status_var.set(f"Offline-Modus ({exc})")

    def _with_client(self, work, success_msg: str):
        try:
            client = SpaceMouseClient.connect()
            try:
                res = work(client)
            finally:
                client.close()
            self.connected = True
            self.status_var.set(success_msg)
            return res
        except Exception as exc:
            self.connected = False
            self.status_var.set(f"USB-Fehler: {exc}")
            messagebox.showerror("SpaceMouse USB", str(exc), parent=self.app.root)
            return None

    def device_page(self, parent) -> None:
        self.choose(parent)
        scroll = tk.Frame(parent, bg=BG)
        scroll.pack(fill="both", expand=True)

        top = self.app.card(scroll)
        top.pack(fill="x", pady=(0, 10))
        self.app.text(top, "SpaceMouse · 3-Achsen 3D-Navigationscontroller", size=16, bold=True).pack(anchor="w")
        tk.Label(top, textvariable=self.status_var, bg=PANEL, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(4, 10)
        )
        btns = tk.Frame(top, bg=PANEL)
        btns.pack(fill="x")
        ttk.Button(btns, text="Neu verbinden & lesen", command=self._refresh_from_device).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Mittelstellung kalibrieren", command=self._calibrate_center).pack(side="left", padx=6)
        ttk.Button(btns, text="Auf RP2040 speichern", command=self._save_all_to_device).pack(side="left", padx=6)
        ttk.Button(btns, text="Konfig Export", command=self._export_json).pack(side="left", padx=6)
        ttk.Button(btns, text="Konfig Import", command=self._import_json).pack(side="left", padx=6)
        ttk.Button(btns, text="Werkseinstellungen", command=self._reset_defaults).pack(side="right")

        cols = tk.Frame(scroll, bg=BG)
        cols.pack(fill="both", expand=True)

        left = self.app.card(cols)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.app.text(left, "Live-Tester & Grafische Achsenkalibrierung", size=13, bold=True).pack(anchor="w")
        self._tester_canvas = tk.Canvas(left, width=360, height=250, bg="#0D141C", highlightthickness=1, highlightbackground=CARD)
        self._tester_canvas.pack(pady=8)
        tk.Label(left, textvariable=self.live_text_var, bg=PANEL, fg=TEXT, font=("Consolas", 10)).pack(anchor="w", pady=(0, 8))

        tbar = tk.Frame(left, bg=PANEL)
        tbar.pack(fill="x")
        ttk.Button(tbar, text="Live-Tester Start / Stop", command=self._toggle_live).pack(side="left", padx=(0, 6))
        ttk.Button(tbar, text="Min/Max-Kalibrierung Start/Stop", command=self._toggle_minmax_cal).pack(side="left")
        self._draw_tester(0, 0, 0, 0)

        self.app.text(left, "Pin-Signal-Monitor (Live)", size=11, bold=True).pack(anchor="w", pady=(12, 2))
        tk.Label(left, textvariable=self.pin_signal_var, bg=PANEL, fg=WARN, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        self._pin_canvas = tk.Canvas(left, width=360, height=195, bg="#0D141C", highlightthickness=1, highlightbackground=CARD)
        self._pin_canvas.pack(fill="x", pady=(0, 4))
        self._draw_pins(None)

        right = self.app.card(cols)
        right.pack(side="left", fill="both", expand=True)
        self.app.text(right, "Anwendungsprofile (Presets)", size=13, bold=True).pack(anchor="w", pady=(0, 6))
        self.app.text(
            right,
            "Wähle ein Profil für Blockbench, Blender oder CircuitCurios Studio. "
            "Belegungen können anschließend auf den RP2040 übertragen und ohne PC genutzt werden.",
            color=MUTED,
            wrap=360,
        ).pack(anchor="w", pady=(0, 8))

        for name in APP_PROFILE_PRESETS:
            row = tk.Frame(right, bg=CARD, padx=10, pady=7)
            row.pack(fill="x", pady=3)
            self.app.text(row, name, bold=True).pack(side="left")
            ttk.Button(row, text="Laden", command=lambda n=name: self._apply_preset(n)).pack(side="right")

        hw = self.app.card(right)
        hw.pack(fill="x", pady=(10, 0))
        self.app.text(hw, "Pinbelegung (RP2040 Zero)", color=ACCENT, bold=True).pack(anchor="w")
        self.app.text(
            hw,
            "OLED SSD1306 (128×64): GP0 SDA / GP1 SCL\n"
            "Taster 1–3: GP2, GP3, GP4  |  Enc-Taster: GP12  |  Joy-Taster: GP15\n"
            "Encoder: GP10/GP11  |  3× NeoPixel: GP13  |  Achsen X/Y/Z: GP26/27/28",
            color=MUTED,
            size=9,
            wrap=360,
        ).pack(anchor="w", pady=(4, 0))

    def _refresh_from_device(self) -> None:
        self.load()
        self.app.build_page()

    def _calibrate_center(self) -> None:
        def _work(c: SpaceMouseClient):
            centers = c.calibrate_center(0x07)
            for i, val in enumerate(centers):
                self.snapshot.axes[i].center_raw = val
            return centers

        res = self._with_client(_work, "Mittelstellung kalibriert (noch nicht im EEPROM gespeichert).")
        if res is not None:
            messagebox.showinfo("Kalibrierung", f"Neue Mittelwerte (ADC): X={res[0]}, Y={res[1]}, Z={res[2]}", parent=self.app.root)

    def _save_all_to_device(self) -> None:
        def _work(c: SpaceMouseClient):
            c.set_state(self.snapshot.state)
            for idx, ax in enumerate(self.snapshot.axes):
                c.set_axis(idx, ax)
            if not getattr(c, "is_omnispace", False):
                for l_idx in range(LAYERS):
                    for b_idx in range(BUTTON_COUNT):
                        want = self.snapshot.keys[l_idx][b_idx]
                        c.write_key(l_idx, b_idx, want)
                        if l_idx == self.layer and c.read_key(l_idx, b_idx) != want:
                            raise SpaceMouseError(f"Taste {b_idx + 1} auf Layer {l_idx} nicht bestätigt.")
                    c.write_encoder(l_idx, False, self.snapshot.encoders[l_idx][0])
                    c.write_encoder(l_idx, True, self.snapshot.encoders[l_idx][1])
            c.save_eeprom()

        if self._with_client(_work, "Alle Einstellungen & Belegungen dauerhaft auf RP2040 gespeichert & bestätigt.") is not None:
            messagebox.showinfo("SpaceMouse", "Belegungen & Einstellungen auf RP2040 gespeichert und bestätigt.", parent=self.app.root)

    def _reset_defaults(self) -> None:
        if not messagebox.askyesno("Werkseinstellungen", "SpaceMouse auf Werkseinstellungen zurücksetzen?", parent=self.app.root):
            return
        self.snapshot = default_snapshot()
        if self.connected:
            self._with_client(lambda c: c.reset_defaults(save=True), "Werkseinstellungen wiederhergestellt.")
        self.app.build_page()

    def _export_json(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.app.root,
            title="SpaceMouse-Konfiguration exportieren",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            initialfile="spacemouse_config.json",
        )
        if not path:
            return
        export_config_json(self.snapshot, path)
        self.status_var.set(f"Konfiguration exportiert: {path}")

    def _import_json(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.app.root,
            title="SpaceMouse-Konfiguration importieren",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            self.snapshot = import_config_json(path)
            self.status_var.set(f"Konfiguration importiert: {path}")
            self.app.build_page()
        except Exception as exc:
            messagebox.showerror("Import fehlgeschlagen", str(exc), parent=self.app.root)

    def _apply_preset(self, name: str) -> None:
        p = APP_PROFILE_PRESETS[name]
        layer = p["layer"]
        self.layer = layer
        self.snapshot.state.active_profile = layer
        self.snapshot.state.nav_mode = p["nav_mode"]
        self.snapshot.state.rgb_hue = p["rgb_hue"]
        self.snapshot.state.rgb_effect = p["rgb_effect"]
        for i, m in enumerate(p["axes_modes"]):
            self.snapshot.axes[i].mode = m
        self.snapshot.keys[layer] = list(p["keys"])
        self.snapshot.encoders[layer] = list(p["encoder"])
        self.status_var.set(f"Profil '{name}' geladen (Layer {layer}).")
        if self.connected:
            self._with_client(lambda c: c.set_state(self.snapshot.state), f"Profil '{name}' an Gerät gesendet.")
        self.app.build_page()

    def _toggle_live(self) -> None:
        if self.live_active:
            self.stop_live()
            return
        self._pin_baseline_adc = None
        self._pin_baseline_gpio = None
        self.live_active = True
        self._poll_live()

    def _toggle_minmax_cal(self) -> None:
        if not self.cal_minmax_active:
            self.cal_min = [1023, 1023, 1023]
            self.cal_max = [0, 0, 0]
            self.cal_minmax_active = True
            if not self.live_active:
                self.live_active = True
                self._poll_live()
            self.status_var.set("Min/Max-Kalibrierung aktiv: Joystick in alle Richtungen & Drehachse voll ausschlagen!")
        else:
            self.cal_minmax_active = False
            for i in range(AXIS_COUNT):
                ctr = self.snapshot.axes[i].center_raw
                min_req = max(10, min(40, ctr // 3))
                max_req = max(10, min(40, (1023 - ctr) // 3))
                if self.cal_min[i] < ctr - min_req and self.cal_max[i] > ctr + max_req:
                    self.snapshot.axes[i].min_raw = self.cal_min[i]
                    self.snapshot.axes[i].max_raw = self.cal_max[i]
            if self.connected:
                def _apply_cal(c: SpaceMouseClient):
                    for i in range(AXIS_COUNT):
                        c.set_axis(i, self.snapshot.axes[i])
                self._with_client(
                    _apply_cal,
                    f"Min/Max übernommen & gesendet: X({self.snapshot.axes[0].min_raw}..{self.snapshot.axes[0].max_raw}), "
                    f"Y({self.snapshot.axes[1].min_raw}..{self.snapshot.axes[1].max_raw}), "
                    f"Z({self.snapshot.axes[2].min_raw}..{self.snapshot.axes[2].max_raw})"
                )
            else:
                self.status_var.set(
                    f"Min/Max übernommen: X({self.snapshot.axes[0].min_raw}..{self.snapshot.axes[0].max_raw}), "
                    f"Y({self.snapshot.axes[1].min_raw}..{self.snapshot.axes[1].max_raw}), "
                    f"Z({self.snapshot.axes[2].min_raw}..{self.snapshot.axes[2].max_raw})"
                )

    def _poll_live(self) -> None:
        if not self.live_active:
            return
        try:
            client = SpaceMouseClient.connect()
            pins: PinTelemetry | None = None
            try:
                t = client.get_live()
                try:
                    pins = client.get_pins()
                except SpaceMouseError:
                    pins = None
            finally:
                client.close()
            self.last_live = t
            self.enc_total += t.encoder_delta
            if self.cal_minmax_active:
                for i in range(AXIS_COUNT):
                    self.cal_min[i] = min(self.cal_min[i], t.raw[i])
                    self.cal_max[i] = max(self.cal_max[i], t.raw[i])
            btns = "".join(str(i + 1) if (t.button_mask & (1 << i)) else "." for i in range(BUTTON_COUNT))
            self.live_text_var.set(
                f"X:{t.pct[0]:+4d}% ({t.raw[0]:4d})  Y:{t.pct[1]:+4d}% ({t.raw[1]:4d})  "
                f"Z:{t.pct[2]:+4d}% ({t.raw[2]:4d})  |  BTN:{btns}  |  ENC:{self.enc_total}"
            )
            self._draw_tester(t.pct[0], t.pct[1], t.pct[2], t.button_mask)
            self._draw_pins(pins)
        except Exception as exc:
            self.live_active = False
            self.status_var.set(f"Live-Tester gestoppt: {exc}")
            return
        self.live_after = self.app.root.after(80, self._poll_live)

    def _draw_tester(self, x_pct: int, y_pct: int, z_pct: int, btn_mask: int) -> None:
        c = self._tester_canvas
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        cx, cy, r = 110, 120, 82
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#415A6B", width=2)
        c.create_line(cx - r, cy, cx + r, cy, fill="#2A3E4E", dash=(3, 3))
        c.create_line(cx, cy - r, cx, cy + r, fill="#2A3E4E", dash=(3, 3))
        px = cx + (x_pct / 100.0) * (r - 10)
        py = cy + (y_pct / 100.0) * (r - 10)
        c.create_oval(px - 10, py - 10, px + 10, py + 10, fill=ACCENT, outline=TEXT, width=2)
        c.create_text(cx, cy + r + 16, text="X / Y Joystick", fill=MUTED, font=("Segoe UI", 9))

        zx, zy, zr = 275, 95, 52
        c.create_oval(zx - zr, zy - zr, zx + zr, zy + zr, outline="#415A6B", width=2)
        angle = math.radians(-90 + (z_pct / 100.0) * 135)
        c.create_line(zx, zy, zx + math.cos(angle) * (zr - 8), zy + math.sin(angle) * (zr - 8), fill=WARN, width=3)
        c.create_text(zx, zy + zr + 16, text=f"Drehachse Z ({z_pct:+d}%)", fill=MUTED, font=("Segoe UI", 9))

        labels = ("T1", "T2", "T3", "Enc", "Joy")
        for i, lbl in enumerate(labels):
            bx = 215 + i * 28
            by = 195
            on = bool(btn_mask & (1 << i))
            c.create_rectangle(bx, by, bx + 24, by + 24, fill=WARN if on else CARD, outline=ACCENT if on else "#415A6B")
            c.create_text(bx + 12, by + 12, text=lbl, fill=BG if on else TEXT, font=("Segoe UI", 8, "bold"))

    def _draw_pins(self, pins: PinTelemetry | None) -> None:
        c = self._pin_canvas
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        if pins is None:
            self.pin_signal_var.set("Aktives Pin-Signal: – (Live-Tester starten)")
            c.create_text(
                180,
                95,
                text="Pin-Monitor wartet auf OmniSpace-Firmware (CMD 0x0B).\n"
                "Live-Tester starten (ggf. neue Firmware flashen).",
                fill=MUTED,
                font=("Segoe UI", 9),
                justify="center",
            )
            return

        if self._pin_baseline_adc is None:
            self._pin_baseline_adc = dict(pins.adc)
        if self._pin_baseline_gpio is None:
            self._pin_baseline_gpio = dict(pins.gpio)

        axis_roles = {pins.axis_pins[0]: "X", pins.axis_pins[1]: "Y", pins.axis_pins[2]: "Drehung"}
        active_signals: list[str] = []

        for idx, pin in enumerate((26, 27, 28, 29)):
            y = 14 + idx * 26
            val = pins.adc.get(pin, 0)
            delta = val - self._pin_baseline_adc.get(pin, val)
            is_active = abs(delta) >= 20
            role = axis_roles.get(pin, "frei")
            if is_active:
                active_signals.append(f"GP{pin} ({role}, {delta:+d})")
            c.create_text(10, y + 7, anchor="w", text=f"GP{pin} ({role})", fill=WARN if is_active else TEXT, font=("Consolas", 9, "bold" if is_active else "normal"))
            bx1, bx2 = 128, 250
            c.create_rectangle(bx1, y + 1, bx2, y + 13, fill=CARD, outline="#415A6B")
            fill_w = max(0, min(bx2 - bx1, round((val / 1023.0) * (bx2 - bx1))))
            if fill_w > 0:
                c.create_rectangle(bx1, y + 1, bx1 + fill_w, y + 13, fill=WARN if is_active else ACCENT, outline="")
            c.create_text(258, y + 7, anchor="w", text=f"{val:4d} ({delta:+5d})", fill=WARN if is_active else MUTED, font=("Consolas", 8))

        dig_items = [
            (pins.button_pins[0], "Kopf"),
            (pins.button_pins[1], "Key 2"),
            (pins.button_pins[2], "Key 3"),
            (pins.encoder_pins[0], "Enc A"),
            (pins.encoder_pins[1], "Enc B"),
        ]
        for idx, (pin, label) in enumerate(dig_items):
            bx = 10 + idx * 69
            by = 124
            high = pins.gpio.get(pin, True)
            changed = high != self._pin_baseline_gpio.get(pin, high)
            on = (not high) or changed
            if not high:
                active_signals.append(f"GP{pin} ({label})")
            elif changed:
                active_signals.append(f"GP{pin} ({label})")
            c.create_rectangle(bx, by, bx + 63, by + 34, fill=WARN if on else CARD, outline=ACCENT if on else "#415A6B")
            c.create_text(bx + 31, by + 11, text=f"GP{pin} {label}", fill=BG if on else TEXT, font=("Segoe UI", 8, "bold"))
            c.create_text(bx + 31, by + 25, text="LOW" if not high else "HIGH", fill=BG if on else MUTED, font=("Consolas", 8))

        other = [
            f"GP{p}={'H' if pins.gpio.get(p, True) else 'L'}"
            for p in range(26)
            if p not in {d[0] for d in dig_items} and pins.gpio.get(p, True) != self._pin_baseline_gpio.get(p, True)
        ]
        if other:
            active_signals.extend(other)
            c.create_text(10, 174, anchor="w", text="Weitere GPIOs: " + ", ".join(other[:5]), fill=WARN, font=("Consolas", 8))
        else:
            c.create_text(10, 174, anchor="w", text="Encoder CW/CCW: " + f"{pins.cw} / {pins.ccw}", fill=MUTED, font=("Consolas", 8))

        self.pin_signal_var.set("Aktives Pin-Signal: " + (", ".join(active_signals) if active_signals else "keins"))

    def keys_page(self, parent) -> None:
        self.choose(parent)
        top = self.app.card(parent)
        top.pack(fill="x", pady=(0, 10))
        self.app.text(top, "Layer / Profil:", color=MUTED, bold=True).pack(side="left", padx=(0, 8))
        layer_cb = ttk.Combobox(
            top,
            state="readonly",
            width=26,
            values=[f"{i} · {PROFILE_NAMES[i]}" for i in range(LAYERS)],
        )
        layer_cb.current(self.layer)
        layer_cb.pack(side="left")
        layer_cb.bind("<<ComboboxSelected>>", lambda _e: self._select_layer(layer_cb.current()))
        ttk.Button(top, text="Belegung auf RP2040 speichern", command=self._save_all_to_device).pack(side="right")

        body = tk.Frame(parent, bg=BG)
        body.pack(fill="both", expand=True)

        left = self.app.card(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.app.text(left, "Grafische Geräteansicht (Element anklicken)", size=13, bold=True).pack(anchor="w", pady=(0, 6))
        canvas = tk.Canvas(left, width=420, height=380, bg="#0D141C", highlightthickness=1, highlightbackground=CARD)
        canvas.pack(pady=4)
        self._draw_device_diagram(canvas)

        right = self.app.card(body)
        right.pack(side="left", fill="both", expand=True)
        self._build_assignment_editor(right)

    def _select_layer(self, layer: int) -> None:
        self.layer = layer
        self.app.build_page()

    def _select_element(self, kind: str, index: int) -> None:
        self.selected_kind = kind
        self.selected_index = index
        self.app.build_page()

    def _draw_device_diagram(self, c: tk.Canvas) -> None:
        c.create_rectangle(30, 20, 390, 360, fill="#16212C", outline="#3A5060", width=2)
        c.create_rectangle(145, 36, 275, 92, fill="#090F14", outline=ACCENT, width=2)
        c.create_text(210, 54, text="OLED SSD1306 (128×64)", fill=ACCENT, font=("Segoe UI", 8, "bold"))
        c.create_text(210, 74, text=f"{PROFILE_NAMES[self.layer]}", fill=TEXT, font=("Consolas", 9))

        r, g, b = qmk_hsv_to_rgb(self.snapshot.state.rgb_hue, self.snapshot.state.rgb_sat, max(120, self.snapshot.state.rgb_val))
        led_hex = f"#{r:02X}{g:02X}{b:02X}"
        for i in range(LED_COUNT):
            lx = 155 + i * 55
            c.create_oval(lx - 10, 102, lx + 10, 122, fill=led_hex, outline=TEXT)
            c.create_text(lx, 112, text=f"L{i+1}", fill=BG, font=("Segoe UI", 7, "bold"))

        jx, jy = 145, 205
        c.create_oval(jx - 62, jy - 62, jx + 62, jy + 62, fill="#1E2D3B", outline="#4E687A", width=2)
        for ax_idx, (ax_lbl, tx, ty) in enumerate((("X", jx + 76, jy), ("Y", jx, jy - 74), ("Z", jx - 76, jy))):
            sel = self.selected_kind == "axis" and self.selected_index == ax_idx
            tag = f"axis_{ax_idx}"
            c.create_rectangle(tx - 24, ty - 14, tx + 24, ty + 14, fill=ACCENT if sel else CARD, outline=WARN if sel else TEXT, tags=tag)
            c.create_text(tx, ty, text=f"Achse {ax_lbl}", fill=BG if sel else TEXT, font=("Segoe UI", 8, "bold"), tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda _e, idx=ax_idx: self._select_element("axis", idx))

        sel_j = self.selected_kind == "button" and self.selected_index == 4
        c.create_oval(jx - 28, jy - 28, jx + 28, jy + 28, fill=ACCENT if sel_j else "#273A4A", outline=WARN if sel_j else TEXT, width=2, tags="btn_4")
        c.create_text(jx, jy - 6, text="Joy-Btn", fill=BG if sel_j else TEXT, font=("Segoe UI", 8, "bold"), tags="btn_4")
        c.create_text(jx, jy + 10, text=sm_short_label(self.snapshot.keys[self.layer][4]), fill=BG if sel_j else WARN, font=("Segoe UI", 8), tags="btn_4")
        c.tag_bind("btn_4", "<Button-1>", lambda _e: self._select_element("button", 4))

        ex, ey = 315, 195
        c.create_oval(ex - 36, ey - 36, ex + 36, ey + 36, fill="#1E2D3B", outline="#4E687A", width=2)
        for d_idx, (lbl, dx) in enumerate((("CCW", -48), ("CW", 48))):
            sel_e = self.selected_kind == "encoder" and self.selected_index == d_idx
            tag = f"enc_{d_idx}"
            c.create_rectangle(ex + dx - 22, ey - 54, ex + dx + 22, ey - 30, fill=ACCENT if sel_e else CARD, outline=WARN if sel_e else TEXT, tags=tag)
            c.create_text(ex + dx, ey - 42, text=f"{lbl}:{sm_short_label(self.snapshot.encoders[self.layer][d_idx])}", fill=BG if sel_e else TEXT, font=("Segoe UI", 7, "bold"), tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda _e, idx=d_idx: self._select_element("encoder", idx))

        sel_ep = self.selected_kind == "button" and self.selected_index == 3
        c.create_oval(ex - 22, ey - 22, ex + 22, ey + 22, fill=ACCENT if sel_ep else "#273A4A", outline=WARN if sel_ep else TEXT, tags="btn_3")
        c.create_text(ex, ey - 5, text="Enc-Btn", fill=BG if sel_ep else TEXT, font=("Segoe UI", 7, "bold"), tags="btn_3")
        c.create_text(ex, ey + 9, text=sm_short_label(self.snapshot.keys[self.layer][3]), fill=BG if sel_ep else WARN, font=("Segoe UI", 7), tags="btn_3")
        c.tag_bind("btn_3", "<Button-1>", lambda _e: self._select_element("button", 3))

        for i in range(3):
            bx = 90 + i * 105
            by = 305
            sel_b = self.selected_kind == "button" and self.selected_index == i
            tag = f"btn_{i}"
            c.create_rectangle(bx - 40, by - 22, bx + 40, by + 22, fill=ACCENT if sel_b else CARD, outline=WARN if sel_b else TEXT, width=2, tags=tag)
            c.create_text(bx, by - 7, text=f"Taste {i+1}", fill=BG if sel_b else TEXT, font=("Segoe UI", 9, "bold"), tags=tag)
            c.create_text(bx, by + 10, text=sm_short_label(self.snapshot.keys[self.layer][i]), fill=BG if sel_b else WARN, font=("Segoe UI", 8), tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda _e, idx=i: self._select_element("button", idx))

    def _build_assignment_editor(self, parent) -> None:
        if self.selected_kind == "axis":
            self._build_axis_editor(parent, self.selected_index)
            return

        if self.selected_kind == "button":
            title = BUTTON_NAMES[self.selected_index]
            current_code = self.snapshot.keys[self.layer][self.selected_index]
        else:
            title = "Encoder Links (CCW)" if self.selected_index == 0 else "Encoder Rechts (CW)"
            current_code = self.snapshot.encoders[self.layer][self.selected_index]

        self.app.text(parent, title, size=14, bold=True).pack(anchor="w")
        self.app.text(parent, f"Aktuelle Aktion: {sm_format_code(current_code)}", color=ACCENT, bold=True).pack(anchor="w", pady=(4, 12))

        action_labels = list(ALL_SM_ACTIONS.keys())
        cb = ttk.Combobox(parent, state="readonly", width=40, values=action_labels)
        cur_label = sm_format_code(current_code)
        if cur_label in ALL_SM_ACTIONS:
            cb.set(cur_label)
        else:
            cb.current(0)
        cb.pack(anchor="w", pady=(0, 8))

        def _apply_combo():
            code = ALL_SM_ACTIONS.get(cb.get(), 0)
            self._set_selected_code(code)

        cb.bind("<<ComboboxSelected>>", lambda _e: _apply_combo())

        def _capture_chord():
            def _on_code(code: int, _label: str):
                self._set_selected_code(code)

            ChordCapture(self.app.root, _on_code)

        btns = tk.Frame(parent, bg=PANEL)
        btns.pack(fill="x", pady=6)
        ttk.Button(btns, text="Aktion übernehmen", command=_apply_combo).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="Tastendruck direkt aufnehmen", command=_capture_chord).pack(side="left")

    def _set_selected_code(self, code: int) -> None:
        if self.selected_kind == "button":
            self.snapshot.keys[self.layer][self.selected_index] = code
            if self.connected:
                idx = self.selected_index
                layer = self.layer
                def _w(c: SpaceMouseClient):
                    c.write_key(layer, idx, code)
                    if c.read_key(layer, idx) != code:
                        raise SpaceMouseError(f"Taste {idx + 1} wurde vom RP2040 nicht bestätigt.")
                self._with_client(_w, f"Taste {idx + 1} (Layer {layer}) direkt auf SpaceMouse übernommen.")
        elif self.selected_kind == "encoder":
            self.snapshot.encoders[self.layer][self.selected_index] = code
            if self.connected:
                cw = self.selected_index == 1
                layer = self.layer
                def _w(c: SpaceMouseClient):
                    c.write_encoder(layer, cw, code)
                    if c.read_encoder(layer, cw) != code:
                        raise SpaceMouseError("Encoder-Belegung wurde vom RP2040 nicht bestätigt.")
                self._with_client(_w, f"Encoder (Layer {layer}) direkt auf SpaceMouse übernommen.")
        self.app.build_page()

    def _build_axis_editor(self, parent, axis_idx: int) -> None:
        ax = self.snapshot.axes[axis_idx]
        self.app.text(parent, AXIS_NAMES[axis_idx], size=14, bold=True).pack(anchor="w", pady=(0, 8))

        mode_var = tk.StringVar(value=AXIS_MODES[ax.mode])
        dz_var = tk.IntVar(value=ax.deadzone_pct)
        sens_var = tk.IntVar(value=ax.sensitivity_pct)
        acc_var = tk.IntVar(value=ax.accel_pct)
        inv_var = tk.BooleanVar(value=ax.invert)
        thr_var = tk.IntVar(value=ax.digital_threshold_pct)
        min_var = tk.IntVar(value=ax.min_raw)
        ctr_var = tk.IntVar(value=ax.center_raw)
        max_var = tk.IntVar(value=ax.max_raw)

        def _row_scale(lbl: str, var: tk.IntVar, lo: int, hi: int):
            r = tk.Frame(parent, bg=PANEL)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=lbl, width=20, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
            tk.Scale(r, from_=lo, to=hi, orient="horizontal", variable=var, bg=PANEL, fg=TEXT, highlightthickness=0, length=170).pack(side="left")

        rm = tk.Frame(parent, bg=PANEL)
        rm.pack(fill="x", pady=4)
        tk.Label(rm, text="Ausgabemodus:", width=20, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        ttk.Combobox(rm, state="readonly", width=22, values=AXIS_MODES, textvariable=mode_var).pack(side="left")

        _row_scale("Deadzone (%):", dz_var, 0, 40)
        _row_scale("Empfindlichkeit (%):", sens_var, 10, 250)
        _row_scale("Beschleunigung (%):", acc_var, 0, 100)
        _row_scale("Digital-Schwelle (%):", thr_var, 10, 90)

        r_cal = tk.Frame(parent, bg=PANEL)
        r_cal.pack(fill="x", pady=4)
        tk.Label(r_cal, text="ADC Min/Mitte/Max:", width=20, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        for lbl, var in (("Min", min_var), ("Mitte", ctr_var), ("Max", max_var)):
            tk.Label(r_cal, text=lbl, bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(4, 2))
            tk.Spinbox(r_cal, from_=0, to=1023, textvariable=var, width=5, bg=CARD, fg=TEXT, buttonbackground=CARD, relief="flat").pack(side="left", padx=(0, 4))

        ttk.Checkbutton(parent, text="Achse umkehren (Invertieren)", variable=inv_var).pack(anchor="w", pady=4)

        action_labels = list(ALL_SM_ACTIONS.keys())
        r_neg = tk.Frame(parent, bg=PANEL)
        r_neg.pack(fill="x", pady=4)
        tk.Label(r_neg, text="Richtung - :", width=14, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        neg_cb = ttk.Combobox(r_neg, state="readonly", width=30, values=action_labels)
        neg_lbl = sm_format_code(ax.keycode_neg)
        neg_cb.set(neg_lbl if neg_lbl in ALL_SM_ACTIONS else action_labels[0])
        neg_cb.pack(side="left")

        r_pos = tk.Frame(parent, bg=PANEL)
        r_pos.pack(fill="x", pady=4)
        tk.Label(r_pos, text="Richtung + :", width=14, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        pos_cb = ttk.Combobox(r_pos, state="readonly", width=30, values=action_labels)
        pos_lbl = sm_format_code(ax.keycode_pos)
        pos_cb.set(pos_lbl if pos_lbl in ALL_SM_ACTIONS else action_labels[0])
        pos_cb.pack(side="left")

        def _save_axis():
            ax.mode = AXIS_MODES.index(mode_var.get())
            ax.deadzone_pct = dz_var.get()
            ax.sensitivity_pct = sens_var.get()
            ax.accel_pct = acc_var.get()
            ax.invert = inv_var.get()
            ax.digital_threshold_pct = thr_var.get()
            try:
                mn = max(0, min(1023, int(min_var.get())))
                ct = max(0, min(1023, int(ctr_var.get())))
                mx = max(0, min(1023, int(max_var.get())))
                if mn < ct < mx:
                    ax.min_raw, ax.center_raw, ax.max_raw = mn, ct, mx
            except (tk.TclError, ValueError):
                pass
            ax.keycode_neg = ALL_SM_ACTIONS.get(neg_cb.get(), ax.keycode_neg)
            ax.keycode_pos = ALL_SM_ACTIONS.get(pos_cb.get(), ax.keycode_pos)
            if self.connected:
                self._with_client(lambda c: c.set_axis(axis_idx, ax), f"{AXIS_NAMES[axis_idx]} aktualisiert.")
            else:
                self.status_var.set(f"{AXIS_NAMES[axis_idx]} lokal übernommen.")

        ttk.Button(parent, text="Achseneinstellung übernehmen", command=_save_axis).pack(anchor="w", pady=(10, 0))

    def leds_page(self, parent) -> None:
        self.choose(parent)
        card = self.app.card(parent)
        card.pack(fill="both", expand=True)
        self.app.text(card, "3 NeoPixel (WS2812B auf GP13) · RGB Matrix & Live-Vorschau", size=14, bold=True).pack(anchor="w", pady=(0, 8))

        self._led_canvas = tk.Canvas(card, width=420, height=90, bg="#0D141C", highlightthickness=1, highlightbackground=CARD)
        self._led_canvas.pack(anchor="w", pady=(0, 10))

        st = self.snapshot.state
        eff_var = tk.StringVar(value=RGB_EFFECTS[st.rgb_effect])
        val_var = tk.IntVar(value=st.rgb_val)
        spd_var = tk.IntVar(value=st.rgb_speed)
        react_var = tk.BooleanVar(value=st.rgb_reactive)

        def _redraw():
            c = self._led_canvas
            if c is None or not c.winfo_exists():
                return
            c.delete("all")
            r, g, b = qmk_hsv_to_rgb(st.rgb_hue, st.rgb_sat, val_var.get())
            hex_c = f"#{r:02X}{g:02X}{b:02X}" if eff_var.get() != "Off" else "#111111"
            for i in range(LED_COUNT):
                cx = 90 + i * 120
                c.create_oval(cx - 28, 17, cx + 28, 73, fill=hex_c, outline=TEXT, width=2)
                c.create_text(cx, 45, text=f"LED {i+1}", fill=BG if val_var.get() > 110 else TEXT, font=("Segoe UI", 9, "bold"))
            if self.live_preview_rgb and self.connected:
                try:
                    client = SpaceMouseClient.connect()
                    try:
                        client.send_rgb_preview(True, [(r, g, b)] * LED_COUNT)
                    finally:
                        client.close()
                except Exception:
                    pass

        r1 = tk.Frame(card, bg=PANEL)
        r1.pack(fill="x", pady=4)
        tk.Label(r1, text="Effekt:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        ecb = ttk.Combobox(r1, state="readonly", width=22, values=RGB_EFFECTS, textvariable=eff_var)
        ecb.pack(side="left")
        ecb.bind("<<ComboboxSelected>>", lambda _e: _redraw())

        def _pick_color():
            initial = qmk_hs_to_hex(st.rgb_hue, st.rgb_sat)
            chosen = colorchooser.askcolor(color=initial, parent=self.app.root)[1]
            if chosen:
                st.rgb_hue, st.rgb_sat = hex_to_qmk_hs(chosen)
                _redraw()

        def _pick_react_color():
            initial = qmk_hs_to_hex(st.rgb_reactive_hue, 255)
            chosen = colorchooser.askcolor(color=initial, parent=self.app.root)[1]
            if chosen:
                st.rgb_reactive_hue, _ = hex_to_qmk_hs(chosen)

        ttk.Button(r1, text="Grundfarbe wählen", command=_pick_color).pack(side="left", padx=8)
        ttk.Button(r1, text="Reaktiv-Farbe", command=_pick_react_color).pack(side="left")

        r2 = tk.Frame(card, bg=PANEL)
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="Helligkeit:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        tk.Scale(r2, from_=0, to=180, orient="horizontal", variable=val_var, bg=PANEL, fg=TEXT, highlightthickness=0, command=lambda _v: _redraw()).pack(side="left")

        r3 = tk.Frame(card, bg=PANEL)
        r3.pack(fill="x", pady=4)
        tk.Label(r3, text="Geschwindigkeit:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        tk.Scale(r3, from_=0, to=255, orient="horizontal", variable=spd_var, bg=PANEL, fg=TEXT, highlightthickness=0).pack(side="left")

        ttk.Checkbutton(card, text="Reaktive Beleuchtung bei Eingaben aktiv", variable=react_var).pack(anchor="w", pady=4)

        prev_var = tk.BooleanVar(value=self.live_preview_rgb)

        def _toggle_preview():
            self.live_preview_rgb = prev_var.get()
            if self.live_preview_rgb:
                _redraw()
            elif self.connected:
                self._with_client(lambda c: c.send_rgb_preview(False), "Live-Vorschau beendet.")

        ttk.Checkbutton(card, text="Live-Vorschau direkt ans Gerät senden (ohne EEPROM)", variable=prev_var, command=_toggle_preview).pack(anchor="w", pady=4)

        def _apply_and_save():
            st.rgb_effect = RGB_EFFECTS.index(eff_var.get())
            st.rgb_val = val_var.get()
            st.rgb_speed = spd_var.get()
            st.rgb_reactive = react_var.get()
            self.live_preview_rgb = False
            if self.connected:
                def _w(c: SpaceMouseClient):
                    c.send_rgb_preview(False)
                    c.set_state(st)
                    c.save_eeprom()
                self._with_client(_w, "RGB-Einstellungen auf RP2040 gespeichert.")

        ttk.Button(card, text="RGB auf RP2040 speichern", command=_apply_and_save).pack(anchor="w", pady=(10, 0))
        _redraw()

    def display_page(self, parent) -> None:
        self.choose(parent)
        card = self.app.card(parent)
        card.pack(fill="both", expand=True)
        self.app.text(card, "OLED SSD1306 (128 × 64 Pixel, I²C0) & Navigationsmodus", size=14, bold=True).pack(anchor="w", pady=(0, 8))

        st = self.snapshot.state
        self._oled_canvas = tk.Canvas(card, width=384, height=192, bg="#05080C", highlightthickness=2, highlightbackground=ACCENT)
        self._oled_canvas.pack(anchor="w", pady=(0, 12))

        page_var = tk.StringVar(value=OLED_PAGES[st.oled_page])
        nav_var = tk.StringVar(value=NAV_MODES[st.nav_mode])
        ctr_var = tk.IntVar(value=st.oled_contrast)
        inv_var = tk.BooleanVar(value=st.oled_invert)

        def _draw_oled():
            c = self._oled_canvas
            if c is None or not c.winfo_exists():
                return
            c.delete("all")
            bg = "#E8F6FF" if inv_var.get() else "#05080C"
            fg = "#05080C" if inv_var.get() else "#E8F6FF"
            c.configure(bg=bg)
            p = page_var.get()
            if p == "Aus":
                c.create_text(192, 96, text="(Display Aus)", fill=MUTED, font=("Consolas", 12))
                return
            if p == "Status":
                c.create_rectangle(0, 0, 384, 28, fill=fg, outline=fg)
                c.create_text(10, 14, anchor="w", text=f"{PROFILE_NAMES[st.active_profile][:12]}   L{st.active_profile}", fill=bg, font=("Consolas", 11, "bold"))
                c.create_text(10, 44, anchor="w", text=f"MODUS: {nav_var.get().split()[0].upper()}", fill=fg, font=("Consolas", 11))
                for idx, ax_l in enumerate(("X", "Y", "Z")):
                    y = 70 + idx * 38
                    c.create_text(10, y + 10, anchor="w", text=ax_l, fill=fg, font=("Consolas", 11))
                    c.create_rectangle(36, y, 368, y + 24, outline=fg)
                    c.create_line(202, y, 202, y + 24, fill=fg)
            elif p == "Diagnose":
                c.create_rectangle(0, 0, 384, 28, fill=fg, outline=fg)
                c.create_text(10, 14, anchor="w", text="DIAGNOSE LIVE", fill=bg, font=("Consolas", 11, "bold"))
                c.create_text(10, 50, anchor="w", text="X: 512     +0%", fill=fg, font=("Consolas", 11))
                c.create_text(10, 82, anchor="w", text="Y: 512     +0%", fill=fg, font=("Consolas", 11))
                c.create_text(10, 114, anchor="w", text="Z: 512     +0%", fill=fg, font=("Consolas", 11))
                c.create_text(10, 154, anchor="w", text="TASTER: . . . . .", fill=fg, font=("Consolas", 11))
            else:
                c.create_rectangle(0, 0, 384, 28, fill=fg, outline=fg)
                c.create_text(10, 14, anchor="w", text="PROFIL & RGB", fill=bg, font=("Consolas", 11, "bold"))
                c.create_text(10, 58, anchor="w", text=f"P{st.active_profile}: {PROFILE_NAMES[st.active_profile][:14]}", fill=fg, font=("Consolas", 11))
                c.create_text(10, 98, anchor="w", text=f"RGB EFF:{st.rgb_effect}  VAL:{st.rgb_val}", fill=fg, font=("Consolas", 11))
                c.create_text(10, 138, anchor="w", text=f"KONTRAST:{ctr_var.get():3d} INV:{int(inv_var.get())}", fill=fg, font=("Consolas", 11))

        r1 = tk.Frame(card, bg=PANEL)
        r1.pack(fill="x", pady=4)
        tk.Label(r1, text="OLED-Ansicht:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        pcb = ttk.Combobox(r1, state="readonly", width=22, values=OLED_PAGES, textvariable=page_var)
        pcb.pack(side="left")
        pcb.bind("<<ComboboxSelected>>", lambda _e: _draw_oled())

        r2 = tk.Frame(card, bg=PANEL)
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="Navigationsmodus:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        ncb = ttk.Combobox(r2, state="readonly", width=22, values=NAV_MODES, textvariable=nav_var)
        ncb.pack(side="left")
        ncb.bind("<<ComboboxSelected>>", lambda _e: _draw_oled())

        r3 = tk.Frame(card, bg=PANEL)
        r3.pack(fill="x", pady=4)
        tk.Label(r3, text="OLED-Kontrast:", width=18, anchor="w", bg=PANEL, fg=TEXT).pack(side="left")
        tk.Scale(r3, from_=10, to=255, orient="horizontal", variable=ctr_var, bg=PANEL, fg=TEXT, highlightthickness=0, command=lambda _v: _draw_oled()).pack(side="left")

        ttk.Checkbutton(card, text="Display invertieren", variable=inv_var, command=_draw_oled).pack(anchor="w", pady=4)

        def _save_display():
            st.oled_page = OLED_PAGES.index(page_var.get())
            st.nav_mode = NAV_MODES.index(nav_var.get())
            st.oled_contrast = ctr_var.get()
            st.oled_invert = inv_var.get()
            if self.connected:
                def _w(c: SpaceMouseClient):
                    c.set_state(st)
                    c.save_eeprom()
                self._with_client(_w, "Display- & Navigations-Einstellungen auf RP2040 gespeichert.")

        ttk.Button(card, text="Display & Modus auf RP2040 speichern", command=_save_display).pack(anchor="w", pady=(10, 0))
        _draw_oled()
