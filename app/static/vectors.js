"use strict";

const vectors = {};
const vectorSelect = byId("active-vector");
let chart;
let valuePage = 0;
const pageSize = 24;

function selectedVector() { return vectors[vectorSelect.value]; }
function secondVector() {
  const alternative = vectors[vectorSelect.value === "A" ? "B" : "A"];
  return alternative?.dimensiones === selectedVector()?.dimensiones ? alternative : null;
}

function card(label, content, greeting) {
  const element = document.createElement("article");
  const heading = document.createElement("strong");
  heading.textContent = label;
  const body = document.createElement("small");
  body.textContent = content;
  if (greeting) {
    const image = document.createElement("img");
    image.alt = label;
    image.src = greeting;
    element.append(image);
  }
  element.append(heading, body);
  return element;
}

window.showFaceVector = async (data, slot) => {
  try {
    const bytes = Uint8Array.from(atob(data.tensor), (character) => character.charCodeAt(0));
    const decompressed = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate"));
    data.values = new DataView(await new Response(decompressed).arrayBuffer());
  } catch {
    throw new Error("No se pudo leer el tensor. Usa una versión actual del navegador.");
  }
  delete data.tensor;
  vectors[slot] = data;
  for (const option of vectorSelect.options) option.disabled = !vectors[option.value];
  vectorSelect.value = slot;
  byId("export-consent").checked = false;
  updateExport();
  byId("analysis").hidden = false;
  drawVector();
};

function drawVector() {
  const data = selectedVector();
  if (!data) return;
  const metrics = data.estadisticas;
  byId("pipeline").replaceChildren(
    card("Imagen original", data.forma_original.join(" × "), data.original),
    card("Detección facial", "Un rostro detectado con OpenCV", data.deteccion),
    card("Rostro recortado", "Región facial con margen", data.recorte),
    card("Imagen redimensionada", data.forma_procesada.join(" × "), data.procesada),
    card("Imagen normalizada", "RGB de −1 a 1; conserva la geometría de la imagen redimensionada.", data.procesada),
    card("Tensor de entrada", data.forma.join(" × ") + " · " + data.tipo),
    card("Modelo neuronal", data.modelo),
    card("Vector resultante", data.dimensiones + " componentes"),
  );
  byId("vector-metrics").replaceChildren(...[
    ["Mínimo", metrics.minimo.toFixed(6)], ["Máximo", metrics.maximo.toFixed(6)],
    ["Media", metrics.media.toFixed(6)], ["Desviación estándar", metrics.desviacion.toFixed(6)],
    ["Norma L2", metrics.norma.toFixed(6)], ["Procesamiento", data.milisegundos.toFixed(2) + " ms"],
    ["Inferencia", data.inferencia_ms.toFixed(2) + " ms"], ["Tipo de tensor", data.tipo],
  ].map(([label, value]) => card(label, value)));
  byId("tensor-y").max = data.forma[1] - 1;
  byId("tensor-x").max = data.forma[2] - 1;
  valuePage = 0;
  displayTensor();
  displayTable();
  chartVector();
}

function displayTensor() {
  const data = selectedVector();
  if (!data) return;
  const x = byId("tensor-x");
  const y = byId("tensor-y");
  if (!x.value || !y.value || !x.validity.valid || !y.validity.valid) {
    byId("tensor-output").textContent = "Indica una fila y columna válidas.";
    return;
  }
  const offset = (Number(y.value) * data.forma[2] + Number(x.value)) * 12;
  const channels = [0, 4, 8].map((channel) => data.values.getFloat32(offset + channel, true).toFixed(6));
  byId("tensor-output").textContent = "RGB normalizado [" + channels.join(", ") + "]";
}

function displayTable() {
  const data = selectedVector();
  if (!data) return;
  const other = secondVector();
  const pages = Math.ceil(data.dimensiones / pageSize);
  valuePage = Math.max(0, Math.min(valuePage, pages - 1));
  const offset = valuePage * pageSize;
  const entries = data.embedding.slice(offset, offset + pageSize).map((value, index) => {
    const row = document.createElement("tr");
    const values = [offset + index + 1, Number(value).toPrecision(9)];
    if (other) values.push(Number(other.embedding[offset + index]).toPrecision(9));
    for (const field of values) {
      const cell = document.createElement("td");
      cell.textContent = field;
      row.append(cell);
    }
    return row;
  });
  byId("second-column").hidden = !other;
  byId("vector-values").replaceChildren(...entries);
  byId("value-page").textContent = "Página " + (valuePage + 1) + " de " + pages;
  byId("prev-values").disabled = valuePage === 0;
  byId("next-values").disabled = valuePage === pages - 1;
}

