"""SD storage page for the existing OmniPad Next editor."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk


def storage_size(size):
    value = size
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024


class SdPage:
    def __init__(self, app, parent):
        self.app = app
        self.box = app.card(parent)
        self.box.pack(fill="both", expand=True)
        self.path = "/"
        self.card = None
        self.entries = ()
        self.path_label = tk.StringVar(value="/")
        self.info_label = tk.StringVar(value="")
        app.text(self.box, "SD-Karte", size=17, bold=True).pack(anchor="w")
        ttk.Label(self.box, textvariable=self.info_label).pack(anchor="w", pady=(6, 3))
        ttk.Label(self.box, textvariable=app.sd_status, wraplength=700).pack(anchor="w", pady=(0, 10))
        toolbar = tk.Frame(self.box, bg=self.box.cget("bg"))
        toolbar.pack(fill="x", pady=(0, 8))
        self.refresh_button = self.button(toolbar, "Aktualisieren", self.refresh)
        self.up_button = self.button(toolbar, "Nach oben", self.up)
        self.mkdir_button = self.button(toolbar, "Neuer Ordner", self.mkdir)
        self.import_button = self.button(toolbar, "Datei importieren", self.import_file)
        self.format_button = self.button(toolbar, "FAT32 formatieren", self.format)
        self.cancel_button = self.button(toolbar, "Abbrechen", app.cancel_sd_job)
        ttk.Label(self.box, textvariable=self.path_label).pack(anchor="w")
        body = tk.Frame(self.box, bg=self.box.cget("bg"))
        body.pack(fill="both", expand=True, pady=(4, 8))
        self.tree = ttk.Treeview(body, columns=("kind", "size"), selectmode="browse")
        self.tree.heading("#0", text="Name")
        self.tree.heading("kind", text="Typ")
        self.tree.heading("size", text="Gr\u00f6\u00dfe")
        self.tree.column("kind", width=100, stretch=False)
        self.tree.column("size", width=115, minwidth=80, stretch=False, anchor="e")
        bar = ttk.Scrollbar(body, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.update_buttons())
        self.tree.bind("<Double-Button-1>", self.open_folder)
        footer = tk.Frame(self.box, bg=self.box.cget("bg"))
        footer.pack(fill="x")
        self.export_button = self.button(footer, "Exportieren", self.export_file)
        self.remove_button = self.button(footer, "L\u00f6schen", self.remove)
        self.restore_button = self.button(footer, "Snippet \u00fcbernehmen", self.restore)
        self.update_buttons()
        self.box.after_idle(self.refresh)

    @staticmethod
    def button(parent, text, command):
        button = ttk.Button(parent, text=text, command=command)
        button.pack(side="left", padx=(0, 5))
        return button

    @property
    def protected(self):
        return self.path.casefold().split("/")[1] == "omnipad"

    def selected(self):
        selection = self.tree.selection()
        return self.entries[int(selection[0])] if selection else None

    def update_buttons(self):
        entry = self.selected()
        ready = bool(self.card and self.card.volume)
        busy = self.app.usb_busy
        states = (
            (self.refresh_button, not busy),
            (self.cancel_button, self.app.sd_cancel is not None),
            (self.up_button, ready and self.path != "/" and not busy),
            (self.format_button, bool(self.card and self.card.identity) and not busy),
            (self.mkdir_button, ready and not self.protected and not busy),
            (self.import_button, ready and not self.protected and not busy),
            (self.export_button, ready and entry and not entry.directory and not busy),
            (self.remove_button, ready and entry and not self.protected and not busy
             and not (self.path == "/" and entry.name.casefold() == "omnipad")),
            (self.restore_button, ready and entry and not entry.directory
             and entry.name.casefold().endswith(".omp") and not busy),
        )
        for widget, enabled in states:
            widget.configure(state="normal" if enabled else "disabled")

    def run(self, label, operation, done=None, *, cancellable=False, clear_on_error=False):
        def complete(result, error):
            if not self.box.winfo_exists():
                return
            if error and clear_on_error:
                self.show("/", None, ())
            if not error and done is not None:
                done(result)
            self.update_buttons()

        if self.app.start_sd_job(label, lambda usb, cancel: operation(usb.sd_card(), cancel),
                                 complete, cancellable=cancellable):
            self.update_buttons()

    def show(self, path, card, files):
        self.path, self.card, self.entries = path, card, files
        self.path_label.set(path)
        self.tree.delete(*self.tree.get_children())
        if card:
            parts = [card.filesystem, f"Gesamt {storage_size(card.total)}"]
            if card.free is not None:
                parts += [f"Frei {storage_size(card.free)}",
                          f"Belegt {storage_size(card.total - card.free)}"]
            self.info_label.set("  |  ".join(parts))
        else:
            self.info_label.set("")
        for index, entry in enumerate(files):
            self.tree.insert("", "end", iid=str(index), text=entry.name,
                             values=("Ordner" if entry.directory else "Datei",
                                     "" if entry.directory else storage_size(entry.size)))

    def refresh(self, path=None):
        target = self.path if path is None else path
        old_volume = self.card.volume if self.card else None

        def load(sd, cancel):
            card = sd.info()
            path = target if card.volume and (old_volume is None or card.volume == old_volume) else "/"
            return path, card, sd.list(path, card.volume, cancel=cancel) if card.volume else ()

        self.run("SD-Karte wird gelesen", load, lambda result: self.show(*result),
                 cancellable=True, clear_on_error=True)

    def child(self, name):
        return self.path.rstrip("/") + "/" + name

    def open_folder(self, _event=None):
        entry = self.selected()
        if entry and entry.directory:
            self.refresh(self.child(entry.name))

    def up(self):
        self.refresh(self.path.rpartition("/")[0] or "/")

    def mkdir(self):
        name = simpledialog.askstring("Neuer SD-Ordner", "Ordnername", parent=self.app.root)
        if not name:
            return
        if "/" in name or "\\" in name:
            messagebox.showerror("Neuer SD-Ordner", "Bitte einen einzelnen Ordnernamen eingeben.",
                                 parent=self.app.root)
            return
        path, volume = self.child(name), self.card.volume
        self.run("Ordner wird erstellt", lambda sd, _: sd.mkdir(path, volume),
                 lambda _: self.refresh())

    def import_file(self):
        source = filedialog.askopenfilename(parent=self.app.root)
        if source:
            path, volume = self.child(Path(source).name), self.card.volume
            self.run("Datei wird auf die SD-Karte kopiert",
                     lambda sd, cancel: sd.import_file(source, path, volume, cancel),
                     lambda _: self.refresh(), cancellable=True)

    def export_file(self):
        entry = self.selected()
        if entry is None or entry.directory:
            return
        destination = filedialog.asksaveasfilename(parent=self.app.root, initialfile=entry.name)
        if destination:
            path, volume = self.child(entry.name), self.card.volume
            self.run("Datei wird exportiert",
                     lambda sd, cancel: sd.export_file(path, volume, destination, cancel),
                     cancellable=True)

    def restore(self):
        entry = self.selected()
        if entry:
            path, volume, project = self.child(entry.name), self.card.volume, self.app.project
            self.run("Snippet wird gelesen", lambda sd, cancel: sd.read_macro(path, volume, cancel),
                     lambda entry: self.app.restore_sd_entry(project, entry), cancellable=True)

    def remove(self):
        entry = self.selected()
        if entry and messagebox.askyesno(
            "Von SD-Karte l\u00f6schen", f"\u201e{entry.name}\u201c dauerhaft l\u00f6schen?",
            default="no", parent=self.app.root,
        ):
            path, volume = self.child(entry.name), self.card.volume
            self.run("Eintrag wird gel\u00f6scht", lambda sd, _: sd.remove(path, volume),
                     lambda _: self.refresh())

    def format(self):
        identity = self.card.identity
        if messagebox.askyesno(
            "SD-Karte formatieren",
            f"Die eingelegte SD-Karte ({storage_size(self.card.total)}) als FAT32 formatieren?\n\n"
            "Alle Dateien darauf werden gel\u00f6scht. SD-Tastenbelegungen verlieren den Zugriff "
            "auf die bisherigen Dateien.",
            icon="warning", default="no", parent=self.app.root,
        ):
            self.run("SD-Karte wird formatiert", lambda sd, _: sd.format(identity),
                     lambda _: self.refresh("/"), clear_on_error=True)
