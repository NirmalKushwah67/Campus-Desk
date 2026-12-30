function getToken() {
  return localStorage.getItem("campusdesk_token");
}

function setToken(token) {
  localStorage.setItem("campusdesk_token", token);
}

function clearToken() {
  localStorage.removeItem("campusdesk_token");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function createEl(tag, options = {}) {
  const node = document.createElement(tag);
  if (options.className) node.className = options.className;
  if (options.text !== undefined) node.textContent = options.text;
  return node;
}

function formatErrorDetail(detail, fallback) {
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        const field = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : null;
        const msg = item?.msg || "Invalid value";
        return field ? `${field}: ${msg}` : msg;
      })
      .join("; ");
  }
  return fallback;
}

function showToast(text, isError = false) {
  let root = document.getElementById("toast-root");
  if (!root) {
    root = createEl("div", { className: "toast-root" });
    root.id = "toast-root";
    document.body.appendChild(root);
  }
  const toast = createEl("div", {
    className: `toast ${isError ? "error" : "success"}`,
    text,
  });
  root.appendChild(toast);
  setTimeout(() => toast.remove(), 3500);
}

function initShell() {
  const path = window.location.pathname;
  document.querySelectorAll(".nav-links a").forEach((link) => {
    const href = link.getAttribute("href");
    if (href === path) {
      link.classList.add("active");
    }
  });

  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const toggleBtn = document.getElementById("menu-toggle");
  if (toggleBtn && sidebar && backdrop) {
    const closeMenu = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    };
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", closeMenu);
  }
}

document.addEventListener("DOMContentLoaded", initShell);

async function apiFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(url, { cache: "no-store", ...options, headers });

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(formatErrorDetail(data.detail, `Request failed (${response.status})`));
    err.status = response.status;
    throw err;
  }
  return data;
}
