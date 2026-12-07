# Manual técnico

## Componentes

- `app/__init__.py` crea Flask, limita solicitudes y registra las medidas de privacidad.
- `app/routes.py` declara pantallas y operaciones HTTP. `app/capture.py` controla los ocho pasos de los borradores. `app/repository.py` concentra las consultas y las transacciones de perfiles.
- `app/db.py` conserva la integridad de SQLite, aplica la migración respaldada y configura Fernet.
- `app/vision.py` valida imágenes, detecta el rostro, crea tensores, ejecuta Keras/TensorFlow y consulta la dimensión desde la salida del modelo.
- `app/templates/` y `app/static/` contienen componentes HTML y scripts separados para interfaz, cámara y visualizaciones.

## Migración, respaldo y clave

`inicializar_db.py` verifica integridad y claves foráneas. La migración v2 crea un respaldo previo dentro de `instance/`, conserva identificadores, fechas y resultados, y copia la referencia histórica al almacenamiento cifrado antes de quitar la antigua columna. Los perfiles migrados pueden seguir verificándose con una referencia. El operador puede actualizarlos por ocho referencias autorizadas.

La clave Fernet se almacena en `instance/facenet.key`. Conserva la clave con los respaldos cifrados que debas restaurar. Los respaldos v1 todavía contienen vectores sin cifrar, quedan fuera de Git y requieren protección mediante permisos del sistema y la política de retención acordada. El borrado en la base activa no retira copias de seguridad, capturas ni exportaciones previas.

## Imágenes y verificación

El cuerpo multipart permanece en memoria y la API limita el archivo a 8 MiB y 16 megapíxeles. El navegador recibe previsualizaciones sin metadatos. Los borradores contienen embeddings en memoria durante la sesión, con expiración de 30 minutos de inactividad comprobada al acceder al almacenamiento de borradores. La captura original no se guarda en SQLite.

FaceNet recibe RGB NHWC float32. La normalización fija convierte los canales de −1 a 1. El recorte Haar conserva una región aproximadamente frontal y no alinea ojos o nariz mediante puntos de referencia. El visor separa el tiempo de inferencia del tiempo total de procesamiento. El tiempo total puede incluir la primera carga y la espera por el acceso al modelo.

Por cada verificación se calcula la distancia coseno a cada referencia del perfil elegido y luego su mediana. La distancia está entre 0 y 2. Con un margen positivo, una diferencia respecto del umbral de hasta ese margen es no concluyente. Una distancia menor fuera de esa banda indica coincidencia suficiente. Si el margen es cero, la igualdad cuenta como coincidencia. Los errores de archivo, detección o ejecución se muestran sin crear una comparación numérica.

## Operación local

El servidor escucha en `127.0.0.1:5000`. Los recursos web se descargan al preparar el proyecto y luego se sirven localmente. Los formularios de escritura utilizan una cabecera exigida por Flask y la aplicación no habilita CORS. El cifrado de los vectores protege frente a la copia aislada de la base de datos. El acceso conjunto a la clave y a la base requiere protección del equipo.

[Diagramas del sistema](diagramas.md) · [Diccionario de datos](diccionario.md)
