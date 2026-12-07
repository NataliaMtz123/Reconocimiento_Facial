"""Inicia FaceVector AI en la interfaz local."""
import argparse

from app import create_app

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5000, help="Puerto HTTP local")
    arguments = parser.parse_args()
    if not 1024 <= arguments.port <= 65535:
        parser.error("El puerto debe estar entre 1024 y 65535.")
    create_app().run(host="127.0.0.1", port=arguments.port, debug=False)
