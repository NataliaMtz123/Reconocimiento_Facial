"""Navegación y API local para registro, verificación y exploración."""
import csv
import io
import math
from datetime import date

from flask import Blueprint, abort, current_app, jsonify, render_template, request, send_file

from .capture import POSES
from .db import get_db
from .repository import dashboard, history_rows, profile_rows, record_event, save_profile, settings
from .verification import COOKIE, SESSION_SECONDS, VerificationError, compare, verified_profile
from .vision import MODEL_ID, ImageError, crop_face, decode_image

routes = Blueprint("ui", __name__)
PAGES = {
    "inicio": ("Panel de control", "grid-1x2", "Actividad y estado del entorno facial."),
    "registro": ("Registro facial", "person-plus", "Ocho referencias consentidas para cada perfil."),
    "verificacion": ("Verificación facial", "shield-check", "Compara una captura con las referencias de tu perfil."),
    "vectores": ("Explorador de vectores", "activity", "Observa la transformación de píxeles en características faciales."),
    "participantes": ("Perfiles registrados", "people", "Consulta, actualiza o elimina las referencias locales."),
    "historial": ("Historial de verificaciones", "clock-history", "Consulta el resultado y los parámetros de cada comparación."),
    "laboratorio": ("Laboratorio de IA", "cpu", "Experimenta con tensores y medidas de similitud."),
    "configuracion": ("Configuración", "sliders", "Ajusta los parámetros de la demostración."),
    "modelo": ("Acerca del sistema", "info-circle", "Modelo, alcance y privacidad de FaceVector AI."),
}
LABELS = {"coincidencia": "Coincidencia suficiente", "insuficiente": "Coincidencia insuficiente",
          "no_concluyente": "Resultado no concluyente"}


def processor():
    return current_app.extensions["face_processor"]


def drafts():
    return current_app.extensions["face_drafts"]


def consent():
    if request.form.get("consentimiento") != "si":
        raise ImageError("Confirma el consentimiento para esta operación.")


def image_input():
    consent()
    upload = request.files.get("imagen")
    raw = upload.read(8 * 1024 * 1024 + 1) if upload else b""
    if len(raw) > 8 * 1024 * 1024:
        abort(413)
    return raw


def filters():
    values = {key: request.args.get(key, "") for key in ("desde", "hasta", "resultado")}
    for key in ("desde", "hasta"):
        if values[key]:
            try:
                values[key] = date.fromisoformat(values[key]).isoformat()
            except ValueError:
                values[key] = ""
    if values["resultado"] not in LABELS:
        values["resultado"] = ""
    values["perfil"] = request.args.get("perfil", type=int)
    return values


@routes.get("/")
@routes.get("/<page>")
def page_view(page="inicio"):
    if page not in PAGES:
        abort(404)
    profiles = profile_rows() if page in {"inicio", "verificacion", "historial"} else []
    context = {"page": page, "pages": PAGES, "model": MODEL_ID, "poses": POSES,
               "profiles": profiles, "labels": LABELS, "search": "", "state": "",
               "paging": 1, "total_pages": 1}
    if page == "inicio":
        context.update(stats=dashboard(processor(), profiles), history=history_rows(filters(), 6))
    if page == "historial":
        selected = filters()
        context.update(selected=selected, history=history_rows(selected, 500))
    if page == "participantes":
        search = request.args.get("q", "")[:100].strip()
        state = request.args.get("estado", "")
        if state not in {"completo", "anterior"}:
            state = ""
        result = profile_rows(search, state)
        total = max(1, math.ceil(len(result) / 10))
        paging = min(total, max(1, request.args.get("p", 1, type=int)))
        context.update(profiles=result[(paging - 1) * 10:paging * 10], search=search,
                       state=state, paging=paging, total_pages=total)
    if page == "verificacion":
        try:
            binding = personal_sessions().binding(session_token())
        except VerificationError:
            context["personal"] = None
        else:
            context["personal"] = verified_profile(binding.profile)
    if page == "registro":
        target = request.args.get("actualizar", type=int)
        existing = get_db().execute("SELECT id,name,description FROM participants WHERE id=?", (target,)).fetchone()
        if target is not None and existing is None:
            abort(404)
        context["existing"] = existing
    if page in {"configuracion", "laboratorio", "verificacion", "modelo"}:
        context.update(settings=settings(), runtime=processor().status())
    return render_template("index.html", **context)


@routes.post("/api/calidad")
def quality():
    _, measurements, _ = crop_face(decode_image(image_input()))
    return jsonify(calidad=measurements)


@routes.post("/api/capturas")
def capture():
    key = request.form.get("sesion")
    drafts().validate_key(key)
    slot = request.form.get("paso", type=int)
    if slot is None or not 1 <= slot <= len(POSES) or request.form.get("pose_confirmada") != "si":
        raise ImageError("Confirma la pose indicada antes de guardar esta referencia.")
    raw = image_input()
    vector, elapsed = processor().process(raw, timed=True)
    drafts().put(key, slot, vector, elapsed, raw)
    return jsonify(mensaje="Referencia válida.", milisegundos=elapsed), 201


@routes.delete("/api/capturas/<key>")
@routes.delete("/api/capturas/<key>/<int:slot>")
def clear_capture(key, slot=None):
    drafts().remove(key, slot)
    return "", 204


