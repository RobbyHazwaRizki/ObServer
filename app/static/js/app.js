const appEl = document.getElementById("app");
const navEl = document.getElementById("bottom-nav");
const globalStatusEl = document.getElementById("global-status");

let csrfToken = "";
let currentView = "summary";
let currentRange = "1h";

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (csrfToken && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = csrfToken;
  }
  const resp = await fetch(path, { ...options, headers, credentials: "same-origin" });
  if (resp.status === 401 && !path.startsWith("/api/auth/")) {
    renderLogin();
    throw new Error("Unauthorized");
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || "Request failed");
  }
  return data;
}

function setStatusBadge(cpu, ram, disk) {
  const maxVal = Math.max(cpu || 0, ram || 0, disk || 0);
  globalStatusEl.className = "status-badge";
  if (maxVal >= 90) {
    globalStatusEl.classList.add("status-crit");
    globalStatusEl.textContent = "Kritis";
  } else if (maxVal >= 75) {
    globalStatusEl.classList.add("status-warn");
    globalStatusEl.textContent = "Waspada";
  } else {
    globalStatusEl.classList.add("status-normal");
    globalStatusEl.textContent = "Normal";
  }
}

function renderSetup() {
  navEl.classList.add("hidden");
  appEl.innerHTML = `
    <div class="card">
      <h2>Setup Admin Pertama</h2>
      <p class="metric-label">Buat akun admin untuk mengamankan ObServer.</p>
      <div id="err" class="error-msg"></div>
      <form id="setup-form">
        <label for="username">Username</label>
        <input id="username" required minlength="3" autocomplete="username">
        <label for="password">Password (minimal 12 karakter)</label>
        <input id="password" type="password" required minlength="12" autocomplete="new-password">
        <button type="submit" class="primary">Simpan Admin</button>
      </form>
    </div>
  `;
  document.getElementById("setup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/setup", {
        method: "POST",
        body: JSON.stringify({
          username: document.getElementById("username").value,
          password: document.getElementById("password").value,
        }),
      });
      renderLogin();
    } catch (err) {
      document.getElementById("err").textContent = err.message;
    }
  });
}

function renderLogin() {
  navEl.classList.add("hidden");
  appEl.innerHTML = `
    <div class="card">
      <h2>Masuk ObServer</h2>
      <div id="err" class="error-msg"></div>
      <form id="login-form">
        <label for="username">Username</label>
        <input id="username" required autocomplete="username">
        <label for="password">Password</label>
        <input id="password" type="password" required autocomplete="current-password">
        <button type="submit" class="primary">Masuk</button>
      </form>
    </div>
  `;
  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          username: document.getElementById("username").value,
          password: document.getElementById("password").value,
        }),
      });
      csrfToken = res.csrf_token || "";
      navEl.classList.remove("hidden");
      loadView("summary");
    } catch (err) {
      document.getElementById("err").textContent = err.message;
    }
  });
}

