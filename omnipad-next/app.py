"""OmniPad Next – small standalone Windows editor (Python standard library only)."""
from __future__ import annotations

import copy
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from uuid import uuid4
from tkinter import colorchooser, filedialog, messagebox, ttk
from xml.etree import ElementTree

from assignment_operations import INPUTS,copy_assignments,paste_assignments,clear_assignments,assignment_changes,undo_assignment_changes
from layer_operations import clear_layers
from firmware_override import prepare_override,build_override
from device import LiveUsb, is_omnipad_connected
from ninekey import (INPUT_NAMES as NINEKEY_INPUTS, KEY_NAMES as NINEKEY_KEY_NAMES,
                     LAYER_NAMES as NINEKEY_LAYER_NAMES, OLED_PAGES as NINEKEY_OLED_PAGES,
                     RGB_ZONE_LABELS as NINEKEY_ZONE_LABELS, RGB_ZONES as NINEKEY_ZONES,
                     is_ninekey_connected)
from ninekey_view import NineKeyView, OMNI, NINE, draw_ninekey_shapes, render_ninekey
from spacemouse import is_spacemouse_connected
from spacemouse_view import SpaceMouseView, SPACEMOUSE
from key_actions import (FACTORY_ACTIONS, LAYER_ACTIONS, MOMENTARY_ACTIONS, SYSTEM_ACTIONS, momentary_allowed, BUILTINS, DEFAULT_ACTION, FUNCTIONS, InternalMacroCapacityError, KEY_MODES, LEGACY_EMPTY,
                         LETTERS, LIBRARY_PREFIX, MEDIA, MOUSE, project_actions, NAVIGATION, NO_ACTION,
                         NUMBERS, SHORTCUTS)
from library_editor import LibraryEditor
from pad_profile import BUTTON_NAMES, KEY_NAMES, ROTATION_ACTIONS, SLIDER_ACTIONS, fixed_key_code, locked_key, key_display_state
from protocol import prepare_lighting, ProtocolError
from model import (BASE_GROUPS, COLOR_MODES, EFFECTS, GESTURES,
                   LAYER_DATA, LAYER_IDS, NAMES, PROTECTED, layer_spec,
                   REACTION_PALETTES, REACTION_SCOPES, ROOT, SCREENS, TRIGGERS, load_project,
                   new_project, save_project)
from renderer import Pulse, hexrgb, render
from sd_page import SdPage

BG = "#111923"
PANEL = "#1A2734"
CARD = "#223344"
TEXT = "#F3F6F8"
MUTED = "#A3B5C4"
ACCENT = "#67B5A9"
KEY_FLASH = "#FFD782"
LIVE_KEYS = (*(f"K{i}" for i in range(1, 11)), "Encoder kurz", "K0")
PROJECT_FILE = ROOT / "omnipad-next" / "data" / "projekt.json"


