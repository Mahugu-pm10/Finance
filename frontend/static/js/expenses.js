// Shows a live preview of which category the auto-categoriser would assign,
// as the user types a description, without needing to submit the form first.
(function () {
  const descInput = document.getElementById("descInput");
  const categorySelect = document.getElementById("categorySelect");
  const hint = document.getElementById("autoHint");
  if (!descInput || !categorySelect || !hint) return;

  let timer = null;

  descInput.addEventListener("input", () => {
    clearTimeout(timer);
    const text = descInput.value.trim();
    if (!text) {
      hint.textContent = "";
      return;
    }
    timer = setTimeout(async () => {
      try {
        const res = await fetch("/api/categorize?description=" + encodeURIComponent(text));
        const data = await res.json();
        if (categorySelect.value === "auto") {
          hint.textContent = "Will be auto-categorised as: " + data.category;
        }
      } catch (err) {
        /* silent - categorisation preview is a convenience, not required */
      }
    }, 300);
  });

  categorySelect.addEventListener("change", () => {
    if (categorySelect.value !== "auto") hint.textContent = "";
  });
})();
