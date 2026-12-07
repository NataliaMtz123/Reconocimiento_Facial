"""Pruebas de migración, privacidad e inferencia real con retrato sintético."""
import base64
import io
import os
import sqlite3
from contextlib import closing
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

from app import create_app
from app.db import get_db
from app.routes import PAGES
from app.vision import cosine_distance

HEADERS = {"X-FaceLab": "local"}
FIXTURE = Path(os.environ.get("FACELAB_TEST_IMAGE", "tests/local/retrato.png"))


def png(image, format="PNG"):
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    return buffer.getvalue()


def samples():
    with Image.open(FIXTURE) as loaded:
        image = loaded.convert("RGB")
        return [png(ImageEnhance.Brightness(image).enhance(0.88 + index * 0.024), "JPEG") for index in range(8)]


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "test.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = self.app.test_client()

    def post(self, action, raw=None, **fields):
        data = {"consentimiento": "si", **fields}
        if raw is not None:
            data["imagen"] = (io.BytesIO(raw), "muestra.png")
        return self.client.post("/api/" + action, data=data, headers=HEADERS)

    def test_nueve_rutas_y_csrf(self):
        for page in PAGES:
            with self.subTest(page=page):
                response = self.client.get("/" + page)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'lang="es"', response.data)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.post("/api/registro").status_code, 403)

    def test_archivo_invalido_y_sin_rostro(self):
        invalid = self.post("vectores", b"archivo invalido")
        empty = self.post("calidad", png(Image.new("RGB", (320, 320), "gray")))
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json["estado"], "imagen_invalida")
        self.assertEqual(empty.status_code, 422)
        self.assertEqual(empty.json["estado"], "sin_rostro")

    def test_consentimiento_pose_y_ocho_capturas_obligatorios(self):
        key = "b" * 32
        self.assertEqual(self.post("registro", nombre="Prueba", sesion=key).status_code, 422)
        self.assertEqual(self.post("calidad", b"x", consentimiento="no").status_code, 422)
        self.assertEqual(self.post("capturas", b"x", sesion=key, paso="1").status_code, 422)

    def test_sesion_personal_requerida(self):
        self.assertEqual(self.client.post("/api/verificacion/intento", headers=HEADERS).status_code, 401)
        self.assertEqual(self.post("verificacion", b"imagen", perfil="1").status_code, 401)
        self.assertEqual(self.client.get("/api/verificacion/1/vector").status_code, 401)

    def start_attempt(self):
        response = self.client.post("/api/verificacion/intento", headers=HEADERS)
        self.assertEqual(response.status_code, 201, response.json)
        return response.json["intento"]

    def test_distancia_coseno(self):
        first = np.array([1, 0], dtype=np.float32)
        for other, distance in [(first, 0), (np.array([0, 1]), 1), (-first, 2)]:
            self.assertAlmostEqual(cosine_distance(first, other), distance)

    def test_configuracion_persistente(self):
        self.assertEqual(self.post("configuracion", umbral="0.4", margen="0.05").status_code, 200)
        self.assertIn(b'value="0.4"', self.client.get("/configuracion").data)
        self.assertEqual(self.post("configuracion", umbral="nan", margen="0.05").status_code, 422)

    def test_migracion_respalda_cifra_y_no_duplica(self):
        legacy = self.database.with_name("legacy.sqlite3")
        vector = bytes(2048)
        connection = sqlite3.connect(legacy)
        with connection:
            connection.executescript("""CREATE TABLE participants(id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, consent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                model TEXT NOT NULL, embedding BLOB NOT NULL CHECK(length(embedding)=2048));
                CREATE TABLE verifications(id INTEGER PRIMARY KEY, participant_id INTEGER NOT NULL
                REFERENCES participants(id) ON DELETE CASCADE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                distance REAL NOT NULL, threshold REAL NOT NULL, matched INTEGER NOT NULL);
                INSERT INTO verifications(id,participant_id,distance,threshold,matched) VALUES(4,7,.1,.35,1);""")
            connection.execute("INSERT INTO participants(id,name,model,embedding) VALUES(7,'Anterior','Modelo',?)", (vector,))
        connection.close()
        migrated = create_app({"TESTING": True, "DATABASE": legacy})
        with migrated.app_context():
            db = get_db()
            row = db.execute("SELECT * FROM face_references").fetchone()
            self.assertEqual(row["participant_id"], 7)
            self.assertNotEqual(row["embedding"], vector)
            self.assertEqual(migrated.extensions["face_cipher"].decrypt(row["embedding"]), vector)
            self.assertEqual(db.execute("SELECT id FROM verifications").fetchone()[0], 4)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        create_app({"TESTING": True, "DATABASE": legacy})
        backups = list(legacy.parent.glob("legacy.antes-v2-*.sqlite3"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as backup:
            self.assertEqual(backup.execute("SELECT embedding FROM participants").fetchone()[0], vector)

    @unittest.skipUnless(FIXTURE.is_file(), "Se requiere un retrato sintético o autorizado")
    def test_facenet_ocho_referencias_exploracion_verificacion_y_borrado(self):
        with Image.open(FIXTURE) as original_file:
            original = png(original_file.convert("RGB"), "JPEG")
        response = self.post("vectores", original)
        self.assertEqual(response.status_code, 200, response.json)
        data = response.json
        self.assertEqual(data["forma"], [1, 160, 160, 3])
        self.assertEqual(data["dimensiones"], 512)
        tensor = np.frombuffer(zlib.decompress(base64.b64decode(data["tensor"])), dtype="<f4")
        self.assertEqual(tensor.size, 76800)
        self.assertTrue(np.all((tensor >= -1) & (tensor <= 1)))
        self.assertAlmostEqual(data["estadisticas"]["norma"], 1, places=5)
        self.assertGreater(data["inferencia_ms"], 0)
        self.assertTrue(data["deteccion"].startswith("data:image/jpeg;base64,"))

        variants = samples()
        key = "a" * 32
        for index, photo in enumerate(variants, 1):
            response = self.post("capturas", photo, sesion=key, paso=str(index), pose_confirmada="si")
            self.assertEqual(response.status_code, 201, response.json)
        registered = self.post("registro", nombre="Perfil sintético", sesion=key)
        self.assertEqual(registered.status_code, 201, registered.json)
        profile = registered.json["perfil"]
        with self.app.app_context():
            db = get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM face_references").fetchone()[0], 8)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM consents").fetchone()[0], 1)
        binding = self.post("verificacion/sesion", perfil=str(profile))
        self.assertEqual(binding.status_code, 200, binding.json)
        self.assertIn("HttpOnly", binding.headers["Set-Cookie"])
        attempt = self.start_attempt()
        with Image.open(FIXTURE) as source:
            face = source.convert("RGB")
        face.thumbnail((340, 340))
        group = Image.new("RGB", (face.width * 2, face.height))
        group.paste(face, (0, 0))
        group.paste(face, (face.width, 0))
        warning = self.post("verificacion/calidad", png(group), intento=attempt)
        self.assertEqual(warning.json["estado"], "varios_rostros")
        verification = self.post("verificacion", original, intento=attempt, perfil="9999")
        self.assertEqual(verification.status_code, 200, verification.json)
        self.assertEqual(verification.json["estado"], "coincidencia")
        self.assertEqual(verification.json["alias"], "Perfil sintético")
        operation = verification.json["operacion"]
        duplicate = self.post("verificacion", original, intento=attempt)
        self.assertEqual(duplicate.json["operacion"], operation)
        self.assertEqual(self.app.test_client().get(f"/api/verificacion/{operation}/vector").status_code, 401)
        trace = self.client.get(f"/api/verificacion/{operation}/vector").json
        np.testing.assert_allclose(trace["embedding"], data["embedding"], atol=1e-6)
        score = verification.json["distancia"]
        self.assertLess(score, 0.35)
        self.assertEqual(verification.json["referencias"], 8)
        print(f"Distancia real del retrato sintético y sus ocho variantes: {score:.6f}")
        with self.app.app_context():
            db = get_db()
            cipher = self.app.extensions["face_cipher"]
            with db:
                for row in db.execute("SELECT id,embedding FROM face_references").fetchall():
                    opposite = -np.frombuffer(cipher.decrypt(row["embedding"]), dtype="<f4")
                    db.execute("UPDATE face_references SET embedding=? WHERE id=?",
                               (cipher.encrypt(opposite.tobytes()), row["id"]))
        rejected = self.post("verificacion", original, intento=self.start_attempt())
        self.assertEqual(rejected.json["estado"], "insuficiente")
        self.assertEqual(rejected.json["mensaje"], "No se pudo verificar el rostro")
        self.assertIsNone(rejected.json["alias"])
        # Un umbral igual al mínimo permitido y un margen amplio cubren la distancia original.
        self.assertEqual(self.post("configuracion", umbral="0.05", margen="0.05").status_code, 200)
        with self.app.app_context():
            db = get_db()
            cipher = self.app.extensions["face_cipher"]
            with db:
                for row in db.execute("SELECT id,embedding FROM face_references").fetchall():
                    restored = -np.frombuffer(cipher.decrypt(row["embedding"]), dtype="<f4")
                    db.execute("UPDATE face_references SET embedding=? WHERE id=?",
                               (cipher.encrypt(restored.tobytes()), row["id"]))
        uncertain = self.post("verificacion", original, intento=self.start_attempt())
        self.assertEqual(uncertain.json["estado"], "no_concluyente")
        self.assertEqual(self.client.delete("/api/verificacion/sesion", headers=HEADERS).status_code, 200)
        self.assertEqual(self.client.get("/api/verificacion/1/vector").status_code, 401)
        report = self.client.get("/api/historial.csv").data.decode("utf-8-sig")
        self.assertIn("Resultado no concluyente", report)
        self.assertNotIn("Perfil sintético", report)
        self.assertEqual(self.client.delete(f"/api/participantes/{profile}", headers=HEADERS).status_code, 200)
        with self.app.app_context():
            db = get_db()
            for table in ("participants", "face_references", "consents", "verifications"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
