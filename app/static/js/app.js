const appEl = document.getElementById("app");
const navEl = document.getElementById("bottom-nav");
const globalStatusEl = document.getElementById("global-status");

let csrfToken = "";
let currentView = "summary";
let currentRange = "1h";

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function statusBadgeHtml(level, label) {
  const iconMap = {
    normal: "/static/icons/status-ok.svg",
    warn: "/static/icons/status-warn.svg",
    crit: "/static/icons/status-crit.svg",
  };
  const cls = level === "crit" ? "status-crit" : level === "warn" ? "status-warn" : "status-normal";
  const icon = iconMap[level] || iconMap.normal;
  return `<span class="status-badge ${cls}"><img src="${icon}" alt="" width="14" height="14"> ${escapeHtml(label)}</span>`;
}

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
  if (maxVal >= 90) {
    globalStatusEl.innerHTML = statusBadgeHtml("crit", "Kritis");
  } else if (maxVal >= 75) {
    globalStatusEl.innerHTML = statusBadgeHtml("warn", "Waspada");
  } else {
    globalStatusEl.innerHTML = statusBadgeHtml("normal", "Normal");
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
      if (res.status === "2fa_required" && res.challenge_token) {
        renderVerify2FA(res.challenge_token);
        return;
      }
      csrfToken = res.csrf_token || "";
      navEl.classList.remove("hidden");
      loadView("summary");
    } catch (err) {
      document.getElementById("err").textContent = err.message;
    }
  });
}

