try {
  const stored = localStorage.getItem("face-theme");
  document.documentElement.dataset.bsTheme = stored === "dark" ? "dark" : "light";
} catch {
  // El tema claro está disponible aunque el navegador bloquee el almacenamiento local.
}
