// Progressive-enhancement helpers (zero inline event handlers)
document.addEventListener("DOMContentLoaded", () => {
  // Accessible Show / Hide Password toggle buttons
  document.querySelectorAll("[data-password-toggle]").forEach((button) => {
    const targetId = button.getAttribute("data-password-toggle");
    const input = targetId ? document.getElementById(targetId) : null;
    if (!input) return;

    button.addEventListener("click", () => {
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      button.setAttribute("aria-pressed", String(isHidden));
      button.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
      button.textContent = isHidden ? "Hide" : "Show";
      input.focus({ preventScroll: true });
    });
  });

  // Prevent double-submission on POST forms without disabling validation
  document.querySelectorAll("form[method='post']").forEach((form) => {
    form.addEventListener("submit", () => {
      if (!form.checkValidity()) return;
      const submitBtn = form.querySelector("button[type='submit']");
      if (submitBtn && !submitBtn.disabled) {
        submitBtn.dataset.originalText = submitBtn.textContent;
        submitBtn.disabled = true;
        window.setTimeout(() => {
          submitBtn.disabled = false;
        }, 4000);
      }
    });
  });

  // Live blueprint totals on the Generate Question Paper page
  const blueprintForm = document.querySelector("[data-blueprint-form]");
  if (blueprintForm) {
    const readInt = (id) => {
      const el = document.getElementById(id);
      const val = el ? parseInt(el.value, 10) : 0;
      return Number.isNaN(val) ? 0 : Math.max(0, val);
    };
    const updateTotals = () => {
      const totalQ =
        readInt("id_part_a_count") +
        readInt("id_part_b_count") +
        readInt("id_part_c_count");
      const totalMarks =
        readInt("id_part_a_count") * readInt("id_part_a_marks") +
        readInt("id_part_b_count") * readInt("id_part_b_marks") +
        readInt("id_part_c_count") * readInt("id_part_c_marks");
      const diffSum =
        readInt("id_easy_pct") +
        readInt("id_medium_pct") +
        readInt("id_hard_pct");

      const qEl = document.getElementById("bp-total-questions");
      const mEl = document.getElementById("bp-total-marks");
      const dEl = document.getElementById("bp-diff-sum");
      if (qEl) qEl.textContent = String(totalQ);
      if (mEl) mEl.textContent = String(totalMarks);
      if (dEl) {
        dEl.textContent = `${diffSum}%`;
        dEl.classList.toggle("text-danger", diffSum !== 100);
        dEl.classList.toggle("text-success", diffSum === 100);
      }
    };
    blueprintForm.addEventListener("input", updateTotals);
    updateTotals();
  }

  // Accessible Drag-and-Drop PDF dropzone
  document.querySelectorAll("[data-dropzone]").forEach((zone) => {
    const input = zone.querySelector("input[type='file']");
    const statusEl = zone.querySelector("[data-dropzone-status]");
    if (!input) return;

    const formatSize = (bytes) => {
      if (bytes < 1024) return `${bytes} B`;
      if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
      return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    };

    const showSelected = (files) => {
      if (!statusEl) return;
      if (files && files.length > 0) {
        const file = files[0];
        statusEl.textContent = `Selected: ${file.name} (${formatSize(file.size)})`;
      } else {
        statusEl.textContent = "No file chosen yet.";
      }
    };

    input.addEventListener("change", () => showSelected(input.files));

    ["dragenter", "dragover"].forEach((evtName) => {
      zone.addEventListener(evtName, (event) => {
        event.preventDefault();
        zone.classList.add("is-dragover");
      });
    });

    ["dragleave", "dragend"].forEach((evtName) => {
      zone.addEventListener(evtName, () => {
        zone.classList.remove("is-dragover");
      });
    });

    zone.addEventListener("drop", (event) => {
      event.preventDefault();
      zone.classList.remove("is-dragover");
      const files = event.dataTransfer && event.dataTransfer.files;
      if (!files || !files.length) return;
      try {
        const dt = new DataTransfer();
        dt.items.add(files[0]);
        input.files = dt.files;
      } catch {
        input.files = files;
      }
      showSelected(input.files);
    });
  });
});
