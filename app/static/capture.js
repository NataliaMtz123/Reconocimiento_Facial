"use strict";

function setupCamera(onFile, onManual, onChange, onError) {
  const video = byId("video");
  const toggle = byId("camera-toggle");
  const capture = byId("capture");
  const preview = byId("preview");
  let stream, photo, objectUrl, generation = 0, locked = false;
  function render() {
    video.hidden = !stream;
    preview.hidden = !!stream || !photo;
    byId("placeholder").hidden = !!stream || !!photo;
    byId("reticle").hidden = !stream;
    byId("camera-state").textContent = stream ? "Cámara activa" : "Cámara apagada";
    toggle.textContent = stream ? "Detener cámara" : "Activar cámara";
    if (capture) capture.disabled = locked || !stream || video.readyState < 2;
  }
  function setPhoto(file) {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    photo = file;
    objectUrl = file ? URL.createObjectURL(file) : null;
    if (objectUrl) preview.src = objectUrl;
    else preview.removeAttribute("src");
    render();
  }
  function stop() {
    generation++;
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.srcObject = null;
    render();
    onChange?.(false);
  }
  async function start() {
    if (stream || toggle.disabled) return;
    const current = ++generation;
    toggle.disabled = true;
    try {
      const acquired = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false });
      if (current !== generation) {
        acquired.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = acquired;
      video.srcObject = stream;
      for (const track of stream.getTracks()) track.addEventListener("ended", stop, { once: true });
      render();
      onChange?.(true);
      if (onError) video.play().catch(() => { if (stream === acquired) onError(); });
    } catch {
      if (onError) onError();
      else setStatus("No se pudo activar la cámara. Revisa el permiso o carga una imagen.");
    } finally { toggle.disabled = false; }
  }
  function snapshot(maximum = 1200) {
    if (!stream || video.readyState < 2 || !video.videoWidth) return Promise.resolve(null);
    const canvas = document.createElement("canvas");
    const ratio = Math.min(1, maximum / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * ratio);
    canvas.height = Math.round(video.videoHeight * ratio);
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", .9));
  }
  toggle.addEventListener("click", () => stream ? stop() : start());
  byId("camera-start").addEventListener("click", start);
  video.addEventListener("loadeddata", render);
  video.addEventListener("playing", render);
  capture?.addEventListener("click", () => onManual?.(snapshot));
  byId("imagen")?.addEventListener("change", (event) => {
    stop();
    const file = event.currentTarget.files[0];
    setPhoto(file);
    onFile?.(file);
  });
  window.addEventListener("pagehide", () => { stop(); setPhoto(null); });
  return { snapshot, stop, setPhoto, active: () => !!stream, lock: (value) => { locked = value; render(); } };
}

function sampleBody(file) {
  const body = new FormData();
  body.set("consentimiento", "si");
  body.set("imagen", file, file.name || "captura.jpg");
  return body;
}

