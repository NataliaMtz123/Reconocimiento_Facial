"""Procesamiento facial local y ejecución del modelo FaceNet con TensorFlow."""
import base64
import importlib.metadata
import io
import threading
import time
import zlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MODEL_KEY = "20180402-114759"
MODEL_ID = f"FaceNet Inception-ResNet-v1 · {MODEL_KEY}"
SIZE = 160
DIMENSIONS = 512  # Contrato del artefacto publicado. La salida se obtiene del modelo cargado.
THRESHOLD = 0.35


class ImageError(ValueError):
    def __init__(self, message, code="imagen_invalida", quality=None):
        super().__init__(message)
        self.code = code
        self.quality = quality


class ModelUnavailable(RuntimeError):
    pass


class FaceProcessor:
    def __init__(self, weights):
        self.weights = Path(weights)
        self.model = None
        self.tf = None
        self.failed = False
        self.lock = threading.Lock()
        try:
            self.version = importlib.metadata.version("tensorflow")
        except importlib.metadata.PackageNotFoundError:
            self.version = None

    def status(self):
        if self.model is not None and not self.failed:
            model = "Operativo"
        elif self.failed:
            model = "Error de procesamiento"
        elif not self.weights.is_file():
            model = "Pesos ausentes"
        else:
            model = "Disponible · pendiente de carga"
        return {
            "tensorflow": f"{self.version} · " + ("inicializado" if self.tf else "instalado")
            if self.version else "No disponible",
            "model": model, "name": MODEL_ID,
            "dimensions": self.model.output_shape[-1] if self.model else None,
        }

    def _infer(self, face):
        with self.lock:
            try:
                if self.model is None:
                    import tensorflow as tf
                    from keras_facenet.inception_resnet_v1 import InceptionResNetV1
                    from keras_facenet.metadata import MODEL_METADATA

                    metadata = MODEL_METADATA[MODEL_KEY]
                    size = metadata["image_size"]
                    self.tf = tf
                    model = InceptionResNetV1(input_shape=(size, size, 3), classes=metadata["dimensions"])
                    model.load_weights(str(self.weights))
                    self.model = model
                size = self.model.input_shape[1]
                resized = resize_face(face, size)
                tensor = (self.tf.convert_to_tensor(resized[None], dtype=self.tf.float32) - 127.5) / 127.5
                start = time.perf_counter()
                output = self.model(tensor, training=False).numpy()
                inference = (time.perf_counter() - start) * 1000
                if output.shape != (1, self.model.output_shape[-1]) or not np.isfinite(output).all():
                    raise ValueError("Forma o valores de salida inesperados")
                norm = np.linalg.norm(output[0])
                if not np.isfinite(norm) or norm <= 0:
                    raise ValueError("Norma de salida inválida")
            except Exception as error:
                self.failed = True
                raise ModelUnavailable("No se pudo ejecutar FaceNet. Revisa la instalación y los pesos.") from error
            self.failed = False
        return resized, tensor.numpy(), (output[0] / norm).astype("<f4"), inference

    def process(self, raw, inspect=False, timed=False, on_infer=None):
        started = time.perf_counter()
        image = decode_image(raw)
        face, quality, box = crop_face(image)
        if on_infer is not None:
            on_infer()
        resized, tensor, embedding, inference = self._infer(face)
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        if not inspect:
            return (embedding, elapsed) if timed else embedding
        x, y, w, h = box
        annotated = image.copy()
        cv2.rectangle(annotated, (x, y), (x + w, y + h), (20, 184, 166), max(2, image.shape[0] // 180))
        return {
            "modelo": MODEL_ID, "dimensiones": embedding.size, "forma": list(tensor.shape),
            "tipo": str(tensor.dtype), "forma_original": list(image.shape),
            "forma_procesada": list(resized.shape),
            "tensor": base64.b64encode(zlib.compress(tensor.astype("<f4").tobytes())).decode("ascii"),
            "minimo": float(tensor.min()), "maximo": float(tensor.max()),
            "estadisticas": {"minimo": float(embedding.min()), "maximo": float(embedding.max()),
                "media": float(embedding.mean()), "desviacion": float(embedding.std()),
                "norma": float(np.linalg.norm(embedding))},
            "embedding": embedding.tolist(), "milisegundos": elapsed, "inferencia_ms": round(inference, 2),
            "original": preview(image), "deteccion": preview(annotated),
            "recorte": preview(face), "procesada": preview(resized), "calidad": quality,
        }


def decode_image(raw):
    if not raw:
        raise ImageError("Selecciona o captura una imagen.")
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > 16_000_000:
                raise ImageError("La imagen supera los 16 megapíxeles.")
            if min(source.size) < 120:
                raise ImageError("La imagen debe medir al menos 120 × 120 píxeles.")
            if getattr(source, "is_animated", False):
                raise ImageError("Usa una fotografía fija.")
            return np.asarray(ImageOps.exif_transpose(source).convert("RGB"))
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ImageError("Archivo inválido. Usa una imagen JPG, PNG o WebP.") from error


def resize_face(crop, size):
    interpolation = cv2.INTER_AREA if max(crop.shape[:2]) > size else cv2.INTER_LINEAR
    return cv2.resize(crop, (size, size), interpolation=interpolation)


def crop_face(image):
    """Valida un solo rostro, margen, luz y nitidez. Devuelve su rectángulo real."""
    height, width = image.shape[:2]
    ratio = min(1.0, 850 / max(height, width))
    reduced = cv2.resize(image, (round(width * ratio), round(height * ratio)), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(reduced, cv2.COLOR_RGB2GRAY)
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = detector.detectMultiScale(cv2.equalizeHist(gray), scaleFactor=1.1, minNeighbors=5, minSize=(34, 34))
    if len(faces) == 0:
        raise ImageError("No se detectó un rostro frontal. Usa un giro leve y buena luz.", "sin_rostro")
    if len(faces) != 1:
        raise ImageError("Se detectó más de un rostro. Usa una foto individual.", "varios_rostros")
    x, y, w, h = (round(int(value) / ratio) for value in faces[0])
    if min(w, h) < 80:
        raise ImageError("El rostro es pequeño. Acércate a la cámara.", "calidad")
    margin = round(max(w, h) * 0.12)
    crop = image[max(0, y-margin):y+h+margin, max(0, x-margin):x+w+margin]
    gray_face = cv2.cvtColor(resize_face(crop, SIZE), cv2.COLOR_RGB2GRAY)
    light = float(gray_face.mean())
    sharpness = float(cv2.Laplacian(gray_face, cv2.CV_64F).var())
    quality = {"luz": round(light, 2), "nitidez": round(sharpness, 2),
               "marco": [x / width, y / height, w / width, h / height]}
    if not 45 <= light <= 215:
        raise ImageError("La iluminación es insuficiente o excesiva.", "calidad", quality)
    if sharpness < 35:
        raise ImageError("La imagen está borrosa. Mantén la cámara quieta.", "calidad", quality)
    return crop, quality, (x, y, w, h)


def preview(image):
    height, width = image.shape[:2]
    ratio = min(1, 650 / max(height, width))
    resized = cv2.resize(image, (round(width * ratio), round(height * ratio)))
    ok, data = cv2.imencode(".jpg", cv2.cvtColor(resized, cv2.COLOR_RGB2BGR),
                            [cv2.IMWRITE_JPEG_QUALITY, 83])
    if not ok:
        raise ImageError("No se pudo generar la vista previa.")
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def cosine_distance(first, second):
    return float(np.clip(1.0 - np.dot(first, second), 0, 2))
