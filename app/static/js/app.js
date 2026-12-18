/* EduPath AI – small, dependency-free UI motion helpers.
   Everything here is progressive enhancement: pages still work with JavaScript off. */
(function () {
  "use strict";
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Staggered entrance for cards and elements marked .reveal */
  function revealAll() {
    const items = document.querySelectorAll(".reveal");
    if (reduceMotion || !("IntersectionObserver" in window)) {
      items.forEach((el) => el.classList.add("in"));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { threshold: 0.08 });
    // Safety net: never leave content hidden if the observer does not fire.
    setTimeout(() => items.forEach((el) => el.classList.add("in")), 1200);
    items.forEach((el, i) => {
      if (!el.style.getPropertyValue("--i")) el.style.setProperty("--i", i % 12);
      io.observe(el);
    });
  }

  /* 2. Count-up numbers: <span data-count="42"></span> */
  function countUp() {
    document.querySelectorAll("[data-count]").forEach((el) => {
      const target = parseInt(el.dataset.count, 10) || 0;
      if (reduceMotion || target === 0) { el.textContent = target; return; }
      const start = performance.now(), dur = 900;
      function step(now) {
        const t = Math.min(1, (now - start) / dur);
        el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3)));
        if (t < 1) requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    });
  }

  /* 3. Progress bars grow from 0 to their value */
  function growBars() {
    document.querySelectorAll(".progress-bar[data-width]").forEach((bar) => {
      bar.style.width = "0%";
      requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.width = bar.dataset.width + "%"; }));
    });
  }

  /* 4. Flash messages fade away after a few seconds */
  function autoDismiss() {
    document.querySelectorAll(".flash-stack .alert-success, .flash-stack .alert-info").forEach((el) => {
      setTimeout(() => { if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close(); }, 5000);
    });
  }

  /* 5. Buttons that start slow AI work show a full-screen loader */
  function loaders() {
    const overlay = document.getElementById("loadingOverlay");
    document.querySelectorAll("form[data-loading]").forEach((form) => {
      form.addEventListener("submit", () => {
        const btn = form.querySelector("[type=submit]");
        if (btn) {
          btn.classList.add("btn-loading");
          btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>' + (form.dataset.loading || "Working…");
        }
        if (overlay && form.dataset.overlay !== "no") {
          overlay.querySelector("[data-msg]").textContent = form.dataset.loading || "Working…";
          overlay.classList.add("show");
        }
      });
    });
  }

  /* 6. Drag-and-drop upload with a real progress bar */
  function dropzone() {
    const form = document.getElementById("uploadForm");
    if (!form) return;
    const zone = form.querySelector(".dropzone");
    const input = form.querySelector("input[type=file]");
    const chip = form.querySelector(".file-chip");
    const errorBox = form.querySelector("[data-upload-error]");
    const maxBytes = parseInt(form.dataset.maxBytes, 10);
    const allowed = (form.dataset.allowed || "").split(",");

    function showError(msg) { errorBox.textContent = msg; errorBox.classList.toggle("d-none", !msg); }
    function describe(file) {
      const ext = file.name.split(".").pop().toLowerCase();
      if (!allowed.includes(ext)) { showError("Only PDF, DOCX, PPTX and TXT files are allowed."); return false; }
      if (file.size > maxBytes) { showError("This file is larger than 10 MB."); return false; }
      showError("");
      chip.querySelector("[data-name]").textContent = file.name;
      chip.querySelector("[data-size]").textContent = (file.size / 1024 / 1024).toFixed(2) + " MB";
      chip.classList.add("show");
      return true;
    }
    ["dragenter", "dragover"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add("dragover"); }));
    ["dragleave", "drop"].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove("dragover"); }));
    zone.addEventListener("drop", (e) => {
      if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; describe(input.files[0]); }
    });
    input.addEventListener("change", () => { if (input.files.length) describe(input.files[0]); });

    form.addEventListener("submit", (e) => {
      if (!input.files.length) return; // let the server show "Please choose a file"
      if (!describe(input.files[0])) { e.preventDefault(); return; }
      if (!window.XMLHttpRequest || !window.FormData) return; // normal upload
      e.preventDefault();
      const box = form.querySelector(".upload-progress");
      const bar = box.querySelector(".progress-bar");
      const label = box.querySelector("[data-label]");
      const btn = form.querySelector("[type=submit]");
      btn.disabled = true;
      box.classList.add("show");
      const xhr = new XMLHttpRequest();
      xhr.open("POST", form.action);
      xhr.upload.addEventListener("progress", (ev) => {
        if (!ev.lengthComputable) return;
        const pct = Math.round((ev.loaded / ev.total) * 100);
        bar.style.width = pct + "%";
        label.textContent = pct < 100 ? "Uploading… " + pct + "%" : "Reading and analysing your document…";
        if (pct >= 100) bar.classList.add("progress-bar-striped", "progress-bar-animated");
      });
      xhr.addEventListener("load", () => {
        if (xhr.status === 413) { showError("This file is larger than 10 MB."); btn.disabled = false; box.classList.remove("show"); return; }
        if (xhr.status === 429) { showError("Too many uploads. Please wait and try again."); btn.disabled = false; box.classList.remove("show"); return; }
        window.location.href = xhr.responseURL || form.dataset.fallback;
      });
      xhr.addEventListener("error", () => { showError("Upload failed. Check your connection."); btn.disabled = false; box.classList.remove("show"); });
      xhr.send(new FormData(form));
    });
  }

  /* 7. Practice quiz: instant feedback + animated score ring */
  function practice() {
    const quiz = document.getElementById("mcqQuiz");
    if (!quiz) return;
    const total = quiz.querySelectorAll(".mcq").length;
    let answered = 0, correct = 0;
    const ring = document.getElementById("scoreRing");
    function update() {
      if (!ring) return;
      const pct = total ? Math.round((correct / total) * 100) : 0;
      ring.style.setProperty("--p", pct);
      ring.querySelector("span").textContent = correct + "/" + total;
      document.getElementById("scoreText").textContent = answered === total
        ? (pct >= 75 ? "Great work! 🎉" : pct >= 50 ? "Good effort. Review the explanations." : "Keep practising. Read the explanations below each question.")
        : answered + " of " + total + " answered";
    }
    quiz.querySelectorAll(".mcq").forEach((q) => {
      const answer = parseInt(q.dataset.answer, 10);
      q.querySelectorAll(".mcq-option").forEach((btn, idx) => {
        btn.addEventListener("click", () => {
          q.querySelectorAll(".mcq-option").forEach((b, j) => {
            b.disabled = true;
            if (j === answer) b.classList.add("correct");
          });
          if (idx !== answer) btn.classList.add("wrong"); else correct++;
          answered++;
          q.querySelector(".mcq-explain").classList.add("show");
          update();
        });
      });
    });
    update();
  }

  /* 8. Flashcards flip on click / Enter / Space */
  function flashcards() {
    document.querySelectorAll(".flashcard").forEach((card) => {
      const flip = () => card.classList.toggle("flipped");
      card.addEventListener("click", flip);
      card.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); flip(); } });
    });
  }

  /* 9. Roadmap tasks tick without a page reload (falls back to a normal form post) */
  function roadmapTasks() {
    document.querySelectorAll("form[data-toggle-task]").forEach((form) => {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const btn = form.querySelector(".task-check"), name = form.querySelector(".task-name");
        try {
          const res = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { "X-Requested-With": "fetch" } });
          if (!res.ok) throw new Error(res.status);
          const data = await res.json();
          btn.classList.toggle("done", data.done);
          btn.setAttribute("aria-pressed", data.done ? "true" : "false");
          name.classList.toggle("text-decoration-line-through", data.done);
          name.classList.toggle("text-muted", data.done);
          const bar = document.getElementById("progressBar");
          if (bar) { bar.style.width = data.progress + "%"; document.getElementById("progressLabel").textContent = data.progress + "%"; }
        } catch (err) { form.submit(); }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    roadmapTasks();
    revealAll(); countUp(); growBars(); autoDismiss(); loaders(); dropzone(); practice(); flashcards();
  });
})();

/* Print button (report page). No inline JavaScript is used. */
document.querySelectorAll("[data-print]").forEach((b) => b.addEventListener("click", () => window.print()));

/* Filters that submit their form when changed. */
document.querySelectorAll("[data-autosubmit]").forEach((el) => el.addEventListener("change", () => el.form.submit()));
