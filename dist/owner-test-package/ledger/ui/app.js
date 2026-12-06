// Core app shell with lazy-loaded route modules (F11)

const ROUTE_TITLES = {
  ledger: "Quick Ledger",
  home: "Home Overview",
  customers: "Customers",
  services: "Service Rates",
  history: "Transaction History",
  reports: "Reports & PDF Statements",
  backup: "Backup & Restore",
  settings: "Settings & Security",
};

export function localToday() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function shiftDate(dateStr, deltaDays) {
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(y, m - 1, d + deltaDays);
  const yy = dt.getFullYear();
  const mm = String(dt.getMonth() + 1).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd}`;
}

const state = {
  route: "ledger",
  selectedCustomerId: null,
  businessDate: localToday(),
  draftsByCustomer: {},
  idemByCustomer: {},
  homeData: null,
};

export function formatPaise(paise) {
  const n = Number(paise || 0);
  const sign = n < 0 ? "-" : "";
  const abs = Math.abs(Math.round(n));
  const rs = Math.floor(abs / 100);
  const rem = abs % 100;
  return rem === 0 ? `${sign}Rs ${rs}` : `${sign}Rs ${rs}.${String(rem).padStart(2, "0")}`;
}

export function rupeesToPaise(val) {
  const num = Number(String(val).trim());
  if (!Number.isFinite(num)) throw new Error("Invalid rupee amount");
  return Math.round(num * 100);
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function showToast(msg, kind = "info") {
  const host = document.getElementById("toast-host");
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  host.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

export async function api(path, options = {}) {
  const opts = {
    headers: { "Content-Type": "application/json" },
    ...options,
  };
  const res = await fetch(path, opts);
  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    if (!res.ok) throw new Error(`Request failed (${res.status})`);
    return res;
  }
  const data = await res.json();
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function openModal(title, htmlOrNode, options = {}) {
  document.getElementById("modal-title").textContent = title;
  const card = document.getElementById("modal-card");
  card.classList.toggle("modal-wide", Boolean(options.wide));
  const body = document.getElementById("modal-body");
  body.innerHTML = "";
  if (typeof htmlOrNode === "string") {
    body.innerHTML = htmlOrNode;
  } else {
    body.appendChild(htmlOrNode);
  }
  document.getElementById("modal-backdrop").style.display = "grid";
  document.body.classList.add("modal-open");
  return body;
}

export function closeModal() {
  document.getElementById("modal-backdrop").style.display = "none";
  document.getElementById("modal-card").classList.remove("modal-wide");
  document.body.classList.remove("modal-open");
}

export function newIdempotencyKey(prefix = "tx") {
  if (crypto?.randomUUID) return `${prefix}-${crypto.randomUUID()}`;
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export async function refreshHomeHeader(dateStr = null) {
  try {
    const targetDate = dateStr || state.businessDate || localToday();
    const data = await api(`/api/home?date=${encodeURIComponent(targetDate)}`);
    state.homeData = data;
    document.getElementById("shop-subtitle").textContent = data.shop_name || "Set Business Name in Settings";
    const dateLabel = targetDate === data.today_date ? "Today" : targetDate;
    document.getElementById("today-work-pill").textContent = `${dateLabel} Work: ${formatPaise(data.daily.work_paise)}`;
    document.getElementById("today-rec-pill").textContent = `Received: ${formatPaise(data.daily.total_receipts_paise)}`;
    document.getElementById("autosave-meta").textContent = data.last_autosave_at
      ? `Last saved: ${data.last_autosave_at.replace("T", " ")}`
      : "Auto-save ready";

    const rem = data.reminder;
    const banner = document.getElementById("reminder-banner");
    const pill = document.getElementById("reminder-pill");
    const outCount = Number(rem.outstanding_count || 0);
    pill.textContent = `Due List (${outCount})`;
    pill.style.display = outCount > 0 ? "inline-flex" : "none";
    if (rem.due_now) {
      banner.style.display = "flex";
      document.getElementById("reminder-banner-desc").textContent =
        `${outCount} customer(s) have ${formatPaise(rem.total_outstanding_paise)} pending.`;
    } else {
      banner.style.display = "none";
    }
  } catch (e) {
    console.error(e);
  }
}

const MODULE_MAP = {
  ledger: "./modules/ledger-workspace.js",
  home: "./modules/home.js",
  customers: "./modules/customers.js",
  services: "./modules/services.js",
  history: "./modules/history.js",
  reports: "./modules/reports.js",
  backup: "./modules/backup.js",
  settings: "./modules/settings.js",
};

export async function navigate(route, extra = {}) {
  if (!MODULE_MAP[route]) route = "ledger";
  state.route = route;
  if (extra.customerId) state.selectedCustomerId = extra.customerId;

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.route === route);
  });
  document.getElementById("page-title").textContent = ROUTE_TITLES[route] || "Smart Customer Ledger";

  const host = document.getElementById("route-host");
  host.innerHTML = '<div class="loading-box">Loading...</div>';

  try {
    const mod = await import(MODULE_MAP[route]);
    await mod.render(host, state, {
      api,
      formatPaise,
      rupeesToPaise,
      escapeHtml,
      showToast,
      openModal,
      closeModal,
      newIdempotencyKey,
      refreshHomeHeader,
      localToday,
      shiftDate,
      navigate,
    });
  } catch (err) {
    host.innerHTML = `<div class="panel"><strong>Error loading view:</strong> ${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById("nav-list").addEventListener("click", (e) => {
  const btn = e.target.closest(".nav-item");
  if (btn) navigate(btn.dataset.route);
});

document.getElementById("modal-close").addEventListener("click", closeModal);
document.getElementById("modal-backdrop").addEventListener("click", (e) => {
  if (e.target.id === "modal-backdrop") closeModal();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.getElementById("modal-backdrop").style.display !== "none") {
    closeModal();
  }
});

document.getElementById("btn-rem-view").addEventListener("click", () => navigate("home"));
document.getElementById("reminder-pill").addEventListener("click", () => navigate("home"));
document.getElementById("btn-rem-snooze").addEventListener("click", async () => {
  await api("/api/reminders/snooze", { method: "POST", body: JSON.stringify({ minutes: 30 }) });
  showToast("Reminder snoozed for 30 minutes");
  refreshHomeHeader();
});
document.getElementById("btn-rem-dismiss").addEventListener("click", async () => {
  await api("/api/reminders/dismiss", { method: "POST", body: JSON.stringify({}) });
  showToast("Reminder dismissed for today");
  refreshHomeHeader();
});

refreshHomeHeader();
navigate("ledger");
