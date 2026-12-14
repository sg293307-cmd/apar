/* APAR Portal — lightweight progressive enhancement. */
(function () {
  "use strict";

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  document.addEventListener("htmx:configRequest", function (event) {
    event.detail.headers["X-CSRFToken"] = getCookie("csrftoken");
  });

  document.addEventListener("htmx:afterSwap", function () {
    initRatingForm();
  });

  document.addEventListener("DOMContentLoaded", function () {
    initRatingForm();
    initTipCarousel();
    initConfirmations();
    initCharts();
    initCopyButtons();
  });

  // Show the override reason requirement only when the selected band differs.
  function initRatingForm() {
    document.querySelectorAll("[data-rating-form]").forEach(function (form) {
      const suggested = form.dataset.suggested || "";
      const note = form.querySelector("[data-override-note]");
      const comment = form.querySelector("[data-comment]");
      const inputs = form.querySelectorAll('input[name="final_band"]');
      function refresh() {
        const checked = form.querySelector('input[name="final_band"]:checked');
        const isOverride = checked && suggested && checked.value !== suggested;
        if (note) note.hidden = !isOverride;
        if (comment) {
          comment.required = !!isOverride;
          comment.setAttribute("aria-required", isOverride ? "true" : "false");
        }
        form.querySelectorAll(".rating-option label").forEach(function (label) {
          label.classList.remove("is-override");
        });
        if (isOverride && checked) {
          const label = form.querySelector('label[for="band_' + checked.value + '"]');
          if (label) label.classList.add("is-override");
        }
      }
      inputs.forEach(function (input) {
        input.addEventListener("change", refresh);
      });
      refresh();
    });
  }

  function initTipCarousel() {
    document.querySelectorAll("[data-tips]").forEach(function (card) {
      let tips = [];
      try {
        tips = JSON.parse(card.dataset.tips || "[]");
      } catch (error) {
        tips = [];
      }
      if (!tips.length) return;
      const text = card.querySelector("[data-tip-text]");
      const dots = card.querySelectorAll("[data-tip-dot]");
      let index = 0;
      function render(next) {
        if (!text) return;
        text.style.opacity = 0;
        window.setTimeout(function () {
          index = next % tips.length;
          text.textContent = tips[index];
          text.style.opacity = 1;
          dots.forEach(function (dot, dotIndex) {
            dot.classList.toggle("on", dotIndex === index);
          });
        }, 160);
      }
      window.setInterval(function () {
        render(index + 1);
      }, 6500);
      card.dataset.tipIndex = "0";
      render(0);
    });
  }

  function initConfirmations() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.dataset.confirm)) {
          event.preventDefault();
        }
      });
    });
  }

  function initCopyButtons() {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      button.addEventListener("click", function () {
        const value = button.getAttribute("data-copy");
        const original = button.innerHTML;
        function done() {
          button.innerHTML = "Copied";
          window.setTimeout(function () {
            button.innerHTML = original;
          }, 1600);
        }
        if (navigator.clipboard && window.isSecureContext) {
          navigator.clipboard.writeText(value).then(done);
        } else {
          const field = document.createElement("textarea");
          field.value = value;
          document.body.appendChild(field);
          field.select();
          document.execCommand("copy");
          document.body.removeChild(field);
          done();
        }
      });
    });
  }

  function initCharts() {
    if (typeof window.Chart === "undefined") return;
    const dataNode = document.getElementById("evidence-chart-data");
    const canvas = document.getElementById("evidenceChart");
    if (!dataNode || !canvas) return;
    let data;
    try {
      data = JSON.parse(dataNode.textContent);
    } catch (error) {
      return;
    }
    const styles = getComputedStyle(document.documentElement);
    const blue = styles.getPropertyValue("--blue").trim() || "#1D4ED8";
    const lime = "#84cc16";
    new window.Chart(canvas, {
      type: "bar",
      data: {
        labels: data.labels,
        datasets: [
          { label: "Present", data: data.present, backgroundColor: blue, borderRadius: 7, maxBarThickness: 26 },
          { label: "Late", data: data.late, backgroundColor: "#f59e0b", borderRadius: 7, maxBarThickness: 26 },
          { label: "Tasks completed", data: data.completed, backgroundColor: lime, borderRadius: 7, maxBarThickness: 26 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 9, boxHeight: 9, usePointStyle: true, font: { family: "Space Grotesk", size: 11 } } },
          tooltip: { backgroundColor: "#0F172A", padding: 10, cornerRadius: 8 },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: { family: "Space Grotesk", size: 11 }, color: "#64748B" } },
          y: { beginAtZero: true, grid: { color: "#eef1f6" }, ticks: { font: { family: "Space Grotesk", size: 11 }, color: "#64748B" } },
        },
      },
    });
  }
})();