class ScrollFrame(tk.Frame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, bg=PANEL, **kwargs)
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, yscrollincrement=24)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=PANEL, padx=10, pady=12)
        self.window_id = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self.window_id, width=e.width))
        self.wheel_tag = f"OmniPadWheel{id(self)}"
        self.wheel_callbacks = {
            event: self.bind_class(self.wheel_tag, event, self._scroll)
            for event in ("<MouseWheel>", "<Button-4>", "<Button-5>")
        }

    def _scroll(self, e):
        if e.num in (4, 5):
            self.canvas.yview_scroll(-1 if e.num == 4 else 1, "units")
        elif e.delta:
            step = max(1, abs(e.delta) // 120)
            self.canvas.yview_scroll(-step if e.delta > 0 else step, "units")
        return "break"

    def bind_contents(self):
        widgets = [self]
        while widgets:
            widget = widgets.pop()
            widget.bindtags((self.wheel_tag, *(tag for tag in widget.bindtags() if tag != self.wheel_tag)))
            widgets.extend(widget.winfo_children())

    def destroy(self):
        for event, callback in self.wheel_callbacks.items():
            self.unbind_class(self.wheel_tag, event)
            self._root().deletecommand(callback)
        super().destroy()


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("OmniPad Next · Neuanfang")
        root.geometry("1240x820")
        root.minsize(1000, 680)
        root.configure(bg=BG)
        self.style()
        self.path = PROJECT_FILE
        self.project = load_project(self.path) if self.path.exists() else new_project()
        self.dirty = False
        self.layer = self.project["active_layer"]
        self.view = "LEDs"
        self.zone = "matrix"
        self.led_tab = 0
        self.selected_keys={'K1'}
        self.assignment_clipboard=[]
        self.clear_history=[]
        self.assignment_menu=None
        self.direct_capture=None
        self.direct_capture_poll=None
        self.direct_capture_widget=None
        self.direct_chord=None
        self.multi_select=tk.BooleanVar(value=False)
        self.selection_status=tk.StringVar(value='1 Taste ausgewählt')
        self.selected_key = "K1"
        self.selected_gesture = "1×"
        self.selected_entry = None
        self.events: list[Pulse] = []
        self.reaction_hue = 0
        self.started = time.monotonic()
        self.render_items = {}
        self._loading = False
        self.usb = LiveUsb()
        self.usb_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="OmniPad USB")
        self.firmware_worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='OmniPad Firmware')
        self.firmware_future=None
        self.firmware_status=tk.StringVar(value='Firmware-Override wird erst nach Bestätigung erstellt.')
        self.usb_future = None
        self.sd_running = None
        self.sd_cancel = None
        self.usb_busy = False
        self.sd_status = tk.StringVar(value="")
        self.usb_refresh = False
        self.device_status = tk.StringVar(value="OmniPad wird gesucht …")
        self.live_status = tk.StringVar(value="Warte auf OmniPad …")
        self.pad_layer = None
        self.held_keys = 0
        self.slider_inputs=None
        self.slider_dialog=None
        self.key_flash_until = {}
        self.key_buttons = {}
        self.animation_tick = None
        self.nav_buttons = {}
        self.device_kind = OMNI
        self.auto_device = True
        self.auto_probe = None
        self.next_auto_probe = 0.0
        self.nine = NineKeyView(self)
        self.spacemouse = SpaceMouseView(self)
        self.build_shell()
        self.build_page()
        self.animation_tick = self.root.after(40, self.animate)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                    arrowcolor=TEXT, selectbackground=ACCENT, selectforeground=BG,
                    padding=6, bordercolor="#526A7A", lightcolor=CARD, darkcolor=CARD)
        s.map("TCombobox", fieldbackground=[("readonly", CARD)],
              foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", CARD)],
              selectforeground=[("readonly", TEXT)])
        for option, color in (("background", CARD), ("foreground", TEXT),
                              ("selectBackground", ACCENT), ("selectForeground", BG)):
            self.root.option_add(f"*TCombobox*Listbox.{option}", color)
        s.configure("TButton", padding=(10, 7), background=CARD, foreground=TEXT)
        s.map("TButton", background=[("active", "#344C5E")])
        s.configure("TCheckbutton", background=PANEL, foreground=TEXT, padding=3)
        s.configure("TRadiobutton", background=PANEL, foreground=TEXT)
        s.configure("TLabel", background=PANEL, foreground=TEXT)
        s.configure("Horizontal.TScale", background=PANEL)
        s.configure("TNotebook", background=PANEL, borderwidth=0)
        s.configure("TNotebook.Tab", background=CARD, foreground=TEXT, padding=(12, 7))
        s.map("TNotebook.Tab", background=[("selected", ACCENT)],
              foreground=[("selected", BG)])

    def text(self, parent, value, *, size=11, color=TEXT, bold=False, wrap=0):
        return tk.Label(parent, text=value, bg=parent.cget("bg"), fg=color,
                        font=("Segoe UI", size, "bold" if bold else "normal"),
                        anchor="w", justify="left", wraplength=wrap)

    def build_shell(self):
        left = tk.Frame(self.root, bg=BG, width=175)
        left.pack(side="left", fill="y", padx=(14, 5), pady=16)
        left.pack_propagate(False)
        self.text(left, "OmniPad", size=19, bold=True).pack(anchor="w", pady=(12, 4))
        self.text(left, "NEXT  /  LOKAL", color=ACCENT, size=9).pack(anchor="w", pady=(0, 30))
        for title in ("Gerät", "LEDs", "Belegung", "Snippets & Makros", "Display", "SD-Karte"):
            btn = tk.Button(left, text=title, anchor="w", bd=0, relief="flat",
                            font=("Segoe UI", 12), padx=16, pady=13,
                            command=lambda v=title: self.show(v))
            btn.pack(fill="x", pady=3)
            self.nav_buttons[title] = btn
        self.text(left, "Firmware-Keymap\nbleibt unverändert", color=MUTED, size=9).pack(
            side="bottom", anchor="w", pady=12)
        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=(5, 18), pady=13)
        top = tk.Frame(main, bg=BG)
        top.pack(fill="x", pady=(5, 12))
        self.title = self.text(top, "LEDs", size=19, bold=True)
        self.title.pack(side="left")
        self.project_tools = top
        ttk.Button(top, text="Projekt speichern", command=self.save).pack(side="right")
        self.save_status = tk.StringVar(value="Lokaler Entwurf")
        self.text(top, "Nur PC-Projekt · kein EEPROM-Schreiben", color=MUTED, size=9).pack(
            side="right", padx=12)
        self.layer_bar = tk.Frame(main, bg=PANEL, padx=14, pady=8)
        self.layer_bar.pack(fill="x", pady=(0, 12))
        self.text(self.layer_bar, "Layer", color=MUTED).pack(side="left", padx=(0, 10))
        self.layer_choice = ttk.Combobox(
            self.layer_bar, state="readonly", width=23,
            values=[f"{i} · {layer['name']}" for i, layer in enumerate(self.project["layers"])])
        self.layer_choice.current(self.layer)
        self.layer_choice.pack(side="left")
        self.layer_choice.bind("<<ComboboxSelected>>", self.select_layer)
        self.layer_choice.bind("<Button-3>",self.show_layer_context_menu)
        self.layer_manage_btn = ttk.Button(self.layer_bar, text="Layer verwalten", command=self.manage_layers)
        self.layer_manage_btn.pack(side="left", padx=10)
        self.status = tk.StringVar(value="Neues Projekt · Änderungen werden lokal gespeichert")
        self.text(self.layer_bar, "", color=MUTED, size=9).pack(side="left", padx=6)
        self.status_label = tk.Label(self.layer_bar, textvariable=self.status, bg=PANEL,
                                     fg=MUTED, font=("Segoe UI", 9))
        self.status_label.pack(side="right")
        self.content = tk.Frame(main, bg=BG)
        self.content.pack(fill="both", expand=True)

    def mark_changed(self):
        self.dirty = True
        self.status.set("Nicht gespeichert")

    def save(self):
        try:
            save_project(self.project, self.path)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror("Projekt speichern", str(exc), parent=self.root)
            return False
        self.dirty = False
        self.status.set(f"Gespeichert: {self.path.name}")
        return True

    def close(self):
        if self.firmware_future is not None:
            messagebox.showinfo('Firmware-Build','Bitte den laufenden Firmware-Build abwarten.',parent=self.root)
            return
        if self.dirty:
            choice = messagebox.askyesnocancel(
                "Änderungen", "Änderungen vor dem Schließen lokal speichern?",
                parent=self.root)
            if choice is None:
                return
            if choice and not self.save():
                return
        self.stop_direct_capture()
        self.spacemouse.stop_live()
        self.root.after_cancel(self.animation_tick)
        if self.slider_dialog is not None:self.slider_dialog.destroy()
        self.usb_worker.submit(self.usb.close)
        self.usb_worker.shutdown(wait=False)
        self.firmware_worker.shutdown(wait=False)
        self.root.destroy()

    def show(self, view):
        if self.device_kind == SPACEMOUSE and view != self.view:
            self.spacemouse.stop_live()
        self.view = view
        self.build_page()

    def switch_device(self, kind, *, manual=False):
        if manual:
            self.auto_device = False
        if kind == self.device_kind or kind not in (OMNI, NINE, SPACEMOUSE):
            return
        if self.usb_busy or self.firmware_future is not None or self.nine.future is not None:
            self.status.set("Bitte laufende Geräteoperation abwarten.")
            self.build_page()
            return
        self.stop_direct_capture()
        if getattr(self, "spacemouse", None) is not None:
            self.spacemouse.stop_live()
        # A queued Omni poll may finish first; all device traffic stays serialized.
        self.usb_future = None
        self.device_kind = kind
        self.view = "Gerät"
        self.selected_key = "K1"
        self.selected_keys = {"K1"}
        self.zone = NINEKEY_ZONES[0] if kind == NINE else BASE_GROUPS[0]
        if kind == NINE:
            self.usb_worker.submit(self.usb.close)
            if hasattr(self.nine, "ensure_state"):
                self.nine.ensure_state()
            self.nine.load()
        elif kind == SPACEMOUSE:
            self.usb_worker.submit(self.usb.close)
            self.nine.snapshot = None
            self.spacemouse.load()
        else:
            self.nine.snapshot = None
            self.usb_refresh = True
        if hasattr(self, "layer_choice"):
            self.refresh_layer_choices()
        self.build_page()

    @staticmethod
    def _probe_other_device(current_kind: str) -> str | None:
        checks = (
            (OMNI, is_omnipad_connected),
            (NINE, is_ninekey_connected),
            (SPACEMOUSE, is_spacemouse_connected),
        )
        for kind, fn in checks:
            if kind != current_kind and fn():
                return kind
        return None

    def maybe_auto_switch(self, *, nine_connected: bool):
        if not getattr(self, "auto_device", False) or self.usb_busy or self.firmware_future is not None:
            return
        if self.auto_probe is not None:
            return
        now = time.monotonic()
        if now < getattr(self, "next_auto_probe", 0.0):
            return
        self.next_auto_probe = now + 1.5
        if not nine_connected:
            self.auto_probe = self.usb_worker.submit(self._probe_other_device, self.device_kind)

    def refresh_layer_choices(self):
        if self.device_kind == NINE:
            self.layer_choice.configure(values=[f"{i} · {name}" for i, name in enumerate(NINEKEY_LAYER_NAMES)])
            self.layer_choice.current(self.nine.active_layer())
            if hasattr(self, "layer_manage_btn") and self.layer_manage_btn.winfo_exists():
                self.layer_manage_btn.configure(state="disabled")
            return
        self.layer_choice.configure(values=[f"{i} · {layer['name']}" for i,layer in enumerate(self.project["layers"])])
        self.layer_choice.current(self.layer)
        if hasattr(self, "layer_manage_btn") and self.layer_manage_btn.winfo_exists():
            self.layer_manage_btn.configure(state="normal")

    def manage_layers(self):
        if self.device_kind == NINE:
            return
        from layer_manager import LayerManager
        LayerManager(self)

    def select_layer(self, _event=None):
        if self.device_kind == NINE:
            self.nine.set_active_layer(self.layer_choice.current())
            self.mark_changed()
            self.simulate("Layerwechsel")
            self.build_page()
            return
        self.layer = self.layer_choice.current()
        self.project["active_layer"] = self.layer
        self.mark_changed()
        self.simulate("Layerwechsel")
        self.build_page()

    def build_page(self):
        self.stop_direct_capture()
        self._loading = True
        try:
            for w in self.content.winfo_children():
                w.destroy()
        finally:
            self._loading = False
        self.title.configure(text=self.view)
        for key, btn in self.nav_buttons.items():
            btn.configure(bg=ACCENT if key == self.view else PANEL,
                          fg=BG if key == self.view else TEXT,
                          activebackground="#85CCBD")
        for name, button in self.nav_buttons.items():
            if self.device_kind == OMNI:
                state = "normal"
            elif self.device_kind == NINE:
                state = "disabled" if name == "SD-Karte" else "normal"
            else:
                state = "normal" if name in ("Gerät", "Belegung") else "disabled"
            button.configure(state=state)
        children = self.project_tools.winfo_children()
        if self.device_kind == SPACEMOUSE:
            self.layer_bar.pack_forget()
            for widget in children[1:]:
                widget.pack_forget()
            if self.view == "Belegung":
                self.spacemouse.keys_page(self.content)
            else:
                self.spacemouse.device_page(self.content)
            return
        if not self.layer_bar.winfo_manager():
            self.layer_bar.pack(fill="x", pady=(0, 12), before=self.content)
            children[1].pack(side="right")
            children[2].pack(side="right", padx=12)
        self.refresh_layer_choices()
        if self.view == "LEDs":
            self.build_led_page()
        elif self.view == "Belegung":
            self.build_keys_page()
        elif self.view == "Snippets & Makros":
            self.build_library_page()
        elif self.view == "SD-Karte":
            self.build_sd_page()
        elif self.view == "Display":
            self.build_display_page()
        else:
            self.build_device_page()

    def card(self, parent, **kwargs):
        return tk.Frame(parent, bg=PANEL, padx=14, pady=14, **kwargs)

    def build_device_page(self):
        self.nine.choose(self.content)
        scroll = ScrollFrame(self.content)
        scroll.pack(fill='both', expand=True)
        box = scroll.body
        self.text(box, "Gerätestatus", size=17, bold=True).pack(anchor="w")
        if self.device_kind == NINE:
            self.text(
                box,
                "Erkanntes Gerät: 9-Key Macro Master (0xFEED:0x9B01). "
                "Belegungen, QMK-Makros (M0–M15), 65-LED-Zonen und OLED-Startseite werden über VIA USB gespeichert.",
                color=MUTED,
                wrap=620,
            ).pack(anchor="w", pady=(8, 15))
            self.text(box, "USB / HID", color=ACCENT, bold=True).pack(anchor="w")
            tk.Label(box, textvariable=self.device_status, bg=PANEL, fg=TEXT,
                     justify="left", anchor="w", wraplength=700).pack(fill="x", pady=8)
            ttk.Button(box, text="Vom 9-Key neu einlesen", command=self.check_device).pack(
                anchor="w", pady=(0, 20))
            for line in (
                "Tasten: 3×3 Matrix (9 Tasten) · Drehencoder mit Drucktaster · 17 Firmware-Layer",
                "LEDs: 9 Tasten-LEDs · 6 Zwischenraum-LEDs · 50 Rahmen-LEDs (65 LEDs, 9 RGB-Slots)",
                "Makros: 16 QMK Dynamic Macro Slots (M0–M15) im EEPROM",
            ):
                self.text(box, line, color=MUTED).pack(anchor="w", pady=4)
            self.text(box, "Projektverwaltung", size=15, bold=True).pack(anchor="w", pady=(28, 8))
            row = tk.Frame(box, bg=PANEL)
            row.pack(anchor="w")
            ttk.Button(row, text="Projekt öffnen", command=self.open_project).pack(side="left", padx=(0, 7))
            ttk.Button(row, text="Speichern unter …", command=self.save_as).pack(side="left")
            scroll.bind_contents()
            return
        self.text(box, "Belegungen können als feste Firmware übernommen werden. Flashen erfolgt ausschließlich separat.",
                  color=MUTED, wrap=620).pack(anchor="w", pady=(8, 15))
        self.text(box, "USB / HID", color=ACCENT, bold=True).pack(anchor="w")
        tk.Label(box, textvariable=self.device_status, bg=PANEL, fg=TEXT,
                 justify="left", anchor="w", wraplength=700).pack(fill="x", pady=8)
        ttk.Button(box,text='Regler kalibrieren …',command=self.calibrate_slider).pack(anchor='w',pady=8)
        ttk.Button(box, text="Verbindung prüfen (nur lesen)", command=self.check_device).pack(
            anchor="w", pady=(0, 24))
        for line in ("Matrix 30 LEDs  ·  Frame 43 LEDs",
                     "Regler  ·  Encoder mit Drucktaster  ·  Zusatzbutton",
                     "Firmware/App-Profil umschalten: nur im Display-Settings-Menü am Pad"):
            self.text(box, line, color=MUTED).pack(anchor="w", pady=4)
        self.text(box, "Projektverwaltung", size=15, bold=True).pack(anchor="w", pady=(28, 8))
        row = tk.Frame(box, bg=PANEL)
        row.pack(anchor="w")
        ttk.Button(row, text="Projekt öffnen", command=self.open_project).pack(side="left", padx=(0, 7))
        ttk.Button(row, text="Speichern unter …", command=self.save_as).pack(side="left")
        self.text(box,'Feste Firmware-Belegung',size=15,bold=True).pack(anchor='w',pady=(18,6))
        self.text(box,'Übernimmt Layer und Belegungen einschließlich Makros/Textschnipseln in die UF2. '
                  'Ein aktiver Override hat Vorrang vor gespeicherten App-Belegungen. Zum erneuten Übertragen zuerst den Override entfernen und die neue UF2 flashen. '
                  'LED-Profile und Display-Vorlagen sind nicht Teil dieses Belegungsexports.',color=MUTED,wrap=700).pack(anchor='w')
        row=ttk.Frame(box);row.pack(anchor='w',pady=8)
        ttk.Button(row,text='App-Belegung als feste Firmware …',command=self.create_firmware_override).pack(side='left')
        ttk.Button(row,text='Firmware-Override entfernen …',command=lambda:self.create_firmware_override(remove=True)).pack(side='left',padx=8)
        ttk.Label(box,textvariable=self.firmware_status,wraplength=700).pack(anchor='w')
        scroll.bind_contents()

    def create_firmware_override(self,remove=False):
        if self.firmware_future is not None:
            messagebox.showinfo('Firmware','Ein Firmware-Build läuft bereits.',parent=self.root);return
        try:prepared=None if remove else prepare_override(self.project)
        except (ValueError,KeyError) as error:
            messagebox.showerror('Firmware-Override',str(error),parent=self.root);return
        detail=('Den festen Override entfernen und die normale Firmware neu bauen?' if remove else
                f"{prepared['layers']} Layer und {prepared['macros']} Makros/Textschnipsel als feste Firmware übernehmen?\n"
                f"{prepared['bytes']} Byte Profildaten. Gespeicherte App-Belegungen werden bei aktivem Override übersteuert.")
        if not messagebox.askyesno('Firmware-Override bestätigen',detail+'\n\nDie bisherige Vorgabe wird gesichert. '
                                  'Es wird nur eine UF2 gebaut. Erst manuelles Flashen ändert das Pad. Fortfahren?',parent=self.root):return
        self.firmware_status.set('Firmware wird gebaut … kein Flashen.');self.status.set('Firmware-Build läuft …')
        self.firmware_future=self.firmware_worker.submit(build_override,ROOT,prepared)

    def calibrate_slider(self):
        if self.slider_dialog is not None and self.slider_dialog.winfo_exists():self.slider_dialog.lift();return
        from slider_calibration import SliderCalibration
        self.slider_dialog=SliderCalibration(self)

    def slider_volume_binding(self):
        target=self.project['layers'][self.layer]['actions']
        target['Regler runter']={'1×':'Leiser'};target['Regler hoch']={'1×':'Lauter'}
        self.mark_changed();self.refresh_key_captions();self.update_key_panel()

    def build_sd_page(self):
        self.sd_page = SdPage(self, self.content)

    def start_sd_job(self, label, work, done=None, *, cancellable=False):
        if self.usb_busy:
            return False
        self.sd_cancel = Event() if cancellable else None
        cancel = self.sd_cancel
        self.sd_running = (done,)
        self.usb_busy = True
        self.update_sd_cancel_button()
        self.sd_status.set(label + " …")
        self.status.set(label + " …")
        self.usb_future = self.usb_worker.submit(self.usb.run_sd, lambda usb: work(usb, cancel))
        return True

    def update_sd_cancel_button(self):
        button = getattr(self, "library_cancel_button", None)
        if button is not None and button.winfo_exists():
            button.configure(state="normal" if self.sd_cancel is not None else "disabled")

    def cancel_sd_job(self):
        if self.sd_cancel is not None:
            self.sd_cancel.set()
            self.sd_status.set("SD-Operation wird abgebrochen …")

    def check_device(self):
        if self.device_kind == NINE:
            self.nine.load()
            return
        self.usb_refresh = True

    def open_project(self):
        file = filedialog.askopenfilename(parent=self.root, filetypes=[("OmniPad-Projekt", "*.json")])
        if not file:
            return
        if self.dirty and not messagebox.askyesno("Entwurf", "Ungespeicherte Änderungen verwerfen?"):
            return
        try:
            project = load_project(Path(file))
        except (ValueError, OSError) as exc:
            messagebox.showerror("Projekt", str(exc))
            return
        self.project, self.path = project, Path(file)
        self.layer = project["active_layer"]
        self.nine.ensure_state()
        self.refresh_layer_choices()
        self.dirty = False
        self.build_page()
        self.status.set("Projekt geladen")

    def save_as(self):
        file = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                filetypes=[("OmniPad-Projekt", "*.json")], initialfile="omnipad-projekt.json")
        if file:
            self.path = Path(file)
            self.save()

    def frame_header(self, parent, title, subtitle=""):
        self.text(parent, title, size=14, bold=True).pack(anchor="w", pady=(0, 3))
        if subtitle:
            self.text(parent, subtitle, size=9, color=MUTED, wrap=460).pack(
                anchor="w", pady=(0, 10))

    def build_led_page(self):
        area = tk.Frame(self.content, bg=BG)
        area.pack(fill="both", expand=True)
        area.grid_columnconfigure(0, weight=3, minsize=400)
        area.grid_columnconfigure(1, weight=2, minsize=320)
        area.grid_rowconfigure(0, weight=1)
        preview = self.card(area)
        preview.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        if self.device_kind == NINE:
            self.frame_header(preview, "65 LEDs · Live-Vorschau",
                              "9 Tasten-LEDs · 6 Zwischenraum-LEDs · 50 Rahmen-LEDs")
        else:
            self.frame_header(preview, "73 LEDs · Live-Vorschau",
                              "30 Matrix-LEDs · 43 Rahmen-LEDs")
        tk.Label(preview, textvariable=self.live_status, bg=PANEL, fg=ACCENT,
                 anchor="w").pack(fill="x", pady=(0, 6))
        self.preview_canvas = tk.Canvas(preview, bg=BG, highlightthickness=0,
                                        height=380)
        self.preview_canvas.pack(fill="both", expand=True)
        self.preview_canvas.bind("<Configure>", lambda _: self.draw_led_shapes())
        row = tk.Frame(preview, bg=PANEL)
        row.pack(side="bottom", fill="x", pady=(8, 0), before=self.preview_canvas)
        self.text(row, "Reaktion simulieren:", size=9, color=MUTED).pack(anchor="w")
        buttons = tk.Frame(row, bg=PANEL)
        buttons.pack(fill="x", pady=(5, 0))
        for i, trigger in enumerate(TRIGGERS):
            btn = ttk.Button(buttons, text=trigger,
                             command=lambda v=trigger: self.simulate(v))
            btn.grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
            buttons.grid_columnconfigure(i % 3, weight=1)
        right = self.card(area)
        right.grid(row=0, column=1, sticky="nsew")
        self.build_assignment_toolbar(right)
        self.upload_button = ttk.Button(right, text="Aktuellen Layer speichern",
                                        command=self.upload_lighting,
                                        state="disabled" if self.usb_busy else "normal")
        self.upload_button.pack(fill="x", pady=(0, 10))
        ttk.Button(right, text="Alle Layer speichern",
                   command=lambda: self.upload_lighting(all_layers=True)).pack(fill="x", pady=(0, 10))
        zones = NINEKEY_ZONES if self.device_kind == NINE else BASE_GROUPS
        if self.zone not in zones:
            self.zone = zones[0]
        zone_names = [NINEKEY_ZONE_LABELS[z] for z in zones] if self.device_kind == NINE else [NAMES[z] for z in zones]
        self.text(right, "LED-Bereich", color=MUTED, size=10).pack(anchor="w")
        self.zone_option = ttk.Combobox(right, state="readonly", values=zone_names)
        self.zone_option.pack(fill="x", pady=(4, 10))
        self.zone_option.current(zones.index(self.zone))
        self.zone_option.bind("<<ComboboxSelected>>", self.change_zone)
        notebook = ttk.Notebook(right)
        notebook.pack(fill="both", expand=True)
        animation_page = ScrollFrame(notebook)
        reaction_page = ScrollFrame(notebook)
        notebook.add(animation_page, text="Animation & Farben")
        notebook.add(reaction_page, text="Reaktion & Trigger")
        notebook.select(self.led_tab)
        notebook.bind("<<NotebookTabChanged>>",
                      lambda _: setattr(self, "led_tab", notebook.index("current")))
        form = animation_page.body
        self.light_vars = {
            "enabled": tk.BooleanVar(),
            "animation": tk.StringVar(),
            "brightness": tk.IntVar(),
            "speed": tk.IntVar(),
            "reverse": tk.BooleanVar(),
            "color_a": tk.StringVar(),
            "color_b": tk.StringVar(),
            "color_a_mode": tk.StringVar(),
            "color_b_mode": tk.StringVar(),
            "color_a_brightness": tk.IntVar(),
            "color_b_brightness": tk.IntVar(),
        }
        v = self.light_vars
        ttk.Checkbutton(form, text="Grundanimation aktiv", variable=v["enabled"]).pack(anchor="w")
        ttk.Combobox(form, state="readonly", textvariable=v["animation"],
                     values=EFFECTS).pack(fill="x", pady=(4, 0))
        ttk.Checkbutton(form, text="Richtung umkehren", variable=v["reverse"]).pack(
            anchor="w", pady=(4, 6))
        # Two visible color swatches with editable hex values. The color mode
        # and per-channel brightness remain independent as before.
        self.color_swatches = {}
        self.color_hex_vars = {}
        self.color_entries = {}
        color_row = tk.Frame(form, bg=PANEL)
        color_row.pack(fill="x", pady=(7, 5))
        color_row.columnconfigure(0, weight=1, uniform="ledcolors")
        color_row.columnconfigure(1, weight=1, uniform="ledcolors")
        for column, (key, title) in enumerate((("color_a", "Farbe A"), ("color_b", "Farbe B"))):
            box = tk.Frame(color_row, bg=PANEL)
            box.grid(row=0, column=column, sticky="nsew",
                     padx=(0, 5) if column == 0 else (5, 0))
            self.text(box, title, color=MUTED, size=10, bold=True).pack(
                anchor="w", pady=(0, 5))
            picker_row = tk.Frame(box, bg=PANEL)
            picker_row.pack(fill="x")
            swatch = tk.Button(
                picker_row, text="", bg=CARD, activebackground=CARD,
                relief="flat", bd=1, highlightthickness=1,
                highlightbackground="#546A79", height=2, cursor="hand2",
                command=lambda k=key: self.pick_color(v[k], v[k + "_mode"]))
            swatch.pack(side="left", fill="x", expand=True, ipady=4)
            self.color_swatches[key] = swatch
            ttk.Button(picker_row, text="…", width=3,
                       command=lambda k=key: self.pick_color(
                           v[k], v[k + "_mode"])).pack(side="left", padx=(4, 0))
            hex_var = tk.StringVar()
            entry = tk.Entry(box, textvariable=hex_var, bg=CARD, fg=TEXT,
                             insertbackground=TEXT, selectbackground=ACCENT,
                             relief="flat", justify="center",
                             font=("Consolas", 10), width=9)
            entry.pack(fill="x", pady=(5, 6), ipady=5)
            entry.bind("<Return>", lambda _event, k=key: self.commit_hex_color(k))
            entry.bind("<FocusOut>", lambda _event, k=key: self.commit_hex_color(k))
            self.color_hex_vars[key] = hex_var
            self.color_entries[key] = entry
            hex_var.trace_add(
                "write", lambda *_args, k=key: self.hex_color_changed(k))
            for mode in COLOR_MODES:
                ttk.Radiobutton(box, text=mode, variable=v[key + "_mode"],
                                value=mode).pack(anchor="w")
            self.make_scale(box, "Helligkeit (%)", v[key + "_brightness"], 0, 100)

        self.text(form, "A/B-Farbmischung", color=MUTED, size=10).pack(
            anchor="w", pady=(3, 3))
        self.color_mix_canvas = tk.Canvas(
            form, height=35, bg=CARD, highlightthickness=1,
            highlightbackground="#546A79")
        self.color_mix_canvas.pack(fill="x", pady=(0, 4))
        self.color_mix_canvas.bind(
            "<Configure>", lambda _event: self.refresh_color_previews())
        self.text(form,
                  "Feste Basisfarben und Kanalhelligkeiten. Dynamische Modi "
                  "siehst du in der LED-Vorschau.",
                  color=MUTED, size=9, wrap=295).pack(anchor="w", pady=(0, 8))
        for key in ("color_a", "color_b", "color_a_mode", "color_b_mode",
                    "color_a_brightness", "color_b_brightness"):
            v[key].trace_add("write",
                             lambda *_args: self.refresh_color_previews())
        self.make_scale(form, "Gesamthelligkeit (%)", v["brightness"], 0, 100)
        self.make_scale(form, "Animationsgeschwindigkeit (auch reaktiv)", v["speed"], 0, 100)

        form = reaction_page.body
        self.reaction_vars = {
            "enabled": tk.BooleanVar(),
            "palette": tk.StringVar(),
            "scope": tk.StringVar(),
            "duration": tk.IntVar(),
        }
        r = self.reaction_vars
        ttk.Checkbutton(form, text="Reaktion aktiv", variable=r["enabled"]).pack(anchor="w")
        self.text(form, "Reaktionsbereich", size=11, bold=True).pack(anchor="w", pady=(12, 4))
        for scope in REACTION_SCOPES:
            ttk.Radiobutton(form, text=scope, value=scope,
                            variable=r["scope"]).pack(anchor="w", pady=2)
        self.text(form,
                  "Zonenreaktion: nur die auslösende Tastengruppe, Regler-, Encoder-, "
                  "K0- oder Displayzone. Gesamtreaktion: alle 30 Matrix-LEDs. "
                  "Am Frame reagieren in beiden Fällen alle 43 LEDs.",
                  color=MUTED, size=9, wrap=300).pack(anchor="w", pady=(3, 9))
        self.text(form, "Trigger", size=11, bold=True).pack(anchor="w", pady=(8, 3))
        trigger_grid = tk.Frame(form, bg=PANEL)
        trigger_grid.pack(fill="x")
        self.trigger_vars = {}
        for index, trigger in enumerate(TRIGGERS):
            var = self.trigger_vars[trigger] = tk.BooleanVar()
            ttk.Checkbutton(trigger_grid, text=trigger, variable=var).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 6))
        self.text(form, "Farbprofil", color=MUTED, size=10).pack(anchor="w", pady=(5, 3))
        ttk.Combobox(form, state="readonly", textvariable=r["palette"],
                     values=REACTION_PALETTES).pack(fill="x")
        self.make_scale(form, "Animationsgeschwindigkeit (auch reaktiv)", v["speed"], 0, 100)
        self.text(form, "Tempo = Bewegung der Animation · Dauer = Zeit, in der die Reaktion aktiv ist.",
                  color=MUTED, size=9, wrap=300).pack(anchor="w", pady=(3, 6))
        self.make_scale(form, "Reaktionsdauer (ms)", r["duration"], 50, 2000)
        for var in (*v.values(), *r.values(), *self.trigger_vars.values()):
            var.trace_add("write", self.write_light)
        animation_page.bind_contents()
        reaction_page.bind_contents()
        self.load_light()
        self.draw_led_shapes()

    def make_scale(self, parent, title, variable, start, end):
        self.text(parent, title, color=MUTED, size=10).pack(anchor="w", pady=(9, 2))
        scale = tk.Scale(parent, from_=start, to=end, variable=variable,
                         orient="horizontal", resolution=1, bg=PANEL, fg=TEXT,
                         troughcolor=CARD, activebackground=ACCENT,
                         highlightthickness=0, relief="flat", bd=0)
        scale.pack(fill="x", pady=(0, 2))

    def edit_target(self):
        if self.device_kind == NINE:
            return {"groups": self.nine.current_rgb_groups()}
        return self.project["layers"][self.layer]

    def load_light(self):
        self._loading = True
        try:
            light = self.edit_target()["groups"][self.zone]
            for key, variable in self.light_vars.items():
                variable.set(light[key])
            reaction = light["reactive"]
            for key, variable in self.reaction_vars.items():
                variable.set(reaction[key])
            for trigger, variable in self.trigger_vars.items():
                variable.set(trigger in reaction["triggers"])
        finally:
            self._loading = False
        self.refresh_color_previews()

    def hex_color_changed(self, key):
        """Apply complete hex colors immediately; keep partial typing local."""
        if not hasattr(self, "color_hex_vars") or key not in self.color_hex_vars:
            return
        from model import valid_color
        raw = self.color_hex_vars[key].get().strip()
        entry = self.color_entries[key]
        if not entry.winfo_exists():
            return
        entry.configure(fg=TEXT if valid_color(raw) or not raw else "#F0A0A0")
        if self._loading or not valid_color(raw):
            return
        normalized = raw.upper()
        if self.light_vars[key].get() != normalized:
            self.light_vars[key].set(normalized)
            # An explicitly typed static color should also be used by the
            # animation; otherwise an old Rainbow mode hides the change.
            self.light_vars[key + "_mode"].set(COLOR_MODES[0])

    def commit_hex_color(self, key):
        """On leaving the field, discard invalid/incomplete hex input."""
        if self._loading:
            return
        from model import valid_color
        raw = self.color_hex_vars[key].get().strip()
        if valid_color(raw):
            self.light_vars[key].set(raw.upper())
        else:
            self.color_hex_vars[key].set(self.light_vars[key].get())
        self.refresh_color_previews()

    def refresh_color_previews(self):
        """Keep swatches, valid hex inputs and brightness-aware A/B mix in sync."""
        if self.view != "LEDs" or not hasattr(self, "color_swatches"):
            return
        from model import valid_color
        for key, button in self.color_swatches.items():
            if not button.winfo_exists():
                return
            value = self.light_vars[key].get()
            if not valid_color(value):
                continue
            button.configure(bg=value, activebackground=value)
            entry = self.color_entries[key]
            if entry.winfo_exists() and self.root.focus_get() != entry:
                if self.color_hex_vars[key].get() != value:
                    self.color_hex_vars[key].set(value)
                entry.configure(fg=TEXT)
        canvas = self.color_mix_canvas
        if not canvas.winfo_exists():
            return
        values = [self.light_vars[key].get() for key in ("color_a", "color_b")]
        if not all(valid_color(value) for value in values):
            return
        levels = [self.light_vars[key + "_brightness"].get() / 100
                  for key in ("color_a", "color_b")]
        endpoints = [
            tuple(round(int(value[i:i + 2], 16) * level) for i in (1, 3, 5))
            for value, level in zip(values, levels)
        ]
        canvas.delete("all")
        width = max(canvas.winfo_width(), 2)
        height = max(canvas.winfo_height(), 2)
        segments = max(2, min(48, width))
        for i in range(segments):
            weight = (i + .5) / segments
            rgb = tuple(round(a * (1 - weight) + b * weight)
                        for a, b in zip(endpoints[0], endpoints[1]))
            color = "#{:02X}{:02X}{:02X}".format(*rgb)
            canvas.create_rectangle(i * width / segments, 0,
                                    (i + 1) * width / segments + 1, height,
                                    fill=color, outline="")

    def change_zone(self, _event=None):
        zones = NINEKEY_ZONES if self.device_kind == NINE else BASE_GROUPS
        self.zone = zones[self.zone_option.current()]
        self.load_light()

    def write_light(self, *_args):
        if self._loading or self.view != "LEDs":
            return
        light = self.edit_target()["groups"][self.zone]
        light.update({key: var.get() for key, var in self.light_vars.items()})
        reaction = light["reactive"]
        reaction.update({key: var.get() for key, var in self.reaction_vars.items()})
        reaction["triggers"] = [trigger for trigger, var in self.trigger_vars.items() if var.get()]
        self.mark_changed()
        if self.device_kind == NINE:
            self.nine.queue_live_rgb_preview()

    def pick_color(self, variable, mode=None):
        selected = colorchooser.askcolor(color=variable.get(), parent=self.root,
                                         title="LED-Farbe")[1]
        if selected:
            variable.set(selected.upper())
            if mode is not None:
                mode.set(COLOR_MODES[0])

    def simulate(self, trigger, at=None):
        now = time.monotonic() - self.started if at is None else at
        self.reaction_hue = (self.reaction_hue + 73) % 256
        layer = self.nine.active_layer() if self.device_kind == NINE else self.layer
        self.events.append(Pulse(trigger, now, layer, self.reaction_hue / 256))
        self.events = self.events[-25:]

    def draw_led_shapes(self):
        if self.view != "LEDs" or not hasattr(self, "preview_canvas"):
            return
        c = self.preview_canvas
        if not c.winfo_exists():
            return
        if self.device_kind == NINE:
            self.render_items = {}
            draw_ninekey_shapes(c, self.render_items)
            self.update_led_colors()
            return
        c.delete("all")
        w, h = max(c.winfo_width(), 450), max(c.winfo_height(), 355)
        self.render_items = {}
        x1, y1, x2, y2 = 31, 31, w - 32, h - 30
        c.create_rectangle(x1, y1, x2, y2, outline="#425C6A", width=2)
        c.create_text(w / 2, 60, text="OMNIPAD / DISPLAY",
                      fill=MUTED, font=("Consolas", 10, "bold"))
        # Outer 43 LEDs along the perimeter, each with a distinct canvas item.
        total = 2 * ((x2 - x1) + (y2 - y1))
        for index in range(43):
            s = index / 43 * total
            width = x2 - x1
            height = y2 - y1
            if s < width:
                x, y = x1 + s, y1
            elif s < width + height:
                x, y = x2, y1 + s - width
            elif s < 2 * width + height:
                x, y = x2 - (s - width - height), y2
            else:
                x, y = x1, y2 - (s - 2 * width - height)
            i = 30 + index
            item = c.create_oval(x - 6, y - 6, x + 6, y + 6,
                                 fill="#314350", outline="")
            self.render_items[i] = item
        x0, y0 = w / 2 - 96, h / 2 - 100
        for i in range(30):
            row, col = divmod(i, 5)
            x, y = x0 + col * 48, y0 + row * 35
            item = c.create_oval(x - 9, y - 9, x + 9, y + 9,
                                 fill="#314350", outline="")
            self.render_items[i] = item
        self.update_led_colors()

    def update_led_colors(self):
        if self.view != "LEDs" or not self.render_items:
            return
        if not self.preview_canvas.winfo_exists():
            return
        now = time.monotonic() - self.started
        self.events = [event for event in self.events if now - event.at < 2.1]
        if self.device_kind == NINE:
            colors = render_ninekey(self.nine.current_rgb_groups(), self.nine.active_layer(), now, self.events)
        else:
            colors = render(self.project, self.layer, now, self.events)
        for i, item in self.render_items.items():
            if i < len(colors):
                self.preview_canvas.itemconfigure(item, fill=hexrgb(colors[i]))
        return colors

    def upload_lighting(self, *, all_layers=False):
        if self.usb_busy:
            return
        if self.device_kind == NINE:
            from ninekey import RGB_LAYER_NAMES
            slot = self.nine.rgb_slot()
            description = (
                "Alle 9 RGB-Slots des 9-Key werden aktualisiert "
                "(je Zone: Farbe A, Helligkeit, Tempo und QMK-Effekt)."
                if all_layers
                else f"RGB-Slot „{RGB_LAYER_NAMES[slot]}“ wird aufs 9-Key gespeichert."
            )
            if messagebox.askyesno("LEDs aufs 9-Key speichern", description, parent=self.root):
                self.nine.save_leds_to_pad(all_slots=all_layers)
            return
        try:
            prepare_lighting(self.project)
        except (ProtocolError, ValueError, KeyError) as exc:
            messagebox.showerror("LEDs ans Pad", str(exc), parent=self.root)
            return
        layer = None if all_layers else self.layer
        description = ("Die LED-Einstellungen aller neun Layer werden ersetzt."
                       if all_layers else
                       f"Nur Layer {self.project['layers'][layer]['name']} wird gespeichert. Andere Layer bleiben unver\u00e4ndert.")
        if messagebox.askyesno("LEDs auf Pad speichern", description, parent=self.root):
            self.start_upload("LED-Einstellungen", layer=layer)

    def upload_keys(self):
        if self.usb_busy:
            return
        if self.device_kind == NINE:
            if messagebox.askyesno(
                "Belegung auf 9-Key speichern",
                "Tasten, Encoder und zugewiesene Snippets/Makros auf das 9-Key übertragen?",
                parent=self.root,
            ):
                self.nine.save_keys_to_pad()
            return
        if messagebox.askyesno(
            "Belegung auf Pad speichern",
            "Belegungen, Snippets und Makros auf das Pad übertragen und den gewählten Layer aktivieren?",
            parent=self.root,
        ):
            self.start_upload("Tastenbelegung", assignments=True)

    def start_upload(self, title, *, assignments=False, layer=None):
        self.usb_busy = True
        self.upload_project=self.project
        self.upload_manifest=([{"id":l["id"],"name":l["name"]} for l in self.project["layers"]] if assignments else None)
        self.upload_title = title
        self.live_status.set("Live-Vorschau pausiert während der Übertragung")
        self.status.set(f"{title} wird übertragen …")
        self.upload_button.configure(state="disabled")
        self.usb_future = self.usb_worker.submit(
            self.usb.upload, copy.deepcopy(self.project), assignments=assignments, layer=layer)

    def update_live_inputs(self, info, now):
        self.device_status.set(f"{info.status}\n{info.detail}" if info.detail else info.status)
        inputs = info.inputs
        self.slider_inputs=inputs
        if self.slider_dialog is not None and self.slider_dialog.winfo_exists():self.slider_dialog.observe(inputs)
        if inputs is None:
            self.held_keys = 0
            self.pad_layer = None
            self.key_flash_until.clear()
            self.live_status.set(info.status)
            return
        self.held_keys = inputs.held
        # A latched press may already be released by the time USB reports it.
        # Only the held mask is physical live feedback; selection is independent.
        self.key_flash_until.clear()
        triggers = inputs.triggers
        if self.pad_layer is not None and inputs.layer != self.pad_layer:
            triggers |= 1 << (len(TRIGGERS) - 1)
        self.pad_layer = inputs.layer
        if self.view == "LEDs":
            for bit, trigger in enumerate(TRIGGERS):
                if triggers & (1 << bit):
                    self.simulate(trigger, now)
            if inputs.layer != self.layer:
                self.live_status.set(f"Pad auf Layer {inputs.layer}: Vorschau nur in der App")
            elif info.preview:
                self.live_status.set("Live am Pad")
            elif not inputs.preview_allowed:
                self.live_status.set("Pad-Vorschau pausiert · Beleuchtung oder Matrixtester prüfen")
            else:
                self.live_status.set("Pad-Vorschau startet …")
        else:
            self.live_status.set(f"Tastenfeedback aktiv · Pad-Layer {inputs.layer}")

    def animate(self):
        if self.auto_probe is not None and self.auto_probe.done():
            probe, self.auto_probe = self.auto_probe, None
            try:
                found = probe.result()
            except (ImportError, OSError, RuntimeError, ValueError):
                found = None
            if found and getattr(self, "auto_device", False) and not self.usb_busy and self.firmware_future is None:
                if isinstance(found, str) and found in (OMNI, NINE, SPACEMOUSE):
                    self.switch_device(found)
                elif found is True:
                    self.switch_device(NINE if self.device_kind == OMNI else OMNI)
        if self.device_kind == NINE:
            self.nine.poll()
            if self.view == "LEDs":
                self.update_led_colors()
            self.animation_tick = self.root.after(40, self.animate)
            return
        if self.device_kind == SPACEMOUSE:
            self.animation_tick = self.root.after(40, self.animate)
            return
        if self.firmware_future is not None and self.firmware_future.done():
            future,self.firmware_future=self.firmware_future,None
            try:
                backup=future.result()
                self.status.set('Firmware-Build fertig – noch nicht geflasht.')
                self.firmware_status.set('Build fertig: build/OmniPad.uf2 – noch nicht geflasht.')
                messagebox.showinfo('Firmware gebaut',f'UF2 erstellt: {ROOT / "build/OmniPad.uf2"}\n'
                                   f'Sicherung: {backup}\nDas Pad wurde nicht geflasht.',parent=self.root)
            except Exception as error:
                self.status.set('Firmware-Build fehlgeschlagen.')
                self.firmware_status.set('Build fehlgeschlagen – bisherige Vorgabe wiederhergestellt.')
                messagebox.showerror('Firmware-Build',str(error),parent=self.root)
        now = time.monotonic() - self.started
        if self.usb_future is not None and self.usb_future.done():
            future, self.usb_future = self.usb_future, None
            if self.sd_running is not None:
                done, = self.sd_running
                self.sd_running = self.sd_cancel = None
                self.usb_busy = False
                self.update_sd_cancel_button()
                result, error = None, None
                try:
                    result = future.result()
                    self.sd_status.set("Bereit")
                    self.status.set("SD-Operation abgeschlossen")
                except (ImportError, OSError, RuntimeError, ValueError) as exc:
                    error = exc
                    self.sd_status.set(str(exc))
                    self.status.set(str(exc))
                if done is not None:
                    done(result, error)
                if self.view == "SD-Karte":
                    self.sd_page.update_buttons()
            elif self.usb_busy:
                self.usb_busy = False
                if hasattr(self, "upload_button") and self.upload_button.winfo_exists():
                    self.upload_button.configure(state="normal")
                try:
                    self.status.set(future.result())
                    if self.upload_manifest is not None and self.project is self.upload_project:
                        self.project["device_layers"]=self.upload_manifest
                        self.dirty=True
                except InternalMacroCapacityError as exc:
                    self.status.set(str(exc))
                    self.migrate_sd_library(reason=str(exc))
                except (ImportError, OSError, RuntimeError, ValueError) as exc:
                    self.status.set("Übertragung fehlgeschlagen")
                    messagebox.showerror(self.upload_title, str(exc), parent=self.root)
            else:
                self.update_live_inputs(future.result(), now)
        colors = self.update_led_colors() if self.view == "LEDs" else None
        if self.view == "Belegung":
            self.update_key_highlights(now)
        if self.usb_future is None:
            if (
                getattr(self, "auto_device", False)
                and self.usb.connection is None
                and self.auto_probe is None
                and not self.usb_busy
                and time.monotonic() >= getattr(self, "next_auto_probe", 0.0)
            ):
                self.next_auto_probe = time.monotonic() + 1.5
                self.auto_probe = self.usb_worker.submit(self._probe_other_device, self.device_kind)
            self.usb_future = self.usb_worker.submit(self.usb.poll, colors, preview_layer=self.layer,
                                                     reconnect=self.usb_refresh)
            self.usb_refresh = False
        self.animation_tick = self.root.after(40, self.animate)

    def update_key_highlights(self, now):
        for key,button in self.key_buttons.items():
            pressed = key in LIVE_KEYS and self.held_keys & (1 << LIVE_KEYS.index(key))
            background = KEY_FLASH if pressed else ACCENT if key in self.selected_keys else CARD
            if button.cget("bg") != background:
                button.configure(bg=background, fg=TEXT if background == CARD else BG,
                                 activebackground=background,
                                 activeforeground=TEXT if background == CARD else BG)

    def build_keys_page(self):
        content = tk.Frame(self.content, bg=BG)
        content.pack(fill="both", expand=True)
        content.grid_columnconfigure(0, weight=2, minsize=380)
        content.grid_columnconfigure(1, weight=2, minsize=360)
        content.grid_rowconfigure(0, weight=1)
        left = self.card(content)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        is_nine = self.device_kind == NINE
        if is_nine:
            valid_inputs = NINEKEY_INPUTS
            if self.selected_key not in valid_inputs:
                self.selected_key = "K1"
            self.selected_keys = {k for k in self.selected_keys if k in valid_inputs} or {self.selected_key}
            self.selection_status.set(f"{len(self.selected_keys)} Eingaben ausgewählt · Bearbeitung: {self.selected_key}")
            self.frame_header(left, "App-Belegungen · 9-Key",
                              "Alle Tasten, Encoder und QMK-Makros sind im gemeinsamen Profil bearbeitbar.")
        else:
            self.frame_header(left, "App-Belegungen",
                              "Alle Tasten und Layer sind im App-Profil bearbeitbar. "
                              "Layer verwalten findest du neben der Layerauswahl.")
        tk.Label(left, textvariable=self.live_status, bg=PANEL, fg=ACCENT,
                 anchor="w").pack(fill="x")
        self.key_buttons = {}
        matrix = tk.Frame(left, bg=PANEL)
        matrix.pack(fill="x", pady=(8, 14))
        if is_nine:
            for col in range(3):
                matrix.grid_columnconfigure(col, weight=1, uniform="keys")
            for row in range(3):
                matrix.grid_rowconfigure(row, minsize=86)
            for i, name in enumerate(NINEKEY_KEY_NAMES):
                btn = tk.Button(matrix, text=self.key_caption(name), font=("Segoe UI", 9),
                                width=12, height=4, bd=0, relief="flat", justify="center", wraplength=110,
                                bg=ACCENT if self.selected_key == name else CARD,
                                fg=BG if self.selected_key == name else TEXT,
                                command=lambda target=name: self.select_key(target))
                btn.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
                self.key_buttons[name] = btn
        else:
            for col in range(4):
                matrix.grid_columnconfigure(col, weight=1, uniform="keys")
            for row in range(3):
                matrix.grid_rowconfigure(row, minsize=76)
            for i, key in enumerate(LAYER_DATA["physical_keys"]):
                name = f"K{i + 1}"
                btn = tk.Button(matrix, text=self.key_caption(name), font=("Segoe UI", 9),
                                width=10, height=4, bd=0, relief="flat", justify="center", wraplength=95,
                                bg=ACCENT if self.selected_key == name else CARD,
                                fg=BG if self.selected_key == name else TEXT,
                                command=lambda target=name: self.select_key(target))
                btn.grid(row=key["y"], column=key["x"],
                         rowspan=key.get("h", 1), columnspan=key.get("w", 1),
                         sticky="nsew", padx=4, pady=4)
                self.key_buttons[name] = btn
        self.text(left, "Weitere Eingaben", size=13, bold=True).pack(anchor="w", pady=(7, 6))
        extra = tk.Frame(left, bg=PANEL)
        extra.pack(fill="x")
        extra_inputs = (*ROTATION_ACTIONS, "Encoder kurz") if is_nine else (*ROTATION_ACTIONS, "Encoder kurz", *SLIDER_ACTIONS, "K0")
        for index, name in enumerate(extra_inputs):
            button = tk.Button(extra, text=self.key_caption(name), font=("Segoe UI", 9), wraplength=120,
                               bg=ACCENT if self.selected_key == name else CARD,
                               fg=BG if self.selected_key == name else TEXT,
                               relief="flat", padx=5, pady=9,
                               command=lambda target=name: self.select_key(target))
            button.grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)
            self.key_buttons[name] = button
            extra.grid_columnconfigure(index % 3, weight=1)
        right = self.card(content)
        right.grid(row=0, column=1, sticky="nsew")
        self.build_assignment_toolbar(right)
        upload_label = "Belegung & Makros auf 9-Key speichern" if is_nine else "Belegung speichern & aktivieren"
        self.upload_button = ttk.Button(
            right, text=upload_label, command=self.upload_keys,
            state="disabled" if self.usb_busy else "normal")
        self.upload_button.pack(fill="x", pady=(0, 9))
        self.key_scroll = ScrollFrame(right)
        self.key_scroll.pack(fill="both", expand=True)
        self.key_panel = self.key_scroll.body
        for name,button in self.key_buttons.items():
            button.bind('<Button-1>',lambda e,k=name:self.key_selection_event(e,k))
            button.bind('<ButtonRelease-1>',lambda e:'break')
            button.bind('<FocusOut>',self.disarm_direct_capture)
            button.bind('<Control-c>',lambda e:self.copy_selected())
            button.bind('<Control-v>',lambda e:self.paste_selected())
            button.bind('<Delete>',lambda e:self.clear_selected_keys())
            button.bind('<Button-3>',lambda e,k=name:self.show_key_context_menu(e,k))
        self.update_key_panel()
        self.update_key_highlights(time.monotonic() - self.started)

    def stop_direct_capture(self):
        self.disarm_direct_capture()
        if getattr(self, "nine", None) is not None and hasattr(self.nine, "stop_direct_capture"):
            self.nine.stop_direct_capture()
        if self.direct_capture_poll is not None:
            self.root.after_cancel(self.direct_capture_poll)
            self.direct_capture_poll=None
        if self.direct_capture is not None:
            self.direct_capture.close()
            self.direct_capture=None

    def disarm_direct_capture(self,event=None):
        if event is not None and event.widget is not self.direct_capture_widget:return
        if self.direct_capture is not None:
            self.direct_capture.focused=False
            self.direct_capture.drain()
        if self.direct_chord is not None:self.direct_chord.reset()
        self.direct_capture_widget=None

    def arm_direct_capture(self):
        self.disarm_direct_capture()
        if self.view!="Belegung" or len(self.selected_keys)!=1:return
        if self.device_kind != NINE and locked_key(self.layer,self.selected_key,self.selected_gesture):return
        button=self.key_buttons.get(self.selected_key)
        if button is None:return
        button.focus_set()
        from direct_capture import ChordCapture
        from windows_key_capture import WindowsKeyCapture,window_handle
        if self.direct_capture is None:
            try:self.direct_capture=WindowsKeyCapture(window_handle(self.root)).install()
            except OSError as error:
                self.status.set(f"Tastatur-Direkteingabe nicht verfuegbar: {error}")
                return
        self.direct_chord=ChordCapture()
        self.direct_capture_widget=button
        self.direct_capture.focused=True
        self.status.set(f"{self.selected_key} / {self.selected_gesture}: Taste oder Shortcut druecken.")
        if self.direct_capture_poll is None:
            self.direct_capture_poll=self.root.after(12,self.poll_direct_capture)

    def poll_direct_capture(self):
        self.direct_capture_poll=None
        native=self.direct_capture
        if native is None:return
        widget=self.direct_capture_widget
        if widget is None or self.root.focus_get() is not widget:
            self.disarm_direct_capture()
        else:
            for pressed,code,identity,_ in native.drain():
                try:
                    if pressed is None:raise ValueError(code)
                    action=self.direct_chord.feed(pressed,code,identity)
                    if action is not None:
                        self.apply_assignment_action(action)
                        self.status.set(f"{self.selected_key} / {self.selected_gesture}: {action} zugewiesen.")
                except ValueError as error:
                    self.direct_chord.reset();self.status.set(str(error))
        self.direct_capture_poll=self.root.after(12,self.poll_direct_capture)

    def build_assignment_toolbar(self,parent):
        ttk.Checkbutton(parent,text='Mehrfachauswahl (auch Strg/Umschalt + Klick)',variable=self.multi_select).pack(anchor='w')
        row=ttk.Frame(parent);row.pack(fill='x',pady=5)
        ttk.Button(row,text='Auswahl kopieren',command=self.copy_selected).pack(side='left')
        ttk.Button(row,text='Einfügen',command=self.paste_selected).pack(side='left',padx=6)
        ttk.Label(parent,textvariable=self.selection_status).pack(anchor='w',pady=(0,6))
        row=ttk.Frame(parent);row.pack(fill='x',pady=(0,6))
        row.columnconfigure(0,weight=1);row.columnconfigure(1,weight=1)
        ttk.Button(row,text='Ausgewählte leeren',command=self.clear_selected_keys).grid(row=0,column=0,sticky='ew',padx=(0,3))
        ttk.Button(row,text='Layer leeren',command=self.clear_current_layer).grid(row=0,column=1,sticky='ew',padx=(3,0))
        self.undo_clear_button=ttk.Button(row,text='Leeren rückgängig',command=self.undo_clear)
        self.undo_clear_button.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(4,0))
        self.update_clear_undo_button()

    def available_clear_history(self):
        self.clear_history = [
            item for item in self.clear_history
            if item['project'] is self.project and item.get('device', OMNI) == self.device_kind
        ]
        return bool(self.clear_history)

    def update_clear_undo_button(self):
        button=getattr(self,'undo_clear_button',None)
        if button is not None and button.winfo_exists():
            button.configure(state='normal' if self.available_clear_history() else 'disabled')

    def new_assignment_menu(self):
        if self.assignment_menu is not None:self.assignment_menu.destroy()
        self.assignment_menu=tk.Menu(self.root,tearoff=False)
        return self.assignment_menu

    def show_key_context_menu(self,event,key):
        event.widget.focus_set()
        if key not in self.selected_keys:self.select_key(key)
        menu=self.new_assignment_menu()
        menu.add_command(label='Taste leeren',command=lambda:self.clear_bindings(False,{key}))
        if len(self.selected_keys)>1:menu.add_command(label='Ausgewählte Tasten leeren',command=self.clear_selected_keys)
        menu.add_command(label='Aktuellen Layer leeren',command=self.clear_current_layer)
        menu.add_separator()
        menu.add_command(label='Belegungen kopieren',command=self.copy_selected)
        menu.add_command(label='Einfügen',command=self.paste_selected,state='normal' if self.assignment_clipboard else 'disabled')
        menu.add_separator()
        menu.add_command(label='Leeren rückgängig',command=self.undo_clear,state='normal' if self.available_clear_history() else 'disabled')
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
        return 'break'

    def show_layer_context_menu(self,event):
        menu=self.new_assignment_menu()
        menu.add_command(label='Aktuellen Layer leeren',command=self.clear_current_layer)
        menu.add_command(label='Leeren rückgängig',command=self.undo_clear,state='normal' if self.available_clear_history() else 'disabled')
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
        return 'break'

    def refresh_cleared_assignments(self):
        self.selected_gesture=GESTURES[0]
        self.mark_changed()
        if self.view=='Belegung':
            self.refresh_key_captions();self.update_key_panel();self.update_clear_undo_button()

    def clear_selected_keys(self):
        self.clear_bindings(False)
        return 'break'

    def clear_current_layer(self):
        self.clear_bindings(True)
        return 'break'

    def clear_bindings(self,whole_layer,keys=None):
        if self.device_kind == NINE:
            layer_idx = self.nine.active_layer()
            layer_name = NINEKEY_LAYER_NAMES[layer_idx]
            if whole_layer and not messagebox.askyesno(
                'Layer leeren',
                f'Alle Tasten- und Encoderbelegungen im 9-Key-Layer „{layer_name}“ leeren?\n'
                'Belegungen können über „Leeren rückgängig“ wiederhergestellt werden.',
                parent=self.root,
            ):
                return
            snap = self.nine.clear_bindings(whole_layer, self.selected_keys if keys is None else keys)
            if snap:
                self.available_clear_history()
                self.clear_history.append({'project': self.project, 'device': NINE, 'snapshot': snap})
                self.clear_history = self.clear_history[-20:]
                self.update_clear_undo_button()
            self.status.set(
                (f'9-Key-Layer „{layer_name}“ geleert.' if whole_layer else 'Auswahl geleert.')
                if snap else 'Die Belegungen sind bereits leer.'
            )
            return
        layer=self.project['layers'][self.layer]
        if whole_layer and not messagebox.askyesno('Layer leeren',
                f'Alle Tasten-, Encoder- und Reglerbelegungen im Layer „{layer["name"]}“ leeren?\n'
                'Name und Licht bleiben erhalten. Leeren rückgängig stellt die Belegungen wieder her.',parent=self.root):return
        before=copy.deepcopy(layer)
        try:
            if whole_layer:clear_layers(self.project,[self.layer]);count=len(INPUTS)
            else:count=clear_assignments(self.project,self.layer,self.selected_keys if keys is None else keys)
        except ValueError as error:
            messagebox.showerror('Belegungen leeren',str(error),parent=self.root);return
        changes=assignment_changes(before,layer)
        if changes:
            self.available_clear_history()
            self.clear_history.append({'project':self.project,'layer':layer['id'],'changes':changes})
            self.clear_history=self.clear_history[-20:]
            self.refresh_cleared_assignments()
        self.status.set((f'Layer „{layer["name"]}“ geleert.' if whole_layer else f'{count} Eingaben geleert.') if changes else 'Die Belegungen sind bereits leer.')

    def undo_clear(self):
        if not self.available_clear_history():return
        item=self.clear_history[-1]
        if item.get('device') == NINE:
            self.clear_history.pop()
            self.nine.restore_clear(item['snapshot'])
            self.update_clear_undo_button()
            self.status.set('Leeren rückgängig gemacht.')
            return
        index=next((i for i,layer in enumerate(self.project['layers']) if layer['id']==item['layer']),None)
        if index is None:
            self.clear_history.pop();self.update_clear_undo_button()
            messagebox.showinfo('Leeren rückgängig','Der betroffene Layer wurde inzwischen gelöscht.',parent=self.root);return
        candidate=copy.deepcopy(self.project)
        try:
            from model import validate
            undo_assignment_changes(candidate['layers'][index],item['changes'])
            validate(candidate)
        except ValueError as error:
            messagebox.showinfo('Leeren rückgängig',str(error),parent=self.root);return
        undo_assignment_changes(self.project['layers'][index],item['changes'])
        self.clear_history.pop();self.layer=index;self.project['active_layer']=index
        self.refresh_layer_choices();self.refresh_cleared_assignments()
        self.status.set('Leeren rückgängig gemacht.')

    def key_selection_event(self,event,key):
        event.widget.focus_set()
        self.select_key(key,add=bool(event.state&4) or self.multi_select.get(),extend=bool(event.state&1))
        self.arm_direct_capture()
        return 'break'

    def copy_selected(self):
        if self.device_kind == NINE:
            try:
                self.assignment_clipboard = self.nine.copy_keys(self.selected_keys)
                self.status.set(f'{len(self.assignment_clipboard)} Belegungen kopiert. Zieltasten wählen und Einfügen.')
            except ValueError as error:
                messagebox.showerror('Belegungen kopieren', str(error), parent=self.root)
            return 'break'
        try:
            self.assignment_clipboard=copy_assignments(self.project,self.layer,self.selected_keys)
            self.status.set(f'{len(self.assignment_clipboard)} Belegungen kopiert. Ziel-Layer und Tasten auswählen, dann Einfügen.')
        except ValueError as error:messagebox.showerror('Belegungen kopieren',str(error),parent=self.root)
        return 'break'

    def paste_selected(self):
        if self.device_kind == NINE:
            try:
                self.nine.paste_keys(self.selected_keys, self.assignment_clipboard)
                self.status.set('Belegungen eingefügt.')
            except ValueError as error:
                messagebox.showerror('Belegungen einfügen', str(error), parent=self.root)
            return 'break'
        try:
            count=paste_assignments(self.project,self.layer,self.selected_keys,self.assignment_clipboard)
            self.mark_changed();self.refresh_key_captions();self.update_key_panel()
            self.status.set(f'{count} Belegungen eingefügt (Reihenfolge K1–K10, Encoder, Regler, K0).')
        except ValueError as error:messagebox.showerror('Belegungen einfügen',str(error),parent=self.root)
        return 'break'

    def key_caption(self, key):
        if self.device_kind == NINE:
            return f"{key}\n{self.nine.display_label(key, short=True)}"
        mode, rows = key_display_state(self.project, self.layer, key)
        shown = [(g, label) for g, label in rows if label != NO_ACTION]
        if not shown:
            return key + "\n" + NO_ACTION
        lines = []
        for g, label in shown[:3]:
            prefix = "" if mode == "Direkt" and len(rows) == 1 else g + ": "
            short = label.replace("Momentary Layer: ", "MO ").replace("Layer: ", "> ")
            lines.append(prefix + (short if len(short) <= 13 else short[:12] + "..."))
        if len(shown) > 3:
            lines[-1] += " +"
        return key + "\n" + "\n".join(lines)

    def refresh_key_captions(self):
        for key, button in self.key_buttons.items():
            button.configure(text=self.key_caption(key))

    def select_key(self, key, *, add=False,extend=False):
        inputs = NINEKEY_INPUTS if self.device_kind == NINE else INPUTS
        if extend:
            a,b=sorted((inputs.index(self.selected_key),inputs.index(key)))
            self.selected_keys.update(inputs[a:b+1])
        elif add:
            if key in self.selected_keys and len(self.selected_keys)>1:self.selected_keys.remove(key)
            else:self.selected_keys.add(key)
        else:self.selected_keys={key}
        if key not in self.selected_keys:key=next(k for k in inputs if k in self.selected_keys)
        self.selection_status.set(f'{len(self.selected_keys)} Eingaben ausgewählt · Bearbeitung: {key}')
        self.selected_key = key
        self.selected_gesture = GESTURES[0]
        self.update_key_panel()
        self.update_key_highlights(time.monotonic() - self.started)

    def update_key_panel(self):
        body = self.key_panel
        for child in body.winfo_children():
            child.destroy()
        key = self.selected_key
        self.frame_header(body, key)
        if self.device_kind == NINE:
            self.text(
                body,
                "Taste anklicken, dann PC-Taste oder Kombination drücken. "
                "Kopieren/Einfügen der Belegungen über die Toolbar.",
                color=MUTED, size=9, wrap=315,
            ).pack(anchor="w", pady=(0, 8))
            layer_dict = self.nine.current_layer_dict()
            current_val = self.nine.get_input_value(layer_dict, key)
            self.text(body, "Belegung - Direkt", color=ACCENT, bold=True).pack(anchor="w", pady=(3, 5))
            overview = tk.Frame(body, bg=PANEL)
            overview.pack(fill="x", pady=(0, 9))
            overview.grid_columnconfigure(1, weight=1)
            tk.Label(overview, text="1×", bg=PANEL, fg=MUTED, anchor="w").grid(row=0, column=0, sticky="w", padx=(0, 7))
            tk.Label(overview, text=self.nine.display_label(key, short=False), bg=PANEL, fg=TEXT,
                     anchor="w", justify="left", wraplength=240).grid(row=0, column=1, sticky="w", pady=2)
            self.text(body, "9-Key Hardware nutzt direkte QMK-Tastencodes oder Firmware Tap Dance.",
                      color=MUTED, size=9, wrap=315).pack(anchor="w", pady=(0, 8))
            categories, self.action_options, category, selected = self.nine.categories_and_actions(current_val)
            self.text(body, "Aktion", color=MUTED, size=10).pack(anchor="w")
            action_category = ttk.Combobox(body, values=tuple(categories), state="readonly")
            action_category.set(category)
            action_category.pack(fill="x", pady=(3, 4))
            self.key_action = tk.StringVar(value=selected)
            picker = ttk.Combobox(body, textvariable=self.key_action, state="readonly")
            def filter_nine_choices(_=None):
                picker.configure(values=categories[action_category.get()])
            filter_nine_choices()
            action_category.bind("<<ComboboxSelected>>", filter_nine_choices)
            picker.pack(fill="x")
            picker.bind("<<ComboboxSelected>>", self.write_action)
            entry = next(
                (e for e in self.project.get("library", []) if current_val == LIBRARY_PREFIX + e["id"]),
                None,
            )
            if entry:
                label = 'Öffnen bearbeiten …' if entry.get('launcher') else 'Ablauf bearbeiten …' if entry.get('workflow') else 'Eintrag bearbeiten …'
                ttk.Button(body, text=label, command=lambda: self.edit_assigned_entry(entry=entry)).pack(fill='x', pady=(10, 3))
                ttk.Button(body, text='Eigene Kopie für diese Taste bearbeiten …', command=lambda: self.edit_assigned_entry(entry=entry, duplicate=True)).pack(fill='x', pady=3)
            ttk.Button(body, text='Text-Snippet für diese Taste …', command=lambda: self.edit_assigned_entry(kind='text')).pack(fill='x', pady=(8, 3))
            ttk.Button(body, text='Makro für diese Taste aufnehmen …', command=lambda: self.edit_assigned_entry(kind='macro')).pack(fill='x', pady=3)
            ttk.Button(body, text='App / URL / Vorlage für diese Taste …', command=lambda: self.edit_assigned_entry(kind='launch')).pack(fill='x', pady=3)
            ttk.Button(body, text='Erweitertes Makro für diese Taste …', command=lambda: self.edit_assigned_entry(kind='workflow')).pack(fill='x', pady=3)
            self.key_scroll.bind_contents()
            return
        self.text(body,"Taste anklicken, dann PC-Taste oder Kombination druecken. "
                       "Bei Tap Dance zuerst die Geste waehlen. Kopieren/Einfuegen der Belegungen ueber die Toolbar.",
                  color=MUTED,size=9,wrap=315).pack(anchor="w",pady=(0,8))
        if key in SLIDER_ACTIONS:
            ttk.Button(body,text='Regler kalibrieren …',command=self.calibrate_slider).pack(fill='x',pady=3)
            ttk.Button(body,text='Lautstärke (voller Bereich) belegen',command=self.slider_volume_binding).pack(fill='x',pady=3)
        display_mode, display_rows = key_display_state(self.project, self.layer, key)
        fixed = fixed_key_code(self.layer, key)
        if fixed and display_mode == "Tap Dance" and self.selected_gesture == GESTURES[0]:
            self.selected_gesture = GESTURES[1]
        self.text(body, "Belegung - " + display_mode, color=ACCENT, bold=True).pack(anchor="w", pady=(3, 5))
        overview = tk.Frame(body, bg=PANEL)
        overview.pack(fill="x", pady=(0, 9))
        overview.grid_columnconfigure(1, weight=1)
        for i, (gesture, label) in enumerate(display_rows):
            caption = f"Schritt {i+1}" if display_mode == "Durchschalten" else gesture
            editable = (gesture in GESTURES and not locked_key(self.layer, key, gesture)
                        and (not fixed or display_mode == "Tap Dance"))
            if editable:
                tk.Button(overview, text=caption, width=9, bd=0, bg=ACCENT if gesture == self.selected_gesture else CARD,
                          fg=BG if gesture == self.selected_gesture else TEXT,
                          command=lambda g=gesture: self.select_gesture(g)).grid(row=i, column=0, sticky="ew", padx=(0, 7), pady=2)
            else:
                tk.Label(overview, text=caption, bg=PANEL, fg=MUTED, anchor="w").grid(row=i, column=0, sticky="w")
            tk.Label(overview, text=label, bg=PANEL, fg=TEXT, anchor="w", justify="left",
                     wraplength=240).grid(row=i, column=1, sticky="w", pady=2)
        self.key_scroll.bind_contents()
        if key in KEY_NAMES:
            index = int(key[1:]) - 1
            source = display_rows[0][1] if fixed else layer_spec(self.project,self.layer)["keys"][index]["tap"]
            self.text(body, f"Werkseinstellung: {source}",
                      color=MUTED, wrap=320).pack(anchor="w", pady=(8, 15))
            if fixed:
                self.text(body, "Die Grundfunktion ist fest. Zusatzgesten gelten bei alleiniger "
                          "Betätigung am OmniPad. Halten löst beim Loslassen aus.",
                          color=ACCENT, size=9, wrap=315).pack(anchor="w", pady=(0, 8))
        target = self.edit_target()
        slots = target["actions"].get(key, {})
        gestures = GESTURES[:1]
        mode = "Direkt"
        if key in BUTTON_NAMES:
            self.text(body, "Tastenmodus", color=MUTED, size=10).pack(anchor="w")
            mode = display_mode
            mode_picker = ttk.Combobox(body, values=KEY_MODES[:2] if fixed else KEY_MODES, state="readonly")
            mode_picker.set(mode)
            mode_picker.pack(fill="x", pady=(3, 10))
            mode_picker.bind("<<ComboboxSelected>>", lambda _: self.change_key_mode(mode_picker.get()))
            gestures = GESTURES[:(1, 5, 4)[KEY_MODES.index(mode)]]
            if mode == "Tap Dance":
                self.text(body, "Halte-/Tippzeit (ms)", color=MUTED, size=10).pack(anchor="w")
                current_term = target.get("key_terms", {}).get(key, 180)
                self.key_term = tk.StringVar(value=str(current_term))
                term_row = tk.Frame(body, bg=PANEL)
                term_row.pack(fill="x", pady=(3, 4))
                term_spin = ttk.Spinbox(term_row, from_=80, to=2000, increment=20, textvariable=self.key_term,
                                        width=7, command=self.write_key_term)
                term_spin.pack(side="left")
                term_spin.bind("<Return>", lambda _: self.write_key_term())
                term_spin.bind("<FocusOut>", lambda _: self.write_key_term())
                ttk.Button(term_row, text="Auf Layer anwenden", command=self.apply_key_term_to_layer).pack(side="left", padx=(8, 0))
                self.text(body, "Ab dieser Dauer gilt ein Druck als Halten (Standard bisher: 180 ms, empfohlen: 300–450 ms).",
                          color=MUTED, size=9, wrap=315).pack(anchor="w", pady=(0, 8))
        if self.selected_gesture not in gestures:
            self.selected_gesture = GESTURES[0]
        if locked_key(self.layer, key, self.selected_gesture):
            self.key_scroll.bind_contents()
            return
        if len(gestures) > 1 and not fixed:
            hint = ("Je Druck der nächste belegte Schritt." if mode == "Durchschalten" else
                    "Eine eigene Aktion für jede Anzahl von Tipps oder für Halten.")
            self.text(body, hint, color=MUTED, size=9).pack(anchor="w")
        current = slots.get(self.selected_gesture, LEGACY_EMPTY)
        if current == LEGACY_EMPTY:
            current = (DEFAULT_ACTION if dict(display_rows).get(self.selected_gesture, NO_ACTION) != NO_ACTION
                       else NO_ACTION)
        layer_options={"Zur letzten Layer":"Zur letzten Layer",**{"Layer: "+l["name"]:"Layer: "+l["id"] for l in self.project["layers"]}}
        momentary_options={"Momentary Layer: "+l["name"]:"Momentary Layer: "+l["id"] for l in self.project["layers"]}
        self.action_options={name:name for name in project_actions(self.project["layers"])
                             if not name.startswith(("Layer: ","Momentary Layer: "))}
        self.action_options.update(layer_options)
        self.action_options.update(momentary_options)
        categories = {"Tasten": (*LETTERS, *NUMBERS, *FUNCTIONS, *NAVIGATION),
                      "Tastatur-Direkteingabe":tuple(n for n in self.action_options if n.startswith("Tastatur: ")),
                      "Weitere Werkbelegungen":tuple(FACTORY_ACTIONS), "Medien": tuple(MEDIA), "Shortcuts": tuple(SHORTCUTS), "Maus": tuple(MOUSE),
                      "Layerwechsel": tuple(layer_options), "System": tuple(SYSTEM_ACTIONS), "Makros": [], "Text-Snippets": [], "Öffnen": [], "Erweiterte Makros": []}
        if momentary_allowed(key, mode, self.selected_gesture, fixed):
            categories["Momentary Layer"] = tuple(momentary_options)
            self.text(body, "Momentary Layer: Ziel-Layer nur solange die Taste gehalten wird. "
                      "Loslassen kehrt zum vorherigen Layer zurück.",
                      color=MUTED, size=9, wrap=315).pack(anchor="w", pady=(4, 8))
        for index, entry in enumerate(self.project.get("library", []), 1):
            category = "Erweiterte Makros" if entry.get('workflow') else "Öffnen" if entry.get('launcher') else "Text-Snippets" if entry["kind"] == "text" else "Makros"
            display = f"{index}. {entry['name']}"
            categories[category].append(display)
            self.action_options[display] = LIBRARY_PREFIX + entry["id"]
        selected = next((label for label, value in self.action_options.items() if value == current), DEFAULT_ACTION)
        category = next((name for name, options in categories.items() if selected in options), "Tasten")
        self.text(body, "Aktion", color=MUTED, size=10).pack(anchor="w")
        action_category = ttk.Combobox(body, values=tuple(categories), state="readonly")
        action_category.set(category)
        action_category.pack(fill="x", pady=(3, 4))
        self.key_action = tk.StringVar(value=selected)
        picker = ttk.Combobox(body, textvariable=self.key_action, state="readonly")
        def filter_choices(_=None):
            picker.configure(values=(DEFAULT_ACTION, NO_ACTION, *categories[action_category.get()]))
        filter_choices()
        action_category.bind("<<ComboboxSelected>>", filter_choices)
        picker.pack(fill="x")
        picker.bind("<<ComboboxSelected>>", self.write_action)
        entry=next((e for e in self.project.get('library',[]) if current=='library:'+e['id']),None)
        if entry:
            label='Öffnen bearbeiten …' if entry.get('launcher') else 'Ablauf bearbeiten …' if entry.get('workflow') else 'Eintrag bearbeiten …'
            ttk.Button(body,text=label,command=lambda:self.edit_assigned_entry(entry=entry)).pack(fill='x',pady=(10,3))
            ttk.Button(body,text='Eigene Kopie für diese Taste bearbeiten …',command=lambda:self.edit_assigned_entry(entry=entry,duplicate=True)).pack(fill='x',pady=3)
        ttk.Button(body,text='Text-Snippet für diese Taste …',command=lambda:self.edit_assigned_entry(kind='text')).pack(fill='x',pady=(8,3))
        ttk.Button(body,text='Makro für diese Taste aufnehmen …',command=lambda:self.edit_assigned_entry(kind='macro')).pack(fill='x',pady=3)
        ttk.Button(body,text='App / URL / Vorlage für diese Taste …',command=lambda:self.edit_assigned_entry(kind='launch')).pack(fill='x',pady=3)
        ttk.Button(body,text='Erweitertes Makro für diese Taste …',command=lambda:self.edit_assigned_entry(kind='workflow')).pack(fill='x',pady=3)
        self.key_scroll.bind_contents()

    def edit_assigned_entry(self,entry=None,kind=None,duplicate=False):
        if duplicate:
            entry=copy.deepcopy(entry);entry['id']=uuid4().hex;entry['name']+=' (Kopie)'
        if self.device_kind == NINE:
            ctx = (self.project, NINE, self.nine.active_layer(), self.selected_key)
            def store_nine(value):
                if self.project is not ctx[0]:
                    return False
                if self.store_library_entry(value) is False:
                    return False
                self.device_kind = NINE
                self.nine.set_active_layer(ctx[2])
                self.selected_key = ctx[3]
                self.selected_keys = {ctx[3]}
                self.refresh_layer_choices()
                self.show('Belegung')
                return self.nine.apply_assignment({ctx[3]}, LIBRARY_PREFIX + value['id'])
            self.open_entry_editor(kind or entry['kind'], store_nine, entry)
            return
        context=(self.project,self.project['layers'][self.layer]['id'],self.selected_key,self.selected_gesture)
        def store(value):
            if self.project is not context[0]:return False
            index=next((i for i,l in enumerate(self.project['layers']) if l['id']==context[1]),None)
            if index is None:return False
            if self.store_library_entry(value) is False:return False
            self.layer=index;self.project['active_layer']=index;self.selected_key=context[2];self.selected_gesture=context[3]
            self.refresh_layer_choices();self.show('Belegung')
            label=next(label for label,action in self.action_options.items() if action=='library:'+value['id'])
            self.key_action.set(label);self.write_action();return True
        self.open_entry_editor(kind or entry['kind'],store,entry)

    def open_entry_editor(self,kind,on_save,entry=None):
        if kind=='workflow' or entry and entry.get('workflow'):
            from workflow_editor import WorkflowEditor
            return WorkflowEditor(self,on_save,entry)
        if kind=='launch' or entry and entry.get('launcher'):
            from launch_editor import LaunchEditor
            return LaunchEditor(self,on_save,entry)
        return LibraryEditor(self,kind,on_save,entry)

    def change_key_mode(self, mode):
        target = self.edit_target()
        old_mode, old_rows = key_display_state(self.project, self.layer, self.selected_key)
        slots = target["actions"].setdefault(self.selected_key, {})
        if self.selected_key not in target.get("key_modes", {}) and all(v == LEGACY_EMPTY for v in slots.values()):
            for gesture, label in old_rows:
                if label != NO_ACTION:
                    slots[gesture] = DEFAULT_ACTION
        target.setdefault("key_modes", {})[self.selected_key] = mode
        if mode == "Tap Dance" and self.selected_key not in target.get("key_terms", {}):
            target.setdefault("key_terms", {})[self.selected_key] = 350
        self.selected_gesture = GESTURES[0]
        self.mark_changed()
        self.refresh_key_captions()
        self.update_key_panel()

    def write_key_term(self):
        if not hasattr(self, "key_term") or self.selected_key not in BUTTON_NAMES:
            return None
        try:
            value = int(self.key_term.get().strip())
        except ValueError:
            return None
        value = max(80, min(2000, value))
        self.key_term.set(str(value))
        target = self.edit_target()
        if target.get("key_terms", {}).get(self.selected_key) != value:
            target.setdefault("key_terms", {})[self.selected_key] = value
            self.mark_changed()
        return value

    def apply_key_term_to_layer(self):
        value = self.write_key_term()
        if value is None:
            return
        terms = self.edit_target().setdefault("key_terms", {})
        for name in BUTTON_NAMES:
            terms[name] = value
        self.mark_changed()

    def select_gesture(self, gesture):
        self.selected_gesture = gesture
        self.update_key_panel()
        self.arm_direct_capture()

    def write_action(self, _event=None):
        self.apply_assignment_action(self.action_options[self.key_action.get()])

    def apply_assignment_action(self, action):
        if self.device_kind == NINE:
            targets = {k for k in self.selected_keys if k in NINEKEY_INPUTS} or {self.selected_key}
            self.nine.apply_assignment(targets, action)
            return
        key = self.selected_key
        if locked_key(self.layer, key, self.selected_gesture):
            return
        target = self.edit_target()
        slots = target["actions"].setdefault(key, {})
        if key in BUTTON_NAMES and key not in target.get("key_modes", {}) and all(v == LEGACY_EMPTY for v in slots.values()):
            mode, rows = key_display_state(self.project, self.layer, key)
            target.setdefault("key_modes", {})[key] = mode
            for gesture, label in rows:
                if label != NO_ACTION:
                    slots[gesture] = DEFAULT_ACTION
        slots[self.selected_gesture] = action
        self.mark_changed()
        self.refresh_key_captions()
        self.update_key_panel()

    def build_library_page(self):
        panel = self.card(self.content)
        panel.pack(fill="both", expand=True)
        self.frame_header(panel, "Snippetbibliothek",
                          "Textbausteine und Tastensequenzen stehen in der Aktionsauswahl bereit.")
        tools = tk.Frame(panel, bg=PANEL)
        tools.pack(fill="x", pady=(0, 10))
        for text, command in (
            ("Text-Snippet anlegen", lambda: self.edit_library_entry("text")),
            ("Makro aufnehmen", lambda: self.edit_library_entry("macro")),
            ("Textdatei als Snippet", self.import_text_snippet),
            ("Bearbeiten", self.edit_library_entry),
            ("Löschen", self.delete_library_entry),
        ):
            ttk.Button(tools, text=text, command=command).pack(side="left", padx=(0, 6))
        launch_tools=tk.Frame(panel,bg=PANEL);launch_tools.pack(fill='x',pady=(0,8))
        ttk.Button(launch_tools,text='App, URL oder GIMP-Vorlage anlegen',command=lambda:self.edit_library_entry('launch')).pack(side='left')
        ttk.Button(launch_tools,text='Erweitertes Makro anlegen',command=lambda:self.edit_library_entry('workflow')).pack(side='left',padx=8)
        is_nine = self.device_kind == NINE
        if is_nine:
            self.text(
                panel,
                "Auf dem 9-Key werden zugewiesene Snippets/Makros beim Speichern der Belegung "
                "als QMK Dynamic Macro (M0–M15, ~3,5 KB EEPROM) übertragen.",
                color=MUTED, size=9, wrap=700,
            ).pack(anchor="w", pady=(0, 8))
        else:
            storage = tk.Frame(panel, bg=PANEL)
            storage.pack(fill="x", pady=(0, 10))
            ttk.Button(storage, text="Auf SD sichern", command=self.sync_sd_library).pack(side="left", padx=(0, 6))
            ttk.Button(storage, text="Vorhandene Einträge auf SD migrieren",
                       command=self.migrate_sd_library).pack(side="left", padx=(0, 6))
            self.library_cancel_button = ttk.Button(storage, text="SD-Transfer abbrechen", command=self.cancel_sd_job)
            self.library_cancel_button.pack(side="left")
            self.update_sd_cancel_button()
            ttk.Label(panel, textvariable=self.sd_status, wraplength=700).pack(anchor="w", pady=(0, 8))
        rows = tk.Frame(panel, bg=PANEL)
        rows.pack(fill="both", expand=True)
        self.library_list = ttk.Treeview(rows, columns=("kind", "storage"), selectmode="browse")
        self.library_list.heading("#0", text="Name")
        self.library_list.heading("kind", text="Typ")
        self.library_list.heading("storage", text="QMK Slot" if is_nine else "Speicherziel")
        self.library_list.column("storage", width=135 if is_nine else 115, stretch=False)
        self.library_list.column("kind", width=160, stretch=False)
        scrollbar = ttk.Scrollbar(rows, command=self.library_list.yview)
        self.library_list.configure(yscrollcommand=scrollbar.set)
        self.library_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        for entry in self.project.get("library", []):
            if is_nine:
                slot = self.nine.slot_for_entry(entry["id"])
                target_label = f"Slot M{slot}" if slot is not None else "Bei Zuweisung"
            else:
                target_label = "SD-Karte" if entry.get("storage") == "sd" else "Intern"
            self.library_list.insert("", "end", iid=entry["id"], text=entry["name"],
                                     values=("Erweitertes Makro" if entry.get('workflow') else "Öffnen-Aktion" if entry.get('launcher') else "Text-Snippet" if entry["kind"] == "text" else "Makro",
                                             target_label))
        if self.selected_entry and self.library_list.exists(self.selected_entry):
            self.library_list.selection_set(self.selected_entry)
        self.library_list.bind("<Double-Button-1>", lambda _: self.edit_library_entry())

    def import_text_snippet(self):
        filename = filedialog.askopenfilename(parent=self.root, filetypes=[("Textdateien", "*.txt"), ("Alle", "*.*")])
        if not filename:
            return
        path = Path(filename)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Textdatei", str(exc), parent=self.root)
            return
        entry = {"id": uuid4().hex, "name": path.stem, "kind": "text", "text": text, "storage": "sd"}
        LibraryEditor(self, "text", self.store_library_entry, entry)

    def restore_sd_entry(self, project, entry):
        if self.project is not project:
            self.sd_status.set("Das Projekt wurde gewechselt. Bitte den Eintrag erneut übernehmen.")
            return
        existing = next((item for item in project.get("library", []) if item["id"] == entry["id"]), None)
        if existing is not None and existing != entry:
            entry["id"] = uuid4().hex
        if entry.get('workflow'):
            self.open_entry_editor('workflow',self.store_library_entry,entry)
            self.sd_status.set('Ablauf geöffnet. Layerziele prüfen und mit Übernehmen speichern.')
            return
        if self.store_library_entry(entry) is False:
            self.sd_status.set('Der Eintrag konnte nicht übernommen werden.');return
        self.sd_status.set(f"„{entry['name']}“ ist in der Snippetbibliothek verfügbar.")

    def sync_sd_library(self):
        entries = [copy.deepcopy(entry) for entry in self.project.get("library", []) if entry.get("storage") == "sd"]
        if not entries:
            self.sd_status.set("Markiere zuerst einen Bibliothekseintrag zum Speichern auf SD.")
            return

        def done(count, error):
            if not error:
                self.sd_status.set(f"{count} Einträge auf SD gesichert.")

        self.start_sd_job("Bibliothek wird auf SD gesichert",
                          lambda usb, cancel: usb.sync_sd_library(entries, cancel), done, cancellable=True)

    def migrate_sd_library(self, *, reason=None):
        question = ("Die Bibliothek und gespeicherte Pad-Makros auf SD kopieren und "
                    "die Tastenbelegung entsprechend aktualisieren? Die lokalen Einträge "
                    "und die internen Makrodaten bleiben erhalten.")
        if reason:
            question = f"{reason}\n\n{question}"
        if self.usb_busy or not messagebox.askyesno(
            "Auf SD migrieren", question, default="yes" if reason else "no", parent=self.root,
        ):
            return
        original = self.project
        snapshot = copy.deepcopy(original)
        migrated = copy.deepcopy(original)
        for entry in migrated.get("library", []):
            entry["storage"] = "sd"

        def done(result, error):
            if error:
                messagebox.showerror("Auf SD migrieren", str(error), parent=self.root)
                return
            if self.project is original and original.get("library") == snapshot.get("library"):
                original["library"] = migrated.get("library", [])
                self.mark_changed()
                if self.view == "Snippets & Makros":
                    self.build_page()
                self.status.set(result)
                self.sd_status.set("Migration abgeschlossen. Projekt lokal speichern.")
            else:
                self.sd_status.set("Das Pad wurde aktualisiert. Die geänderte lokale Bibliothek ist erhalten.")

        self.start_sd_job("Einträge werden auf SD migriert", lambda usb, cancel:
                          usb.upload_assignments(migrated, migrate_sd=True, cancel=cancel),
                          done, cancellable=True)

    def get_library_entry(self):
        selected = self.library_list.selection()
        return next((item for item in self.project.get("library", []) if item["id"] in selected), None)

    def edit_library_entry(self, kind=None):
        entry = None if kind else self.get_library_entry()
        if kind or entry:self.open_entry_editor(kind or entry['kind'],self.store_library_entry,entry)

    def store_library_entry(self, entry):
        candidate=copy.deepcopy(self.project)
        entries=candidate.setdefault('library',[])
        old=next((i for i,e in enumerate(entries) if e['id']==entry['id']),None)
        if old is None:entries.append(entry)
        else:entries[old]=entry
        try:
            from model import validate
            validate(candidate)
        except ValueError as error:
            messagebox.showerror('Bibliothekseintrag',str(error),parent=self.root);return False
        entries = self.project.setdefault("library", [])
        for index, old in enumerate(entries):
            if old["id"] == entry["id"]:
                entries[index] = entry
                break
        else:
            entries.append(entry)
        self.selected_entry = entry["id"]
        self.mark_changed()
        self.build_page()
        return True

    def delete_library_entry(self):
        entry = self.get_library_entry()
        if entry is None:
            return
        token = LIBRARY_PREFIX + entry["id"]
        if any(token in slots.values() for layer in self.project["layers"]
               for slots in layer["actions"].values()) or any(
                   token in layer.get("actions", {}).values()
                   for layer in self.project.get("ninekey", {}).get("layers", [])
               ):
            messagebox.showinfo("Snippetbibliothek", "Entferne zuerst die zugehörigen Belegungen.",
                                parent=self.root)
            return
        if messagebox.askyesno("Snippetbibliothek", f"„{entry['name']}“ löschen?", parent=self.root):
            self.project["library"].remove(entry)
            self.nine.prune_deleted_entry(entry["id"])
            self.selected_entry = None
            self.mark_changed()
            self.build_page()

    def build_display_page(self):
        if self.device_kind == NINE:
            area = tk.Frame(self.content, bg=BG)
            area.pack(fill="both", expand=True)
            area.grid_columnconfigure(0, weight=1)
            area.grid_columnconfigure(1, weight=2)
            area.grid_rowconfigure(0, weight=1)
            left = self.card(area)
            left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
            self.frame_header(left, "9-Key OLED 128×32", "Standard-Startseite nach dem Booten wählen.")
            current_view = self.nine.oled_view()
            descriptions = {
                "Keys": "Zeigt die aktuellen 9 Tastenbelegungen und Layer-Kürzel.",
                "Tap Dance": "Zeigt die Tap-Dance-Belegungen und Mehrfachtipp-Ziele.",
                "RGB Help": "Zeigt die Kurzhilfe für RGB-Zonen, Farben und Effekte.",
                "System Help": "Zeigt Encoder-, Reset- und Systemfunktionen.",
            }
            def choose_oled(index: int):
                self.nine.ensure_state()["oled_view"] = index
                self.mark_changed()
                self.build_page()
            for idx, page_name in enumerate(NINEKEY_OLED_PAGES):
                tk.Button(
                    left, text=page_name, bd=0, anchor="w", padx=13, pady=13,
                    bg=ACCENT if current_view == idx else CARD,
                    fg=BG if current_view == idx else TEXT,
                    command=lambda i=idx: choose_oled(i),
                ).pack(fill="x", pady=4)
            right = self.card(area)
            right.grid(row=0, column=1, sticky="nsew")
            selected_name = NINEKEY_OLED_PAGES[current_view]
            self.frame_header(right, f"OLED-Startseite: {selected_name}",
                              "Wird über VIA Custom Channel 1 im 9-Key EEPROM gespeichert.")
            self.text(right, descriptions.get(selected_name, ""), color=MUTED, wrap=490).pack(anchor="w", pady=(8, 16))
            self.upload_button = ttk.Button(
                right,
                text="Als Standard-Startseite auf 9-Key speichern",
                command=lambda: self.nine.save_oled_to_pad(self.nine.oled_view()),
                state="disabled" if self.usb_busy else "normal",
            )
            self.upload_button.pack(anchor="w")
            tk.Label(right, textvariable=self.live_status, bg=PANEL, fg=ACCENT,
                     anchor="w").pack(fill="x", pady=(16, 0))
            return
        self.screen = getattr(self, "screen", SCREENS[0])
        area = tk.Frame(self.content, bg=BG)
        area.pack(fill="both", expand=True)
        area.grid_columnconfigure(0, weight=1)
        area.grid_columnconfigure(1, weight=2)
        area.grid_rowconfigure(0, weight=1)
        left = self.card(area)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.frame_header(left, "Feste Firmware-Seiten", "Nur SVG-Vorlagen auswählen.")
        screen_titles = {"active-layer": "Aktiver Layer / Layermap",
                         "layer-list": "Layerliste", "matrix-tester": "Matrixtester",
                         "settings": "Settings"}
        for key in SCREENS:
            tk.Button(left, text=screen_titles[key], bd=0, anchor="w",
                      padx=13, pady=13,
                      bg=ACCENT if self.screen == key else CARD,
                      fg=BG if self.screen == key else TEXT,
                      command=lambda item=key: self.select_screen(item)).pack(
                          fill="x", pady=4)
        self.text(left, "SVG wird extern bearbeitet. Auf dem Pad "
                  "zeichnet die bestehende Firmware weiterhin ihre festen Ansichten.",
                  color=MUTED, wrap=310).pack(anchor="w", pady=(24, 0))
        right = self.card(area)
        right.grid(row=0, column=1, sticky="nsew")
        self.frame_header(right, screen_titles[self.screen],
                          "Vorlagenzuordnung im lokalen Projekt (noch keine Hardwareübertragung)")
        library = ROOT / "display_library" / "svg"
        choices = sorted(library.glob(f"*/{self.screen}.svg"))
        saved = self.project["display_templates"].get(self.screen, "")
        if saved and Path(saved) not in choices:
            choices.append(Path(saved))
        self.svg_paths = choices
        options = [f"{p.parent.name} · {p.name}" for p in choices]
        chosen = next((i for i, p in enumerate(choices) if str(p) == saved), 0)
        self.svg_choice = ttk.Combobox(right, state="readonly",
                                       values=options)
        self.svg_choice.pack(fill="x", pady=(12, 10))
        if choices:
            self.svg_choice.current(chosen)
        row = tk.Frame(right, bg=PANEL)
        row.pack(fill="x")
        ttk.Button(row, text="Vorlage auswählen", command=self.assign_svg).pack(
            side="left", padx=(0, 7))
        ttk.Button(row, text="Eigene SVG-Datei …", command=self.browse_svg).pack(
            side="left", padx=(0, 7))
        ttk.Button(row, text="Extern öffnen", command=self.open_svg).pack(side="left")
        self.template_info = tk.StringVar()
        tk.Label(right, textvariable=self.template_info, bg=PANEL, fg=MUTED,
                 justify="left", wraplength=490).pack(anchor="w", pady=(18, 0))
        self.show_svg_info()

    def select_screen(self, key):
        self.screen = key
        self.build_page()

    def inspect_svg(self, path):
        root = ElementTree.parse(path).getroot()
        if root.tag != "{http://www.w3.org/2000/svg}svg":
            raise ValueError("Keine gültige SVG-Datei.")
        return root

    def show_svg_info(self):
        path = self.project["display_templates"].get(self.screen, "")
        if not path:
            self.template_info.set("Für diese Seite ist noch keine Vorlage aktiviert.")
            return
        try:
            root = self.inspect_svg(Path(path))
        except (ValueError, OSError, ElementTree.ParseError) as exc:
            self.template_info.set("Vorlage kann nicht gelesen werden: " + str(exc))
            return
        self.template_info.set(
            f"Aktiv im Projekt:\n{path}\n\n"
            f"SVG-Größe: {root.get('width', '?')} × {root.get('height', '?')}\n"
            "SVG wird noch nicht auf dem RP2040 gerendert. "
            "Die bestehende Firmware unterstützt nur begrenzte Designmetadaten.")

    def assign_svg(self):
        index = self.svg_choice.current()
        if not 0 <= index < len(self.svg_paths):
            return
        path = self.svg_paths[index]
        try:
            self.inspect_svg(path)
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            messagebox.showerror("SVG", str(exc))
            return
        self.project["display_templates"][self.screen] = str(path)
        self.mark_changed()
        self.show_svg_info()

    def browse_svg(self):
        file = filedialog.askopenfilename(parent=self.root, filetypes=[("SVG", "*.svg")])
        if file:
            try:
                self.inspect_svg(Path(file))
            except (OSError, ValueError, ElementTree.ParseError) as exc:
                messagebox.showerror("SVG", str(exc))
                return
            self.project["display_templates"][self.screen] = file
            self.mark_changed()
            self.build_page()

    def open_svg(self):
        path = self.project["display_templates"].get(self.screen, "")
        if not path:
            messagebox.showinfo("SVG", "Zuerst eine Vorlage auswählen.")
            return
        import os
        if not Path(path).exists():
            messagebox.showerror("SVG", "Vorlage wurde nicht gefunden.")
            return
        os.startfile(path)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
