const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function showToast(message) {
  const toast = $("#toast");
  if (!toast) return;
  toast.textContent = message;
  toast.hidden = false;
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => {
    toast.hidden = true;
  }, 2400);
}

function setDrawers(openId = "") {
  const backdrop = $(".drawer-backdrop");
  $$(".drawer").forEach((drawer) => {
    const isOpen = drawer.id === openId;
    drawer.classList.toggle("open", isOpen);
    drawer.setAttribute("aria-hidden", String(!isOpen));
  });
  if (backdrop) backdrop.hidden = !openId;
}

async function openClientDetail(clientId) {
  const region = $("#client-detail-region");
  if (!region) return;
  region.innerHTML = '<div class="empty-state"><strong>Загрузка карточки...</strong></div>';
  setDrawers("client-detail-drawer");

  const response = await fetch(`/clients/${clientId}`, {
    headers: { Accept: "text/html" },
  });

  if (!response.ok) {
    region.innerHTML = '<div class="empty-state"><strong>Клиент не найден.</strong><p>Запись могла измениться или быть удалена.</p></div>';
    return;
  }

  region.innerHTML = await response.text();
  const heading = $(".detail-hero h3", region);
  if (heading) $("#detail-title").textContent = heading.textContent;
}

async function submitFetchForm(form) {
  const response = await fetch(form.action, {
    method: form.method || "POST",
    body: new FormData(form),
    headers: {
      Accept: "application/json",
      "X-Requested-With": "fetch",
    },
  });

  const payload = await parseJsonResponse(response);
  if (!response.ok || payload.ok === false) {
    return { ok: false, payload };
  }
  return { ok: true, payload };
}

async function parseJsonResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const text = await response.text();
    return {
      ok: false,
      errors: { response: text ? "Сервер вернул неожиданный ответ." : "Пустой ответ сервера." },
    };
  }
  return response.json();
}

function renderErrors(target, errors) {
  if (!target) return;
  const messages = Object.entries(errors || {}).map(([field, message]) => `${field}: ${message}`);
  target.innerHTML = messages.join("<br>");
  target.hidden = messages.length === 0;
}

function currentClientParams() {
  const params = new URLSearchParams();
  const search = $("#global-search");
  const status = $("#status-filter");
  const priority = $("#priority-filter");
  const source = $("#source-filter");

  if (search?.value) params.set("q", search.value);
  if (status?.value) params.set("status_filter", status.value);
  if (priority?.value) params.set("priority_filter", priority.value);
  if (source?.value) params.set("source_filter", source.value);

  return params;
}

async function refreshClientList() {
  const region = $("#client-list-region");
  if (!region) return;

  const response = await fetch(`/clients/list?${currentClientParams().toString()}`);
  if (response.ok) region.innerHTML = await response.text();
}

async function postStatus(clientId, status) {
  const formData = new FormData();
  formData.set("status", status);
  const response = await fetch(`/clients/${clientId}/status`, {
    method: "POST",
    body: formData,
    headers: {
      Accept: "application/json",
      "X-Requested-With": "fetch",
    },
  });
  const payload = await parseJsonResponse(response);
  if (!response.ok || payload.ok === false) {
    throw new Error("status update failed");
  }
  return payload;
}

function formatMoney(value) {
  return `${Number(value || 0).toLocaleString("ru-RU")} ₽`;
}

function updatePipelineColumn(column) {
  if (!column) return;
  const count = $$(".client-card", column).length;
  const counter = $("[data-column-count]", column);
  const subtitle = $("[data-column-subtitle]", column);
  if (counter) counter.textContent = String(count);
  if (subtitle) subtitle.textContent = `${count} заявок`;

  const dropzone = $("[data-dropzone]", column);
  if (!dropzone) return;
  const empty = $(".empty-column", dropzone);
  if (count === 0 && !empty) {
    const placeholder = document.createElement("div");
    placeholder.className = "empty-column";
    placeholder.textContent = "Пока нет заявок";
    dropzone.appendChild(placeholder);
  }
  if (count > 0 && empty) empty.remove();
}

function updatePipelineSummary(fromStatus, toStatus, budget) {
  if (!fromStatus || !toStatus || fromStatus === toStatus) return;
  [
    { status: fromStatus, countDelta: -1, valueDelta: -budget },
    { status: toStatus, countDelta: 1, valueDelta: budget },
  ].forEach(({ status, countDelta, valueDelta }) => {
    const summary = $(`[data-summary-status="${status}"]`);
    if (!summary) return;
    const countEl = $("strong", summary);
    const valueEl = $("small", summary);
    const currentCount = Number(countEl?.textContent || 0);
    const currentValue = Number(summary.dataset.summaryValue || 0);
    const nextValue = Math.max(0, currentValue + valueDelta);
    summary.dataset.summaryValue = String(nextValue);
    if (countEl) countEl.textContent = String(Math.max(0, currentCount + countDelta));
    if (valueEl) valueEl.textContent = formatMoney(nextValue);
  });
}

function movePipelineCard(card, fromColumn, toColumn) {
  const dropzone = $("[data-dropzone]", toColumn);
  if (!card || !fromColumn || !toColumn || !dropzone) {
    throw new Error("invalid pipeline move");
  }

  const fromStatus = fromColumn.dataset.status;
  const toStatus = toColumn.dataset.status;
  const budget = Number(card.dataset.budget || 0);
  const emptyTarget = $(".empty-column", dropzone);
  if (emptyTarget) emptyTarget.remove();

  dropzone.appendChild(card);
  const select = card.querySelector("select[name='status']");
  if (select) select.value = toStatus;
  card.classList.remove("dragging");

  updatePipelineColumn(fromColumn);
  updatePipelineColumn(toColumn);
  updatePipelineSummary(fromStatus, toStatus, budget);
}