function mapFigure(values, slot, limit) {
  const width = 32;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = Math.ceil(values.length / width);
  const ctx = canvas.getContext("2d");
  values.forEach((value, index) => {
    const fraction = Math.min(1, Math.abs(value) / limit);
    const target = value < 0 ? [36, 86, 207] : [4, 151, 129];
    const rgb = target.map((color) => Math.round(235 + (color - 235) * fraction));
    ctx.fillStyle = "rgb(" + rgb.join(",") + ")";
    ctx.fillRect(index % width, Math.floor(index / width), 1, 1);
  });
  const detail = document.createElement("figcaption");
  detail.textContent = "Vector " + slot + " · azul negativo, turquesa positivo; escala ±" + limit.toFixed(4);
  const figure = document.createElement("figure");
  figure.append(canvas, detail);
  return figure;
}

function chartVector() {
  const data = selectedVector();
  if (!data) return;
  const other = secondVector();
  const entries = [[vectorSelect.value, data.embedding]];
  if (other) entries.push([vectorSelect.value === "A" ? "B" : "A", other.embedding]);
  const mode = byId("chart-mode").value;
  const limit = Math.max(1e-6, ...entries.flatMap(([, values]) => values.map(Math.abs)));
  chart?.destroy();
  byId("heatmap").hidden = mode !== "heatmap";
  byId("chart-container").hidden = mode === "heatmap";
  if (mode === "heatmap") {
    byId("heatmap").replaceChildren(...entries.map(([slot, values]) => mapFigure(values, slot, limit)));
  } else if (window.Chart) {
    const bins = 16;
    const labels = mode === "histogram" ? Array.from({length: bins}, (_, index) =>
      (-limit + (index + .5) * 2 * limit / bins).toFixed(3)) : data.embedding.map((_, index) => index + 1);
    const distribution = (values) => {
      const counts = Array(bins).fill(0);
      for (const value of values) counts[Math.max(0, Math.min(bins - 1, Math.floor((value + limit) / (2 * limit) * bins)))]++;
      return counts;
    };
    chart = new Chart(byId("vector-chart"), {
      type: mode === "line" ? "line" : "bar",
      data: { labels, datasets: entries.map(([slot, values], index) => ({
        label: "Vector " + slot, data: mode === "histogram" ? distribution(values) : values,
        borderColor: palette[index], backgroundColor: palette[index] + "99", borderWidth: 1, pointRadius: 0,
      })) },
      options: chartOptions(),
    });
  }
  const distance = other ? Math.max(0, Math.min(2, 1 - data.embedding.reduce((sum, value, index) =>
    sum + value * other.embedding[index], 0))) : null;
  byId("compare-output").textContent = distance === null ? "" : "Distancia coseno entre A y B: " + distance.toFixed(5);
}

function updateExport() {
  const disabled = !byId("export-consent").checked || !selectedVector();
  byId("export-json").disabled = disabled;
  byId("export-csv").disabled = disabled;
}

function exportVectors(format) {
  if (!byId("export-consent").checked || !selectedVector()) return;
  const payload = Object.entries(vectors).map(([slot, { modelo, dimensiones, forma, embedding, estadisticas, milisegundos }]) =>
    ({ muestra: slot, modelo, dimensiones, forma, embedding, estadisticas, milisegundos }));
  if (format === "json") {
    fileDownload("vectores-prueba.json", JSON.stringify(payload, null, 2), "application/json");
  } else {
    const rows = payload.flatMap((entry) => entry.embedding.map((value, index) => [entry.muestra, index + 1, value].join(",")));
    fileDownload("vectores-prueba.csv", ["muestra,componente,valor", ...rows].join("\r\n"), "text/csv");
  }
}

vectorSelect.addEventListener("change", drawVector);
byId("chart-mode").addEventListener("change", chartVector);
for (const id of ["tensor-x", "tensor-y"]) byId(id).addEventListener("input", displayTensor);
byId("prev-values").addEventListener("click", () => { valuePage--; displayTable(); });
byId("next-values").addEventListener("click", () => { valuePage++; displayTable(); });
byId("export-consent").addEventListener("change", updateExport);
byId("export-json").addEventListener("click", () => exportVectors("json"));
byId("export-csv").addEventListener("click", () => exportVectors("csv"));
document.addEventListener("face-theme-change", chartVector);
window.addEventListener("pagehide", () => {
  chart?.destroy();
  for (const slot of Object.keys(vectors)) delete vectors[slot];
  for (const id of ["pipeline", "vector-metrics", "vector-values", "heatmap"]) byId(id).replaceChildren();
  byId("analysis").hidden = true;
  byId("export-consent").checked = false;
  updateExport();
});

const verificationOperation = new URLSearchParams(location.search).get("verificacion");
if (/^[1-9]\d*$/.test(verificationOperation || "")) {
  setStatus("Cargando el tensor de la verificación autorizada…", "info", true);
  api("/api/verificacion/" + verificationOperation + "/vector")
    .then(async (data) => {
      await window.showFaceVector(data, "A");
      setStatus("Tensor y vector de la verificación #" + verificationOperation + ".", "success");
    })
    .catch((error) => setStatus(error.message));
}