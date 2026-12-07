"use strict";
const byId = (id) => document.getElementById(id);
const securityHeaders = { "X-FaceLab": "local" };
const palette = ["#6366f1", "#14b8a6", "#e49a37", "#dc5661"];
let toastTimer;

function toast(message, kind = "success") {
  const note = document.createElement("div");
  note.className = "alert toast-note alert-" + kind;
  note.textContent = message;
  byId("toast-zone").replaceChildren(note);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => note.remove(), 4500);
}

function setStatus(message, kind = "danger", busy = false) {
  const output = byId("status");
  if (!output) return;
  output.className = "status alert alert-" + kind;
  output.textContent = message;
  output.hidden = !message;
  output.setAttribute("aria-busy", String(busy));
}

async function api(url, options = {}) {
  let response;
  let data;
  try {
    response = await fetch(url, { ...options, headers: securityHeaders });
    data = response.headers.get("Content-Type")?.includes("application/json") ? await response.json() : {};
  } catch {
    throw new Error("No se pudo leer la respuesta del servidor local. Vuelve a intentarlo.");
  }
  if (!response.ok) {
    const error = new Error(data.error || "No se pudo completar la operación.");
    error.code = data.estado;
    error.quality = data.calidad;
    throw error;
  }
  return data;
}

function chartOptions(extra = {}) {
  const styles = getComputedStyle(document.documentElement);
  const color = styles.getPropertyValue("--muted").trim();
  const grid = styles.getPropertyValue("--border").trim();
  return {
    responsive: true, maintainAspectRatio: false, animation: false, color,
    scales: { x: { ticks: { color, maxTicksLimit: 10 }, grid: { color: grid } },
      y: { ticks: { color }, grid: { color: grid } } },
    ...extra,
  };
}

function fileDownload(name, data, type) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2500);
}

const shell = document.querySelector(".shell");
const navToggle = byId("nav-toggle");
const mobile = matchMedia("(max-width: 760px)");
try { shell.classList.toggle("collapsed", localStorage.getItem("face-nav") === "small"); } catch {}
function updateNavigation() {
  navToggle.setAttribute("aria-expanded", String(mobile.matches ? shell.classList.contains("nav-open") : !shell.classList.contains("collapsed")));
}
updateNavigation();
mobile.addEventListener("change", updateNavigation);
navToggle.addEventListener("click", () => {
  if (mobile.matches) shell.classList.toggle("nav-open");
  else {
    shell.classList.toggle("collapsed");
    try { localStorage.setItem("face-nav", shell.classList.contains("collapsed") ? "small" : "wide"); } catch {}
  }
  updateNavigation();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && shell.classList.contains("nav-open")) {
    shell.classList.remove("nav-open");
    updateNavigation();
    navToggle.focus();
  }
});

for (const button of document.querySelectorAll("[data-theme-toggle]")) {
  button.addEventListener("click", () => {
    const theme = document.documentElement.dataset.bsTheme === "dark" ? "light" : "dark";
    document.documentElement.dataset.bsTheme = theme;
    try { localStorage.setItem("face-theme", theme); } catch {}
    document.dispatchEvent(new Event("face-theme-change"));
  });
}

