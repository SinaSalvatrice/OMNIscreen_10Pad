"""OmniPad Next workspace for the OmniSpace RP2040 Zero."""
from __future__ import annotations

import os
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from ninekey_view import OMNI, NINE
from omnispace import (AXIS_NAMES, BANK, BINDINGS, CENTER, DEFAULTS, INPUT_NAMES,
                       REPOSITORY, REPOSITORY_URL, SAVE, TARGETS,
                       Axis, Binding, OmniSpaceClient)

# Retain the application's device-routing key; this is not the old firmware.
SPACEMOUSE = "SpaceMouse"


class OmniSpaceView:
    def __init__(self, app):
        self.app = app
        self.status = tk.StringVar(value="Nicht verbunden")
        self.telemetry = tk.StringVar(value="Live-Tester aus")
        self.axes = None
        self.bindings = None
        self.timer = None
        self.live_client = None
        self.live_context = None
        self.bank = None

    def stop_live(self):
        if self.timer is not None:
            self.app.root.after_cancel(self.timer)
            self.timer = None
        context, self.live_context = self.live_context, None
        self.live_client = None
        if context is not None:
            context.__exit__(None, None, None)

    def _run(self, action, success, *, quiet=False):
        self.stop_live()
        try:
            with OmniSpaceClient.connect() as device:
                action(device)
            self.status.set(success)
        except (RuntimeError, ValueError, OSError) as exc:
            self.status.set(str(exc))
            if not quiet:
                messagebox.showerror("OmniSpace", str(exc), parent=self.app.root)
            return False
        return True

    def _read(self, device):
        axes = [device.axis(i) for i in range(3)]
        bindings = [device.binding(i) for i in range(5)]
        self.axes, self.bindings = axes, bindings
        self.bank = device.live().bank

    def load(self):
        self.axes = self.bindings = self.bank = None
        self._run(self._read, "OmniSpace verbunden · Raw HID v1", quiet=True)

    def _reload(self):
        self.load()
        self.app.build_page()

    def _toolbar(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 10))
        for label, key in ((OMNI, OMNI), (NINE, NINE), ("OmniSpace", SPACEMOUSE)):
            ttk.Button(bar, text=label, command=lambda k=key: self.app.switch_device(k, manual=True)
                       ).pack(side="left", padx=(0, 6))
        auto = tk.BooleanVar(master=self.app.root, value=self.app.auto_device)
        ttk.Checkbutton(bar, text="Auto-Erkennung", variable=auto,
                        command=lambda: setattr(self.app, "auto_device", auto.get())).pack(side="right")
        ttk.Label(parent, text="OmniSpace · RP2040 Zero", font=("Segoe UI", 15, "bold")).pack(anchor="w")
        ttk.Label(parent, textvariable=self.status).pack(anchor="w", pady=6)
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 10))
        ttk.Button(row, text="Neu verbinden & lesen", command=self._reload).pack(side="left")
        ttk.Button(row, text="Konfiguration im Flash speichern",
                   command=lambda: self._run(lambda d: d.request(SAVE), "Flash-Speicherung bestätigt.")
                   ).pack(side="left", padx=6)

    def _command(self, command, message, data=b""):
        def update(device):
            device.request(command, data)
            self._read(device)
        if self._run(update, message):
            self.app.build_page()

    def _toggle_live(self):
        if self.live_client is not None:
            self.stop_live()
            self.telemetry.set("Live-Tester aus")
            return
        context = OmniSpaceClient.connect()
        try:
            self.live_client = context.__enter__()
            self.live_context = context
            self._tick()
        except (RuntimeError, OSError, ValueError) as exc:
            self.telemetry.set(str(exc))

    def _tick(self):
        self.timer = None
        if self.live_client is None:
            return
        try:
            live = self.live_client.live()
            mask = " / ".join("an" if live.buttons & (1 << i) else "aus" for i in range(3))
            state = " · Kalibriert…" if live.starting else (" · ADC bereit" if live.ready else " · ADC startet")
            self.telemetry.set(
                f"ADC {live.raw} · Gefiltert {live.filtered} · HID {live.scaled}\n"
                f"Taster: {mask} · Encoder rechts/links: {live.cw}/{live.ccw} · Bank {live.bank}{state}")
            self.timer = self.app.root.after(125, self._tick)
        except (RuntimeError, OSError, ValueError) as exc:
            self.stop_live()
            self.telemetry.set(str(exc))

    def device_page(self, parent):
        self._toolbar(parent)
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 8))
        for bank in (0, 1):
            ttk.Button(row, text=f"Bank {bank}" + (" ✓" if self.bank == bank else ""),
                       command=lambda bank=bank: self._command(BANK, f"Bank {bank} aktiv.", bytes((bank,)))
                       ).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Mitte kalibrieren",
                   command=lambda: self._command(CENTER, "Neue Mitte im RAM. Zum Behalten im Flash speichern.")
                   ).pack(side="left", padx=6)
        ttk.Button(row, text="Werkseinstellungen im RAM",
                   command=lambda: self._command(DEFAULTS, "Standardwerte im RAM; Flash unverändert.")
                   ).pack(side="left", padx=6)
        ttk.Button(parent, text="Live-Tester starten / stoppen", command=self._toggle_live
                   ).pack(anchor="w", pady=(8, 4))
        ttk.Label(parent, textvariable=self.telemetry, justify="left").pack(anchor="w")
        ttk.Label(parent, text="3 analoge Achsen · 3 Taster · Encoder ohne Taster · kein OLED oder RGB"
                  ).pack(anchor="w", pady=(20, 4))
        ttk.Label(parent, text=f"Firmware-Repo: {REPOSITORY}").pack(anchor="w")
        repo = ttk.Frame(parent)
        repo.pack(fill="x", pady=5)
        ttk.Button(repo, text="Repo-Ordner öffnen",
                   state="normal" if os.name == "nt" and REPOSITORY.is_dir() else "disabled",
                   command=lambda: os.startfile(str(REPOSITORY))).pack(side="left")
        ttk.Button(repo, text="GitHub", command=lambda: webbrowser.open(REPOSITORY_URL)
                   ).pack(side="left", padx=6)

    def keys_page(self, parent):
        self._toolbar(parent)
        if self.axes is None or self.bindings is None:
            ttk.Label(parent, text="OmniSpace anschließen und zuerst auslesen.").pack(anchor="w")
            return
        table = ttk.LabelFrame(parent, text="Achsen kalibrieren und zuordnen")
        table.pack(fill="x", pady=(0, 12))
        target_names = {number: label for label, number in TARGETS.items()}
        for i, head in enumerate(("Achse", "Min", "Mitte", "Max", "Totzone", "Gain %", "Invert.", "Bank 0", "Bank 1")):
            ttk.Label(table, text=head).grid(row=0, column=i, padx=4, pady=4)
        for i, axis in enumerate(self.axes):
            ttk.Label(table, text=AXIS_NAMES[i]).grid(row=i+1, column=0, sticky="w", padx=4)
            fields = []
            for col, value in enumerate((axis.low, axis.center, axis.high, axis.deadzone, axis.gain), 1):
                var = tk.StringVar(master=self.app.root, value=str(value))
                fields.append(var)
                ttk.Entry(table, textvariable=var, width=6).grid(row=i+1, column=col, padx=3)
            invert = tk.BooleanVar(master=self.app.root, value=bool(axis.invert))
            ttk.Checkbutton(table, variable=invert).grid(row=i+1, column=6)
            b0 = tk.StringVar(master=self.app.root, value=target_names[axis.bank0])
            b1 = tk.StringVar(master=self.app.root, value=target_names[axis.bank1])
            for col, var in ((7, b0), (8, b1)):
                ttk.Combobox(table, textvariable=var, values=tuple(TARGETS), state="readonly",
                             width=4).grid(row=i+1, column=col, padx=4)
            def apply_axis(index=i, fields=fields, inv=invert, b0=b0, b1=b1):
                def write(device):
                    axis = Axis(*(int(field.get()) for field in fields), int(inv.get()),
                                TARGETS[b0.get()], TARGETS[b1.get()])
                    device.set_axis(index, axis)
                    self.axes[index] = axis
                self._run(write, f"{AXIS_NAMES[index]} im RAM übernommen und zurückgelesen.")
            ttk.Button(table, text="Übernehmen", command=apply_axis).grid(row=i+1, column=9, padx=5, pady=3)

        table = ttk.LabelFrame(parent, text="Taster und Encoderrichtungen")
        table.pack(fill="x")
        ttk.Label(table, text="Joystick: 1–16. Tastatur: HID-Code, z. B. 0x4B für Bild hoch."
                  ).grid(row=0, columnspan=4, sticky="w", padx=5, pady=4)
        for i, binding in enumerate(self.bindings):
            kind = tk.StringVar(master=self.app.root, value=BINDINGS[binding.kind])
            number = (str(binding.value + 1) if binding.kind == 1 else
                      hex(binding.value) if binding.kind == 2 else "0")
            value = tk.StringVar(master=self.app.root, value=number)
            ttk.Label(table, text=INPUT_NAMES[i]).grid(row=i+1, column=0, sticky="w", padx=4)
            ttk.Combobox(table, textvariable=kind, values=BINDINGS, state="readonly",
                         width=25).grid(row=i+1, column=1, padx=4)
            ttk.Entry(table, textvariable=value, width=9).grid(row=i+1, column=2, padx=4)
            def apply_binding(index=i, kind=kind, value=value):
                def write(device):
                    n = BINDINGS.index(kind.get())
                    k = int(value.get(), 10 if n == 1 else 0) if n in (1, 2) else 0
                    binding = Binding(n, k - 1 if n == 1 else k)
                    device.set_binding(index, binding)
                    self.bindings[index] = binding
                self._run(write, f"{INPUT_NAMES[index]} im RAM übernommen und zurückgelesen.")
            ttk.Button(table, text="Übernehmen", command=apply_binding).grid(row=i+1, column=3, padx=4, pady=3)
