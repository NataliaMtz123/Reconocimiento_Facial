# Manual de usuario

1. **Panel de control.** Consulta referencias, resultados y tiempos medidos. El estado del modelo cambia después de inicializarlo con una inferencia.
2. **Registro facial.** Escribe un alias, acepta el consentimiento y elige cámara guiada, cámara manual o archivo. Sigue cada pose y confírmala. La cámara guiada espera un encuadre estable y completa una cuenta regresiva. En manual, pulsa **Capturar foto**. Con archivos, pulsa **Validar esta fotografía**.
3. **Referencias.** El asistente indica la captura actual y conserva miniaturas temporales. Usa **Repetir** para reemplazar una captura o **Reiniciar sesión** para volver a empezar. Guarda el perfil cuando el progreso llegue a 8 de 8.
4. **Verificación facial.** Vincula tu propio perfil y autoriza la sesión. Activa la cámara y sostén la mirada hasta obtener el resultado. Revisa las métricas o abre **Explorar esta verificación**. Para otra comparación, activa nuevamente la cámara. También puedes cargar una foto desde el panel alternativo. Pulsa **Desvincular** al finalizar en un equipo compartido.
5. **Explorador de vectores.** Carga una muestra A. Consulta el tensor por fila y columna. Para comparar, selecciona B y carga otra foto autorizada. Puedes cambiar de gráfica y paginar los componentes. La exportación requiere una autorización adicional.
6. **Perfiles registrados.** Busca por alias, filtra por estado y abre el detalle. Para renovar las referencias selecciona **Actualizar**. Para retirar los datos selecciona **Eliminar** y confirma.
7. **Historial.** Filtra por perfil, fecha y resultado. El reporte CSV omite alias, imágenes y embeddings.
8. **Laboratorio de IA.** Modifica componentes de dos vectores sintéticos para ver las medidas y su representación en el plano.
9. **Configuración y Acerca del sistema.** Ajusta umbral, margen y tema. Consulta el modelo y el aviso de privacidad.

## Prueba presencial de la cámara

Usa Chrome o Edge en `http://127.0.0.1:5000` y autoriza la cámara. Con permiso del participante, activa la vista. En cámara guiada, comprueba que el desenfoque, mala luz, ausencia de rostro o movimiento eviten completar la cuenta regresiva. Vuelve a una postura estable y confirma manualmente cada pose. Incluye las ocho orientaciones con giros leves. Detén la cámara en mitad de una cuenta y vuelve a iniciarla. Repite un paso, guarda y sal del módulo. Verifica que el indicador de cámara del navegador se apague. Repite la prueba en modo manual y realiza una verificación con una captura nueva.

En verificación automática, comprueba además que al entrar una segunda persona la cámara solicite un solo rostro. Vuelve a estar a solas y permanece estable. Confirma que aparezca un único resultado en el historial, que el video se apague y que el enlace del explorador muestre los 512 componentes de esa prueba.