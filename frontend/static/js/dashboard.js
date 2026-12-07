// Renders the spending-by-category bar chart from data embedded server-side.
(function () {
  const dataEl = document.getElementById("dashboard-data");
  if (!dataEl || typeof Chart === "undefined") return;

  const categories = JSON.parse(dataEl.textContent);
  const TEAL = "#0F3D3E", EMERALD = "#1F9D73", CORAL = "#C1443B", LINE = "#DCE6E3";

  Chart.defaults.font.family = "IBM Plex Sans, sans-serif";
  Chart.defaults.color = "#5B6E69";

  const canvas = document.getElementById("categoryChart");
  if (!canvas || !categories.length) return;

  const palette = [TEAL, EMERALD, "#2E6F6E", "#4FB894", CORAL, "#C98A2B", "#7A9B97", "#8FBFB4", "#D97B73", "#A9C9A0"];

  new Chart(canvas, {
    type: "bar",
    data: {
      labels: categories.map((c) => c.category),
      datasets: [{
        label: "Total spend",
        data: categories.map((c) => c.total),
        backgroundColor: categories.map((_, i) => palette[i % palette.length]),
        borderRadius: 4,
      }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { color: LINE }, beginAtZero: true },
        y: { grid: { display: false } },
      },
    },
  });
})();
