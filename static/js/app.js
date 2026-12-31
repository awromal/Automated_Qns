// Paperly progressive-enhancement helpers
document.addEventListener("DOMContentLoaded", () => {
  // Initialize Lucide icons (shadcn/ui icon set)
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  // Collapsible Sidebar (desktop rail + mobile drawer)
  const toggleBtn = document.querySelector("[data-sidebar-toggle]");
  const closeBackdrop = document.querySelector("[data-sidebar-close]");
  const isMobile = () => window.innerWidth < 992;

  try {
    if (!isMobile() && localStorage.getItem("paperly_sidebar_collapsed") === "1") {
      document.body.classList.add("sidebar-collapsed");
    }
  } catch {
    // ignore storage errors
  }

  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      if (isMobile()) {
        document.body.classList.toggle("sidebar-open");
      } else {
        const collapsed = document.body.classList.toggle("sidebar-collapsed");
        try {
          localStorage.setItem("paperly_sidebar_collapsed", collapsed ? "1" : "0");
        } catch {
          // ignore
        }
      }
    });
  }

  if (closeBackdrop) {
    closeBackdrop.addEventListener("click", () => {
      document.body.classList.remove("sidebar-open");
    });
  }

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

  // Live blueprint totals + visual Template Card selection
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
      const easy = readInt("id_easy_pct");
      const med = readInt("id_medium_pct");
      const hard = readInt("id_hard_pct");
      const diffSum = easy + med + hard;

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

      // Update live stacked difficulty bar if present
      const barEasy = document.getElementById("bp-bar-easy");
      const barMed = document.getElementById("bp-bar-med");
      const barHard = document.getElementById("bp-bar-hard");
      const norm = diffSum > 0 ? diffSum : 100;
      if (barEasy) barEasy.style.width = `${(easy / norm) * 100}%`;
      if (barMed) barMed.style.width = `${(med / norm) * 100}%`;
      if (barHard) barHard.style.width = `${(hard / norm) * 100}%`;
    };

    blueprintForm.addEventListener("input", updateTotals);
    updateTotals();

    const templateSelect = blueprintForm.querySelector("[data-template-select]");
    const templatesDataEl = document.getElementById("paper-templates-data");
    const templateNoteEl = document.getElementById("template-preview-note");
    const templateCards = document.querySelectorAll("[data-template-card]");

    if (templatesDataEl) {
      let templatesMap = {};
      try {
        templatesMap = JSON.parse(templatesDataEl.textContent || "{}");
      } catch {
        templatesMap = {};
      }

      const setVal = (id, value) => {
        const el = document.getElementById(id);
        if (el && value !== undefined && value !== null) {
          el.value = String(value);
        }
      };

      const syncCardHighlight = (selectedId) => {
        templateCards.forEach((card) => {
          const isMatch = card.getAttribute("data-template-card") === String(selectedId || "");
          card.classList.toggle("is-selected", isMatch);
          card.setAttribute("aria-pressed", String(isMatch));
        });
      };

      const renderTemplateNote = (tpl) => {
        if (!templateNoteEl) return;
        if (!tpl) {
          templateNoteEl.hidden = true;
          templateNoteEl.textContent = "";
          return;
        }
        const desc = tpl.description ? ` — ${tpl.description}` : "";
        templateNoteEl.textContent = `${tpl.exam_type_label}: ${tpl.pattern_summary} (${tpl.total_marks} marks, ${tpl.duration_minutes} mins)${desc}`;
        templateNoteEl.hidden = false;
      };

      const applyTemplate = (id) => {
        if (templateSelect) {
          templateSelect.value = id || "";
        }
        syncCardHighlight(id);
        const tpl = templatesMap[id];
        if (!tpl) {
          renderTemplateNote(null);
          return;
        }
        if (tpl.subject_id) {
          setVal("id_subject", tpl.subject_id);
        }
        setVal("id_title", tpl.title);
        setVal("id_duration_minutes", tpl.duration_minutes);
        setVal("id_part_a_count", tpl.part_a_count);
        setVal("id_part_a_marks", tpl.part_a_marks);
        setVal("id_part_b_count", tpl.part_b_count);
        setVal("id_part_b_marks", tpl.part_b_marks);
        setVal("id_part_c_count", tpl.part_c_count);
        setVal("id_part_c_marks", tpl.part_c_marks);
        setVal("id_easy_pct", tpl.easy_pct);
        setVal("id_medium_pct", tpl.medium_pct);
        setVal("id_hard_pct", tpl.hard_pct);
        renderTemplateNote(tpl);
        updateTotals();
      };

      templateCards.forEach((card) => {
        card.addEventListener("click", () => {
          applyTemplate(card.getAttribute("data-template-card") || "");
        });
      });

      if (templateSelect) {
        templateSelect.addEventListener("change", () => {
          applyTemplate(templateSelect.value);
        });
        syncCardHighlight(templateSelect.value);
        if (templateSelect.value && templatesMap[templateSelect.value]) {
          renderTemplateNote(templatesMap[templateSelect.value]);
        }
      }
    }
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
