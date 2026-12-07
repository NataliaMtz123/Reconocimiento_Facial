"""Ocho pasos de registro y borradores efímeros sin fotografías."""
import hashlib
import re
import threading
import time
from dataclasses import dataclass

from .vision import ImageError

POSES = (
    ("Frente neutro", "Mira al centro con expresión relajada.", "person-bounding-box"),
    ("Frente con sonrisa", "Mantén la cabeza recta y sonríe.", "emoji-smile"),
    ("Giro a la izquierda", "Gira ligeramente hacia tu izquierda.", "arrow-left"),
    ("Giro a la derecha", "Gira ligeramente hacia tu derecha.", "arrow-right"),
    ("Mirada hacia arriba", "Eleva un poco el mentón.", "arrow-up"),
    ("Mirada hacia abajo", "Baja un poco el mentón.", "arrow-down"),
    ("Izquierda con sonrisa", "Gira ligeramente a la izquierda y sonríe.", "arrow-up-left"),
    ("Derecha con sonrisa", "Gira ligeramente a la derecha y sonríe.", "arrow-up-right"),
)


@dataclass(frozen=True)
class Sample:
    pose: str
    vector: object
    duration: float
    fingerprint: bytes


class Drafts:
    def __init__(self):
        self.lock = threading.Lock()
        self.entries = {}

    def prune(self):
        cutoff = time.monotonic() - 1800
        for key in [key for key, (created, _) in self.entries.items() if created < cutoff]:
            self.entries.pop(key)

    def put(self, key, slot, embedding, duration, raw):
        self.validate_key(key)
        digest = hashlib.sha256(raw).digest()
        with self.lock:
            self.prune()
            if key not in self.entries and len(self.entries) >= 24:
                raise ImageError("Hay demasiadas sesiones abiertas. Reinicia una sesión anterior.")
            captures = self.entries.get(key, (0, {}))[1]
            if any(sample.fingerprint == digest and index != slot for index, sample in captures.items()):
                raise ImageError("Esta fotografía ya se utilizó en otro paso. Toma una nueva captura.")
            captures[slot] = Sample(POSES[slot - 1][0], embedding, duration, digest)
            self.entries[key] = time.monotonic(), captures

    def remove(self, key, slot=None):
        self.validate_key(key)
        with self.lock:
            self.prune()
            if slot is None:
                self.entries.pop(key, None)
            elif key in self.entries:
                self.entries[key][1].pop(slot, None)

    def finish(self, key, save):
        self.validate_key(key)
        with self.lock:
            self.prune()
            captures = self.entries.get(key, (0, {}))[1]
            if set(captures) != set(range(1, len(POSES) + 1)):
                raise ImageError("Completa las ocho referencias válidas. La sesión dura 30 minutos.")
            profile = save([captures[slot] for slot in range(1, len(POSES) + 1)])
            if profile is not None:
                del self.entries[key]
            return profile

    @staticmethod
    def validate_key(key):
        if not isinstance(key, str) or re.fullmatch(r"[a-f0-9]{32}", key) is None:
            raise ImageError("Reinicia la sesión de captura e inténtalo de nuevo.")