const registerForm = byId("registration");
if (registerForm) {
  const method = byId("method");
  const confirmed = byId("pose-confirmed");
  const consent = byId("consentimiento");
  const poses = [...byId("poses").children];
  const done = new Map();
  let session = crypto.randomUUID().replaceAll("-", "");
  let current = 1, source, busy = false, fileVersion = 0, captureVersion = 0;
  let previousBox, stable = 0, tick, targetTime;
  const camera = setupCamera(fileSelected, () => manualCapture(), (active) => {
    clearGuide();
    if (active) scheduleGuide();
  });

  function render() {
    for (const [index, pose] of poses.entries()) {
      const slot = index + 1;
      const image = pose.querySelector("img");
      const isDone = done.has(slot);
      if (current === slot) pose.setAttribute("aria-current", "step");
      else pose.removeAttribute("aria-current");
      pose.classList.toggle("is-done", isDone);
      image.hidden = !isDone;
      if (isDone) image.src = done.get(slot);
      else image.removeAttribute("src");
      pose.querySelector(".pose-icon").hidden = isDone;
      pose.querySelector(".pose-status").textContent = isDone ? "Completada" : slot === current ? "Actual" : "Pendiente";
      pose.querySelector(".retry").hidden = !isDone;
      pose.querySelector(".retry").disabled = busy;
    }
    byId("capture-count").textContent = done.size + " / 8";
    byId("capture-progress").value = done.size;
    byId("upload-wrap").hidden = method.value !== "archivo";
    byId("accept-file").hidden = method.value !== "archivo";
    byId("accept-file").disabled = busy || !source || !confirmed.checked || !consent.checked || !current;
    byId("submit").disabled = busy || done.size !== poses.length || !consent.checked;
    byId("reset-capture").disabled = busy;
    method.disabled = busy;
    byId("imagen").disabled = busy;
    camera.lock(busy || !confirmed.checked || !consent.checked || !current || method.value === "archivo");
  }

  function clearGuide() {
    clearTimeout(tick);
    previousBox = null;
    stable = 0;
    targetTime = null;
    byId("countdown").hidden = true;
  }
  function showQuality(data, message) {
    byId("quality-message").textContent = message;
    byId("quality-face").textContent = data ? "Un rostro" : "En espera";
    byId("quality-light").textContent = data ? data.luz.toFixed(1) : "—";
    byId("quality-sharp").textContent = data ? data.nitidez.toFixed(1) : "—";
  }
  function scheduleGuide() {
    clearTimeout(tick);
    if (camera.active() && method.value === "guiada" && consent.checked && confirmed.checked && current && !busy) {
      tick = setTimeout(inspectFrame, 420);
    }
  }
  async function inspectFrame() {
    const version = captureVersion;
    const slot = current;
    try {
      const frame = await camera.snapshot(560);
      if (!frame || busy || !confirmed.checked || !consent.checked) return;
      const { calidad } = await api("/api/calidad", { method: "POST", body: sampleBody(frame) });
      if (version !== captureVersion || !camera.active() || slot !== current || !confirmed.checked || !consent.checked || method.value !== "guiada") return;
      const close = previousBox && calidad.marco.every((value, index) => Math.abs(value - previousBox[index]) <= .04);
      stable = close ? stable + 1 : 1;
      if (!close) { previousBox = calidad.marco; targetTime = null; }
      showQuality(calidad, stable >= 3 ? "Encuadre estable. Mantén la pose confirmada." : "Rostro válido. Mantén el encuadre estable.");
      if (stable >= 3) {
        targetTime ??= performance.now() + 2000;
        const remaining = targetTime - performance.now();
        byId("countdown").hidden = false;
        byId("countdown").textContent = Math.max(1, Math.ceil(remaining / 1000));
        if (remaining <= 0) await accept(await camera.snapshot());
      } else byId("countdown").hidden = true;
    } catch (error) {
      if (version === captureVersion) { clearGuide(); showQuality(null, error.message); }
    } finally { scheduleGuide(); }
  }

  async function fileSelected(file) {
    source = file;
    const version = ++fileVersion;
    render();
    if (!file || !consent.checked) return;
    try {
      const response = await api("/api/calidad", { method: "POST", body: sampleBody(file) });
      if (version === fileVersion) showQuality(response.calidad, "Fotografía apta para este paso.");
    } catch (error) { if (version === fileVersion) showQuality(null, error.message); }
  }

  async function accept(file) {
    if (!file || busy || !current || !consent.checked || !confirmed.checked) return;
    const slot = current;
    busy = true;
    clearGuide();
    render();
    setStatus("Validando la captura y generando el vector…", "info", true);
    try {
      const body = sampleBody(file);
      body.set("paso", slot);
      body.set("pose_confirmada", "si");
      body.set("sesion", session);
      await api("/api/capturas", { method: "POST", body });
      done.set(slot, URL.createObjectURL(file));
      current = poses.findIndex((_, index) => !done.has(index + 1)) + 1;
      confirmed.checked = false;
      source = null;
      byId("imagen").value = "";
      if (!camera.active()) camera.setPhoto(null);
      setStatus(current ? "Referencia guardada en esta sesión. Continúa con el siguiente paso." : "Ocho referencias válidas. Ya puedes guardar el perfil.", "success");
    } catch (error) { setStatus(error.message); showQuality(null, error.message); }
    finally { busy = false; render(); scheduleGuide(); }
  }

  async function manualCapture() {
    if (!camera.active() || !confirmed.checked || !consent.checked || busy || !current) return;
    const version = ++captureVersion;
    clearGuide();
    busy = true;
    render();
    for (let second = 2; second >= 1; second--) {
      byId("countdown").hidden = false;
      byId("countdown").textContent = second;
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (!camera.active() || version !== captureVersion) break;
    }
    const sample = version === captureVersion ? await camera.snapshot() : null;
    busy = false;
    byId("countdown").hidden = true;
    render();
    if (sample) await accept(sample);
    else scheduleGuide();
  }

  method.addEventListener("change", () => {
    captureVersion++;
    clearGuide();
    if (method.value === "archivo") camera.stop();
    else { source = null; camera.setPhoto(null); byId("imagen").value = ""; }
    render();
    scheduleGuide();
  });
  for (const control of [confirmed, consent]) control.addEventListener("change", () => {
    captureVersion++;
    clearGuide();
    if (control === consent && consent.checked && source) fileSelected(source);
    render();
    scheduleGuide();
  });
  byId("accept-file").addEventListener("click", () => accept(source));
  for (const [index, pose] of poses.entries()) pose.querySelector(".retry").addEventListener("click", async () => {
    const slot = index + 1;
    captureVersion++;
    clearGuide();
    busy = true;
    render();
    try {
      await api("/api/capturas/" + session + "/" + slot, { method: "DELETE" });
      URL.revokeObjectURL(done.get(slot));
      done.delete(slot);
      current = slot;
      confirmed.checked = false;
      setStatus("Vuelve a capturar la referencia seleccionada.", "info");
    } catch (error) { setStatus(error.message); }
    finally { busy = false; render(); }
  });
  function reset() {
    camera.stop();
    camera.setPhoto(null);
    captureVersion++;
    fileVersion++;
    for (const url of done.values()) URL.revokeObjectURL(url);
    done.clear();
    session = crypto.randomUUID().replaceAll("-", "");
    source = null;
    byId("imagen").value = "";
    current = 1;
    confirmed.checked = false;
    consent.checked = false;
    showQuality(null, "Alinea el rostro e inicia una nueva sesión.");
    render();
  }
  byId("reset-capture").addEventListener("click", async () => {
    try {
      await api("/api/capturas/" + session, { method: "DELETE" });
      reset();
      setStatus("Sesión reiniciada.", "info");
    } catch (error) { setStatus(error.message); }
  });
  window.addEventListener("pagehide", () => {
    fetch("/api/capturas/" + session, { method: "DELETE", headers: securityHeaders, keepalive: true }).catch(() => {});
    reset();
  });
  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (done.size !== poses.length || busy || !registerForm.reportValidity()) return;
    busy = true;
    render();
    const payload = new FormData(registerForm);
    payload.set("sesion", session);
    if (registerForm.dataset.profile) payload.set("perfil", registerForm.dataset.profile);
    try {
      const result = await api("/api/registro", { method: "POST", body: payload });
      reset();
      setStatus(result.mensaje, "success");
      toast(result.mensaje);
      if (!registerForm.dataset.profile) registerForm.reset();
    } catch (error) { setStatus(error.message); }
    finally { busy = false; render(); }
  });
  render();
}