@routes.post("/api/registro")
def register():
    consent()
    name = " ".join(request.form.get("nombre", "").split())
    description = request.form.get("descripcion", "").strip()
    if not 2 <= len(name) <= 100 or not name.isprintable() or len(description) > 300:
        raise ImageError("Usa un alias de 2 a 100 caracteres y una descripción de hasta 300.")
    profile = request.form.get("perfil", type=int)
    updated = drafts().finish(request.form.get("sesion"),
                              lambda samples: save_profile(name, description, samples, MODEL_ID, profile))
    if updated is None:
        return jsonify(error="El perfil ya no existe."), 404
    message = "Referencias actualizadas." if profile is not None else "Perfil registrado con ocho referencias."
    return jsonify(mensaje=message, perfil=updated), 200 if profile else 201


def personal_sessions():
    return current_app.extensions["personal_sessions"]


def session_token():
    return request.cookies.get(COOKIE)


@routes.post("/api/verificacion/sesion")
def bind_verification_profile():
    consent()
    profile = verified_profile(request.form.get("perfil", type=int))
    if profile is None:
        raise VerificationError("Selecciona un perfil autorizado con referencias compatibles.", 404)
    token = personal_sessions().bind(session_token(), profile["id"])
    response = jsonify(mensaje="Perfil vinculado a esta sesión local.")
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="Strict",
                        secure=request.is_secure)
    return response


@routes.delete("/api/verificacion/sesion")
def unbind_verification_profile():
    personal_sessions().unbind(session_token())
    response = jsonify(mensaje="Sesión desvinculada.")
    response.delete_cookie(COOKIE, httponly=True, samesite="Strict", secure=request.is_secure)
    return response


@routes.post("/api/verificacion/intento")
def start_verification():
    binding = personal_sessions().binding(session_token())
    if verified_profile(binding.profile) is None:
        raise VerificationError("El perfil vinculado ya no tiene referencias compatibles.", 404)
    return jsonify(intento=personal_sessions().start(session_token())), 201


@routes.get("/api/verificacion/intento/<identifier>")
def verification_stage(identifier):
    return jsonify(estado=personal_sessions().read(session_token(), identifier))


@routes.delete("/api/verificacion/intento/<identifier>")
def cancel_verification(identifier):
    personal_sessions().cancel(session_token(), identifier)
    return "", 204


@routes.post("/api/verificacion/calidad")
def verification_quality():
    sessions = personal_sessions()
    sessions.sample(session_token(), request.form.get("intento"))
    if not sessions.quality_workers.acquire(blocking=False):
        raise VerificationError("Espera antes de revisar otro fotograma.", 429, "frecuencia")
    try:
        _, measurements, _ = crop_face(decode_image(image_input()))
    finally:
        sessions.quality_workers.release()
    return jsonify(calidad=measurements)


@routes.post("/api/verificacion")
def verify():
    raw = image_input()
    sessions = personal_sessions()
    token = session_token()
    attempt_id = request.form.get("intento")
    profile, cached = sessions.claim(token, attempt_id)
    if cached is not None:
        return jsonify(cached)
    try:
        result = compare(profile, raw, processor(), current_app.extensions["face_cipher"],
                         sessions, token, attempt_id)
    except Exception:
        sessions.fail(token, attempt_id)
        raise
    return jsonify(result)


@routes.get("/api/verificacion/<int:operation>/vector")
def verification_vector(operation):
    profile, trace = personal_sessions().explore(session_token(), operation)
    if verified_profile(profile) is None:
        raise VerificationError("El perfil vinculado ya no está disponible.", 404)
    payload = current_app.json.dumps(trace).encode("utf-8")
    return send_file(io.BytesIO(payload), mimetype="application/json", conditional=False)



@routes.post("/api/vectores")
def vectors():
    result = processor().process(image_input(), inspect=True)
    db = get_db()
    with db:
        record_event(db, "exploracion", [result["milisegundos"]])
    payload = current_app.json.dumps(result).encode("utf-8")
    return send_file(io.BytesIO(payload), mimetype="application/json", conditional=False)


@routes.post("/api/configuracion")
def configure():
    threshold = request.form.get("umbral", type=float)
    margin = request.form.get("margen", type=float)
    if threshold is None or margin is None or not 0.05 <= threshold <= 1 or not 0 <= margin <= min(0.2, threshold):
        raise ImageError("Usa un umbral entre 0.05 y 1 y un margen entre 0 y 0.20, inferior o igual al umbral.")
    db = get_db()
    with db:
        db.executemany("""INSERT INTO settings(name,value) VALUES (?,?) ON CONFLICT(name)
            DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP""",
            (("threshold", str(threshold)), ("margin", str(margin))))
    return jsonify(mensaje="Configuración guardada.")


@routes.delete("/api/participantes/<int:profile>")
def delete(profile):
    db = get_db()
    with db:
        cursor = db.execute("DELETE FROM participants WHERE id=?", (profile,))
    if cursor.rowcount == 0:
        return jsonify(error="El perfil ya no existe."), 404
    personal_sessions().revoke_profile(profile)
    return jsonify(mensaje="Perfil, referencias, consentimientos e historial eliminados.")


@routes.get("/api/historial.csv")
def report():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("operacion", "fecha_utc", "resultado", "distancia_coseno", "umbral", "duracion_ms", "modelo"))
    for item in history_rows(filters(), -1):
        writer.writerow((item["id"], item["created_at"], LABELS[item["result"]], item["distance"],
                         item["threshold"], item["duration"], item["effective_model"]))
    return send_file(io.BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                     download_name="historial-facevector.csv", as_attachment=True, conditional=False)
