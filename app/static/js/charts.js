/* EduPredict charts (Chart.js, stored locally). Data comes from a JSON script tag, not from user HTML. */
(function () {
  const el = document.getElementById("chartData");
  if (!el || !window.Chart) return;
  const data = JSON.parse(el.textContent);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = "#64748b";
  const anim = reduce ? false : { duration: 1100, easing: "easeOutQuart" };

  const sc = document.getElementById("subjectChart");
  if (sc && data.subjects.length) {
    new Chart(sc, {
      type: "bar",
      data: {
        labels: data.subjects.map((s) => s.label),
        datasets: [{
          label: "Score %",
          data: data.subjects.map((s) => s.pct),
          backgroundColor: data.subjects.map((s) => s.pct >= 75 ? "#22c55e" : s.pct < 50 ? "#ef4444" : "#6366f1"),
          borderRadius: 6,
        }],
      },
      options: {
        indexAxis: "y", maintainAspectRatio: false, animation: anim,
        scales: { x: { min: 0, max: 100, grid: { color: "#eef0f6" } }, y: { grid: { display: false } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          label: (c) => " " + c.parsed.x + "%" + (data.subjects[c.dataIndex].complete ? "" : " (internal only)") } } },
      },
    });
  }
  const sem = document.getElementById("semesterChart");
  if (sem && data.semesters.length) {
    const ctx = sem.getContext("2d");
    const grad = ctx.createLinearGradient(0, 0, 0, 260);
    grad.addColorStop(0, "rgba(124,58,237,.35)"); grad.addColorStop(1, "rgba(124,58,237,0)");
    new Chart(sem, {
      type: "line",
      data: { labels: data.semesters.map((s) => s.label),
        datasets: [{ label: "SGPA", data: data.semesters.map((s) => s.sgpa), borderColor: "#7c3aed", backgroundColor: grad,
          fill: true, tension: .35, pointRadius: 5, pointBackgroundColor: "#fff", pointBorderWidth: 2, spanGaps: true }] },
      options: { maintainAspectRatio: false, animation: anim,
        scales: { y: { min: 0, max: 10, grid: { color: "#eef0f6" } }, x: { grid: { display: false } } },
        plugins: { legend: { display: false } } },
    });
  }
})();
