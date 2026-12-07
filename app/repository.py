"""Consultas de perfiles, historial y métricas del laboratorio."""
from flask import current_app

from .db import get_db


def profile_rows(query="", state=""):
    return get_db().execute("""
        SELECT p.*, COUNT(r.id) AS refs FROM participants p
        LEFT JOIN face_references r ON r.participant_id = p.id
        WHERE instr(fold(p.name), fold(?)) > 0 OR ? = ''
        GROUP BY p.id HAVING ? = '' OR (? = 'completo' AND refs = 8)
        OR (? = 'anterior' AND refs < 8)
        ORDER BY p.name COLLATE NOCASE, p.id
        """, (query, query, state, state, state)).fetchall()


def history_rows(filters, limit=1000):
    return get_db().execute("""
        SELECT v.*, p.name, COALESCE(v.model,p.model) AS effective_model,
        COALESCE(v.outcome, CASE v.matched WHEN 1 THEN 'coincidencia' ELSE 'insuficiente' END) AS result
        FROM verifications v JOIN participants p ON p.id=v.participant_id
        WHERE (? IS NULL OR p.id=?) AND (?='' OR date(v.created_at)>=?)
        AND (?='' OR date(v.created_at)<=?) AND (?='' OR
        COALESCE(v.outcome, CASE v.matched WHEN 1 THEN 'coincidencia' ELSE 'insuficiente' END)=?)
        ORDER BY v.id DESC LIMIT ?
        """, (filters["perfil"], filters["perfil"], filters["desde"], filters["desde"],
              filters["hasta"], filters["hasta"], filters["resultado"], filters["resultado"], limit)).fetchall()


def settings():
    values = {"threshold": 0.35, "margin": 0.02}
    for row in get_db().execute("SELECT name, value FROM settings"):
        if row["name"] in values:
            values[row["name"]] = float(row["value"])
    return values


def record_event(db, kind, durations, profile=None):
    db.executemany("INSERT INTO events(participant_id, kind, vectors, duration) VALUES (?, ?, 1, ?)",
                   [(profile, kind, duration) for duration in durations])


def save_profile(name, description, samples, model, profile=None):
    """Aplica los ocho cambios juntos y preserva el historial al actualizar."""
    db = get_db()
    cipher = current_app.extensions["face_cipher"]
    with db:
        db.execute("BEGIN IMMEDIATE")
        purpose = "actualizacion" if profile is not None else "registro"
        if profile is None:
            profile = db.execute("""INSERT INTO participants(name, description, model, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)""", (name, description, model)).lastrowid
        else:
            updated = db.execute("""UPDATE participants SET name=?, description=?, model=?,
                updated_at=CURRENT_TIMESTAMP WHERE id=?""", (name, description, model, profile))
            if updated.rowcount != 1:
                return None
            db.execute("DELETE FROM face_references WHERE participant_id=?", (profile,))
        db.executemany("""INSERT INTO face_references
            (participant_id, slot, pose, model, dimensions, embedding) VALUES (?, ?, ?, ?, ?, ?)""",
            [(profile, index, sample.pose, model, sample.vector.size, cipher.encrypt(sample.vector.tobytes()))
             for index, sample in enumerate(samples, 1)])
        db.execute("INSERT INTO consents(participant_id, purpose, policy) VALUES (?, ?, 'v2')",
                   (profile, purpose))
        record_event(db, purpose, [sample.duration for sample in samples], profile)
    return profile


def dashboard(processor, profiles):
    db = get_db()
    results = dict(db.execute("""SELECT COALESCE(outcome, CASE matched WHEN 1 THEN 'coincidencia'
        ELSE 'insuficiente' END), COUNT(*) FROM verifications GROUP BY 1""").fetchall())
    vectors, average = db.execute("SELECT COALESCE(SUM(vectors),0), AVG(duration) FROM events").fetchone()
    activity = db.execute("""SELECT date(created_at), COUNT(*) FROM verifications
        GROUP BY 1 ORDER BY 1 DESC LIMIT 14""").fetchall()[::-1]
    timings = db.execute("""SELECT id, ROUND(duration, 2) FROM events WHERE duration IS NOT NULL
        ORDER BY id DESC LIMIT 20""").fetchall()[::-1]
    return {
        "profiles": len(profiles), "refs": sum(row["refs"] for row in profiles),
        "vectors": vectors, "checks": sum(results.values()), "matches": results.get("coincidencia", 0),
        "negative": results.get("insuficiente", 0), "inconclusive": results.get("no_concluyente", 0),
        "average": round(average, 1) if average is not None else None,
        "database": "Conectada", "runtime": processor.status(),
        "activity": [list(item) for item in activity], "timings": [list(item) for item in timings],
        "references": [[row["name"], row["refs"]] for row in profiles[:20]],
    }