function renderVerify2FA(challengeToken) {
  navEl.classList.add("hidden");
  appEl.innerHTML = `
    <div class="card">
      <h2>Verifikasi 2FA</h2>
      <p class="metric-label">Masukkan 6 digit kode TOTP dari aplikasi autentikator.</p>
      <div id="err" class="error-msg"></div>
      <form id="twofa-form">
        <label for="totp-code">Kode TOTP</label>
        <input id="totp-code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required autocomplete="one-time-code">
        <button type="submit" class="primary">Verifikasi</button>
      </form>
    </div>
  `;
  document.getElementById("twofa-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/auth/verify-2fa", {
        method: "POST",
        body: JSON.stringify({
          challenge_token: challengeToken,
          code: document.getElementById("totp-code").value,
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
    const [m, hist, evRes] = await Promise.all([
      api("/api/metrics/current"),
      api("/api/metrics/history?range=1h"),
      api("/api/events?limit=5"),
    ]);
    setStatusBadge(m.cpu_percent, m.ram_percent, m.disk_percent);
    const batteryCard = m.battery
      ? `<div class="card">
          <div class="metric-label">Baterai &amp; Charger</div>
          <div class="metric-value">${escapeHtml(m.battery.percent ?? "-")}%</div>
          <div class="metric-label">${escapeHtml(m.battery.status)} — AC: ${m.battery.ac_online === true ? "Terhubung" : m.battery.ac_online === false ? "Terputus" : "-"}</div>
        </div>`
      : "";
    const recentAlerts = (evRes.events || []).filter((e) => e.event_type === "alert" || e.event_type === "unclean_shutdown");
    const alertsCard = recentAlerts.length
      ? `<div class="card"><h3>Peringatan Terbaru</h3>${recentAlerts.map((a) => `<div class="metric-label">• ${escapeHtml(a.message)} (${escapeHtml(a.created_at)})</div>`).join("")}</div>`
      : `<div class="card"><div class="metric-label">Tidak ada peringatan aktif.</div></div>`;
    appEl.innerHTML = `
      <div class="grid-2">
        <div class="card"><div class="metric-label">CPU</div><div class="metric-value">${escapeHtml(m.cpu_percent)}%</div>${renderSparklineSvg(hist.points, "cpu", "#2563eb")}</div>
        <div class="card"><div class="metric-label">RAM</div><div class="metric-value">${escapeHtml(m.ram_percent)}%</div>${renderSparklineSvg(hist.points, "ram", "#16a34a")}</div>
        <div class="card"><div class="metric-label">Disk</div><div class="metric-value">${escapeHtml(m.disk_percent)}%</div></div>
        <div class="card"><div class="metric-label">Suhu</div><div class="metric-value">${escapeHtml(m.temp_celsius ?? "-")}°C</div></div>
      </div>
      ${batteryCard}
      ${alertsCard}
      <div class="card">
        <div class="metric-label">Uptime</div>
        <div>${Math.floor((m.uptime_seconds || 0) / 3600)} jam</div>
      </div>
      <button id="goto-events" type="button" class="secondary">Lihat Riwayat Peristiwa</button>
    `;
    document.getElementById("goto-events").addEventListener("click", () => loadView("events"));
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
    const disksHtml = res.disks.map((d) => `
      <div class="card">
        <strong>${escapeHtml(d.mountpoint)}</strong> (${escapeHtml(d.fstype)})
        <div class="metric-value">${escapeHtml(d.percent)}%</div>
        <div class="metric-label">${escapeHtml(d.used_gb)} GB / ${escapeHtml(d.total_gb)} GB</div>
      </div>
    `).join("") || `<div class="card">Tidak ada data disk.</div>`;

    const smartHtml = (res.smart || []).length
      ? `<h3>Kesehatan SMART</h3>` + res.smart.map((s) => `
        <div class="card">
          <strong>${escapeHtml(s.device)}</strong>
          ${statusBadgeHtml(s.health_status === "healthy" ? "normal" : "crit", s.health_status === "healthy" ? "Normal" : "Kritis")}
          <div class="metric-label">SMART: ${escapeHtml(s.smart_status ?? "-")} | Suhu: ${escapeHtml(s.temperature_celsius ?? "-")}°C</div>
        </div>
      `).join("")
      : "";

    const mountsHtml = (res.mounts || []).length
      ? `<h3>Mount Terpantau</h3>` + res.mounts.map((mt) => `
        <div class="card">
          <strong>${escapeHtml(mt.path)}</strong>
          ${statusBadgeHtml(mt.healthy ? "normal" : "crit", mt.healthy ? "Normal" : "Kritis")}
          <div class="metric-label">Terpasang: ${mt.mounted ? "Ya" : "Tidak"} | Kosong: ${escapeHtml(mt.free_gb ?? "-")} GB</div>
        </div>
      `).join("")
      : "";

    appEl.innerHTML = disksHtml + smartHtml + mountsHtml;
  } else if (view === "containers") {
    try {
      const res = await api("/api/containers");
      appEl.innerHTML = res.containers.map((c) => `
        <div class="card">
          <strong>${escapeHtml(c.name || c.id)}</strong>
          <div class="metric-label">${escapeHtml(c.image)}</div>
          <div>${escapeHtml(c.state)} — ${escapeHtml(c.status)}</div>
        </div>
      `).join("") || `<div class="card">Tidak ada container.</div>`;
    } catch (err) {
      appEl.innerHTML = `<div class="card error-msg">${escapeHtml(err.message)}</div>`;
    }
  } else if (view === "events") {
    const res = await api("/api/events");
    appEl.innerHTML = res.events.map((ev) => `
      <div class="card">
        <strong>${escapeHtml(ev.event_type)}</strong>
        <div>${escapeHtml(ev.message)}</div>
        <div class="metric-label">${escapeHtml(ev.created_at)}</div>
      </div>
    `).join("") || `<div class="card">Belum ada peristiwa.</div>`;
  } else if (view === "settings") {
    const [s, tfa] = await Promise.all([api("/api/settings"), api("/api/2fa/status")]);
    appEl.innerHTML = `
      <div class="card">
        <h3>Ambang Alert &amp; Webhook n8n</h3>
        <div id="settings-msg" class="metric-label"></div>
        <form id="settings-form">
          <label for="ram_th">RAM (%)</label>
          <input id="ram_th" type="number" value="${escapeHtml(s.ram_threshold)}">
          <label for="disk_th">Disk (%)</label>
          <input id="disk_th" type="number" value="${escapeHtml(s.disk_threshold)}">
          <label for="temp_th">Suhu (°C)</label>
          <input id="temp_th" type="number" value="${escapeHtml(s.temp_threshold)}">
          <label for="webhook_url">Webhook n8n URL (opsional)</label>
          <input id="webhook_url" type="url" placeholder="https://n8n.local/webhook/...">
          <label class="checkbox-row"><input id="webhook_enabled" type="checkbox" ${s.webhook_enabled ? "checked" : ""}><span>Aktifkan Webhook n8n</span></label>
          <button type="submit" class="primary">Simpan Pengaturan</button>
        </form>
        <button id="test-tg" type="button" class="secondary">Uji Alert Telegram</button>
        <button id="test-wh" type="button" class="secondary">Uji Webhook n8n</button>
      </div>
      <div class="card">
        <h3>Autentikasi Dua Faktor (TOTP 2FA)</h3>
        <div id="twofa-msg" class="metric-label">Status: ${tfa.enabled ? "Aktif" : "Nonaktif"}</div>
        <form id="twofa-pw-form">
          <label for="twofa_pw">Password Saat Ini</label>
          <input id="twofa_pw" type="password" required autocomplete="current-password">
          <button type="submit" class="secondary">${tfa.enabled ? "Nonaktifkan 2FA" : "Mulai Aktivasi 2FA"}</button>
        </form>
        <div id="twofa-confirm-box" class="hidden">
          <div id="twofa-secret" class="metric-label"></div>
          <form id="twofa-confirm-form">
            <label for="twofa_code">Kode 6 Digit</label>
            <input id="twofa_code" inputmode="numeric" maxlength="6" required>
            <button type="submit" class="primary">Konfirmasi 2FA</button>
          </form>
        </div>
      </div>
      <div class="card">
        <h3>Ganti Password</h3>
        <div id="pw-msg" class="metric-label"></div>
        <form id="pw-form">
          <label for="cur_pw">Password Saat Ini</label>
          <input id="cur_pw" type="password" required autocomplete="current-password">
          <label for="new_pw">Password Baru (min. 12 karakter)</label>
          <input id="new_pw" type="password" minlength="12" required autocomplete="new-password">
          <button type="submit" class="primary">Ubah Password</button>
        </form>
        <button id="logout-btn" type="button" class="secondary">Keluar</button>
      </div>
    `;
    const msgEl = document.getElementById("settings-msg");
    document.getElementById("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const body = {
          ram_threshold: Number(document.getElementById("ram_th").value),
          disk_threshold: Number(document.getElementById("disk_th").value),
          temp_threshold: Number(document.getElementById("temp_th").value),
          battery_threshold: s.battery_threshold || 20,
          alert_cooldown_seconds: s.alert_cooldown_seconds || 900,
          webhook_enabled: document.getElementById("webhook_enabled").checked,
        };
        const whUrl = document.getElementById("webhook_url").value.trim();
        if (whUrl) body.webhook_url = whUrl;
        await api("/api/settings", { method: "PUT", body: JSON.stringify(body) });
        msgEl.textContent = "Pengaturan disimpan.";
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
    document.getElementById("test-tg").addEventListener("click", async () => {
      try {
        await api("/api/alerts/test", { method: "POST" });
        msgEl.textContent = "Alert uji Telegram terkirim.";
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
    document.getElementById("test-wh").addEventListener("click", async () => {
      try {
        await api("/api/alerts/webhook/test", { method: "POST" });
        msgEl.textContent = "Webhook uji terkirim.";
      } catch (err) {
        msgEl.textContent = err.message;
      }
    });
    document.getElementById("twofa-pw-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const twofaMsg = document.getElementById("twofa-msg");
      const curPw = document.getElementById("twofa_pw").value;
      try {
        if (tfa.enabled) {
          await api("/api/2fa/disable", { method: "POST", body: JSON.stringify({ current_password: curPw }) });
          loadView("settings");
        } else {
          const res = await api("/api/2fa/enable", { method: "POST", body: JSON.stringify({ current_password: curPw }) });
          document.getElementById("twofa-secret").textContent = `Secret: ${res.secret}`;
          document.getElementById("twofa-confirm-box").classList.remove("hidden");
        }
      } catch (err) {
        twofaMsg.textContent = err.message;
      }
    });
    document.getElementById("twofa-confirm-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/2fa/confirm", {
          method: "POST",
          body: JSON.stringify({
            current_password: document.getElementById("twofa_pw").value,
            code: document.getElementById("twofa_code").value,
          }),
        });
        loadView("settings");
      } catch (err) {
        document.getElementById("twofa-msg").textContent = err.message;
      }
    });
    document.getElementById("pw-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const pwMsg = document.getElementById("pw-msg");
      try {
        await api("/api/settings/password", {
          method: "POST",
          body: JSON.stringify({
            current_password: document.getElementById("cur_pw").value,
            new_password: document.getElementById("new_pw").value,
          }),
        });
        pwMsg.textContent = "Password berhasil diubah.";
      } catch (err) {
        pwMsg.textContent = err.message;
      }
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
    const csrfRes = await api("/api/auth/csrf");
    csrfToken = csrfRes.csrf_token || "";
    await loadView("summary");
    navEl.classList.remove("hidden");
  } catch {
    renderLogin();
  }
}

init();
