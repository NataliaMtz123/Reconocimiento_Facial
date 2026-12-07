# Guía de exposición y evidencias

## Demostración

1. Abre el panel y presenta el uso local y voluntario. Indica qué métricas tienen datos y cuáles esperan operaciones.
2. Abre el registro. Explica que OpenCV revisa rostro y calidad, mientras que el participante confirma la pose. Completa las ocho referencias con una persona voluntaria o muestra un registro de prueba.
3. En el explorador, sigue la imagen original, detección, recorte y redimensionado. Consulta un píxel normalizado en el tensor. Muestra forma, tipo, norma y los 512 componentes producidos por TensorFlow.
4. Cambia entre líneas, barras, histograma y mapa de calor. Compara dos muestras autorizadas. En el laboratorio, usa A=(1,0), B=(0.8,0.6) para explicar similitud 0.8, distancia coseno 0.2 y distancia euclidiana aproximada 0.6325.
5. Realiza una verificación individual y explica que el resultado usa la mediana de las distancias a las referencias. Explica el significado del resultado no concluyente.
6. Abre historial y perfiles. Muestra el reporte sin vectores y elimina únicamente un perfil creado para la exposición.

## Evidencias para entregar

- Panel con operaciones reales en los indicadores y las cuatro gráficas.
- Registro con las ocho referencias completas, instrucciones, barra y contador.
- Explorador con las etapas, lectura del tensor, gráfica y componentes numéricos.
- Verificación con medida, umbral, tiempo y resultado.
- Historial filtrado y evidencia del retiro de un perfil de demostración.
- Terminal con `pip check` y la ejecución de pruebas. Documenta por separado la prueba física de cámara.

Las capturas automatizadas se guardan en `evidencias/facevector/`. Usa el retrato sintético incluido en el espacio local o imágenes con autorización explícita para la entrega. Mantén las exportaciones con vectores y las fotos fuera del repositorio.
