(function () {
  const filtersRoot = document.querySelector("[data-collection-filters]");
  const grid = document.querySelector("[data-items-grid]");
  if (!filtersRoot || !grid) return;

  const filterInputs = Array.from(filtersRoot.querySelectorAll("[data-filter-field]"));
  const cards = Array.from(grid.querySelectorAll("[data-item-card]"));
  const counterEl = filtersRoot.querySelector("[data-results-counter]");
  const resetBtn = filtersRoot.querySelector("[data-reset-filters]");
  const emptyResetBtn = document.querySelector("[data-reset-filters-empty]");
  const emptyState = document.querySelector("[data-empty-state]");

  // Carga diferida bajo demanda (IntersectionObserver)
  const lazyImages = Array.from(grid.querySelectorAll("img[data-src]"));

  function loadImage(img) {
    const src = img.dataset.src;
    if (!src) return;

    const media = img.parentElement;
    img.removeAttribute("data-src");

    const markLoaded = () => {
      img.classList.add("is-loaded");
      if (media) media.classList.remove("is-loading");
    };

    const markError = () => {
      if (media) {
        media.classList.remove("is-loading");
        media.classList.add("is-fallback");
      }
      img.remove();
    };

    img.addEventListener("load", markLoaded, { once: true });
    img.addEventListener("error", markError, { once: true });
    img.src = src;

    if (img.complete) {
      if (img.naturalWidth > 0) {
        markLoaded();
      } else {
        markError();
      }
    }
  }

  if ("IntersectionObserver" in window && lazyImages.length > 0) {
    const imageObserver = new IntersectionObserver(
      (entries, observer) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const img = entry.target;
          observer.unobserve(img);
          loadImage(img);
        });
      },
      {
        rootMargin: "300px 0px",
        threshold: 0.01,
      }
    );

    lazyImages.forEach((img) => imageObserver.observe(img));
  } else {
    lazyImages.forEach(loadImage);
  }

  function normalizeText(value) {
    return (value || "")
      .toString()
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim();
  }

  function applyFilters() {
    let visibleCount = 0;
    let hasActiveFilter = false;

    const activeFilters = filterInputs.map((input) => {
      const value = normalizeText(input.value);
      if (value !== "") hasActiveFilter = true;
      return {
        field: input.dataset.filterField,
        type: input.dataset.filterType,
        value,
      };
    });

    cards.forEach((card) => {
      const matches = activeFilters.every((filter) => {
        if (!filter.value) return true;
        const rawFieldValue = card.getAttribute(`data-field-${filter.field}`) || "";
        const fieldValue = normalizeText(rawFieldValue);
        if (filter.type === "select") {
          return fieldValue === filter.value;
        }
        return fieldValue.includes(filter.value);
      });

      card.hidden = !matches;
      if (matches) visibleCount += 1;
    });

    if (counterEl) {
      counterEl.innerHTML = `Mostrando <strong>${visibleCount}</strong> de <strong>${cards.length}</strong> elementos`;
    }

    if (resetBtn) {
      resetBtn.hidden = !hasActiveFilter;
    }

    if (emptyState) {
      emptyState.hidden = visibleCount > 0;
    }
  }

  function resetFilters() {
    filterInputs.forEach((input) => {
      input.value = "";
    });
    applyFilters();
  }

  filterInputs.forEach((input) => {
    const eventName = input.tagName === "SELECT" ? "change" : "input";
    input.addEventListener(eventName, applyFilters);
  });

  if (resetBtn) resetBtn.addEventListener("click", resetFilters);
  if (emptyResetBtn) emptyResetBtn.addEventListener("click", resetFilters);

  // Modal de detalle al hacer clic en una tarjeta
  const modal = document.getElementById("item-detail-modal");
  const modalCloseBtn = document.getElementById("modal-close-btn");
  const modalMedia = document.getElementById("modal-media");
  const modalTitle = document.getElementById("modal-title");
  const modalSubtitle = document.getElementById("modal-subtitle");
  const modalBadge = document.getElementById("modal-badge");
  const modalDetails = document.getElementById("modal-details");

  const detailFields = modalDetails
    ? (modalDetails.dataset.fields || "")
        .split("|")
        .filter(Boolean)
        .map((entry) => {
          const sepIndex = entry.indexOf(":");
          return {
            key: sepIndex >= 0 ? entry.slice(0, sepIndex) : entry,
            label: sepIndex >= 0 ? entry.slice(sepIndex + 1) : entry,
          };
        })
    : [];

  function openModal(card) {
    if (!modal) return;
    const title = card.dataset.title || "";
    const subtitle = card.dataset.subtitle || "";
    const badge = card.dataset.badge || "";
    const image = card.dataset.image || "";

    modalTitle.textContent = title;

    if (subtitle) {
      modalSubtitle.textContent = subtitle;
      modalSubtitle.hidden = false;
    } else {
      modalSubtitle.hidden = true;
    }

    if (badge) {
      modalBadge.textContent = badge;
      modalBadge.hidden = false;
    } else {
      modalBadge.hidden = true;
    }

    if (modalDetails) {
      modalDetails.innerHTML = "";
      let hasDetails = false;

      detailFields.forEach(({ key, label }) => {
        const value = (card.getAttribute(`data-field-${key}`) || "").trim();
        if (!value) return;

        const row = document.createElement("div");
        row.className = "modal-detail-row";

        const dt = document.createElement("dt");
        dt.textContent = label;

        const dd = document.createElement("dd");
        dd.textContent = value;

        row.appendChild(dt);
        row.appendChild(dd);
        modalDetails.appendChild(row);
        hasDetails = true;
      });

      modalDetails.hidden = !hasDetails;
    }

    modalMedia.innerHTML = "";
    if (image) {
      const img = document.createElement("img");
      img.src = image;
      img.alt = title;
      modalMedia.appendChild(img);
      modalMedia.hidden = false;
    } else {
      modalMedia.hidden = true;
    }

    modal.showModal();
  }

  cards.forEach((card) => {
    card.addEventListener("click", () => openModal(card));
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openModal(card);
      }
    });
  });

  if (modal && modalCloseBtn) {
    modalCloseBtn.addEventListener("click", () => modal.close());
    modal.addEventListener("click", (event) => {
      if (event.target === modal) modal.close();
    });
  }
})();
