# FaceVector AI — Plataforma de inteligencia facial

Aplicación local para **Fundamentos de Inteligencia Artificial**. Registra ocho referencias faciales consentidas, genera embeddings reales con TensorFlow y verifica una captura contra el perfil elegido. El explorador presenta los datos de cada etapa de procesamiento.

## Problema y justificación

Una imagen digital contiene píxeles. Para comparar capturas faciales se necesita una representación que reúna características útiles para calcular similitud. El laboratorio permite ver la transformación, medir la distancia y revisar el efecto de usar varias referencias.

## Objetivos y alcance

El objetivo general es demostrar el uso de TensorFlow para generar embeddings faciales y aplicar una verificación individual con consentimiento. Los objetivos específicos son guiar ocho capturas válidas, mostrar el tensor real y el vector generado, comparar contra un único perfil y mantener datos y auditoría en el equipo. El alcance es educativo. Se excluyen búsquedas por identidad, clasificación de desconocidos, vigilancia y autenticación de producción.

## Requerimientos

| Funcionales | No funcionales |
| --- | --- |
| Registrar, actualizar y eliminar perfiles con ocho referencias nuevas y consentimiento. | Ejecución local, interfaz en español y diseño adaptable. |
| Comparar con el perfil seleccionado y registrar el resultado. | Cifrado de vectores, validación de entradas y transacciones. |
| Explorar dos embeddings, sus tensores y gráficas. | Procesamiento real, trazabilidad de métricas y accesibilidad por teclado. |
| Administrar perfiles, filtros, historial, reportes y configuración. | Recursos web alojados localmente y scripts reproducibles para PowerShell. |

## Arquitectura y estructura

```text
app/
  __init__.py       Fábrica Flask y privacidad
  routes.py         Controladores HTTP
  capture.py        Registro guiado y borradores
  db.py             Conexiones, respaldo, migración y clave
  repository.py     Consultas y transacciones
  vision.py         Validación, OpenCV y FaceNet
  templates/        Plantilla base, componentes y nueve pantallas
  static/           Diseño, cámara, gráficas y recursos visuales
docs/               Diagramas, manuales, diccionario y exposición
tests/              Pruebas Python y Chrome
instance/           SQLite, clave y respaldos locales excluidos de Git
weights/            Pesos de FaceNet descargados por preparar.py
```

[Arquitectura, flujo, entidad-relación, casos de uso y secuencias](docs/diagramas.md) · [Diccionario de datos](docs/diccionario.md) · [Manual técnico](docs/manual-tecnico.md)

SQLite conserva perfiles, consentimiento, referencias con embeddings cifrados, verificaciones, configuración y eventos. La migración respalda la base anterior, mantiene sus identificadores y fecha de registro y conserva las verificaciones existentes. El perfil histórico puede seguir usándose con su referencia anterior hasta actualizarlo.

## Modelo y tecnologías

| Componente | Versión o contrato |
| --- | --- |
| Entorno | Python 3.11 x64 · Flask 3.1.3 · SQLite de Python |
| Modelo | FaceNet Inception-ResNet-v1 · pesos 20180402-114759 · VGGFace2 |
| Inferencia | TensorFlow 2.15.1 para CPU · Keras 2.15.0 · keras-facenet 0.3.2 |
| Imágenes | OpenCV 4.11.0.86 · NumPy 1.26.4 · Pillow 11.3.0 |
| Cifrado | Fernet mediante cryptography 51.0.1 |
| Interfaz | HTML5, CSS3 y JavaScript · Bootstrap 5.3.3 · Chart.js 4.4.9 · Bootstrap Icons 1.11.3 · Inter Variable 5.2.5 |

FaceNet toma un tensor RGB `1 × 160 × 160 × 3` de tipo `float32`. El programa calcula `(píxel − 127.5) / 127.5` y ejecuta el modelo de Keras sobre TensorFlow. La dimensión se valida contra la salida de la red cargada. El modelo seleccionado genera 512 componentes y la aplicación valida su finitud y los normaliza con norma L2. El explorador muestra tiempo total y tiempo de inferencia por separado.

La verificación usa una sesión personal vinculada voluntariamente a un único perfil. Al activar la cámara, comprueba la calidad y la estabilidad del encuadre, captura automáticamente y registra una comparación. El resultado usa la mediana de las distancias coseno entre la captura y las referencias compatibles del perfil vinculado. El umbral inicial es 0.35 y el margen inicial es ±0.02. Ambos se pueden ajustar. Estos valores son parámetros de demostración y carecen de calibración poblacional.

