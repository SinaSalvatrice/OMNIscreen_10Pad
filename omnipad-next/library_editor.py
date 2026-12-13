"""Editors for reusable text snippets and focus-scoped keyboard recordings."""

import tkinter as tk
import os
from tkinter import messagebox, ttk
from uuid import uuid4

from key_actions import MacroCapture, compile_entry, step_label


class LibraryEditor(tk.Toplevel):
    def __init__(self, app, kind, on_save, entry=None):
        super().__init__(app.root)
        self.title("Text-Snippet" if kind == "text" else "Makrorecorder")
        self.transient(app.root)
        self.minsize(500, 350)
        self.app = app
        self.kind = kind
        self.on_save = on_save
        self.identifier = entry["id"] if entry else uuid4().hex
        self.steps = entry.get("steps", []) if entry else []
        self.capture = None
        self.native_capture = None
        self.capture_poll = None
        body = app.card(self)
        body.pack(fill="both", expand=True)
        app.text(body, "Name").pack(anchor="w")
        self.name = ttk.Entry(body)
        self.name.pack(fill="x", pady=(2, 10))
        if entry:
            self.name.insert(0, entry["name"])
        self.sd_storage = tk.BooleanVar(value=entry.get("storage") == "sd" if entry else True)
        ttk.Checkbutton(body, text="Auf SD-Karte speichern", variable=self.sd_storage).pack(anchor="w", pady=(0, 8))
        if kind == "text":
            app.text(body, "Text-Snippet · deutsches Tastaturlayout", bold=True).pack(anchor="w")
            app.text(body, "Typografische Zeichen wie – — „ “ … werden unter Windows "
                     "als Alt-Ziffernblock-Codes ausgegeben (Num-Lock einschalten). "
                     "Nicht alle Unicode-Zeichen werden vom Pad unterstützt.",
                     size=9, color="#A3B5C4", wrap=450).pack(anchor="w", pady=(2, 6))
            self.snippet = tk.Text(body, wrap="word", height=8, undo=True)
            self.snippet.pack(fill="both", expand=True, pady=(3, 9))
            if entry:
                self.snippet.insert("1.0", entry["text"])
        else:
            self.build_recorder(body)
        footer = tk.Frame(body, bg=body.cget("bg"))
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="Abbrechen", command=self.destroy).pack(side="right")
        self.save_button = ttk.Button(footer, text="Übernehmen", command=self.save)
        self.save_button.pack(side="right", padx=6)
        self.name.focus_set()
        self.grab_set()

    def build_recorder(self, body):
        toolbar = tk.Frame(body, bg=body.cget("bg"))
        toolbar.pack(fill="x", pady=(0, 8))
        self.start_button = ttk.Button(toolbar, text="Aufnahme starten", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(toolbar, text="Stopp", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=6)
        self.record_status = tk.StringVar(value="Tastendrücke im Aufnahmefeld werden aufgezeichnet.")
        ttk.Label(body, textvariable=self.record_status, wraplength=440).pack(anchor="w")
        self.record_field = ttk.Entry(body)
        self.record_field.pack(fill="x", pady=(4, 8))
        self.record_field.state(["disabled"])
        self.record_field.bind("<KeyPress>", lambda event: self.record(event, True))
        self.record_field.bind("<KeyRelease>", lambda event: self.record(event, False))
        self.record_field.bind("<FocusIn>", self.record_focus)
        self.record_field.bind("<FocusOut>", lambda _: self.stop())
        frame = tk.Frame(body)
        frame.pack(fill="both", expand=True)
        self.step_display = tk.Listbox(frame, height=7)
        scrollbar = ttk.Scrollbar(frame, command=self.step_display.yview)
        self.step_display.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.step_display.pack(side="left", fill="both", expand=True)
        self.show_steps(self.steps)

    def show_steps(self, steps):
        self.step_display.delete(0, "end")
        for step in steps:
            self.step_display.insert("end", step_label(step))
        self.step_display.see("end")

    def start(self):
        self.capture = MacroCapture()
        self.show_steps([])
        self.record_field.state(["!disabled"])
        self.start_button.state(["disabled"])
        self.stop_button.state(["!disabled"])
        self.save_button.state(["disabled"])
        self.record_status.set("Aufnahme läuft. Zum Beenden auf Stopp klicken.")
        self.record_field.focus_force()
        if os.name=="nt":
            from windows_key_capture import WindowsKeyCapture,window_handle
            try:
                self.native_capture=WindowsKeyCapture(window_handle(self)).install()
            except OSError as error:
                self.stop(f"Windows-Tastaturaufnahme konnte nicht gestartet werden: {error}")
                return
            self.native_capture.focused=self.focus_get()==self.record_field
            self.record_status.set("Aufnahme läuft. Auch Win+Strg+Pfeil wird hier aufgezeichnet; "
                                   "der Desktop wechselt währenddessen nicht. Stopp beendet die Aufnahme.")
            self.capture_poll=self.after(8,self.poll_capture)

    def stop(self, status=None):
        if self.capture is None:
            return
        if self.capture_poll is not None:
            self.after_cancel(self.capture_poll);self.capture_poll=None
        native,self.native_capture=self.native_capture,None
        if native is not None:
            native.close()
            try:self.collect_capture(native)
            except ValueError as error:status=status or str(error)
        self.steps = self.capture.finish()
        self.capture = None
        self.record_field.state(["disabled"])
        self.start_button.state(["!disabled"])
        self.stop_button.state(["disabled"])
        self.save_button.state(["!disabled"])
        self.show_steps(self.steps)
        self.record_status.set(status or f"Aufnahme beendet · {len(self.steps)} Schritte")

    def record_focus(self,_event=None):
        if self.native_capture is not None:self.native_capture.focused=True

    def collect_capture(self,native):
        before=len(self.capture.steps)
        try:
            for pressed,code,identity,when in native.drain():
                if pressed is None:raise ValueError(code)
                self.capture.physical_event(pressed,code,identity,now=when)
        finally:
            for step in self.capture.steps[before:]:self.step_display.insert("end",step_label(step))
            self.step_display.see("end")
            held=[step_label([2,code]).split(' · ',1)[1] for code in self.capture.pressed.values()]
            status='Aufnahme läuft · Gehalten: '+(', '.join(held) if held else 'keine Taste')
            if self.record_status.get()!=status:self.record_status.set(status)

    def poll_capture(self):
        self.capture_poll=None
        if self.native_capture is None or self.capture is None:return
        try:self.collect_capture(self.native_capture)
        except ValueError as error:
            self.stop(str(error));return
        self.capture_poll=self.after(8,self.poll_capture)

    def destroy(self):
        if getattr(self,"capture",None) is not None:self.stop()
        super().destroy()

    def record(self, event, pressed):
        if self.native_capture is not None:return "break"
        if self.capture is not None:
            try:
                steps = self.capture.steps
                length = len(steps)
                self.capture.event(pressed, event.keysym, event.keycode, event.char)
                for step in steps[length:]:
                    self.step_display.insert("end", step_label(step))
                self.step_display.see("end")
            except ValueError as exc:
                self.stop(str(exc))
        return "break"

    def save(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showerror(self.title(), "Bitte einen Namen eingeben.", parent=self)
            return
        entry = {"id": self.identifier, "kind": self.kind, "name": name,
                 "storage": "sd" if self.sd_storage.get() else "internal"}
        if self.kind == "text":
            entry["text"] = self.snippet.get("1.0", "end-1c")
        else:
            entry["steps"] = self.steps
        try:
            compile_entry(entry)
        except ValueError as exc:
            messagebox.showerror(self.title(), str(exc), parent=self)
            return
        if self.on_save(entry) is not False:self.destroy()
