"""Recorrido de FaceVector AI en Chrome local con fotos sintéticas y cámara virtual."""
import json
import os
from pathlib import Path
import tempfile
from threading import Thread

import cv2
from PIL import Image
import numpy as np

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import create_app
from app.routes import PAGES
from tests.test_app import FIXTURE, samples


def main():
    if not FIXTURE.is_file():
        raise FileNotFoundError("Se requiere un retrato sintético o autorizado en " + str(FIXTURE))
    evidence = Path("evidencias") / "facevector"
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        app = create_app({"DATABASE": Path(temporary) / "browser.sqlite3"})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            video = Path(temporary) / "retrato.y4m"
            write_camera_fixture(video)
            check_browser(f"http://127.0.0.1:{server.server_port}", evidence, video)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


def write_camera_fixture(path):
    with Image.open(FIXTURE) as photo:
        photo = photo.convert("RGB")
        width = 480
        height = max(2, round(photo.height * width / photo.width / 2) * 2)
        frame = np.asarray(photo.resize((width, height)))
    yuv = cv2.cvtColor(frame, cv2.COLOR_RGB2YUV_I420).tobytes()
    with path.open("wb") as stream:
        stream.write(f"YUV4MPEG2 W{width} H{height} F15:1 Ip A1:1 C420jpeg\n".encode("ascii"))
        for _ in range(15):
            stream.write(b"FRAME\n")
            stream.write(yuv)


def check_browser(base, evidence, video):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=os.environ.get("FACELAB_BROWSER", "chrome"),
            args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                  f"--use-file-for-fake-video-capture={video}"],
        )
        page = browser.new_page(viewport={"width": 1366, "height": 900}, permissions=["camera"])
        page.set_default_timeout(18_000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for path, (title, _, _) in PAGES.items():
            assert page.goto(f"{base}/{path}").ok
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
        page.goto(base + "/registro")
        page.locator("#camera-start").click()
        expect(page.locator("#video")).to_be_visible()
        page.locator("#consentimiento").check()
        page.locator("#pose-confirmed").check()
        expect(page.locator("#capture-count")).to_have_text("1 / 8", timeout=90_000)
        page.locator("#camera-toggle").click()
        expect(page.locator("#video")).to_be_hidden()
        page.locator("#reset-capture").click()
        expect(page.locator("#capture-count")).to_have_text("0 / 8")
        page.locator("#nombre").fill("Perfil sintético")
        page.locator("#method").select_option("archivo")
        page.locator("#consentimiento").check()
        expect(page.locator("#submit")).to_be_disabled()
        photos = samples()
        for index, content in enumerate(photos, 1):
            page.locator("#imagen").set_input_files({
                "name": f"referencia-{index}.jpg", "mimeType": "image/jpeg", "buffer": content,
            })
            page.locator("#pose-confirmed").check()
            page.locator("#accept-file").click()
            expect(page.locator("#capture-count")).to_have_text(f"{index} / 8", timeout=90_000)
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=evidence / "registro.png", full_page=True)
        page.locator("#submit").click()
        expect(page.locator("#status")).to_contain_text("Perfil registrado")
        page.goto(base + "/verificacion")
        page.locator("#perfil").select_option(index=1)
        page.locator("#bind-profile input[type=checkbox]").check()
        page.get_by_role("button", name="Vincular mi perfil").click()
        expect(page.locator("#smart-verification")).to_be_visible()
        page.reload()
        expect(page.locator("#perfil")).to_have_count(0)
        page.locator("#camera-start").click()
        expect(page.locator("#video")).to_be_visible(timeout=15_000)
        try:
            expect(page.locator("#live-status")).to_have_text("Coincidencia suficiente", timeout=25_000)
        except AssertionError:
            print("Cámara:", page.locator("#video").evaluate("(v) => [v.readyState, v.videoWidth, v.paused]"))
            print("Orientación:", page.locator("#live-guidance").inner_text(), "JS:", errors)
            raise
        expect(page.locator("#live-result-detail")).to_contain_text("Perfil sintético")
        expect(page.locator("#live-metrics")).to_contain_text("512")
        expect(page.locator("#video")).to_be_hidden()
        page.screenshot(path=evidence / "verificacion-automatica.png", full_page=True)
        page.locator("#live-explore").click()
        expect(page.locator("#status")).to_contain_text("Tensor y vector de la verificación", timeout=20_000)
        expect(page.locator("#pipeline")).to_contain_text("512 componentes")
        for slot in ("A", "B"):
            page.locator("#vector-target").select_option(slot)
            page.locator("#imagen").set_input_files(FIXTURE)
            page.locator("#consentimiento").check()
            page.locator("#submit").click()
            expect(page.locator("#status")).to_contain_text("Tensor y vector generados", timeout=45_000)
        expect(page.locator("#compare-output")).to_contain_text("Distancia coseno")
        page.get_by_text("Inspeccionar el tensor float32").click()
        page.locator("#tensor-y").fill("79")
        expect(page.locator("#tensor-output")).to_contain_text("RGB normalizado")
        for mode in ("bar", "histogram", "heatmap", "line"):
            page.locator("#chart-mode").select_option(mode)
        page.get_by_text("Tabla de valores numéricos").click()
        page.locator("#next-values").click()
        expect(page.locator("#value-page")).to_contain_text("Página 2")
        expect(page.locator("#export-json")).to_be_disabled()
        page.locator("#export-consent").check()
        with page.expect_download() as download:
            page.locator("#export-json").click()
        payload = json.loads(download.value.path().read_text(encoding="utf-8"))
        assert len(payload) == 2 and all(item["dimensiones"] == len(item["embedding"]) == 512 for item in payload)
        with page.expect_download() as download:
            page.locator("#export-csv").click()
        assert len(download.value.path().read_text(encoding="utf-8").splitlines()) == 1025
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=evidence / "vectores.png", full_page=True)

        page.goto(base)
        assert page.evaluate("Object.keys(Chart.instances).length === 4")
        page.screenshot(path=evidence / "panel.png", full_page=True)
        page.locator("[data-theme-toggle]").first.click()
        assert page.locator("html").get_attribute("data-bs-theme") == "dark"
        page.screenshot(path=evidence / "panel-oscuro.png")
        page.goto(base + "/historial")
        expect(page.get_by_role("cell", name="Perfil sintético", exact=True)).to_be_visible()
        with page.expect_download() as download:
            page.get_by_role("link", name="Reporte CSV").click()
        assert "Perfil sintético" not in download.value.path().read_text(encoding="utf-8-sig")
        page.goto(base + "/participantes")
        page.get_by_role("button", name="Eliminar").click()
        page.locator("dialog").get_by_role("button", name="Eliminar").click()
        expect(page.locator("#toast-zone")).to_contain_text("eliminados")
        page.goto(base + "/historial")
        expect(page.get_by_text("Aún no hay verificaciones")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        for path in ("inicio", "registro", "vectores", "participantes", "laboratorio"):
            page.goto(f"{base}/{path}")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), path
        page.locator("#nav-toggle").click()
        expect(page.locator("#navigation")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#navigation")).to_be_hidden()
        assert not errors, errors
        browser.close()
        print("Chrome aprobó navegación, captura automática con cámara virtual, ocho referencias por archivo, verificación, gráficas, dos vectores, JSON/CSV, historial, borrado, temas y ancho móvil.")


if __name__ == "__main__":
    main()
