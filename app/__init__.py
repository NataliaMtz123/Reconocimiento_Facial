"""Fábrica Flask, encabezados de privacidad y dependencias locales."""
import io
import sqlite3
from pathlib import Path

from flask import Flask, Request, abort, jsonify, request

from .capture import Drafts
from .db import close_db, initialize
from .routes import routes
from .verification import PersonalSessions, VerificationError
from .vision import FaceProcessor, ImageError, ModelUnavailable

ROOT = Path(__file__).resolve().parent.parent


class MemoryRequest(Request):
    """Mantiene las fotos multipart en memoria con límite de tamaño por solicitud."""
    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return io.BytesIO()


def create_app(config=None):
    app = Flask(__name__)
    app.request_class = MemoryRequest
    app.config.update(
        DATABASE=ROOT / "instance" / "facenet.sqlite3",
        WEIGHTS=ROOT / "weights" / "20180402-114759-weights.h5",
        MAX_CONTENT_LENGTH=9 * 1024 * 1024,
        MAX_FORM_PARTS=16,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )
    app.config.update(config or {})
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)
    with app.app_context():
        initialize()
    app.extensions["face_processor"] = FaceProcessor(app.config["WEIGHTS"])
    app.extensions["face_drafts"] = Drafts()
    app.extensions["personal_sessions"] = PersonalSessions()
    app.register_blueprint(routes)

    @app.before_request
    def require_local_client():
        if request.method in {"POST", "DELETE"} and request.headers.get("X-FaceLab") != "local":
            abort(403)

    @app.after_request
    def privacy_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'; form-action 'self'; "
            "base-uri 'none'; object-src 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ImageError)
    def image_error(error):
        return jsonify(error=str(error), estado=error.code, calidad=error.quality), 422

    @app.errorhandler(VerificationError)
    def verification_error(error):
        return jsonify(error=str(error), estado=error.code), error.status

    @app.errorhandler(ModelUnavailable)
    def model_error(error):
        app.logger.error("Error de inferencia", exc_info=error)
        return jsonify(error=str(error), estado="error_procesamiento"), 503

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="El archivo supera el límite de 8 MiB.", estado="imagen_invalida"), 413

    @app.errorhandler(403)
    def forbidden(_error):
        return jsonify(error="La operación requiere una solicitud de la aplicación local."), 403

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.error("Error de SQLite", exc_info=error)
        return jsonify(error="No se pudo completar la operación en SQLite.", estado="error_procesamiento"), 503

    return app
