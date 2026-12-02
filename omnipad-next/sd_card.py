"""File and macro operations on the OmniPad's FatFs volume over VIA HID."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import secrets
import struct
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from uuid import uuid4
from zlib import crc32

from key_actions import compile_entry, valid_library_id
from pad_profile import SD_FIRST_ACTION, SD_LAST_ACTION
from protocol import ProtocolError, UnsupportedFirmware

(INFO, PATH_RESET, PATH_ADD, LIST_OPEN, LIST_NEXT, LIST_NAME, MKDIR, REMOVE,
 READ_OPEN, READ, WRITE_OPEN, WRITE, COMMIT, CLOSE, FORMAT, WRITE_MACRO,
 READ_SEEK) = range(1, 18)
NO_FILE, NO_PATH, EXISTS = 4, 5, 8
END, BUSY, QUEUED, NO_RESULT = 244, 253, 254, 255
CHUNK = 26
MAX_FILE = (1 << 32) - 1
HEADER = struct.Struct("<4s32sI")
ERRORS = {
    1: "SD-Lesefehler oder Schreibfehler", 2: "Dateisystemfehler", 3: "SD-Karte nicht bereit",
    4: "Datei fehlt", 5: "Ordner fehlt", 6: "Ung\u00fcltiger Datei- oder Ordnername",
    7: "Zugriff verweigert, Ordner nicht leer oder Karte voll", 8: "Name bereits vorhanden",
    9: "Dateizugriff abgebrochen", 10: "SD-Karte schreibgesch\u00fctzt",
    13: "Kein lesbares FAT-Dateisystem", 14: "FAT32 konnte auf dieser Karte nicht angelegt werden",
    16: "Datei wird gerade verwendet", 19: "Ung\u00fcltiger Parameter",
    240: "Keine SD-Karte erkannt", 241: "SD-Karte oder Dateisystem wurde gewechselt",
    242: "Zu wenig freier Speicher", 243: "Datei\u00fcbertragung unvollst\u00e4ndig",
    BUSY: "SD-Karte ist gerade in Gebrauch", NO_RESULT: "SD-Antwort fehlt",
}


class SdError(ProtocolError):
    def __init__(self, code):
        self.code = code
        super().__init__(ERRORS.get(code, f"SD-Dateisystemfehler ({code})"))


@dataclass(frozen=True)
class CardInfo:
    filesystem: str
    identity: int
    total: int
    free: int | None
    volume: int


@dataclass(frozen=True)
class CardFile:
    name: str
    size: int
    directory: bool


class SdCard:
    def __init__(self, usb):
        self.usb = usb
        reply = usb.exchange((0x08, 0, 0x6F))
        if reply[3:7] != b"SDF1":
            raise UnsupportedFirmware("Bitte die Firmware mit der SD-Dateiverwaltung flashen.")
        if not reply[7]:
            raise SdError(3)
        self.sequence = secrets.randbelow(255) + 1
        self.cancel = None

    def call(self, op, payload=b"", *, timeout=12, allowed=()):
        if len(payload) > 27:
            raise ValueError("SD-HID-Paket ist zu lang.")
        self.sequence = self.sequence % 255 + 1
        seq = self.sequence
        deadline = monotonic() + timeout
        reply = self.usb.exchange(bytes((0x07, 0, 0x6F, op, seq)) + payload)
        if reply[4] != seq:
            raise ProtocolError("Falsche SD-Antwort.")
        if reply[3] != QUEUED:
            raise SdError(reply[3])
        while monotonic() < deadline:
            reply = self.usb.exchange((0x08, 0, 0x6F, 1, seq))
            if reply[4] != seq:
                raise ProtocolError("Falsche SD-Antwort.")
            status = reply[3]
            if status == 0 or status in allowed:
                return status, reply[5:]
            if status != QUEUED:
                raise SdError(status)
            sleep(.004)
        raise ProtocolError("Zeitlimit der SD-Operation erreicht.")

    def info(self):
        _, data = self.call(INFO, timeout=180)
        kind, identity, total, free, volume = struct.unpack_from("<B4I", data)
        filesystem = {0: "Unformatiert oder unbekannt", 1: "FAT12", 2: "FAT16", 3: "FAT32"}.get(kind, "Unbekannt")
        return CardInfo(filesystem, identity, total * 512, free * 512 if volume else None, volume)

    def volume(self):
        info = self.info()
        if not info.volume:
            raise SdError(13)
        return info.volume

    def format(self, identity):
        self.call(FORMAT, struct.pack("<II", identity, secrets.randbits(32)), timeout=240)

    def at_path(self, op, path, volume):
        raw = path.encode("utf-8")
        if not raw.startswith(b"/") or len(raw) > 1023:
            raise ValueError("Ung\u00fcltiger oder zu langer SD-Pfad.")
        self.call(PATH_RESET)
        for offset in range(0, len(raw), CHUNK):
            chunk = raw[offset:offset + CHUNK]
            self.call(PATH_ADD, bytes((len(chunk),)) + chunk)
        return self.call(op, struct.pack("<I", volume))[1]

    def close_file(self):
        self.call(CLOSE)

    @contextmanager
    def file_session(self):
        try:
            yield
        except BaseException:
            try:
                self.close_file()
            except (OSError, RuntimeError):
                pass
            raise
        else:
            self.close_file()

    def list(self, path, volume, *, cancel=None):
        self.at_path(LIST_OPEN, path, volume)
        files = []
        with self.file_session():
            while True:
                self.check_cancel(cancel)
                status, reply = self.call(LIST_NEXT, allowed=(END,))
                if status == END:
                    break
                attr, size, length = struct.unpack_from("<BIH", reply)
                name = bytearray(reply[7:7 + min(length, 20)])
                while len(name) < length:
                    _, tail = self.call(LIST_NAME, struct.pack("<H", len(name)))
                    count = tail[0]
                    if not 0 < count <= min(CHUNK, length - len(name)):
                        raise ProtocolError("Ung\u00fcltiger SD-Dateiname empfangen.")
                    name.extend(tail[1:1 + count])
                files.append(CardFile(name.decode("utf-8"), size, bool(attr & 0x10)))
        return sorted(files, key=lambda file: (not file.directory, file.name.casefold()))

    def mkdir(self, path, volume):
        self.at_path(MKDIR, path, volume)

    def remove(self, path, volume):
        self.at_path(REMOVE, path, volume)

    @staticmethod
    def check_cancel(cancel):
        if cancel is not None and cancel.is_set():
            raise InterruptedError("SD-Operation abgebrochen.")

    def read_chunks(self, size, cancel=None):
        while size:
            self.check_cancel(cancel)
            _, reply = self.call(READ)
            count = reply[0]
            # An operation may consume only the prefix (for example a macro header).
            if not 0 < count <= CHUNK:
                raise ProtocolError("SD-Datei ist unvollst\u00e4ndig.")
            used = min(count, size)
            yield reply[1:1 + used]
            size -= used

    def write_stream(self, parts, cancel=None):
        size = 0
        checksum = 0
        for part in parts:
            for offset in range(0, len(part), CHUNK):
                self.check_cancel(cancel)
                chunk = part[offset:offset + CHUNK]
                size += len(chunk)
                if size > MAX_FILE:
                    raise ValueError("Die Datei \u00fcberschreitet die FAT32-Dateigr\u00f6\u00dfe von 4 GiB minus 1 Byte.")
                self.call(WRITE, bytes((len(chunk),)) + chunk)
                checksum = crc32(chunk, checksum)
        self.check_cancel(cancel)
        self.call(COMMIT, struct.pack("<II", size, checksum))

    def import_file(self, source, path, volume, cancel=None):
        if Path(source).stat().st_size > MAX_FILE:
            raise ValueError("Datei zu gro\u00df f\u00fcr FAT32.")
        with open(source, "rb") as stream:
            self.at_path(WRITE_OPEN, path, volume)
            with self.file_session():
                self.write_stream(iter(lambda: stream.read(8192), b""), cancel)

    def export_file(self, path, volume, destination, cancel=None):
        size, = struct.unpack_from("<I", self.at_path(READ_OPEN, path, volume))
        destination = Path(destination)
        temporary = None
        try:
            with self.file_session():
                with NamedTemporaryFile(dir=destination.parent, prefix=".omnipad-",
                                        suffix=".tmp", delete=False) as stream:
                    temporary = Path(stream.name)
                    for chunk in self.read_chunks(size, cancel):
                        stream.write(chunk)
            self.check_cancel(cancel)
            os.replace(temporary, destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def macro_path(action):
        return f"/OMNIPAD/{action:04X}.OMP"

    def store_macro(self, bytecode, entry, volume, cancel=None):
        cancel = cancel or self.cancel
        source = json.dumps(entry, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        if not bytecode or HEADER.size + len(bytecode) + len(source) > MAX_FILE:
            raise ValueError("Makrodatei ist leer oder zu gro\u00df f\u00fcr FAT32.")
        digest = sha256(bytecode)
        digest.update(source)
        digest = digest.digest()
        header = HEADER.pack(b"OMS1", digest, len(bytecode))
        width = SD_LAST_ACTION - SD_FIRST_ACTION + 1
        start = int.from_bytes(digest[:4], "little") % width
        for delta in range(width):
            self.check_cancel(cancel)
            action = SD_FIRST_ACTION + (start + delta) % width
            try:
                length, = struct.unpack_from("<I", self.at_path(READ_OPEN, self.macro_path(action), volume))
            except SdError as exc:
                if exc.code not in (NO_FILE, NO_PATH):
                    raise
                try:
                    self.call(WRITE_MACRO, struct.pack("<HI", action, volume))
                except SdError as exc:
                    if exc.code == EXISTS:
                        continue
                    raise
                with self.file_session():
                    self.write_stream((header, bytecode, source), cancel)
                return action
            with self.file_session():
                if length == len(header) + len(bytecode) + len(source) and header == b"".join(self.read_chunks(HEADER.size)):
                    return action
        raise ProtocolError("Alle SD-Aktionsnummern sind belegt.")

    def read_macro(self, path, volume, cancel=None):
        size, = struct.unpack_from("<I", self.at_path(READ_OPEN, path, volume))
        with self.file_session():
            if size <= HEADER.size:
                raise ValueError("Keine OmniPad-Snippetdatei.")
            magic, digest, length = HEADER.unpack(b"".join(self.read_chunks(HEADER.size, cancel)))
            if magic != b"OMS1" or not 0 < length < size - HEADER.size or length % 3:
                raise ValueError("Besch\u00e4digte OmniPad-Snippetdatei.")
            self.call(READ_SEEK, struct.pack("<I", HEADER.size + length))
            source = b"".join(self.read_chunks(size - HEADER.size - length, cancel))
        entry = json.loads(source)
        if (not isinstance(entry, dict) or entry.get("kind") not in ("text", "macro") or
            not isinstance(entry.get("name"), str) or not entry["name"].strip() or
            (not isinstance(entry.get("text"), str) if entry["kind"] == "text" else
             not isinstance(entry.get("steps"), list) or
             any(not isinstance(step, list) or len(step) != 2 for step in entry["steps"]))):
            raise ValueError("Ung\u00fcltiger Snippet-Eintrag.")
        entry["storage"] = "sd"
        bytecode = compile_entry(entry)
        checksum = sha256(bytecode)
        checksum.update(source)
        if len(bytecode) != length or checksum.digest() != digest:
            raise ValueError("Die SD-Snippetdatei passt nicht zu ihrem Quelltext.")
        if not valid_library_id(entry.get("id")):
            entry["id"] = uuid4().hex
        return entry