async function submitFollowup(form) {
  const clientId = new FormData(form).get("client_id");
  if (!clientId) {
    return { ok: false, payload: { errors: { client_id: "Выберите клиента." } } };
  }
  const formData = new FormData(form);
  formData.delete("client_id");

  const response = await fetch(`/clients/${clientId}/follow-up`, {
    method: "POST",
    body: formData,
    headers: {
      Accept: "application/json",
      "X-Requested-With": "fetch",
    },
  });
  const payload = await parseJsonResponse(response);
  return { ok: response.ok && payload.ok !== false, payload };
}

document.addEventListener("click", (event) => {
  const sidebarToggle = event.target.closest("[data-toggle-sidebar]");
  if (sidebarToggle) {
    document.body.classList.toggle("sidebar-collapsed");
    sidebarToggle.textContent = document.body.classList.contains("sidebar-collapsed") ? "›" : "‹";
    return;
  }

  const openButton = event.target.closest("[data-open-drawer]");
  if (openButton) {
    setDrawers(openButton.dataset.openDrawer);
    return;
  }

  if (event.target.closest("[data-close-drawers]")) {
    setDrawers("");
    return;
  }

  const clientButton = event.target.closest("[data-client-id]");
  if (clientButton && !event.target.closest("form")) {
    openClientDetail(clientButton.dataset.clientId);
  }
});

document.addEventListener("change", async (event) => {
  const statusForm = event.target.closest(".inline-status-form, .detail-update-form");
  if (!statusForm) return;
  const card = statusForm.closest(".client-card");
  const fromColumn = card?.closest(".pipeline-column");
  const selectedStatus = statusForm.querySelector("select[name='status']")?.value;
  const toColumn = selectedStatus ? $(`.pipeline-column[data-status="${selectedStatus}"]`) : null;

  const result = await submitFetchForm(statusForm);
  if (!result.ok) {
    showToast("Не удалось обновить запись.");
    return;
  }

  showToast(result.payload.message || "Запись обновлена.");
  if (card && fromColumn && toColumn && fromColumn !== toColumn) {
    movePipelineCard(card, fromColumn, toColumn);
    return;
  }
  if (card) return;
  window.setTimeout(() => window.location.reload(), 450);
});

const addForm = $("#add-client-form");
if (addForm) {
  addForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const result = await submitFetchForm(addForm);
    const errors = $("#add-client-errors");
    if (!result.ok) {
      renderErrors(errors, result.payload.errors);
      return;
    }

    renderErrors(errors, {});
    showToast("Клиент сохранен.");
    addForm.reset();
    window.setTimeout(() => window.location.reload(), 500);
  });
}

const search = $("#global-search");
if (search) {
  let timer = 0;
  search.addEventListener("input", () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(refreshClientList, 180);
  });
}

["#status-filter", "#priority-filter", "#source-filter"].forEach((selector) => {
  const filter = $(selector);
  if (filter) filter.addEventListener("change", refreshClientList);
});

let draggedCard = null;

document.addEventListener("dragstart", (event) => {
  const card = event.target.closest(".client-card[draggable='true']");
  if (!card) return;
  draggedCard = card;
  card.classList.add("dragging");
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", card.dataset.clientId);
});

document.addEventListener("dragend", () => {
  if (draggedCard) draggedCard.classList.remove("dragging");
  $$(".pipeline-column").forEach((column) => column.classList.remove("drag-over"));
  draggedCard = null;
});

document.addEventListener("dragover", (event) => {
  const column = event.target.closest(".pipeline-column");
  if (!column || !draggedCard) return;
  event.preventDefault();
  column.classList.add("drag-over");
});

document.addEventListener("dragleave", (event) => {
  const column = event.target.closest(".pipeline-column");
  if (column && !column.contains(event.relatedTarget)) {
    column.classList.remove("drag-over");
  }
});

document.addEventListener("drop", async (event) => {
  const column = event.target.closest(".pipeline-column");
  if (!column || !draggedCard) return;
  event.preventDefault();

  const card = draggedCard;
  const fromColumn = card.closest(".pipeline-column");
  const clientId = card.dataset.clientId;
  const nextStatus = column.dataset.status;
  column.classList.remove("drag-over");

  try {
    if (!nextStatus || !fromColumn || !column.querySelector("[data-dropzone]")) {
      throw new Error("invalid drop target");
    }
    if (fromColumn.dataset.status === nextStatus) {
      showToast("Карточка уже на этом этапе.");
      return;
    }
    const payload = await postStatus(clientId, nextStatus);
    movePipelineCard(card, fromColumn, column);
    showToast(payload.message || "Статус обновлен.");
  } catch (error) {
    showToast("Не удалось перенести карточку.");
  }
});

const followupForm = $("#followup-form");
if (followupForm) {
  followupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const result = await submitFollowup(followupForm);
    const errors = $("#followup-errors");
    if (!result.ok) {
      renderErrors(errors, result.payload.errors);
      return;
    }

    renderErrors(errors, {});
    showToast(result.payload.message || "Дело сохранено.");
    followupForm.reset();
    window.setTimeout(() => window.location.reload(), 500);
  });
}

document.addEventListener("submit", async (event) => {
  const completeForm = event.target.closest(".followup-complete-form");
  if (!completeForm) return;

  event.preventDefault();
  const result = await submitFetchForm(completeForm);
  if (!result.ok) {
    showToast("Не удалось закрыть дело.");
    return;
  }

  showToast(result.payload.message || "Дело закрыто.");
  window.setTimeout(() => window.location.reload(), 450);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setDrawers("");
});
