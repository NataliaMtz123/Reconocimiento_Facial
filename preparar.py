"""Descarga y comprueba los recursos públicos necesarios para el modo local."""
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "app" / "static" / "vendor"
RELEASE = "https://github.com/faustomorales/keras-facenet/releases/download/v0.3.1/"
CDN = "https://cdn.jsdelivr.net/npm/"
RESOURCES = [
    (VENDOR / "chart.umd.js", CDN + "chart.js@4.4.9/dist/chart.umd.js", "de315773454b6076b63990bfa05ce5155a37f71992c87d7bb5f9a2ea698697ef"),
    (VENDOR / "fonts" / "inter.woff2", CDN + "@fontsource-variable/inter@5.2.5/files/inter-latin-wght-normal.woff2", "f052ee44c3728dfd23aba8a4567150bc314d23903026fbb6ad089422c2df56af"),
    (VENDOR / "chart-LICENSE.md", CDN + "chart.js@4.4.9/LICENSE.md", "41a84aa2caba645f966a18d9c2056b73e6d3a81d80bc0046bc0011a2634d4cce"),
    (VENDOR / "inter-LICENSE", CDN + "@fontsource-variable/inter@5.2.5/LICENSE", "18aabf190848725e2576eefb5c29ba06aac1029d02132252a7f312eac2e50cf3"),
    (ROOT / "weights" / "20180402-114759-weights.h5",
     RELEASE + "20180402-114759-weights.h5",
     "8b71e7045497e841c00ee568f031d1a4d30908fceadf6884aef2dec4d545202b"),
    (VENDOR / "bootstrap.min.css", CDN + "bootstrap@5.3.3/dist/css/bootstrap.min.css",
     "3c8f27e6009ccfd710a905e6dcf12d0ee3c6f2ac7da05b0572d3e0d12e736fc8"),
    (VENDOR / "icons.css", CDN + "bootstrap-icons@1.11.3/font/bootstrap-icons.min.css", "f643d6fe7e679f9de3e16311600c5ef5cd6b098f7a3a8828fcc29255d2b33e62"),
    (VENDOR / "fonts" / "bootstrap-icons.woff2", CDN + "bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff2", "476adf42b40325098fcfa8b36ab3e769186bb4f6ce6a249753e2e1a9c22bf99e"),
    (VENDOR / "fonts" / "bootstrap-icons.woff", CDN + "bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff", "bb1de989b83970f6f4e54de1cd974c5cba55b73582da5e1b225a6d0edf029483"),
]


def download(target, url, expected):
    """Publica el archivo local únicamente después de completar la descarga."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        with target.open("rb") as existing:
            if expected is None or hashlib.file_digest(existing, "sha256").hexdigest() == expected:
                return
    print(f"Descargando {target.name}", flush=True)
    temporary = target.with_suffix(target.suffix + ".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=45) as source, temporary.open("wb") as output:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
                output.write(block)
        if expected and digest.hexdigest() != expected:
            raise ValueError(f"SHA-256 inesperado para {target.name}: {digest.hexdigest()}")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    for resource in RESOURCES:
        download(*resource)
    print("Pesos y recursos locales listos.")
