"use strict";

const linkForm = byId("bind-profile");
if (linkForm) linkForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = linkForm.querySelector("button");
  button.disabled = true;
  try {
    await api("/api/verificacion/sesion", { method: "POST", body: new FormData(linkForm) });
    location.reload();
  } catch (error) { setStatus(error.message); button.disabled = false; }
});

const smartVerification = byId("smart-verification");
if (smartVerification) {
  const labels = {
    apagada: ["Cámara desactivada", ""],
    esperando: ["Esperando rostro", ""],
    detectado: ["Rostro detectado", ""],
    calidad: ["Validando calidad", ""],
    procesando: ["Procesando imagen", "busy"],
    generando: ["Generando vector facial", "busy"],
    comparando: ["Comparando referencias", "busy"],
    coincidencia: ["Coincidencia suficiente", "success"],
    insuficiente: ["No se pudo verificar el rostro", "warning"],
    no_concluyente: ["Resultado no concluyente", "warning"],
    varios_rostros: ["Múltiples rostros detectados", "warning"],
    error_procesamiento: ["Error de procesamiento", "error"],
  };
  let activeRun, box, completed = false;
  let pendingCancel = Promise.resolve();
  const camera = setupCamera(null, null, (active) => {
    if (active) beginCameraRun();
    else {
      drawBox(null);
      if (!completed) {
        cancelRun();
        state("apagada", "Activa la cámara y mantén tu rostro centrado con luz frontal.");
      }
    }
  }, () => state("error_procesamiento", "Revisa el permiso de cámara o usa una fotografía autorizada."));

  function state(key, guidance) {
    const [label, tone] = labels[key] || labels.error_procesamiento;
    const badge = byId("live-status");
    if (badge.textContent !== label) badge.textContent = label;
    badge.dataset.tone = tone;
    smartVerification.classList.toggle("is-processing", tone === "busy");
    byId("live-elapsed").hidden = tone !== "busy";
    if (guidance && byId("live-guidance").textContent !== guidance) byId("live-guidance").textContent = guidance;
  }

  function drawBox(rectangle = box) {
    box = rectangle;
    const overlay = byId("reticle");
    const video = byId("video");
    if (!box || !camera.active() || !video.videoWidth) {
      overlay.hidden = true;
      return;
    }
    const scale = Math.min(video.clientWidth / video.videoWidth, video.clientHeight / video.videoHeight);
    const width = video.videoWidth * scale;
    const height = video.videoHeight * scale;
    const [x, y, w, h] = box;
    overlay.style.left = ((video.clientWidth - width) / 2 + (1 - x - w) * width) + "px";
    overlay.style.top = ((video.clientHeight - height) / 2 + y * height) + "px";
    overlay.style.width = w * width + "px";
    overlay.style.height = h * height + "px";
    overlay.hidden = false;
  }
  new ResizeObserver(() => drawBox()).observe(byId("video"));

  function quality(data, status = "En espera") {
    byId("live-face").textContent = data ? "Un rostro" : status;
    byId("live-light").textContent = data ? data.luz.toFixed(1) : "—";
    byId("live-sharpness").textContent = data ? data.nitidez.toFixed(1) : "—";
    drawBox(data?.marco || null);
  }

  function deleteAttempt(id, keepalive = false) {
    return fetch("/api/verificacion/intento/" + id, {
      method: "DELETE", headers: securityHeaders, keepalive,
    }).catch(() => {});
  }

  function cancelRun(keepalive = false) {
    const run = activeRun;
    if (!run) return pendingCancel;
    activeRun = null;
    run.controller.abort();
    clearTimeout(run.timer);
    if (run.id) pendingCancel = deleteAttempt(run.id, keepalive);
    return pendingCancel;
  }

  async function startRun() {
    const run = { controller: new AbortController(), stable: 0, started: performance.now() };
    activeRun = run;
    completed = false;
    byId("live-result").hidden = true;
    byId("live-result-detail").textContent = "La comparación se registra al finalizar.";
    setStatus("");
    try {
      await pendingCancel;
      if (activeRun !== run) return null;
      const response = await api("/api/verificacion/intento", { method: "POST" });
      run.id = response.intento;
      if (activeRun !== run) { await deleteAttempt(run.id); return null; }
      return run;
    } catch (error) { handleError(run, error); return null; }
  }

  async function beginCameraRun() {
    state("esperando", "Centra un solo rostro frente a la cámara.");
    quality(null);
    const run = await startRun();
    if (run && camera.active()) schedule(run);
  }

  function schedule(run) {
    if (activeRun === run && camera.active()) run.timer = setTimeout(() => sample(run), 500);
  }

  async function sample(run) {
    if (activeRun !== run) return;
    if (performance.now() - run.started > 110000) {
      handleError(run, new Error("Se agotó el tiempo de espera. Vuelve a iniciar la cámara."));
      return;
    }
    try {
      const frame = await camera.snapshot(540);
      if (!frame || activeRun !== run) return;
      if (!run.anchor) state("calidad");
      const body = sampleBody(frame);
      body.set("intento", run.id);
      const { calidad } = await api("/api/verificacion/calidad", {
        method: "POST", body, signal: run.controller.signal,
      });
      if (activeRun !== run) return;
      quality(calidad);
      const steady = run.anchor && calidad.marco.every((value, index) => Math.abs(value - run.anchor[index]) < .045);
      run.stable = steady ? run.stable + 1 : 1;
      if (!steady) run.anchor = calidad.marco;
      if (run.stable >= 3) {
        const photo = await camera.snapshot();
        if (photo && activeRun === run) { await submit(run, photo); return; }
      }
      state("detectado", "Un rostro en el encuadre. Mantén la posición.");
    } catch (error) {
      if (activeRun !== run) return;
      run.anchor = null;
      run.stable = 0;
      if (error.code === "varios_rostros") {
        quality(null, "Varios rostros");
        state("varios_rostros", error.message);
      } else if (error.code === "sin_rostro" || error.code === "calidad" || error.code === "frecuencia") {
        quality(error.quality, error.code === "calidad" ? "Revisar calidad" : "En espera");
        state(error.code === "calidad" ? "calidad" : "esperando", error.message);
      } else { handleError(run, error); return; }
    } finally {
      if (!run.submitted) schedule(run);
    }
  }

  async function poll(run) {
    if (activeRun !== run) return;
    byId("live-elapsed").textContent = "En curso: " + ((performance.now() - run.processingStart) / 1000).toFixed(1) + " s";
    try {
      const data = await api("/api/verificacion/intento/" + run.id, { signal: run.controller.signal });
      if (activeRun === run && ["procesando", "generando", "comparando"].includes(data.estado)) state(data.estado);
    } catch {
      // La solicitud de comparación informa el resultado o error definitivo.
    } finally {
      if (activeRun === run) run.timer = setTimeout(() => poll(run), 350);
    }
  }

  async function submit(run, photo) {
    run.submitted = true;
    run.processingStart = performance.now();
    byId("live-elapsed").textContent = "En curso: 0.0 s";
    setStatus("");
    state("procesando", "Se está procesando la captura autorizada.");
    run.timer = setTimeout(() => poll(run), 250);
    const body = sampleBody(photo);
    body.set("intento", run.id);
    try {
      const result = await api("/api/verificacion", { method: "POST", body, signal: run.controller.signal });
      if (activeRun !== run) return;
      clearTimeout(run.timer);
      activeRun = null;
      completed = true;
      camera.stop();
      showResult(result);
    } catch (error) { handleError(run, error); }
  }

  function handleError(run, error) {
    if (activeRun !== run) return;
    cancelRun();
    completed = true;
    camera.stop();
    byId("live-result-detail").textContent = error.message;
    state("error_procesamiento", "Revisa la captura y vuelve a iniciar.");
    if (error.code === "sin_sesion") setStatus("Recarga la página para volver a vincular tu perfil.");
  }

  function showResult(result) {
    state(result.estado, "La cámara se detuvo. Iníciala de nuevo para realizar otra comparación.");
    const descriptions = {
      coincidencia: "La comparación de " + result.alias + " quedó dentro del criterio configurado.",
      insuficiente: "La distancia superó el criterio de coincidencia para las referencias de la sesión.",
      no_concluyente: "La distancia cayó cerca del umbral. Prueba con otra captura frontal y bien iluminada.",
    };
    byId("live-result-detail").textContent = descriptions[result.estado];
    byId("live-index").textContent = result.indice.toFixed(1) + " / 100";
    byId("live-score").value = result.indice;
    byId("live-score").dataset.outcome = result.estado;
    const metrics = byId("live-metrics");
    metrics.replaceChildren();
    for (const [label, value] of [
      ["Similitud coseno", result.similitud.toFixed(4)],
      ["Distancia coseno", result.distancia.toFixed(4)],
      ["Umbral de distancia", result.umbral.toFixed(2)],
      ["Tiempo de procesamiento", result.milisegundos.toFixed(1) + " ms"],
      ["Modelo", result.modelo], ["Referencias", result.referencias],
      ["Dimensión del vector", result.dimensiones],
      ["Fecha y hora", new Date(result.fecha).toLocaleString("es", { timeZoneName: "short" })],
    ]) {
      const name = document.createElement("dt");
      const content = document.createElement("dd");
      name.textContent = label;
      content.textContent = value;
      metrics.append(name, content);
    }
    byId("live-explore").href = "/vectores?verificacion=" + result.operacion;
    byId("live-result").hidden = false;
  }

  byId("verify-file").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = byId("imagen");
    const photo = input.files[0];
    if (!photo || activeRun?.submitted) return;
    const button = event.currentTarget.querySelector("button");
    button.disabled = true;
    try {
      await cancelRun();
      const run = await startRun();
      if (run) await submit(run, photo);
    } finally { button.disabled = false; input.value = ""; }
  });

  byId("unbind-profile").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    camera.stop();
    await cancelRun();
    try {
      await api("/api/verificacion/sesion", { method: "DELETE" });
      location.reload();
    } catch (error) { setStatus(error.message); button.disabled = false; }
  });
  window.addEventListener("pagehide", () => cancelRun(true));
}
