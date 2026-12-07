"""Inicializa o migra SQLite y comprueba la integridad."""
from app import create_app
from app.db import get_db

if __name__ == "__main__":
    with create_app().app_context():
        database = get_db()
        if database.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("SQLite requiere revisión de integridad.")
        if database.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("SQLite contiene claves foráneas inválidas.")
        print("SQLite inicializado. Integridad y claves foráneas correctas.")
