(() => {
  "use strict";

  const ready = (callback) => {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", callback, { once: true });
    } else {
      callback();
    }
  };

  ready(() => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // Mobile application navigation.
    const sidebar = document.getElementById("app-navigation");
    const navToggle = document.querySelector("[data-nav-toggle]");
    const navClosers = [...document.querySelectorAll("[data-nav-close]")];
    let navReturnTarget = null;

    const closeNav = ({ restoreFocus = true } = {}) => {
      if (!sidebar) return;
      document.body.classList.remove("nav-open");
      navToggle?.setAttribute("aria-expanded", "false");
      if (restoreFocus && navReturnTarget instanceof HTMLElement) navReturnTarget.focus();
    };

    const openNav = () => {
      if (!sidebar) return;
      navReturnTarget = document.activeElement;
      document.body.classList.add("nav-open");
      navToggle?.setAttribute("aria-expanded", "true");
      const firstControl = sidebar.querySelector("[data-nav-close], a, button");
      window.requestAnimationFrame(() => firstControl?.focus());
    };

    navToggle?.addEventListener("click", () => {
      if (document.body.classList.contains("nav-open")) closeNav();
      else openNav();
    });
    navClosers.forEach((control) => control.addEventListener("click", () => closeNav()));
    sidebar?.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => closeNav({ restoreFocus: false }));
    });
    document.addEventListener("keydown", (event) => {
      if (!document.body.classList.contains("nav-open") || !sidebar) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closeNav();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [...sidebar.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )].filter((element) => element.getClientRects().length > 0);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
    window.addEventListener("resize", () => {
      if (window.innerWidth >= 1024 && document.body.classList.contains("nav-open")) {
        closeNav({ restoreFocus: false });
      }
    });

    // Flash message dismissal.
    document.querySelectorAll("[data-dismiss-flash]").forEach((button) => {
      button.addEventListener("click", () => {
        const message = button.closest(".flash-message");
        if (!message) return;
        if (reducedMotion) {
          message.remove();
          return;
        }
        message.animate(
          [
            { opacity: 1, transform: "translateY(0)" },
            { opacity: 0, transform: "translateY(-8px)" }
          ],
          { duration: 160, easing: "ease-out" }
        ).finished.then(() => message.remove()).catch(() => message.remove());
      });
    });

    // Password visibility controls.
    document.querySelectorAll("[data-password-toggle]").forEach((button) => {
      const fieldId = button.getAttribute("aria-controls");
      const input = fieldId ? document.getElementById(fieldId) : null;
      if (!(input instanceof HTMLInputElement)) return;
      button.addEventListener("click", () => {
        const willShow = input.type === "password";
        input.type = willShow ? "text" : "password";
        button.textContent = willShow ? "Hide" : "Show";
        button.setAttribute("aria-label", `${willShow ? "Hide" : "Show"} password`);
        input.focus();
      });
    });

    // Demo account autofill, both from landing query parameters and account buttons.
    const demoButtons = [...document.querySelectorAll("[data-demo-account]")];
    const demoAnnouncement = document.querySelector("[data-demo-announcement]");
    const fillDemoAccount = (button, { focusPassword = false } = {}) => {
      const email = document.getElementById("email");
      const password = document.getElementById("password");
      if (!(email instanceof HTMLInputElement) || !(password instanceof HTMLInputElement)) return;
      email.value = button.dataset.email || "";
      password.value = button.dataset.password || "";
      email.dispatchEvent(new Event("input", { bubbles: true }));
      password.dispatchEvent(new Event("input", { bubbles: true }));
      demoButtons.forEach((item) => item.classList.toggle("is-selected", item === button));
      const label = button.dataset.role === "official" ? "Official demo" : "Citizen demo";
      if (demoAnnouncement) demoAnnouncement.textContent = `${label} credentials filled in. Select Sign in to continue.`;
      if (focusPassword) password.focus();
    };
    demoButtons.forEach((button) => {
      button.addEventListener("click", () => fillDemoAccount(button, { focusPassword: true }));
    });
    if (demoButtons.length) {
      const role = new URLSearchParams(window.location.search).get("role")?.toLowerCase();
      const matchingButton = demoButtons.find((button) => button.dataset.role === role);
      if (matchingButton) fillDemoAccount(matchingButton);
    }

    // Character counters for explanatory fields.
    document.querySelectorAll("[data-char-count][data-for]").forEach((counter) => {
      const input = document.getElementById(counter.dataset.for);
      if (!(input instanceof HTMLInputElement || input instanceof HTMLTextAreaElement)) return;
      const update = () => {
        const maximum = input.maxLength > 0 ? input.maxLength : null;
        counter.textContent = maximum ? `${input.value.length} / ${maximum}` : `${input.value.length}`;
      };
      input.addEventListener("input", update);
      update();
    });

    // Official review: reveal the approved amount only for partial decisions.
    document.querySelectorAll("[data-decision-form]").forEach((form) => {
      const partialGroup = form.querySelector("[data-partial-amount]");
      const amount = partialGroup?.querySelector('input[name="amount_approved"]');
      const radios = [...form.querySelectorAll('input[name="status"]')];
      const updateDecisionFields = () => {
        const selected = radios.find((radio) => radio.checked)?.value;
        const isPartial = selected === "Partially Approved";
        if (partialGroup) partialGroup.hidden = !isPartial;
        if (amount instanceof HTMLInputElement) {
          amount.required = isPartial;
          amount.disabled = !isPartial;
          if (!isPartial) amount.setCustomValidity("");
        }
      };
      radios.forEach((radio) => radio.addEventListener("change", updateDecisionFields));
      updateDecisionFields();
    });

    // Live preview for community alerts.
    document.querySelectorAll("[data-alert-form]").forEach((form) => {
      const preview = form.querySelector("[data-alert-preview]");
      const previewCard = preview?.querySelector(".alert-preview__card");
      const titleOutput = preview?.querySelector("[data-alert-preview-title]");
      const messageOutput = preview?.querySelector("[data-alert-preview-message]");
      const typeOutput = preview?.querySelector("[data-alert-preview-type]");
      const title = form.querySelector('[name="title"]');
      const message = form.querySelector('[name="message"]');
      const type = form.querySelector('[name="alert_type"]');
      const severity = form.querySelector('[name="severity"]');
      const updatePreview = () => {
        if (titleOutput) titleOutput.textContent = title?.value.trim() || "Your alert title";
        if (messageOutput) messageOutput.textContent = message?.value.trim() || "Your alert message will appear here.";
        if (typeOutput) typeOutput.textContent = type?.value || "General";
        if (previewCard) previewCard.dataset.previewSeverity = (severity?.value || "Info").toLowerCase();
      };
      form.querySelectorAll("[data-alert-preview-field]").forEach((field) => {
        field.addEventListener("input", updatePreview);
        field.addEventListener("change", updatePreview);
      });
      updatePreview();
    });

    // Progressive client-side filtering for the official request queue.
    const filterTable = document.querySelector("[data-filter-table]");
    if (filterTable) {
      const rows = [...filterTable.querySelectorAll("[data-filter-row]")];
      const search = document.querySelector("[data-table-search]");
      const filterButtons = [...document.querySelectorAll("[data-request-filter]")];
      const emptyState = document.querySelector("[data-filter-empty]");
      const announcement = document.querySelector("[data-filter-announcement]");
      let activeFilter = "all";

      const matchesFilter = (row) => {
        if (activeFilter === "all") return true;
        if (activeFilter === "pending") return row.dataset.status === "pending";
        if (activeFilter === "critical") return row.dataset.priority === "critical";
        if (activeFilter === "reviewed") return row.dataset.status !== "pending";
        return true;
      };
      const applyFilters = () => {
        const query = search?.value.trim().toLowerCase() || "";
        let visible = 0;
        rows.forEach((row) => {
          const searchText = row.dataset.search || row.textContent.toLowerCase();
          const show = matchesFilter(row) && (!query || searchText.includes(query));
          row.hidden = !show;
          if (show) visible += 1;
        });
        emptyState?.classList.toggle("is-hidden", visible !== 0);
        if (announcement) announcement.textContent = `${visible} request${visible === 1 ? "" : "s"} shown.`;
      };
      filterButtons.forEach((button) => {
        button.addEventListener("click", () => {
          activeFilter = button.dataset.requestFilter || "all";
          filterButtons.forEach((item) => {
            const selected = item === button;
            item.classList.toggle("is-active", selected);
            item.setAttribute("aria-pressed", String(selected));
          });
          applyFilters();
        });
      });
      search?.addEventListener("input", applyFilters);
    }

    // Preserve native validation while preventing accidental duplicate POSTs.
    document.querySelectorAll("form[data-submit-once]").forEach((form) => {
      form.addEventListener("submit", (event) => {
        if (!form.checkValidity()) {
          event.preventDefault();
          form.reportValidity();
          return;
        }
        const submitter = event.submitter instanceof HTMLButtonElement
          ? event.submitter
          : form.querySelector('button[type="submit"]');
        if (!submitter || submitter.disabled) {
          if (submitter?.disabled) event.preventDefault();
          return;
        }
        submitter.dataset.originalLabel = submitter.innerHTML;
        submitter.textContent = submitter.dataset.submitLabel || "Working…";
        submitter.disabled = true;
        submitter.setAttribute("aria-busy", "true");
      });
    });

    // Move focus to server-side validation summaries after a failed POST.
    const errorSummary = document.querySelector("[data-error-summary]");
    if (errorSummary instanceof HTMLElement) {
      window.requestAnimationFrame(() => errorSummary.focus());
    }
  });
})();
