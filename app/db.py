"""Conexiones, migración transaccional y cifrado local de referencias."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from flask import current_app, g

DDL = [
    """CREATE TABLE IF NOT EXISTS participants (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        consent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, model TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', updated_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS verifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, participant_id INTEGER NOT NULL
        REFERENCES participants(id) ON DELETE CASCADE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        distance REAL NOT NULL CHECK(distance BETWEEN 0 AND 2), threshold REAL NOT NULL,
        matched INTEGER NOT NULL CHECK(matched IN (0,1)), outcome TEXT, duration REAL,
        model TEXT, reference_count INTEGER, margin REAL)""",
    """CREATE TABLE IF NOT EXISTS consents (
        id INTEGER PRIMARY KEY, participant_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
        purpose TEXT NOT NULL, policy TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS face_references (
        id INTEGER PRIMARY KEY, participant_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
        slot INTEGER NOT NULL CHECK(slot BETWEEN 1 AND 8), pose TEXT NOT NULL, model TEXT NOT NULL,
        dimensions INTEGER NOT NULL CHECK(dimensions > 0), embedding BLOB NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(participant_id, slot))""",
    """CREATE TABLE IF NOT EXISTS settings (
        name TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, participant_id INTEGER REFERENCES participants(id) ON DELETE CASCADE,
        kind TEXT NOT NULL, vectors INTEGER NOT NULL CHECK(vectors >= 0),
        duration REAL CHECK(duration >= 0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    "CREATE INDEX IF NOT EXISTS verification_participant ON verifications(participant_id)",
    "CREATE INDEX IF NOT EXISTS verification_date ON verifications(created_at)",
    "CREATE INDEX IF NOT EXISTS events_kind ON events(kind, created_at)",
    "CREATE INDEX IF NOT EXISTS consent_participant ON consents(participant_id)",
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.create_function("fold", 1, str.casefold, deterministic=True)
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA secure_delete = ON")
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def columns(db, table):
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def initialize():
    """Respalda el esquema anterior y conserva identificadores, fechas y resultados."""
    db = get_db()
    database = Path(current_app.config["DATABASE"])
    legacy = "embedding" in columns(db, "participants")
    if legacy:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = database.with_name(f"{database.stem}.antes-v2-{stamp}.sqlite3")
        with closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)

    key_path = database.with_suffix(".key")
    if not key_path.exists():
        if "embedding" in columns(db, "face_references"):
            if db.execute("SELECT 1 FROM face_references LIMIT 1").fetchone():
                raise RuntimeError("Falta la clave de cifrado de SQLite. Restaura la clave local original.")
        try:
            descriptor = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(Fernet.generate_key())

    cipher = Fernet(key_path.read_bytes())
    current_app.extensions["face_cipher"] = cipher
    with db:
        db.execute("BEGIN IMMEDIATE")
        for statement in DDL:
            db.execute(statement)
        for table, additions in {
            "participants": {"description": "TEXT NOT NULL DEFAULT ''", "updated_at": "TEXT"},
            "verifications": {"outcome": "TEXT", "duration": "REAL", "model": "TEXT",
                              "reference_count": "INTEGER", "margin": "REAL"},
        }.items():
            existing = columns(db, table)
            for field, definition in additions.items():
                if field not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {field} {definition}")
        if "embedding" in columns(db, "participants"):
            for row in db.execute("SELECT * FROM participants").fetchall():
                db.execute("""INSERT INTO face_references
                    (participant_id, slot, pose, model, dimensions, embedding, created_at)
                    VALUES (?, 1, 'Referencia anterior', ?, ?, ?, ?)""",
                    (row["id"], row["model"], len(row["embedding"]) // 4,
                     cipher.encrypt(row["embedding"]), row["consent_at"]))
                db.execute("""INSERT INTO consents(participant_id, purpose, policy, created_at)
                    VALUES (?, 'registro', 'v1', ?)""", (row["id"], row["consent_at"]))
                db.execute("""INSERT INTO events(participant_id, kind, vectors, created_at)
                    VALUES (?, 'registro', 1, ?)""", (row["id"], row["consent_at"]))
            db.execute("""INSERT INTO events(participant_id, kind, vectors, created_at)
                SELECT participant_id, 'verificacion', 1, created_at FROM verifications""")
            db.execute("ALTER TABLE participants DROP COLUMN embedding")
        db.execute("PRAGMA user_version = 2")
