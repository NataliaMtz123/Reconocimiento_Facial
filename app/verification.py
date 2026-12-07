"""Sesión personal, control de intentos y comparación FaceNet uno a uno."""
import secrets
import time
from dataclasses import dataclass
from threading import BoundedSemaphore, RLock

import numpy as np
from cryptography.fernet import InvalidToken

from .db import get_db
from .repository import record_event, settings
from .vision import MODEL_ID, ModelUnavailable, cosine_distance

COOKIE = "facevector_personal"
SESSION_SECONDS = 8 * 60 * 60
TRACE_SECONDS = 10 * 60
RUN_SECONDS = 120
MESSAGES = {
    "coincidencia": "Coincidencia suficiente",
    "insuficiente": "No se pudo verificar el rostro",
    "no_concluyente": "Resultado no concluyente",
}


class VerificationError(RuntimeError):
    def __init__(self, message, status=409, code="error_procesamiento"):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass
class Attempt:
    token: str
    started: float
    state: str = "esperando"
    result: dict | None = None
    trace: dict | None = None
    finished: float | None = None


@dataclass
class Binding:
    profile: int
    created: float
    attempt: Attempt | None = None
    last_quality: float = -1.0


class PersonalSessions:
    """Aísla la sesión por cookie y evita procesar dos veces el mismo intento."""

    def __init__(self):
        self.lock = RLock()
        self.sessions = {}
        self.quality_workers = BoundedSemaphore(2)

    def _prune(self):
        now = time.monotonic()
        for key, binding in list(self.sessions.items()):
            if now - binding.created >= SESSION_SECONDS:
                del self.sessions[key]
            elif binding.attempt and binding.attempt.finished is not None:
                if now - binding.attempt.finished >= TRACE_SECONDS:
                    binding.attempt.trace = None

    def bind(self, old_token, profile):
        with self.lock:
            self._prune()
            self.sessions.pop(old_token, None)
            if len(self.sessions) >= 16:
                raise VerificationError("Demasiadas sesiones locales activas.", 429)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = Binding(profile, time.monotonic())
            return token

    def unbind(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def revoke_profile(self, profile):
        with self.lock:
            for token, binding in list(self.sessions.items()):
                if binding.profile == profile:
                    del self.sessions[token]

    def binding(self, token):
        with self.lock:
            self._prune()
            binding = self.sessions.get(token)
            if binding is None:
                raise VerificationError("Vincula tu perfil para comenzar una sesión personal.", 401, "sin_sesion")
            return binding

    def start(self, token):
        with self.lock:
            binding = self.binding(token)
            attempt = binding.attempt
            if attempt and attempt.state in {"procesando", "generando", "comparando"}:
                raise VerificationError("Ya hay una comparación en curso.")
            binding.attempt = Attempt(secrets.token_urlsafe(18), time.monotonic())
            return binding.attempt.token

    def _attempt(self, token, identifier):
        binding = self.binding(token)
        attempt = binding.attempt
        if attempt is None or attempt.token != identifier:
            raise VerificationError("El intento terminó. Inicia una nueva verificación.")
        return binding, attempt

    def sample(self, token, identifier):
        with self.lock:
            binding, attempt = self._attempt(token, identifier)
            now = time.monotonic()
            if attempt.state != "esperando" or now - attempt.started >= RUN_SECONDS:
                raise VerificationError("El intento terminó. Inicia una nueva verificación.")
            if now - binding.last_quality < .30:
                raise VerificationError("Espera antes de revisar otro fotograma.", 429, "frecuencia")
            binding.last_quality = now

    def claim(self, token, identifier):
        with self.lock:
            binding, attempt = self._attempt(token, identifier)
            if attempt.result is not None:
                return binding.profile, attempt.result
            if attempt.state != "esperando" or time.monotonic() - attempt.started >= RUN_SECONDS:
                raise VerificationError("La comparación ya está en curso o el intento ha terminado.")
            attempt.state = "procesando"
            return binding.profile, None

    def stage(self, token, identifier, state):
        with self.lock:
            _, attempt = self._attempt(token, identifier)
            attempt.state = state

    def cancel(self, token, identifier):
        with self.lock:
            binding = self.binding(token)
            attempt = binding.attempt
            if attempt and attempt.token == identifier and attempt.result is None:
                binding.attempt = None

    def fail(self, token, identifier):
        with self.lock:
            try:
                _, attempt = self._attempt(token, identifier)
            except VerificationError:
                return
            attempt.state = "error_procesamiento"

    def complete(self, token, identifier, persist, trace):
        with self.lock:
            _, attempt = self._attempt(token, identifier)
            result = persist()
            attempt.result = result
            attempt.state = result["estado"]
            attempt.trace = trace
            attempt.finished = time.monotonic()
            return result

    def read(self, token, identifier):
        with self.lock:
            return self._attempt(token, identifier)[1].state

    def explore(self, token, operation):
        with self.lock:
            binding = self.binding(token)
            attempt = binding.attempt
            if not attempt or not attempt.result or attempt.result["operacion"] != operation or not attempt.trace:
                raise VerificationError("El detalle de esta verificación ya no está disponible.", 404)
            return binding.profile, attempt.trace


def verified_profile(profile):
    return get_db().execute("""SELECT p.id,p.name,COUNT(r.id) AS refs FROM participants p
        JOIN face_references r ON r.participant_id=p.id AND r.model=? WHERE p.id=? GROUP BY p.id""",
        (MODEL_ID, profile)).fetchone()


def compare(profile, raw, processor, cipher, sessions, token, attempt_id):
    """Decodifica una captura y compara únicamente las referencias de la sesión."""
    started = time.perf_counter()
    db = get_db()
    subject = verified_profile(profile)
    if subject is None:
        raise VerificationError("El perfil vinculado ya no tiene referencias compatibles.", 404)
    references = db.execute("""SELECT dimensions,embedding FROM face_references
        WHERE participant_id=? AND model=? ORDER BY slot""", (profile, MODEL_ID)).fetchall()
    trace = processor.process(raw, inspect=True,
                              on_infer=lambda: sessions.stage(token, attempt_id, "generando"))
    sessions.stage(token, attempt_id, "comparando")
    query = np.asarray(trace["embedding"], dtype="<f4")
    distances = []
    for reference in references:
        try:
            vector = np.frombuffer(cipher.decrypt(reference["embedding"]), dtype="<f4")
        except (InvalidToken, ValueError) as error:
            raise ModelUnavailable("Una referencia cifrada no se pudo recuperar.") from error
        if vector.shape != query.shape or vector.size != reference["dimensions"] or not np.isfinite(vector).all():
            raise ModelUnavailable("El perfil contiene una referencia incompatible.")
        distances.append(cosine_distance(vector, query))
    score = float(np.median(distances))
    config = settings()
    threshold, margin = config["threshold"], config["margin"]
    if margin > 0 and abs(score - threshold) <= margin:
        outcome = "no_concluyente"
    else:
        outcome = "coincidencia" if score <= threshold else "insuficiente"
    elapsed = round((time.perf_counter() - started) * 1000, 2)

    def persist():
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("""SELECT embedding FROM face_references
                WHERE participant_id=? AND model=? ORDER BY slot""", (profile, MODEL_ID)).fetchall()
            if not references or [r["embedding"] for r in references] != [r["embedding"] for r in current]:
                raise VerificationError("Las referencias cambiaron durante la comparación. Vuelve a intentarlo.")
            identifier, timestamp = db.execute("""INSERT INTO verifications
                (participant_id,distance,threshold,matched,outcome,duration,model,reference_count,margin)
                VALUES (?,?,?,?,?,?,?,?,?) RETURNING id,created_at""",
                (profile, score, threshold, outcome == "coincidencia", outcome, elapsed,
                 MODEL_ID, len(references), margin)).fetchone()
            record_event(db, "verificacion", [elapsed], profile)
        return {
            "mensaje": MESSAGES[outcome], "estado": outcome, "distancia": score,
            "similitud": 1 - score, "indice": (1 - score / 2) * 100, "umbral": threshold,
            "margen": margin, "milisegundos": elapsed, "referencias": len(references),
            "operacion": identifier, "fecha": timestamp.replace(" ", "T") + "Z",
            "modelo": MODEL_ID, "dimensiones": query.size,
            "alias": subject["name"] if outcome == "coincidencia" else None,
        }

    return sessions.complete(token, attempt_id, persist, trace)