Los repositorios originales de FaceNet y su port Keras publican el código bajo MIT. Los pesos se descargan de la publicación del port y su SHA-256 se comprueba contra los metadatos publicados. El modelo fue entrenado con VGGFace2. [FaceNet](https://github.com/davidsandberg/facenet) · [Licencia original](https://github.com/davidsandberg/facenet/blob/master/LICENSE.md) · [Port Keras y licencia](https://github.com/faustomorales/keras-facenet) · [Metadatos de pesos](https://github.com/faustomorales/keras-facenet/blob/master/keras_facenet/metadata.py) · [VGGFace2](https://arxiv.org/abs/1710.08092)

Chart.js se distribuye bajo MIT e Inter bajo OFL 1.1. La preparación guarda sus licencias con los recursos locales. [Chart.js 4.4.9](https://github.com/chartjs/Chart.js/releases/tag/v4.4.9) · [Licencia y datos de Inter](https://fontsource.org/fonts/inter/about)

## Instalación en PowerShell y VS Code

Usa Windows 10 u 11 x64, Python 3.11 con el lanzador `py`, Microsoft Visual C++ Redistributable x64 y Chrome o Edge actualizado. La instalación inicial necesita red para las dependencias y pesos. [Instalación de TensorFlow en Windows](https://www.tensorflow.org/install/pip)

Desde la carpeta del proyecto:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\ejecutar.ps1
```

Si el entorno ya está preparado:

```powershell
.\.venv\Scripts\python.exe run.py
```

Abre **http://127.0.0.1:5000/**. Si otra instancia usa ese puerto, inicia la plataforma con `powershell -NoProfile -ExecutionPolicy Bypass -File .\ejecutar.ps1 -Puerto 5001` y abre **http://127.0.0.1:5001/**. Selecciona `.venv\Scripts\python.exe` como intérprete de VS Code. Detén Flask mediante **Ctrl+C**. Para inicializar o revisar la base por separado ejecuta `.\.venv\Scripts\python.exe inicializar_db.py`.

## Manual, configuración y exposición

El panel presenta datos registrados por la aplicación. El contador de vectores incluye registros guardados, verificaciones válidas y exploraciones, y excluye borradores descartados. El promedio usa únicamente tiempos registrados. Configuración modifica umbral y margen para comparaciones nuevas. El tema se guarda en el navegador. El laboratorio compara vectores sintéticos de dos dimensiones y el explorador requiere una muestra real o sintética autorizada para inferencia. [Manual de usuario y prueba física de cámara](docs/manual-usuario.md) · [Guía de exposición y capturas](docs/exposicion.md)

## Pruebas

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\pruebas.ps1
.\.venv\Scripts\python.exe -m pip install playwright==1.65.3
powershell -NoProfile -ExecutionPolicy Bypass -File .\pruebas.ps1 -Navegador
```

El recorrido completo usa el retrato generado con ImageGen que está disponible en `tests/local/retrato.png` o una imagen autorizada en la ruta indicada por `$env:FACELAB_TEST_IMAGE`. Las pruebas crean bases temporales. Para usar Edge, configura `$env:FACELAB_BROWSER = 'msedge'`. La prueba de navegador guarda evidencias en `evidencias/facevector/`.

### Resultados observados

| Comprobación | Resultado |
| --- | --- |
| Entorno Python 3.11.9 en Windows 11 | Dependencias satisfechas, `pip check` correcto y recursos locales verificados mediante SHA-256. |
| Migración SQLite | Conservó 1 perfil, 1 referencia histórica y 2 verificaciones. Comprobaciones de integridad y claves foráneas correctas. |
| Suite de Python | 7 de 7 pruebas aprobaron tras corregir el cierre del respaldo de prueba en Windows. |
| FaceNet real | Tensor `1 × 160 × 160 × 3`, embedding unitario de 512 dimensiones y distancia mediana 0.002993 con un retrato sintético y ocho variantes de luminosidad. La prueba también recorrió los estados insuficiente y no concluyente. |
| Chrome y Playwright | Captura automática con cámara virtual, ocho referencias por archivo, verificación, gráficas, comparación, JSON/CSV, historial, borrado, modo oscuro y navegación a 390 px. |
| Arranque de la aplicación | HTTP 200 en 127.0.0.1:5001. La aplicación anterior usaba el puerto 5000 durante la prueba. |

La cámara física, las ocho poses reales y una instalación independiente en Windows 10 requieren validación presencial. Las variantes sintéticas verifican el recorrido y la inferencia, sin aportar mediciones de precisión biométrica.

### Verificación automática y escala visual

Vincula tu propio perfil en **Verificación facial** y confirma el consentimiento de sesión. Después basta con activar la cámara. Se revisa un fotograma reducido cada 500 ms como máximo, con solicitudes secuenciales. Tres encuadres válidos y estables desencadenan la captura final. La cámara se apaga al presentar el resultado. Puedes iniciar otra verificación o usar el formulario alternativo para cargar una foto.

La distancia original es **d = 1 − coseno**. La barra transforma linealmente la distancia `d ∈ [0, 2]` a `100 × (1 − d/2)`. Un coseno de cero produce 50 puntos. La barra indica similitud reescalada y carece de interpretación probabilística. El sistema aplica el umbral y el margen sobre la **distancia original**.

La vinculación usa una cookie opaca de sesión local que dura hasta ocho horas. Desvincular, eliminar el perfil o reiniciar el servidor invalida la sesión. Sirve para recordar el perfil consentido en ese navegador y carece de credenciales de acceso. El enlace al explorador permite consultar el tensor y el embedding de la última verificación de esa sesión durante un máximo de diez minutos. Empezar otro intento descarta ese detalle. El historial conserva únicamente sus métricas y su resultado. Usa **Desvincular** al finalizar en un equipo compartido.

## Limitaciones, ética y privacidad

- La cascada Haar funciona mejor con rostros aproximadamente frontales. La pose o expresión se confirma manualmente. La estabilidad automática se estima a partir de rectángulos sucesivos, tamaño, iluminación y nitidez.
- El resultado depende de las condiciones de captura y de las referencias. La distancia coseno no es probabilidad de identidad. El sistema carece de detección de suplantación y de autenticación certificada.
- Las imágenes se procesan en memoria y las referencias activas están cifradas. El almacenamiento de la clave junto a SQLite exige proteger el usuario y el disco. Guardar reportes o capturas crea copias separadas. Los respaldos v1 pueden contener vectores en claro.
- Usa exclusivamente participantes voluntarios y muestras autorizadas. Las bases, claves, pesos, fotografías y exportaciones biométricas quedan excluidos de Git.

## Conclusión

El proyecto permite demostrar cómo TensorFlow transforma píxeles en 512 características, cómo se inspeccionan esos valores y cómo se aplica un criterio cuantitativo a una verificación voluntaria.