function renderSparklineSvg(points, key, stroke) {
  if (!points.length) return "<p class='metric-label'>Belum ada data riwayat.</p>";
  const w = 320;
  const h = 90;
  const coords = points.map((p, i) => {
    const x = points.length === 1 ? w / 2 : (i / (points.length - 1)) * w;
    const y = h - (Math.min(100, Math.max(0, p[key] || 0)) / 100) * (h - 10) - 5;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Grafik ${key}">
    <polyline fill="none" stroke="${stroke}" stroke-width="2" points="${coords.join(" ")}" />
  </svg>`;
}

async function loadView(view) {
  currentView = view;
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });

  if (view === "summary") {
    const m = await api("/api/metrics/current");
    setStatusBadge(m.cpu_percent, m.ram_percent, m.disk_percent);
    appEl.innerHTML = `
      <div class="grid-2">
        <div class="card"><div class="metric-label">CPU</div><div class="metric-value">${m.cpu_percent}%</div></div>
        <div class="card"><div class="metric-label">RAM</div><div class="metric-value">${m.ram_percent}%</div></div>
        <div class="card"><div class="metric-label">Disk</div><div class="metric-value">${m.disk_percent}%</div></div>
        <div class="card"><div class="metric-label">Suhu</div><div class="metric-value">${m.temp_celsius ?? "-"}°C</div></div>
      </div>
      <div class="card">
        <div class="metric-label">Uptime</div>
        <div>${Math.floor((m.uptime_seconds || 0) / 3600)} jam</div>
      </div>
    `;
  } else if (view === "metrics") {
    const hist = await api(`/api/metrics/history?range=${currentRange}`);
    appEl.innerHTML = `
      <div class="range-bar">
        ${["1h", "24h", "7d"].map((r) => `<button type="button" class="range-btn ${r === currentRange ? "active" : ""}" data-range="${r}">${r}</button>`).join("")}
      </div>
      <div class="card"><div class="metric-label">CPU (%)</div>${renderSparklineSvg(hist.points, "cpu", "#2563eb")}</div>
      <div class="card"><div class="metric-label">RAM (%)</div>${renderSparklineSvg(hist.points, "ram", "#16a34a")}</div>
      <div class="card"><div class="metric-label">Disk (%)</div>${renderSparklineSvg(hist.points, "disk", "#d97706")}</div>
    `;
    document.querySelectorAll(".range-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        currentRange = btn.dataset.range;
        loadView("metrics");
      });
    });
  } else if (view === "disks") {
    const res = await api("/api/disks");
    appEl.innerHTML = res.disks.map((d) => `
      <div class="card">
        <strong>${d.mountpoint}</strong> (${d.fstype})
        <div class="metric-value">${d.percent}%</div>
        <div class="metric-label">${d.used_gb} GB / ${d.total_gb} GB</div>
      </div>
    `).join("") || `<div class="card">Tidak ada data disk.</div>`;
  } else if (view === "containers") {
    try {
      const res = await api("/api/containers");
      appEl.innerHTML = res.containers.map((c) => `
        <div class="card">
          <strong>${c.name || c.id}</strong>
          <div class="metric-label">${c.image}</div>
          <div>${c.state} — ${c.status}</div>
        </div>
      `).join("") || `<div class="card">Tidak ada container.</div>`;
    } catch (err) {
      appEl.innerHTML = `<div class="card error-msg">${err.message}</div>`;
    }
  } else if (view === "events") {
    const res = await api("/api/events");
    appEl.innerHTML = res.events.map((ev) => `
      <div class="card">
        <strong>${ev.event_type}</strong>
        <div>${ev.message}</div>
        <div class="metric-label">${ev.created_at}</div>
      </div>
    `).join("") || `<div class="card">Belum ada peristiwa.</div>`;
  } else if (view === "settings") {
    const s = await api("/api/settings");
    appEl.innerHTML = `
      <div class="card">
        <h3>Ambang Alert</h3>
        <form id="settings-form">
          <label for="ram_th">RAM (%)</label>
          <input id="ram_th" type="number" value="${s.ram_threshold}">
          <label for="disk_th">Disk (%)</label>
          <input id="disk_th" type="number" value="${s.disk_threshold}">
          <label for="temp_th">Suhu (°C)</label>
          <input id="temp_th" type="number" value="${s.temp_threshold}">
          <button type="submit" class="primary">Simpan Pengaturan</button>
        </form>
        <button id="test-tg" type="button" class="secondary">Uji Alert Telegram</button>
        <button id="logout-btn" type="button" class="secondary">Keluar</button>
      </div>
    `;
    document.getElementById("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          ram_threshold: Number(document.getElementById("ram_th").value),
          disk_threshold: Number(document.getElementById("disk_th").value),
          temp_threshold: Number(document.getElementById("temp_th").value),
          alert_cooldown_seconds: s.alert_cooldown_seconds || 900,
        }),
      });
    });
    document.getElementById("test-tg").addEventListener("click", async () => {
      await api("/api/alerts/test", { method: "POST" }).catch(() => {});
    });
    document.getElementById("logout-btn").addEventListener("click", async () => {
      await api("/api/auth/logout", { method: "POST" });
      csrfToken = "";
      renderLogin();
    });
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => loadView(btn.dataset.view));
});

async function init() {
  const status = await api("/api/setup/status");
  if (status.needs_setup) {
    renderSetup();
    return;
  }
  try {
    await loadView("summary");
    navEl.classList.remove("hidden");
  } catch {
    renderLogin();
  }
}

init();