const operation = byId("operation");
if (operation) {
  let source;
  const camera = setupCamera((file) => { source = file; setStatus(""); }, async (snapshot) => {
    source = await snapshot();
    if (!source) return setStatus("Espera a que la cámara muestre la imagen.");
    byId("imagen").value = "";
    camera.setPhoto(source);
    camera.stop();
    setStatus("Fotografía capturada.", "info");
  });
  operation.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!source) return setStatus("Carga o captura una fotografía.");
    if (source.size > 8 * 1024 * 1024) return setStatus("La fotografía supera el límite de 8 MiB.");
    const target = byId("vector-target").value;
    const body = new FormData(operation);
    body.set("imagen", source, source.name || "captura.jpg");
    camera.stop();
    byId("submit").disabled = true;
    byId("imagen").disabled = true;
    setStatus("Procesando la imagen con TensorFlow…", "info", true);
    try {
      const result = await api("/api/vectores", { method: "POST", body });
      await window.showFaceVector(result, target);
      setStatus("Tensor y vector generados.", "success");
      byId("consentimiento").checked = false;
      source = null;
      byId("imagen").value = "";
    } catch (error) {
      const label = { sin_rostro: "Rostro no detectado", imagen_invalida: "Imagen inválida",
        error_procesamiento: "Error de procesamiento" }[error.code];
      setStatus(label ? label + ". " + error.message : error.message);
    } finally { byId("submit").disabled = false; byId("imagen").disabled = false; }
  });
}