const dashboardNode = byId("dashboard-charts");
if (dashboardNode && window.Chart) {
  const stats = JSON.parse(dashboardNode.dataset.stats);
  const charts = [];
  function drawDashboard() {
    while (charts.length) charts.pop().destroy();
    const definitions = {
      activity: ["line", stats.activity.map(([date]) => date), stats.activity.map(([, count]) => count), "Verificaciones"],
      results: ["doughnut", ["Coincidencia", "Insuficiente", "No concluyente"], [stats.matches, stats.negative, stats.inconclusive], "Resultados"],
      references: ["bar", stats.references.map(([alias]) => alias), stats.references.map(([, count]) => count), "Referencias"],
      timings: ["line", stats.timings.map(([id]) => "#" + id), stats.timings.map(([, duration]) => duration), "Tiempo en ms"],
    };
    for (const canvas of dashboardNode.querySelectorAll("canvas")) {
      const [type, labels, data, title] = definitions[canvas.dataset.chart];
      const options = chartOptions(type === "doughnut" ? { scales: {} } : { plugins: { legend: { display: false } } });
      if (["activity", "references"].includes(canvas.dataset.chart)) {
        options.scales.y.beginAtZero = true;
        options.scales.y.ticks.precision = 0;
      }
      charts.push(new Chart(canvas, {
        type, data: { labels, datasets: [{ label: title, data, borderColor: type === "doughnut" ? "transparent" : palette[0],
          backgroundColor: type === "doughnut" ? [palette[1], palette[3], palette[2]] : "#6366f177", tension: .25 }] },
        options,
      }));
    }
  }
  drawDashboard();
  document.addEventListener("face-theme-change", drawDashboard);
}

const settingsForm = byId("settings-form");
if (settingsForm) settingsForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = settingsForm.querySelector("button");
  button.disabled = true;
  try {
    const result = await api("/api/configuracion", { method: "POST", body: new FormData(settingsForm) });
    toast(result.mensaje);
  } catch (error) { toast(error.message, "danger"); }
  finally { button.disabled = false; }
});

const confirmDialog = byId("confirm-dialog");
confirmDialog.setAttribute("aria-labelledby", "confirm-title");
for (const button of document.querySelectorAll(".delete")) {
  button.addEventListener("click", () => {
    byId("confirm-message").textContent = "Se eliminarán las referencias, consentimientos e historial de " + button.dataset.name + ".";
    confirmDialog.returnValue = "";
    confirmDialog.addEventListener("close", async () => {
      if (confirmDialog.returnValue !== "aceptar") return;
      button.disabled = true;
      try {
        const result = await api("/api/participantes/" + button.dataset.id, { method: "DELETE" });
        const row = button.closest("tr");
        const rows = row.parentElement;
        row.remove();
        if (!rows.children.length) {
          const message = document.createElement("p");
          message.textContent = "Sin perfiles en esta vista.";
          rows.closest(".table-responsive").replaceWith(message);
        }
        toast(result.mensaje);
      } catch (error) { toast(error.message, "danger"); button.disabled = false; }
    }, { once: true });
    confirmDialog.showModal();
  });
}

const lab = byId("vector-lab");
if (lab) {
  let labChart;
  function calculate(event) {
    event?.preventDefault();
    const [ax, ay, bx, by] = ["a1", "a2", "b1", "b2"].map((id) => byId(id).valueAsNumber);
    const normA = Math.hypot(ax, ay);
    const normB = Math.hypot(bx, by);
    const cosine = normA && normB ? Math.max(-1, Math.min(1, ax / normA * (bx / normB) + ay / normA * (by / normB))) : null;
    const euclidean = Math.hypot(ax - bx, ay - by);
    byId("lab-output").textContent = cosine === null
      ? "El coseno requiere dos vectores de norma positiva. Distancia euclidiana: " + euclidean.toFixed(4)
      : "Similitud coseno " + cosine.toFixed(4) + " · distancia coseno " + (1 - cosine).toFixed(4) +
        " · distancia euclidiana " + euclidean.toFixed(4);
    if (!window.Chart) return;
    labChart?.destroy();
    labChart = new Chart(byId("lab-chart"), {
      type: "scatter", data: { datasets: [[ax, ay], [bx, by]].map(([x, y], index) => ({
        label: ["Vector A", "Vector B"][index], data: [{ x: 0, y: 0 }, { x, y }], showLine: true,
        borderColor: palette[index], backgroundColor: palette[index], pointRadius: 4,
      })) }, options: chartOptions(),
    });
  }
  byId("lab-form").addEventListener("submit", calculate);
  document.addEventListener("face-theme-change", () => calculate());
  calculate();
}
