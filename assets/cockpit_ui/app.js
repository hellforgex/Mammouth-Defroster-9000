const uiState = {
  data: null,
  activeView: "overview",
  subTabs: {
    workspace: "kanban",
    tools: "explorer",
    settings: "security",
  },
  mode: "full",
  previousWebTab: null,
  logFilter: "ALL",
  consoleOpen: false,
  toolQuery: "",
  memQuery: "",
  kbQuery: "",
  kbFilter: "ALL",
  draftFields: {},
  revealedToken: null,
  draftExtraHosts: [],
  paletteOpen: false,
  paletteIdx: 0,
};

const SVG_ICONS = {
  search: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
  copy: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>`,
  check: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
  key: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/></svg>`,
  refresh: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></svg>`,
  book: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`,
  shield: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
  cpu: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/></svg>`,
  layers: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
  wrench: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>`,
  sun: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>`,
  moon: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`,
  gemini: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2C12.7 7.4 16.6 11.3 22 12C16.6 12.7 12.7 16.6 12 22C11.3 16.6 7.4 12.7 2 12C7.4 11.3 11.3 7.4 12 2Z" fill="currentColor"/></svg>`,
  chatgpt: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M12 3a4.5 4.5 0 0 1 4.2 6"/><path d="M19.8 7.5a4.5 4.5 0 0 1-2.6 6.8"/><path d="M19.8 16.5a4.5 4.5 0 0 1-7.2 1"/><path d="M12 21a4.5 4.5 0 0 1-4.2-6"/><path d="M4.2 16.5a4.5 4.5 0 0 1 2.6-6.8"/><path d="M4.2 7.5a4.5 4.5 0 0 1 7.2-1"/></svg>`,
  claude: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3v18"/><path d="M4.2 7.5 19.8 16.5"/><path d="M19.8 7.5 4.2 16.5"/><path d="M7.5 4.2 16.5 19.8"/><path d="M16.5 4.2 7.5 19.8"/></svg>`,
  qwen: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 20.5 7 20.5 17 12 22 3.5 17 3.5 7 12 2"/><circle cx="12" cy="12" r="3.5"/><path d="m14.5 14.5 4 4"/></svg>`,
  mammouth: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6 11c0-3.8 2.6-6.5 6-6.5s6 2.7 6 6.5"/><path d="M6 11c-2 0-3 2-3 4.5S5 20 8 19c-1.8-.4-2.5-2-2-4"/><path d="M18 11c2 0 3 2 3 4.5S19 20 16 19c1.8-.4 2.5-2 2-4"/><path d="M10.5 12.5v4.5c0 1.4.8 2.5 2 2.5"/></svg>`,
  mistral: `<svg class="svg-ico" viewBox="0 0 24 24" fill="currentColor"><rect x="3" y="4" width="4" height="4" rx="1"/><rect x="17" y="4" width="4" height="4" rx="1"/><rect x="3" y="10" width="9" height="4" rx="1"/><rect x="12" y="10" width="9" height="4" rx="1"/><rect x="3" y="16" width="4" height="4" rx="1"/><rect x="10" y="16" width="4" height="4" rx="1"/><rect x="17" y="16" width="4" height="4" rx="1"/></svg>`,
  grok: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8"/><path d="m7 17 10-10"/></svg>`,
  globe: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M12 3a14 14 0 0 0 0 18"/><path d="M12 3a14 14 0 0 1 0 18"/></svg>`,
  compass: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polygon points="16.2 7.8 14.1 14.1 7.8 16.2 9.9 9.9 16.2 7.8"/></svg>`,
  code: `<svg class="svg-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`,
};

let rpcSeq = 0;
const pendingCalls = new Map();

function rpc(action, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++rpcSeq;
    pendingCalls.set(id, { resolve, reject });
    const msg = { id, action, params };
    if (window.chrome && window.chrome.webview && typeof window.chrome.webview.postMessage === "function") {
      window.chrome.webview.postMessage(msg);
    } else {
      pendingCalls.delete(id);
      reject(new Error("WebView2 bridge is unavailable."));
    }
  });
}

window.__defrostrReceive = (ev) => {
  if (!ev || typeof ev !== "object") return;
  if (ev.type === "response") {
    const cb = pendingCalls.get(ev.id);
    if (cb) {
      pendingCalls.delete(ev.id);
      if (ev.ok) cb.resolve(ev.data || {});
      else cb.reject(new Error(ev.error || "Action failed"));
    }
    return;
  }
  if (ev.type === "state" && ev.state) {
    applyServerState(ev.state);
    return;
  }
  if (ev.type === "log" && ev.line && uiState.data) {
    uiState.data.logs.push(ev.line);
    if (uiState.data.logs.length > 400) uiState.data.logs.shift();
    renderConsole();
    refreshOverviewRecentLogs();
    return;
  }
  if (ev.type === "mode") {
    applyModeEvent(ev);
    return;
  }
  if (ev.type === "open_view") {
    uiState.previousWebTab = null;
    uiState.activeView = ev.view || "overview";
    if (ev.subtab && uiState.subTabs && uiState.activeView in uiState.subTabs) {
      uiState.subTabs[uiState.activeView] = ev.subtab;
    }
    uiState.mode = "full";
    document.documentElement.setAttribute("data-mode", "full");
    renderNavHighlights();
    renderCurrentView();
    return;
  }
  if (ev.type === "command_palette") {
    openPalette(ev.previousWebTab || null);
  }
};

function esc(val) {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function toast(msg, kind = "info") {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = `toast toast-${kind}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function formatUptime(sec) {
  if (!sec || sec < 0) return "0s";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

function formatLogLineHtml(line) {
  const raw = String(line || "");
  const up = raw.toUpperCase();
  let cls = "log-line";
  if (up.includes("ERROR") || up.includes("FAIL") || up.includes("REJECT")) cls += " log-err";
  else if (up.includes("WARN") || up.includes("OAUTH") || up.includes("SECURITY")) cls += " log-warn";
  else if (up.includes("NETWORK") || up.includes("TUNNEL") || up.includes("LIVE!")) cls += " log-net";
  else if (up.includes("MCP") || up.includes("TOOL") || up.includes("QWEN") || up.includes("CLAUDE")) cls += " log-mcp";

  const tsMatch = raw.match(/^(\[\d{2}:\d{2}:\d{2}\])\s*(.*)$/);
  if (tsMatch) {
    return `<div class="${cls}"><span class="log-ts">${esc(tsMatch[1])}</span> ${esc(tsMatch[2])}</div>`;
  }
  return `<div class="${cls}">${esc(raw)}</div>`;
}

function refreshOverviewRecentLogs() {
  const feed = document.getElementById("overview-recent-logs");
  if (!feed || !uiState.data) return;
  const recent = (uiState.data.logs || []).slice(-6);
  feed.innerHTML = recent.length
    ? recent.map(formatLogLineHtml).join("")
    : `<div class="log-line log-ts">Waiting for server events...</div>`;
}

function applyTheme(mode) {
  const resolved = String(mode || "Dark").toLowerCase() === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", resolved);
  const btn = document.getElementById("btn-topbar-theme");
  if (btn) {
    btn.innerHTML = resolved === "light" ? SVG_ICONS.moon : SVG_ICONS.sun;
  }
}

function applyModeEvent(ev) {
  uiState.mode = ev.mode || "full";
  document.documentElement.setAttribute("data-mode", uiState.mode === "rail" ? "rail" : "full");
  const rail = document.getElementById("rail");
  rail.classList.toggle("collapsed", Boolean(ev.rail_collapsed));
  if (uiState.data && uiState.data.ui) {
    uiState.data.ui.active_tab = ev.active_tab || uiState.data.ui.active_tab;
    uiState.data.ui.rail_collapsed = Boolean(ev.rail_collapsed);
  }
  renderNavHighlights();
}

function applyServerState(state) {
  const activeEl = document.activeElement;
  const preserveFocusId = activeEl && activeEl.closest("#view-container") && activeEl.id ? activeEl.id : null;
  const selStart = activeEl && typeof activeEl.selectionStart === "number" ? activeEl.selectionStart : null;

  snapshotDraftInputs();
  uiState.data = state;
  uiState.draftExtraHosts = [...(state.auth?.extra_oauth_redirect_hosts || [])];
  applyTheme(state.security?.appearance_mode);
  renderHeaderAndRail();
  renderCurrentView();
  restoreDraftInputs();
  renderConsole();

  if (preserveFocusId) {
    const restored = document.getElementById(preserveFocusId);
    if (restored) {
      restored.focus();
      if (selStart !== null && typeof restored.setSelectionRange === "function") {
        try { restored.setSelectionRange(selStart, selStart); } catch (_) {}
      }
    }
  }
}

const DRAFT_INPUT_IDS = [
  "kb-title",
  "kb-desc",
  "kb-prio",
  "kb-target",
  "kb-search",
  "mem-key",
  "mem-cat",
  "mem-val",
  "mem-search",
  "sch-name",
  "sch-prompt",
  "sch-int",
  "sch-target",
  "ssh-alias",
  "ssh-host",
  "ssh-user",
  "ssh-port",
  "ssh-pass",
  "sec-oauth-host-input",
];

function snapshotDraftInputs() {
  for (const id of DRAFT_INPUT_IDS) {
    const el = document.getElementById(id);
    if (el) uiState.draftFields[id] = el.value;
  }
}

function restoreDraftInputs() {
  for (const id of DRAFT_INPUT_IDS) {
    if (!(id in uiState.draftFields)) continue;
    const el = document.getElementById(id);
    if (el && typeof uiState.draftFields[id] === "string") {
      el.value = uiState.draftFields[id];
    }
  }
}

function clearDraftInputs(ids) {
  for (const id of ids) {
    delete uiState.draftFields[id];
    const el = document.getElementById(id);
    if (el && el.tagName !== "SELECT") el.value = "";
  }
}

function resolveBuiltinIcon(label) {
  const low = String(label || "").toLowerCase();
  if (low.includes("qwen")) return { icon: SVG_ICONS.qwen, tint: "#818cf8" };
  if (low.includes("mistral")) return { icon: SVG_ICONS.mistral, tint: "#f59e0b" };
  if (low.includes("grok")) return { icon: SVG_ICONS.grok, tint: "#cbd5e1" };
  return { icon: SVG_ICONS.globe, tint: "#38bdf8" };
}

function aiNavItems(state) {
  const items = [];
  const tabs = state.ui?.provider_tabs || {};
  const specs = [
    { key: "🤖 ChatGPT Web", label: "ChatGPT", icon: SVG_ICONS.chatgpt, color: "#10b981", enabled: tabs.chatgpt },
    { key: "🟠 Claude Web", label: "Claude", icon: SVG_ICONS.claude, color: "#ea8c6b", enabled: tabs.claude },
    { key: "✨ Gemini Web", label: "Gemini", icon: SVG_ICONS.gemini, color: "#60a5fa", enabled: tabs.gemini },
    { key: "💬 Mammouth AI Web", label: "Mammouth AI", icon: SVG_ICONS.mammouth, color: "#fb923c", enabled: tabs.mammouth },
  ];
  for (const sp of specs) {
    if (sp.enabled) items.push({ key: sp.key, label: sp.label, icon: sp.icon, color: sp.color, badge: "" });
  }
  const hidden = new Set(state.ui?.hidden_shortcuts || []);
  for (const app of state.ui?.builtin_web_apps || []) {
    if (!hidden.has(app.label)) {
      const ico = resolveBuiltinIcon(app.label);
      items.push({ key: app.label, label: app.label, icon: ico.icon, color: ico.tint, badge: "Web" });
    }
  }
  const hub = state.agent_hub || {};
  for (const ag of hub.agents || []) {
    if (ag.enabled) {
      items.push({
        key: `agent_hub:${ag.id}`,
        label: ag.name,
        icon: ag.type === "web_app" ? SVG_ICONS.globe : SVG_ICONS.compass,
        color: ag.type === "web_app" ? "#38bdf8" : "#f97316",
        badge: ag.type === "web_app" ? "App" : "Hub",
      });
    }
  }
  return items;
}

function renderHeaderAndRail() {
  const st = uiState.data;
  if (!st) return;

  document.getElementById("version-badge").textContent = st.version || "v0.9.7";
  const running = Boolean(st.server?.running);
  const tunnelLive = Boolean(st.server?.tunnel_live);

  const railDot = document.getElementById("rail-status-dot");
  railDot.className = `dot ${running ? (tunnelLive ? "dot-green" : "dot-amber") : "dot-red"}`;
  document.getElementById("rail-status-text").textContent = running
    ? tunnelLive ? `Live · ${formatUptime(st.server.uptime_sec)}` : `Local · :${st.server.port}`
    : "Stopped";

  const railBtn = document.getElementById("btn-rail-server");
  railBtn.classList.toggle("running", running);
  document.getElementById("rail-server-label").textContent = running ? "Stop Server" : "Start Server";

  const topBtn = document.getElementById("btn-topbar-server");
  topBtn.classList.toggle("running", running);
  topBtn.textContent = running ? "Stop Server" : "Start Server";

  document.getElementById("topbar-tunnel-dot").className = `dot ${tunnelLive ? "dot-green" : running ? "dot-amber" : "dot-red"}`;
  document.getElementById("topbar-endpoint-url").textContent = st.server?.active_url || "";
  const logLen = String((st.logs || []).length);
  document.getElementById("log-count-pill").textContent = logLen;
  const drawerCount = document.getElementById("console-drawer-count");
  if (drawerCount) drawerCount.textContent = logLen;

  const profSel = document.getElementById("topbar-profile-select");
  const curProf = st.tools?.profile_id || "mammouth_safe";
  profSel.innerHTML = (st.tools?.profiles || [])
    .map((p) => `<option value="${esc(p.id)}" ${p.id === curProf ? "selected" : ""}>${esc(p.name)} (~${p.token_estimate}t)</option>`)
    .join("");

  const wsBadge = document.getElementById("nav-workspace-badge");
  if (wsBadge) {
    const tasks = st.kanban || [];
    const openCount = st.telemetry?.open_tasks_count ?? tasks.filter((t) => t.status !== "done").length;
    const activeCount = st.telemetry?.in_progress_count ?? tasks.filter((t) => t.status === "in_progress").length;
    wsBadge.textContent = String(openCount);
    wsBadge.classList.toggle("hidden", openCount <= 0);
    wsBadge.classList.toggle("nav-badge-active", activeCount > 0);
  }

  const aiNav = document.getElementById("ai-nav");
  aiNav.innerHTML = aiNavItems(st)
    .map(
      (item) => `
      <button class="nav-item" data-ai-tab="${esc(item.key)}" title="${esc(item.label)}">
        <span class="nav-ico" style="color:${esc(item.color)};">${item.icon}</span>
        <span class="rail-label nav-label-truncate">${esc(item.label)}</span>
        ${item.badge ? `<span class="nav-badge ${item.badge === "Hub" ? "nav-badge-hub" : ""} rail-label">${esc(item.badge)}</span>` : ""}
      </button>`
    )
    .join("");
  renderNavHighlights();
}

function renderNavHighlights() {
  const activeTab = uiState.data?.ui?.active_tab || uiState.activeView;
  const isWeb = uiState.mode === "rail";
  document.querySelectorAll("#cockpit-nav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", !isWeb && btn.dataset.nav === uiState.activeView);
  });
  document.querySelectorAll("#ai-nav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", isWeb && btn.dataset.aiTab === activeTab);
  });
}

function renderConsole() {
  const st = uiState.data;
  if (!st) return;
  const drawer = document.getElementById("console-drawer");
  drawer.classList.toggle("collapsed", !uiState.consoleOpen);
  const logs = st.logs || [];
  const logLen = String(logs.length);
  document.getElementById("log-count-pill").textContent = logLen;
  const drawerCount = document.getElementById("console-drawer-count");
  if (drawerCount) drawerCount.textContent = logLen;

  const filter = uiState.logFilter;
  const filtered = logs.filter((line) => {
    const up = line.toUpperCase();
    if (filter === "ERROR") return up.includes("ERROR") || up.includes("FAIL") || up.includes("WARNING");
    if (filter === "AUTH") return up.includes("OAUTH") || up.includes("AUTH") || up.includes("TOKEN") || up.includes("SECURITY");
    if (filter === "MCP") return up.includes("MCP") || up.includes("TOOL") || up.includes("QWEN") || up.includes("GEMINI") || up.includes("CLAUDE");
    return true;
  });
  const pre = document.getElementById("console-output");
  pre.innerHTML = filtered.slice(-200).map(formatLogLineHtml).join("");
  pre.scrollTop = pre.scrollHeight;
}

const VIEW_HEADERS = {
  overview: ["Overview & Clients", "MCP Bridge & 1-Click Client Setup"],
  workspace: ["Workspace", "Kanban, Scheduler, Memory Vault & Prompts"],
  tools: ["Tools & CLI", "MCP Tool Explorer, CLI Agents & SSH Fleet"],
  settings: ["Security & Settings", "OAuth Hosts, Credentials, Tunnels & Agent Hub"],
};

function renderCurrentView() {
  const st = uiState.data;
  if (!st) return;
  const [title, subtitle] = VIEW_HEADERS[uiState.activeView] || VIEW_HEADERS.overview;
  document.getElementById("view-title").textContent = title;
  document.getElementById("view-subtitle").textContent = subtitle;

  const container = document.getElementById("view-container");
  const prevScroll = container.scrollTop;
  if (uiState.activeView === "overview") container.innerHTML = renderOverviewView(st);
  else if (uiState.activeView === "workspace") container.innerHTML = renderWorkspaceView(st);
  else if (uiState.activeView === "tools") container.innerHTML = renderToolsView(st);
  else container.innerHTML = renderSettingsView(st);
  container.scrollTop = prevScroll;
}

/* ---------------- Overview & Clients ---------------- */
function renderOverviewView(st) {
  const srv = st.server;
  const sec = st.security || {};
  const tools = st.tools || {};
  const tel = st.telemetry || {};
  const qwen = st.clients?.qwen || {};
  const qDesk = qwen.desktop || {};
  const qCli = qwen.cli || {};
  const claudeCli = st.clients?.claude_code || {};
  const recentLogs = (st.logs || []).slice(-6);

  const toolsTotal = tel.tools_total ?? (tools.items || []).length;
  const toolsActive = tel.tools_active ?? (tools.items || []).filter((i) => i.selected).length;
  const modsTotal = tel.modules_total ?? Object.keys(tools.modules || {}).length;
  const modsEnabled = tel.modules_enabled ?? Object.values(tools.modules || {}).filter((m) => m?.enabled).length;
  const cpuPct = Number(tel.cpu_percent ?? 0).toFixed(1);
  const ramPct = Number(tel.ram_percent ?? 0).toFixed(1);
  const tokRatio = Math.min(100, Math.round(((tools.token_estimate || 0) / 8000) * 100));

  return `
    <div class="hero-card">
      <div class="hero-left">
        <div class="hero-badges">
          <span class="pill ${srv.running ? "pill-green" : "pill-red"}">
            <span class="dot ${srv.running ? "dot-green" : "dot-red"}"></span>
            ${srv.running ? `Online · ${formatUptime(srv.uptime_sec)}` : "Server Offline"}
          </span>
          <span class="pill ${srv.tunnel_live ? "pill-green" : "pill-amber"}">
            ${esc(srv.tunnel_mode)}${srv.tunnel_live ? " Active" : " · Local Only"}
          </span>
          <span class="pill pill-accent">${esc(tools.listing_mode)} · ~${tools.token_estimate} tokens</span>
        </div>
        <button class="hero-url-bar" type="button" data-action="copy-connector" data-client="url" title="Click to copy connector URL">
          <span class="hero-url-text">${esc(srv.connector_url)}</span>
          ${SVG_ICONS.copy}
        </button>
      </div>
      <div class="hero-actions">
        <button class="primary-btn" data-action="copy-connector" data-client="url">${SVG_ICONS.copy}<span>Copy MCP URL</span></button>
        <button class="ghost-btn" data-action="copy-connector" data-client="token">${SVG_ICONS.key}<span>Bearer Token</span></button>
        <button class="ghost-btn" data-action="refresh-url">${SVG_ICONS.refresh}<span>Refresh</span></button>
        <button class="ghost-btn" data-action="open-quickstart">${SVG_ICONS.book}<span>Quickstart</span></button>
      </div>
    </div>

    <div class="kpi-strip">
      <div class="kpi-card">
        <div class="kpi-label"><span>MCP Surface</span>${SVG_ICONS.wrench}</div>
        <div class="kpi-value">${toolsActive} <span style="font-size:12px; font-weight:600; color:var(--text-muted);">/ ${toolsTotal} tools</span></div>
        <div class="kpi-sub">Profile: <strong>${esc(tools.profile_id || "all")}</strong> (~${tools.token_estimate}t)</div>
        <div class="meter-track"><div class="meter-fill" style="width:${tokRatio}%;"></div></div>
      </div>

      <div class="kpi-card">
        <div class="kpi-label"><span>Host Telemetry</span>${SVG_ICONS.cpu}</div>
        <div class="kpi-value" id="kpi-cpu-ram">${cpuPct}% <span style="font-size:12px; font-weight:600; color:var(--text-muted);">CPU · ${ramPct}% RAM</span></div>
        <div class="kpi-sub" id="kpi-uptime">${srv.running ? `Bridge uptime ${formatUptime(srv.uptime_sec)}` : "Bridge standing by"}</div>
        <div class="meter-track"><div id="kpi-cpu-bar" class="meter-fill meter-fill-ember" style="width:${Math.min(100, Number(cpuPct))}%;"></div></div>
      </div>

      <div class="kpi-card">
        <div class="kpi-label"><span>Modules &amp; OAuth</span>${SVG_ICONS.layers}</div>
        <div class="kpi-value">${modsEnabled} <span style="font-size:12px; font-weight:600; color:var(--text-muted);">/ ${modsTotal} active</span></div>
        <div class="kpi-sub">PKCE S256 · Streamable HTTP</div>
        <div class="meter-track"><div class="meter-fill meter-fill-emerald" style="width:${modsTotal ? Math.round((modsEnabled / modsTotal) * 100) : 0}%;"></div></div>
      </div>

      <div class="kpi-card">
        <div class="kpi-label"><span>Security Shield</span><button class="kpi-action-link" type="button" data-action="jump-security">Configure &rarr;</button></div>
        <div class="kpi-value">${sec.enforce_workspace_sandbox ? "Protected" : "Open"}</div>
        <div class="kpi-sub">Sandbox ${sec.enforce_workspace_sandbox ? "ON" : "OFF"} · Secret Shield ${sec.protect_secret_files ? "ON" : "OFF"}</div>
        <div class="meter-track"><div class="meter-fill ${sec.enforce_workspace_sandbox && sec.protect_secret_files ? "meter-fill-emerald" : "meter-fill-ember"}" style="width:${(sec.enforce_workspace_sandbox ? 50 : 0) + (sec.protect_secret_files ? 50 : 0)}%;"></div></div>
      </div>
    </div>

    <div class="section-header">
      <span class="section-title">Connect AI Clients (1-Click Setup)</span>
      <span class="section-meta">OAuth 2.1 DCR + PKCE S256 &amp; Streamable HTTP (/mcp) ready</span>
    </div>

    <div class="grid-cards">
      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-gemini">${SVG_ICONS.gemini}</div>
            <span class="card-title">Google Gemini (DevMode)</span>
          </div>
          <span class="pill pill-accent">OAuth 2.1</span>
        </div>
        <p class="card-desc">Runs in isolated English DevMode (<code>?hl=en</code>). Leave OAuth Client ID &amp; Secret blank; enter your Bearer key on consent.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="copy-connector" data-client="gemini">Copy /mcp URL</button>
          <button class="ghost-btn" data-ai-tab="✨ Gemini Web">Open Gemini</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-chatgpt">${SVG_ICONS.chatgpt}</div>
            <span class="card-title">ChatGPT (Developer Mode)</span>
          </div>
          <span class="pill pill-accent">OAuth 2.1</span>
        </div>
        <p class="card-desc">Enable Developer Mode in Settings &rarr; Apps &amp; Connectors, create a Custom MCP Connector, and authorize with your Bearer key.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="copy-connector" data-client="chatgpt">Copy /mcp URL</button>
          <button class="ghost-btn" data-ai-tab="🤖 ChatGPT Web">Open ChatGPT</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-claude">${SVG_ICONS.claude}</div>
            <span class="card-title">Claude.ai &amp; Claude Code</span>
          </div>
          <span class="pill ${claudeCli.configured ? "pill-green" : "pill-muted"}">${claudeCli.configured ? "CLI Synced" : "OAuth 2.1"}</span>
        </div>
        <p class="card-desc">Paste /mcp URL into Claude Connectors (blank OAuth ID/Secret), or sync Claude Code CLI in one click.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="copy-connector" data-client="claude">Copy /mcp URL</button>
          <button class="ghost-btn" data-action="sync-claude">Sync CLI</button>
          <button class="ghost-btn" data-ai-tab="🟠 Claude Web">Open</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-qwen">${SVG_ICONS.qwen}</div>
            <span class="card-title">Qwen (Desktop &amp; CLI)</span>
          </div>
          <span class="pill ${qDesk.configured || qCli.configured ? "pill-green" : "pill-amber"}">${qCli.configured && qCli.auth_mode === "oauth" ? "CLI OAuth" : qDesk.configured ? "Desktop OK" : "Ready"}</span>
        </div>
        <p class="card-desc"><strong>Qwen Desktop</strong> uses <code>httpStream</code> + Bearer; <strong>Qwen Code CLI</strong> supports OAuth 2.1 (<code>~/.qwen/settings.json</code>). Web runs embedded.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="sync-qwen-cli">Sync CLI (OAuth)</button>
          <button class="ghost-btn" data-action="sync-qwen-desktop">Sync Desktop</button>
          <button class="ghost-btn" data-ai-tab="Qwen Chat">Web Chat</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-mammouth">${SVG_ICONS.mammouth}</div>
            <span class="card-title">Mammouth.ai Web</span>
          </div>
          <span class="pill pill-ember">Native Bridge</span>
        </div>
        <p class="card-desc">Connect Defrostr as a custom MCP tool server inside Mammouth AI Web or use the embedded Cockpit browser tab.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="copy-connector" data-client="mammouth">Copy /mcp URL</button>
          <button class="ghost-btn" data-ai-tab="💬 Mammouth AI Web">Open Mammouth</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-mcp">${SVG_ICONS.code}</div>
            <span class="card-title">Universal MCP JSON / Cursor</span>
          </div>
          <span class="pill pill-muted">Bearer</span>
        </div>
        <p class="card-desc">Standard Streamable HTTP <code>mcpServers</code> snippet with Bearer authentication for Cursor, Windsurf, or custom MCP clients.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="copy-connector" data-client="mcp_json">Copy mcp.json</button>
          <button class="ghost-btn" data-action="copy-connector" data-client="qwen_cli_oauth">Qwen OAuth JSON</button>
        </div>
      </div>
    </div>

    <div class="section-header" style="margin-top:15px;">
      <span class="section-title">Recent Server Activity</span>
      <button class="ghost-btn compact" data-action="open-console">Expand Live Console</button>
    </div>
    <div class="card" style="padding:12px 14px;">
      <div id="overview-recent-logs" class="log-feed">
        ${recentLogs.map(formatLogLineHtml).join("") || `<div class="log-line log-ts">Waiting for server events...</div>`}
      </div>
    </div>`;
}

/* ---------------- Workspace ---------------- */
function renderWorkspaceView(st) {
  const sub = uiState.subTabs.workspace;
  let body = "";
  if (sub === "kanban") body = renderKanbanSub(st);
  else if (sub === "scheduler") body = renderSchedulerSub(st);
  else if (sub === "memory") body = renderMemorySub(st);
  else body = renderPromptsSub(st);

  return `
    <div class="subtabs">
      <button class="subtab-btn ${sub === "kanban" ? "active" : ""}" data-subtab-group="workspace" data-subtab="kanban">Kanban <span class="pill pill-muted">${(st.kanban || []).length}</span></button>
      <button class="subtab-btn ${sub === "scheduler" ? "active" : ""}" data-subtab-group="workspace" data-subtab="scheduler">Scheduler <span class="pill pill-muted">${(st.scheduler || []).length}</span></button>
      <button class="subtab-btn ${sub === "memory" ? "active" : ""}" data-subtab-group="workspace" data-subtab="memory">Memory Vault <span class="pill pill-muted">${(st.memory || []).length}</span></button>
      <button class="subtab-btn ${sub === "prompts" ? "active" : ""}" data-subtab-group="workspace" data-subtab="prompts">Prompt Catalog</button>
    </div>
    ${body}`;
}

function formatTargetLabel(target) {
  const raw = String(target || "").trim();
  if (!raw) return "";
  const low = raw.toLowerCase();
  const map = {
    chatgpt_web: "ChatGPT",
    claude_web: "Claude",
    gemini_web: "Gemini",
    mammouth_web: "Mammouth",
    agent_web: "Agent Hub",
    powershell: "PowerShell",
    mammouth_code: "Mammouth CLI",
    claude_code: "Claude CLI",
    notification: "Alert",
  };
  if (map[low]) return map[low];
  if (low.startsWith("agent_web:")) return `Agent:${raw.slice(10)}`;
  return raw;
}

function chatTargetOptions(st) {
  const opts = [{ value: "active", label: "Active Chat Tab" }];
  const tabs = st.ui?.provider_tabs || {};
  if (tabs.chatgpt) opts.push({ value: "chatgpt_web", label: "ChatGPT Web" });
  if (tabs.claude) opts.push({ value: "claude_web", label: "Claude Web" });
  if (tabs.gemini) opts.push({ value: "gemini_web", label: "Gemini Web" });
  if (tabs.mammouth) opts.push({ value: "mammouth_web", label: "Mammouth AI Web" });
  const hub = st.agent_hub || {};
  if (hub.enabled) {
    opts.push({ value: "agent_web", label: "Agent Hub (Active)" });
    for (const ag of hub.agents || []) {
      if (ag.enabled && ag.type !== "web_app") {
        opts.push({ value: `agent_web:${ag.id}`, label: `Agent: ${ag.name}` });
      }
    }
  }
  const hidden = new Set(st.ui?.hidden_shortcuts || []);
  for (const app of st.ui?.builtin_web_apps || []) {
    if (!hidden.has(app.label)) {
      opts.push({ value: app.label, label: `${app.label} (Web)` });
    }
  }
  return opts;
}

function splitCardPromptAndOutput(description) {
  const raw = String(description || "");
  if (raw.includes("\n\n--- Output ---\n")) {
    const idx = raw.indexOf("\n\n--- Output ---\n");
    return { prompt: raw.slice(0, idx).trim(), output: raw.slice(idx + 16).trim(), outputKind: "Output" };
  }
  if (raw.includes("\n\n--- Error ---\n")) {
    const idx = raw.indexOf("\n\n--- Error ---\n");
    return { prompt: raw.slice(0, idx).trim(), output: raw.slice(idx + 15).trim(), outputKind: "Error" };
  }
  return { prompt: raw.trim(), output: "", outputKind: "" };
}

function renderKanbanSub(st) {
  const allTasks = st.kanban || [];
  const q = uiState.kbQuery.trim().toLowerCase();
  const flt = uiState.kbFilter || "ALL";
  const tasks = allTasks.filter((t) => {
    const src = String(t.source || "manual").toLowerCase();
    if (flt === "CHAT" && src === "manual") return false;
    if (flt === "MANUAL" && src !== "manual") return false;
    if (!q) return true;
    return `${t.id} ${t.title} ${t.description} ${t.result_summary || ""} ${t.target || ""} ${src}`.toLowerCase().includes(q);
  });

  const targetOpts = chatTargetOptions(st);
  const tabStates = st.tab_states || [];
  const tabCtrlOn = Boolean(st.ui?.tab_control_enabled);
  const autoTrack = st.security?.auto_track_chat_tasks !== false;

  const cols = [
    { id: "todo", label: "To Do" },
    { id: "in_progress", label: "In Progress" },
    { id: "blocked", label: "Blocked" },
    { id: "done", label: "Done" },
  ];

  const prioPill = (p) => {
    if (p === "urgent" || p === "high") return "pill-red";
    if (p === "low") return "pill-muted";
    return "pill-amber";
  };

  return `
    <div class="workspace-head-bar">
      <div class="tab-status-strip">
        <span class="pill ${autoTrack ? "pill-green" : "pill-muted"}">${autoTrack ? "Auto-Track Chat Tasks: ON" : "Auto-Track: OFF"}</span>
        <span class="pill ${tabCtrlOn ? "pill-accent" : "pill-amber"}">${tabCtrlOn ? "Tab Control: Active (Auto-Done)" : "Tab Control: Off (Dispatch only)"}</span>
        ${tabStates
          .map((tb) => {
            const dotCls = tb.state === "busy" ? "dot-amber" : tb.state === "idle" ? "dot-green" : tb.state === "not_logged_in" ? "dot-red" : "dot-amber";
            return `<button type="button" class="tab-pill" data-ai-tab="${esc(tb.target === "chatgpt_web" ? "🤖 ChatGPT Web" : tb.target === "claude_web" ? "🟠 Claude Web" : tb.target === "gemini_web" ? "✨ Gemini Web" : tb.target === "mammouth_web" ? "💬 Mammouth AI Web" : `agent_hub:${String(tb.target || "").replace("agent_web:", "")}`)}" title="${esc(tb.title || tb.detail || tb.state)}">
              <span class="dot ${dotCls}"></span>
              <span>${esc(formatTargetLabel(tb.target))}</span>
              <span style="color:var(--text-muted);">${esc(tb.state || "idle")}</span>
            </button>`;
          })
          .join("")}
      </div>
      <div style="display:flex; gap:7px;">
        <button class="ghost-btn compact" data-action="kb-cleanup-modal">Cleanup Done</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:13px;">
      <div class="kanban-form-grid">
        <div class="field">
          <label for="kb-title">Task Title / Short Prompt</label>
          <input id="kb-title" type="text" placeholder="e.g. Audit auth flow or ask ChatGPT..." />
        </div>
        <div class="field">
          <label for="kb-desc">Full Prompt / Acceptance Notes (optional)</label>
          <input id="kb-desc" type="text" placeholder="Detailed prompt sent to chat or context notes" />
        </div>
        <div class="field">
          <label for="kb-target">Target Window</label>
          <select id="kb-target">
            ${targetOpts.map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label for="kb-prio">Priority</label>
          <select id="kb-prio">
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
            <option value="low">Low</option>
          </select>
        </div>
        <div style="display:flex; gap:7px; justify-content:flex-end;">
          <button class="ghost-btn" data-action="kb-create">+ Add Card</button>
          <button class="primary-btn" data-action="kb-quick-dispatch">Send to Chat</button>
        </div>
      </div>
    </div>

    <div class="kanban-toolbar">
      <div class="chip-row">
        <button class="chip ${flt === "ALL" ? "active" : ""}" data-kb-filter="ALL">All (${allTasks.length})</button>
        <button class="chip ${flt === "CHAT" ? "active" : ""}" data-kb-filter="CHAT">Chat &amp; Auto</button>
        <button class="chip ${flt === "MANUAL" ? "active" : ""}" data-kb-filter="MANUAL">Manual</button>
      </div>
      <div class="search-input-wrap" style="width:280px; max-width:100%;">
        ${SVG_ICONS.search}
        <input id="kb-search" type="text" placeholder="Filter tasks, models, outputs..." value="${esc(uiState.kbQuery)}" />
      </div>
    </div>

    <div class="kanban-cols">
      ${cols
        .map((c) => {
          const items = tasks.filter((t) => (t.status || "todo") === c.id);
          return `
            <div class="kanban-col" data-col="${esc(c.id)}">
              <div class="kanban-col-head">
                <span>${esc(c.label)}</span>
                <span class="pill pill-muted">${items.length}</span>
              </div>
              ${items
                .map((t) => {
                  const split = splitCardPromptAndOutput(t.description);
                  const tgtLabel = formatTargetLabel(t.target);
                  const srcLabel = t.source && t.source !== "manual" ? t.source : "";
                  const stamp = String(t.updated_at || "").slice(5, 16).replace("T", " ");
                  return `
                  <div class="kanban-card">
                    <div style="display:flex; justify-content:space-between; gap:8px; align-items:flex-start;">
                      <strong class="kanban-card-title" data-action="kb-inspect" data-id="${t.id}" title="Click to inspect or edit">#${t.id} ${esc(t.title)}</strong>
                      <span class="pill ${prioPill(t.priority)}">${esc(t.priority || "medium")}</span>
                    </div>
                    ${(tgtLabel || srcLabel || t.artifact_path || stamp) ? `
                      <div class="kanban-meta-row">
                        ${tgtLabel ? `<span class="pill pill-accent">${esc(tgtLabel)}</span>` : ""}
                        ${srcLabel ? `<span class="pill pill-muted">${esc(srcLabel)}</span>` : ""}
                        ${t.artifact_path ? `<span class="pill pill-ember" title="${esc(t.artifact_path)}">Saved</span>` : ""}
                        ${stamp ? `<span style="font-size:10.5px; color:var(--text-muted); margin-left:auto;">${esc(stamp)}</span>` : ""}
                      </div>` : ""}
                    ${split.prompt ? `<p class="card-desc line-clamp-2">${esc(split.prompt)}</p>` : ""}
                    ${t.result_summary ? `<div class="kanban-summary ${c.id === "done" ? "is-done" : c.id === "blocked" ? "is-blocked" : ""} line-clamp-2">${esc(t.result_summary)}</div>` : ""}
                    <div class="kanban-actions">
                      <button class="ghost-btn compact" data-action="kb-inspect" data-id="${t.id}">Inspect</button>
                      ${c.id !== "done" ? `<button class="ghost-btn compact" data-action="kb-send-chat" data-id="${t.id}" title="Dispatch to chat window">Send</button>` : ""}
                      ${c.id !== "in_progress" && c.id !== "done" ? `<button class="ghost-btn compact" data-action="kb-move" data-id="${t.id}" data-status="in_progress">Doing</button>` : ""}
                      ${c.id !== "done" ? `<button class="ghost-btn compact" data-action="kb-move" data-id="${t.id}" data-status="done">Done</button>` : `<button class="ghost-btn compact" data-action="kb-save-mem" data-id="${t.id}" title="Save card into Memory Vault">Save Mem</button>`}
                      <button class="ghost-btn compact" data-action="kb-handoff" data-id="${t.id}">Handoff</button>
                      <button class="danger-btn compact" style="margin-left:auto;" data-action="kb-delete" data-id="${t.id}" title="Delete card">&times;</button>
                    </div>
                  </div>`;
                })
                .join("") || `<div style="color:var(--text-muted); font-size:11.5px; padding:14px 4px; text-align:center;">No cards in ${esc(c.label)}</div>`}
            </div>`;
        })
        .join("")}
    </div>`;
}

function renderSchedulerSub(st) {
  const list = st.scheduler || [];
  const hubAgents = (st.agent_hub?.agents || []).filter((a) => a.enabled && a.type !== "web_app");
  return `
    <div class="card" style="margin-bottom:15px;">
      <div class="form-grid" style="align-items:end;">
        <div class="field"><label for="sch-name">Task Name</label><input id="sch-name" type="text" placeholder="Morning Digest" /></div>
        <div class="field"><label for="sch-prompt">Prompt / Command</label><input id="sch-prompt" type="text" placeholder="Summarize open Kanban items..." /></div>
        <div class="field" style="max-width:130px;"><label for="sch-int">Interval (sec)</label><input id="sch-int" type="number" value="300" min="10" /></div>
        <div class="field" style="max-width:190px;">
          <label for="sch-target">Target</label>
          <select id="sch-target">
            <option value="mammouth_web">Mammouth Web</option>
            <option value="chatgpt_web">ChatGPT Web</option>
            <option value="claude_web">Claude Web</option>
            <option value="gemini_web">Gemini Web</option>
            <option value="agent_web">Agent Hub Active</option>
            ${hubAgents.map((a) => `<option value="agent_web:${esc(a.id)}">Agent: ${esc(a.name)}</option>`).join("")}
            <option value="powershell">PowerShell</option>
            <option value="mammouth_code">Mammouth Code CLI</option>
            <option value="notification">Desktop Alert</option>
          </select>
        </div>
        <button class="primary-btn" data-action="sch-create">+ Schedule</button>
      </div>
    </div>
    <div class="grid-cards">
      ${list
        .map((t) => {
          const isActive = t.status === "active";
          const runs = t.runs_done ?? t.runs_completed ?? 0;
          const nextRun = t.next_run ? String(t.next_run).slice(0, 16).replace("T", " ") : "";
          return `
            <div class="card">
              <div class="card-head">
                <span class="card-title">#${t.id} ${esc(t.name)}</span>
                <span class="pill ${isActive ? "pill-green" : "pill-muted"}">
                  <span class="dot ${isActive ? "dot-green" : "dot-amber"}"></span>
                  ${esc(t.status || "paused")}
                </span>
              </div>
              <p class="card-desc line-clamp-3">${esc(t.prompt)}</p>
              ${t.last_result ? `<div class="kanban-summary line-clamp-2">${esc(t.last_result)}</div>` : ""}
              <div style="display:flex; flex-wrap:wrap; gap:6px;">
                <span class="pill pill-muted">Every ${t.interval_seconds}s</span>
                <span class="pill pill-accent">${esc(formatTargetLabel(t.target) || t.target)}</span>
                <span class="pill pill-muted">${runs} runs</span>
                ${nextRun ? `<span class="pill pill-muted" title="Next scheduled run">Next ${esc(nextRun)}</span>` : ""}
              </div>
              <div class="card-actions">
                <button class="primary-btn" data-action="sch-run" data-id="${t.id}">Run Now</button>
                <button class="ghost-btn" data-action="sch-toggle" data-id="${t.id}" data-active="${isActive ? "0" : "1"}">${isActive ? "Pause" : "Resume"}</button>
                <button class="danger-btn" data-action="sch-delete" data-id="${t.id}">Delete</button>
              </div>
            </div>`;
        })
        .join("") || `<div class="card"><p class="card-desc">No scheduled tasks configured.</p></div>`}
    </div>`;
}

function renderMemorySub(st) {
  const q = uiState.memQuery.trim().toLowerCase();
  const list = (st.memory || []).filter((m) => !q || `${m.key} ${m.category} ${m.content || ""}`.toLowerCase().includes(q));
  return `
    <div class="card" style="margin-bottom:14px;">
      <div class="mem-form-grid">
        <div class="field"><label for="mem-key">Key</label><input id="mem-key" type="text" placeholder="project_notes" /></div>
        <div class="field"><label for="mem-cat">Category</label><input id="mem-cat" type="text" value="general" /></div>
        <div class="field"><label for="mem-val">Content</label><input id="mem-val" type="text" placeholder="Shared context across all AI models..." /></div>
        <button class="primary-btn" data-action="mem-save">+ Save Memory</button>
      </div>
    </div>
    <div class="search-input-wrap" style="margin-bottom:14px;">
      ${SVG_ICONS.search}
      <input id="mem-search" type="text" placeholder="Filter memory keys, categories, or contents..." value="${esc(uiState.memQuery)}" />
    </div>
    <div class="grid-cards">
      ${list
        .map((m) => {
          const content = String(m.content || "");
          const chars = m.content_chars ?? content.length;
          const stamp = String(m.updated_at || "").slice(0, 16).replace("T", " ");
          return `
          <div class="card">
            <div class="card-head">
              <span class="card-title mono" style="overflow:hidden; text-overflow:ellipsis;">${esc(m.key)}</span>
              <span class="pill pill-accent">${esc(m.category || "general")}</span>
            </div>
            <p class="card-desc line-clamp-4">${esc(content || "(empty)")}</p>
            <div class="card-foot-meta">
              <span>${chars} chars</span>
              ${stamp ? `<span>· ${esc(stamp)}</span>` : ""}
            </div>
            <div class="card-actions">
              <button class="ghost-btn" data-action="mem-inspect" data-key="${esc(m.key)}">View / Edit</button>
              <button class="ghost-btn" data-action="mem-copy" data-key="${esc(m.key)}">${SVG_ICONS.copy}<span>Copy</span></button>
              <button class="danger-btn" data-action="mem-delete" data-key="${esc(m.key)}">Delete</button>
            </div>
          </div>`;
        })
        .join("") || `<div class="card"><p class="card-desc">No matching memory entries.</p></div>`}
    </div>`;
}

function renderPromptsSub(st) {
  return `
    <div class="grid-cards">
      ${(st.prompts || [])
        .map(
          (p) => `
          <div class="card">
            <div class="card-head">
              <span class="card-title">${esc(p.title)}</span>
              <span class="pill pill-accent">${esc(p.category)}</span>
            </div>
            <p class="card-desc">${esc(p.description)}</p>
            <div class="card-actions">
              <button class="primary-btn" data-action="prompt-copy" data-text="${esc(p.prompt)}">${SVG_ICONS.copy}<span>Copy Prompt</span></button>
              <button class="ghost-btn" data-action="prompt-send" data-text="${esc(p.prompt)}">Send to Active Chat</button>
            </div>
          </div>`
        )
        .join("")}
    </div>`;
}

/* ---------------- Tools & CLI ---------------- */
function renderToolsView(st) {
  const sub = uiState.subTabs.tools;
  return `
    <div class="subtabs">
      <button class="subtab-btn ${sub === "explorer" ? "active" : ""}" data-subtab-group="tools" data-subtab="explorer">MCP Tools &amp; Profiles</button>
      <button class="subtab-btn ${sub === "cli" ? "active" : ""}" data-subtab-group="tools" data-subtab="cli">CLI Agents &amp; SSH Fleet</button>
    </div>
    ${sub === "explorer" ? renderToolExplorerSub(st) : renderCliSshSub(st)}`;
}

function renderToolExplorerSub(st) {
  const tools = st.tools || {};
  const q = uiState.toolQuery.trim().toLowerCase();
  const items = (tools.items || []).filter((it) => !q || `${it.name} ${it.module}`.toLowerCase().includes(q));
  const mods = Object.entries(tools.modules || {});

  return `
    <div class="section-header">
      <span class="section-title">Active Tool Profile (~${tools.token_estimate} est. tokens)</span>
      <div style="display:flex; gap:7px;">
        <button class="ghost-btn compact" data-action="allowlist-save">Save Tool Selection</button>
        <button class="ghost-btn compact" data-action="allowlist-reset">Use Profile Defaults</button>
      </div>
    </div>
    <div class="profile-grid">
      ${(tools.profiles || [])
        .map((p) => {
          const isCur = p.id === tools.profile_id;
          const pct = Math.min(100, Math.round(((p.token_estimate || 0) / 8000) * 100));
          return `
          <div class="card ${isCur ? "profile-card-active" : ""}">
            <div class="card-head">
              <span class="card-title">${esc(p.name)}</span>
              <span class="pill ${isCur ? "pill-accent" : "pill-muted"}">${p.token_estimate ? `~${p.token_estimate}t` : "Custom"}</span>
            </div>
            <p class="card-desc">${esc(p.description)}</p>
            <div class="meter-track"><div class="meter-fill ${isCur ? "" : "meter-fill-ember"}" style="width:${pct}%;"></div></div>
            <div class="card-actions">
              <button class="${isCur ? "primary-btn" : "ghost-btn"} full-width" data-action="set-profile" data-id="${esc(p.id)}">
                ${isCur ? `${SVG_ICONS.check}<span>Active Profile</span>` : "Activate"}
              </button>
            </div>
          </div>`;
        })
        .join("")}
    </div>

    <div class="section-header">
      <span class="section-title">Modules &amp; Per-Tool Allowlist (${tools.custom_allowlist === null ? "Profile Default" : `${tools.custom_allowlist.length} Explicit`})</span>
      <div class="search-input-wrap" style="width:270px;">
        ${SVG_ICONS.search}
        <input id="tool-search" type="text" placeholder="Filter tools or modules..." value="${esc(uiState.toolQuery)}" />
      </div>
    </div>

    <div class="grid-cards" style="margin-bottom:16px;">
      ${mods
        .map(
          ([k, m]) => `
          <div class="switch-row">
            <div class="switch-info">
              <span class="switch-title">${esc(m.name || k)}</span>
              <span class="switch-sub mono">${esc(k)}</span>
            </div>
            <label class="toggle">
              <input type="checkbox" class="mod-toggle" data-module="${esc(k)}" ${m.enabled ? "checked" : ""} />
              <span class="toggle-track"></span>
            </label>
          </div>`
        )
        .join("")}
    </div>

    <div class="tool-grid">
      ${items
        .map(
          (it) => `
          <label class="tool-item">
            <div style="min-width:0;">
              <div class="mono" style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(it.name)}</div>
              <div style="font-size:11px; color:var(--text-muted);">${esc(it.module)}</div>
            </div>
            <input type="checkbox" class="tool-allow-cb" data-tool="${esc(it.name)}" ${it.selected ? "checked" : ""} />
            <span class="tool-check-box">${SVG_ICONS.check}</span>
          </label>`
        )
        .join("")}
    </div>`;
}

function renderCliSshSub(st) {
  const qwen = st.clients?.qwen || {};
  const qCli = qwen.cli || {};
  const qDesk = qwen.desktop || {};
  const claude = st.clients?.claude_code || {};
  const mc = st.clients?.mammouth_code || {};
  const hosts = st.hosts || [];

  return `
    <div class="grid-cards" style="margin-bottom:18px;">
      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-qwen">${SVG_ICONS.qwen}</div>
            <span class="card-title">Qwen Code CLI &amp; Desktop</span>
          </div>
          <span class="pill ${qCli.installed || qDesk.configured ? "pill-green" : "pill-muted"}">${qCli.installed ? "CLI Detected" : "Config Ready"}</span>
        </div>
        <p class="card-desc">
          CLI (<code>~/.qwen/settings.json</code>): <strong>${qCli.configured ? esc(qCli.auth_mode || "configured") : "not synced"}</strong><br/>
          Desktop (<code>%APPDATA%\\Qwen</code>): <strong>${qDesk.configured ? (qDesk.has_bearer_prefix ? "Bearer OK" : "Missing Bearer") : "not synced"}</strong>
        </p>
        <div class="card-actions">
          <button class="primary-btn" data-action="sync-qwen-cli">Sync CLI (OAuth)</button>
          <button class="ghost-btn" data-action="sync-qwen-desktop">Sync Desktop</button>
          <button class="ghost-btn" data-action="launch-qwen-cli">Launch CLI</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-claude">${SVG_ICONS.claude}</div>
            <span class="card-title">Claude Code CLI</span>
          </div>
          <span class="pill ${claude.configured ? "pill-green" : "pill-muted"}">${claude.installed ? "Installed" : "Optional"}</span>
        </div>
        <p class="card-desc">Synchronizes <code>~/.claude.json</code> and workspace <code>.mcp.json</code> with your active HTTPS/localhost endpoint.</p>
        <div class="card-actions">
          <button class="primary-btn" data-action="sync-claude">Sync MCP Config</button>
          <button class="ghost-btn" data-action="launch-claude">Launch Terminal</button>
        </div>
      </div>

      <div class="card client-card">
        <div class="card-head">
          <div class="client-head-left">
            <div class="client-icon-badge brand-tint-mammouth">${SVG_ICONS.mammouth}</div>
            <span class="card-title">Mammouth Code CLI</span>
          </div>
          <span class="pill ${mc.installed ? "pill-green" : "pill-muted"}">${mc.installed ? "Installed" : "Not Found"}</span>
        </div>
        <div class="field"><label for="mc-model">Model</label><input id="mc-model" type="text" value="${esc(mc.model)}" placeholder="claude-sonnet-4" /></div>
        <div class="field"><label for="mc-key">API Key (leave blank to keep existing)</label><input id="mc-key" type="password" placeholder="${mc.has_api_key ? "DPAPI key saved" : "Enter API key"}" /></div>
        <div class="card-actions">
          <button class="primary-btn" data-action="save-mc">Save CLI</button>
          <button class="ghost-btn" data-action="launch-mc">Launch</button>
        </div>
      </div>
    </div>

    <div class="section-header">
      <span class="section-title">SSH Fleet &amp; PuTTY Hosts (DPAPI Protected)</span>
    </div>
    <div class="card" style="margin-bottom:14px;">
      <div class="ssh-form-grid">
        <div class="field"><label for="ssh-alias">Alias</label><input id="ssh-alias" type="text" placeholder="prod-box" /></div>
        <div class="field"><label for="ssh-host">Host / IP</label><input id="ssh-host" type="text" placeholder="192.168.1.50" /></div>
        <div class="field"><label for="ssh-user">Username</label><input id="ssh-user" type="text" value="root" /></div>
        <div class="field"><label for="ssh-port">Port</label><input id="ssh-port" type="number" value="22" /></div>
        <div class="field"><label for="ssh-pass">Password (optional)</label><input id="ssh-pass" type="password" placeholder="DPAPI encrypted" /></div>
        <button class="primary-btn" data-action="ssh-save">+ Save Host</button>
      </div>
    </div>
    <div class="grid-cards">
      ${hosts
        .map(
          (h) => `
          <div class="card">
            <div class="card-head">
              <span class="card-title">${esc(h.alias)}</span>
              ${h.has_password ? `<span class="pill pill-green">DPAPI</span>` : `<span class="pill pill-muted">Key / Agent</span>`}
            </div>
            <div class="mono" style="color:var(--text-secondary);">${esc(h.username)}@${esc(h.host)}:${h.port}</div>
            <div class="card-actions">
              <button class="primary-btn" data-action="ssh-open" data-alias="${esc(h.alias)}">Open PuTTY</button>
              <button class="danger-btn" data-action="ssh-delete" data-alias="${esc(h.alias)}">Delete</button>
            </div>
          </div>`
        )
        .join("") || `<div class="card"><p class="card-desc">No SSH hosts configured yet.</p></div>`}
    </div>`;
}

/* ---------------- Security & Settings ---------------- */
function renderSettingsView(st) {
  const sub = uiState.subTabs.settings;
  let body = "";
  if (sub === "security") body = renderSecuritySub(st);
  else if (sub === "network") body = renderNetworkSub(st);
  else body = renderAgentHubSub(st);

  return `
    <div class="subtabs">
      <button class="subtab-btn ${sub === "security" ? "active" : ""}" data-subtab-group="settings" data-subtab="security">Security &amp; OAuth</button>
      <button class="subtab-btn ${sub === "network" ? "active" : ""}" data-subtab-group="settings" data-subtab="network">Network, Hotkeys &amp; UI</button>
      <button class="subtab-btn ${sub === "hub" ? "active" : ""}" data-subtab-group="settings" data-subtab="hub">Agent Hub <span class="pill pill-muted">${(st.agent_hub?.agents || []).length}</span></button>
    </div>
    ${body}`;
}

function renderSecuritySub(st) {
  const auth = st.auth || {};
  const sec = st.security || {};
  const tokDisplay = uiState.revealedToken !== null ? uiState.revealedToken : auth.token_masked;

  return `
    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <span class="card-title">Authentication &amp; Bearer Token</span>
          <span class="pill ${auth.enforce_auth ? "pill-green" : "pill-amber"}">${auth.enforce_auth ? "Fail-Closed" : "Open"}</span>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Require Bearer Authentication</span><span class="switch-sub">Fail-closed OAuth 2.1 + Authorization header check</span></div>
          <label class="toggle"><input id="sec-enforce-auth" type="checkbox" ${auth.enforce_auth ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="field">
          <label for="sec-token">Active API Token</label>
          <div style="display:flex; gap:6px;">
            <input id="sec-token" class="mono" type="text" value="${esc(tokDisplay)}" style="flex:1;" readonly />
            <button class="ghost-btn" data-action="reveal-token">${uiState.revealedToken !== null ? "Hide" : "Reveal"}</button>
            <button class="ghost-btn" data-action="copy-connector" data-client="token">Copy</button>
            <button class="ghost-btn" data-action="gen-token">Generate</button>
          </div>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Allow URL Query Token (?token=...)</span><span class="switch-sub">Only for legacy web SSE clients; off by default</span></div>
          <label class="toggle"><input id="sec-query-token" type="checkbox" ${auth.allow_query_token ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>

        <div class="field">
          <label for="sec-oauth-host-input">Extra OAuth Redirect Hosts (HTTPS exact hostnames)</label>
          <div class="chip-box" id="oauth-host-chips">
            ${uiState.draftExtraHosts
              .map(
                (h) => `
                <span class="host-chip">${esc(h)} <button type="button" data-action="remove-oauth-host" data-host="${esc(h)}">&times;</button></span>`
              )
              .join("") || `<span style="font-size:11.5px; color:var(--text-muted);">No extra hosts configured (built-in hosts stay active)</span>`}
          </div>
          <div style="display:flex; gap:6px;">
            <input id="sec-oauth-host-input" type="text" placeholder="e.g. chat.custom.ai, app.example.com" style="flex:1;" />
            <button class="ghost-btn" data-action="add-oauth-host">+ Add</button>
          </div>
          <span style="font-size:11px; color:var(--text-muted);">No * wildcards, schemes, ports, or paths. Built-in: Mammouth, ChatGPT, Claude, Gemini, Qwen, Mistral, Grok, HuggingChat, localhost.</span>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <span class="card-title">Sandboxing, Shell &amp; Protocol Safety</span>
          <span class="pill ${sec.enforce_workspace_sandbox ? "pill-green" : "pill-amber"}">${sec.enforce_workspace_sandbox ? "Sandboxed" : "Unrestricted"}</span>
        </div>
        <div class="field">
          <label for="sec-workspace">Workspace Root</label>
          <div style="display:flex; gap:6px;">
            <input id="sec-workspace" class="mono" type="text" value="${esc(sec.workspace_root)}" style="flex:1;" />
            <button class="ghost-btn" data-action="pick-workspace">Browse...</button>
          </div>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Enforce Workspace Sandbox</span><span class="switch-sub">Keep file tools restricted to workspace</span></div>
          <label class="toggle"><input id="sec-sandbox" type="checkbox" ${sec.enforce_workspace_sandbox ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Secret-File Shield</span><span class="switch-sub">Block reading .env, oauth.db, credentials, keys</span></div>
          <label class="toggle"><input id="sec-secret-shield" type="checkbox" ${sec.protect_secret_files ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Allow Admin / Modifying Shell</span><span class="switch-sub">Allow modifying PowerShell commands (off = read-only)</span></div>
          <label class="toggle"><input id="sec-admin-shell" type="checkbox" ${sec.allow_admin_shell ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Allow Shell HTTP / Downloads</span><span class="switch-sub">Allow curl/wget/irm inside Admin Shell (stagers stay blocked)</span></div>
          <label class="toggle"><input id="sec-shell-dl" type="checkbox" ${sec.allow_shell_downloads ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Screen Capture Consent Required</span><span class="switch-sub">Prompt before screen_capture runs</span></div>
          <div style="display:flex; gap:8px; align-items:center;">
            <button class="ghost-btn compact" data-action="grant-consent">Grant Session</button>
            <label class="toggle"><input id="sec-screen-consent" type="checkbox" ${sec.require_screen_consent ? "checked" : ""} /><span class="toggle-track"></span></label>
          </div>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Local HTTPS / TLS</span><span class="switch-sub">Enable TLS on local listener</span></div>
          <label class="toggle"><input id="sec-tls" type="checkbox" ${sec.enable_tls ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Expose MCP Tool Annotations</span><span class="switch-sub">Emit readOnlyHint / destructiveHint metadata</span></div>
          <label class="toggle"><input id="sec-annotations" type="checkbox" ${sec.expose_tool_annotations ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Auto-Track Chat Tasks on Kanban</span><span class="switch-sub">Log chat tab dispatches &amp; Scheduler prompts as In Progress &rarr; Done</span></div>
          <label class="toggle"><input id="sec-auto-track" type="checkbox" ${sec.auto_track_chat_tasks !== false ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
      </div>
    </div>
    <div style="margin-top:16px; display:flex; justify-content:flex-end;">
      <button class="primary-btn" data-action="save-security">Save Security &amp; OAuth Settings</button>
    </div>`;
}

function renderNetworkSub(st) {
  const srv = st.server || {};
  const sec = st.security || {};
  const ui = st.ui || {};
  const tabs = ui.provider_tabs || {};
  const hidden = new Set(ui.hidden_shortcuts || []);

  return `
    <div class="grid-2">
      <div class="card">
        <div class="card-head"><span class="card-title">Network &amp; Public Tunnel</span></div>
        <div class="form-grid">
          <div class="field"><label for="net-host">Bind Host</label><input id="net-host" type="text" value="${esc(srv.host)}" /></div>
          <div class="field"><label for="net-port">Port</label><input id="net-port" type="number" value="${srv.port}" /></div>
          <div class="field">
            <label for="net-path">Endpoint Path</label>
            <select id="net-path">
              ${["/mcp", "/sse", "/messages", "/"].map((p) => `<option value="${p}" ${srv.endpoint_path === p ? "selected" : ""}>${p}</option>`).join("")}
            </select>
          </div>
          <div class="field">
            <label for="net-tunnel">Tunnel Mode</label>
            <select id="net-tunnel">
              ${["Tailscale Funnel", "Cloudflare Tunnel", "ngrok", "Direct / LAN IP", "Custom Domain"].map((m) => `<option value="${m}" ${srv.tunnel_mode === m ? "selected" : ""}>${m}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="field"><label for="net-custom-url">Custom Public URL (optional)</label><input id="net-custom-url" type="text" value="${esc(srv.custom_public_url)}" placeholder="https://mcp.example.com" /></div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Auto-Start Public Tunnel</span><span class="switch-sub">Launch tunnel automatically with server</span></div>
          <label class="toggle"><input id="net-auto-tunnel" type="checkbox" ${srv.auto_tunnel ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Auto-Start Server on Launch</span></div>
          <label class="toggle"><input id="net-auto-start" type="checkbox" ${srv.auto_start_server ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><span class="card-title">Appearance, UI Mode &amp; Visible Tabs</span></div>
        <div class="form-grid">
          <div class="field">
            <label for="net-theme">Theme</label>
            <select id="net-theme">
              ${["Dark", "Light", "System"].map((t) => `<option value="${t}" ${sec.appearance_mode === t ? "selected" : ""}>${t}</option>`).join("")}
            </select>
          </div>
          <div class="field">
            <label for="net-startup">Startup Tab</label>
            <select id="net-startup">
              ${[
                ["dashboard", "Dashboard / Overview"],
                ["agent_hub", "Agent Hub"],
                ["chatgpt", "ChatGPT Web"],
                ["claude", "Claude Web"],
                ["gemini", "Gemini Web"],
                ["mammouth", "Mammouth AI Web"],
              ].map(([k, l]) => `<option value="${k}" ${ui.startup_tab === k ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="switch-row">
          <div class="switch-info"><span class="switch-title">Modern WebView2 Cockpit UI</span><span class="switch-sub">Turn off &amp; restart to revert to classic Tkinter tabs</span></div>
          <label class="toggle"><input id="net-modern-ui" type="checkbox" ${sec.modern_ui ? "checked" : ""} /><span class="toggle-track"></span></label>
        </div>
        <div class="switch-row"><span class="switch-title">Show ChatGPT Tab</span><label class="toggle"><input id="vis-cg" type="checkbox" ${tabs.chatgpt ? "checked" : ""} /><span class="toggle-track"></span></label></div>
        <div class="switch-row"><span class="switch-title">Show Claude Tab</span><label class="toggle"><input id="vis-cl" type="checkbox" ${tabs.claude ? "checked" : ""} /><span class="toggle-track"></span></label></div>
        <div class="switch-row"><span class="switch-title">Show Gemini Tab</span><label class="toggle"><input id="vis-gm" type="checkbox" ${tabs.gemini ? "checked" : ""} /><span class="toggle-track"></span></label></div>
        <div class="switch-row"><span class="switch-title">Show Mammouth AI Tab</span><label class="toggle"><input id="vis-mm" type="checkbox" ${tabs.mammouth ? "checked" : ""} /><span class="toggle-track"></span></label></div>
        ${(ui.builtin_web_apps || [])
          .map(
            (w) => `
            <div class="switch-row">
              <span class="switch-title">Show ${esc(w.label)} (Embedded Web App)</span>
              <label class="toggle"><input type="checkbox" class="vis-builtin-app" data-app="${esc(w.label)}" ${!hidden.has(w.label) ? "checked" : ""} /><span class="toggle-track"></span></label>
            </div>`
          )
          .join("")}
      </div>
    </div>
    <div style="margin-top:16px; display:flex; justify-content:space-between;">
      <button class="ghost-btn" data-action="check-updates">Check for Updates</button>
      <button class="primary-btn" data-action="save-network">Save Network &amp; UI Settings</button>
    </div>`;
}

function renderAgentHubSub(st) {
  const hub = st.agent_hub || { enabled: false, agents: [] };
  return `
    <div class="section-header">
      <span class="section-title">Custom Agents &amp; Self-Hosted Web Apps</span>
      <div style="display:flex; gap:12px; align-items:center;">
        <label style="display:flex; gap:7px; align-items:center; font-size:12px; cursor:pointer;">
          <input id="hub-enabled-cb" type="checkbox" ${hub.enabled ? "checked" : ""} /> Enable Agent Hub
        </label>
        <button class="primary-btn" data-action="hub-add-modal">+ Add Entry</button>
      </div>
    </div>
    <div class="grid-cards">
      ${(hub.agents || [])
        .map(
          (a) => `
          <div class="card client-card">
            <div class="card-head">
              <div class="client-head-left">
                <div class="client-icon-badge ${a.type === "web_app" ? "brand-tint-mcp" : "brand-tint-mammouth"}">${a.type === "web_app" ? SVG_ICONS.globe : SVG_ICONS.compass}</div>
                <span class="card-title">${esc(a.name)}</span>
              </div>
              <span class="pill ${a.type === "web_app" ? "pill-accent" : "pill-ember"}">${a.type === "web_app" ? "Web App" : "Agent"}</span>
            </div>
            <div class="mono" style="color:var(--text-secondary); word-break:break-all;">${esc(a.url)}</div>
            <div class="card-actions">
              <button class="primary-btn" data-ai-tab="agent_hub:${esc(a.id)}">Open</button>
              ${a.type === "agent" && a.sign_in_command?.length ? `<button class="ghost-btn" data-action="hub-signin" data-id="${esc(a.id)}">Sign In</button>` : ""}
              <button class="ghost-btn" data-action="hub-edit-modal" data-id="${esc(a.id)}">Edit</button>
              <button class="danger-btn" data-action="hub-delete" data-id="${esc(a.id)}">Delete</button>
            </div>
          </div>`
        )
        .join("") || `<div class="card"><p class="card-desc">No Agent Hub entries configured yet. Click '+ Add Entry' to embed Open WebUI, LibreChat, or custom web apps.</p></div>`}
    </div>`;
}

/* ---------------- Modals & Command Palette ---------------- */
function openModal(title, bodyHtml, footerHtml) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = bodyHtml;
  document.getElementById("modal-footer").innerHTML = footerHtml;
  document.getElementById("modal-backdrop").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
}

function getPaletteCommands() {
  const st = uiState.data;
  if (!st) return [];
  const cmds = [
    { label: "View: Overview & Clients", cat: "Navigate", run: () => navigateTo("overview") },
    { label: "View: Workspace (Kanban, Scheduler, Memory)", cat: "Navigate", run: () => navigateTo("workspace") },
    { label: "Workspace: Kanban Board", cat: "Workspace", run: () => { uiState.subTabs.workspace = "kanban"; navigateTo("workspace"); } },
    { label: "Workspace: Task Scheduler", cat: "Workspace", run: () => { uiState.subTabs.workspace = "scheduler"; navigateTo("workspace"); } },
    { label: "Workspace: Memory Vault", cat: "Workspace", run: () => { uiState.subTabs.workspace = "memory"; navigateTo("workspace"); } },
    { label: "View: Tools, Qwen/Claude CLI & SSH", cat: "Navigate", run: () => navigateTo("tools") },
    { label: "View: Security, OAuth Hosts & Settings", cat: "Navigate", run: () => navigateTo("settings") },
    { label: st.server?.running ? "Server: Stop MCP Server" : "Server: Start MCP Server", cat: "Server", run: () => handleRpcAction("toggle_server") },
    { label: "Copy: Google Gemini Developer Mode /mcp URL", cat: "Clients", run: () => doCopyConnector("gemini") },
    { label: "Copy: ChatGPT Developer Mode /mcp URL", cat: "Clients", run: () => doCopyConnector("chatgpt") },
    { label: "Copy: Claude.ai Connector /mcp URL", cat: "Clients", run: () => doCopyConnector("claude") },
    { label: "Sync: Qwen Code CLI OAuth (~/.qwen/settings.json)", cat: "Qwen", run: () => doSyncQwenCli() },
    { label: "Sync: Qwen Chat Desktop (httpStream + Bearer)", cat: "Qwen", run: () => doSyncQwenDesktop() },
    { label: "Copy: Active Bearer API Token", cat: "Security", run: () => doCopyConnector("token") },
    { label: "Toggle: Dark / Light Theme", cat: "UI", run: () => toggleThemeNow() },
    { label: "Toggle: Zen Mode", cat: "UI", run: () => handleRpcAction("toggle_zen") },
    { label: "Toggle: Live Console Drawer", cat: "UI", run: () => { uiState.consoleOpen = !uiState.consoleOpen; renderConsole(); } },
  ];
  for (const item of aiNavItems(st)) {
    cmds.push({ label: `Open Chat: ${item.label}`, cat: "AI Web", run: () => navigateTo(item.key, true) });
  }
  return cmds;
}

function renderPaletteList() {
  const q = document.getElementById("palette-input").value.trim().toLowerCase();
  const cmds = getPaletteCommands().filter((c) => !q || `${c.label} ${c.cat}`.toLowerCase().includes(q));
  uiState.paletteIdx = Math.min(uiState.paletteIdx, Math.max(0, cmds.length - 1));
  const list = document.getElementById("palette-list");
  list.innerHTML = cmds
    .map(
      (c, idx) => `
      <button class="palette-item ${idx === uiState.paletteIdx ? "selected" : ""}" data-pal-idx="${idx}">
        <span>${esc(c.label)}</span>
        <span class="pill pill-muted">${esc(c.cat)}</span>
      </button>`
    )
    .join("");
  list._cmds = cmds;
}

function openPalette(prevWebTab = null) {
  uiState.previousWebTab = prevWebTab;
  uiState.paletteOpen = true;
  uiState.paletteIdx = 0;
  document.documentElement.setAttribute("data-mode", "full");
  document.getElementById("palette-backdrop").classList.remove("hidden");
  const inp = document.getElementById("palette-input");
  inp.value = "";
  renderPaletteList();
  inp.focus();
}

function closePalette(restoreWeb = true) {
  uiState.paletteOpen = false;
  document.getElementById("palette-backdrop").classList.add("hidden");
  if (restoreWeb && uiState.previousWebTab) {
    const tab = uiState.previousWebTab;
    uiState.previousWebTab = null;
    navigateTo(tab, true);
  }
}

/* ---------------- Actions ---------------- */
async function navigateTo(target, isAiTab = false) {
  uiState.previousWebTab = null;
  if (!isAiTab) {
    uiState.activeView = target;
    uiState.mode = "full";
    document.documentElement.setAttribute("data-mode", "full");
  }
  try {
    const res = await rpc("navigate", { target });
    if (res.state) applyServerState(res.state);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function handleRpcAction(action, params = {}) {
  try {
    const res = await rpc(action, params);
    if (res.state) applyServerState(res.state);
    return res;
  } catch (err) {
    toast(err.message, "error");
    return null;
  }
}

async function doCopyConnector(client) {
  const res = await handleRpcAction("copy_connector", { client });
  if (res) toast(res.hint ? `${res.title} — ${res.hint}` : res.title, "success");
}

async function doSyncQwenCli() {
  const res = await handleRpcAction("sync_qwen_cli", { use_oauth: true, cloud: true });
  if (res) toast(`Synced Qwen Code CLI OAuth -> ${res.result?.url || ""}`, "success");
}

async function doSyncQwenDesktop() {
  const res = await handleRpcAction("sync_qwen_desktop", { cloud: true });
  if (res) toast(`Synced Qwen Desktop httpStream -> ${res.result?.url || ""}`, "success");
}

async function toggleThemeNow() {
  const cur = uiState.data?.security?.appearance_mode || "Dark";
  const next = cur.toLowerCase() === "light" ? "Dark" : "Light";
  await handleRpcAction("save_network_ui", { appearance_mode: next });
}

function commitDraftExtraHostInput() {
  const inp = document.getElementById("sec-oauth-host-input");
  if (!inp || !inp.value.trim()) return;
  const parts = inp.value.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean);
  for (const p of parts) {
    if (!uiState.draftExtraHosts.includes(p)) uiState.draftExtraHosts.push(p);
  }
  inp.value = "";
  renderCurrentView();
}

function openKanbanInspectModal(task) {
  const st = uiState.data || {};
  const targetOpts = chatTargetOptions(st);
  const split = splitCardPromptAndOutput(task.description);
  const curTarget = String(task.target || "");
  openModal(
    `Task #${task.id} · ${task.source || "manual"}`,
    `
      <div class="field"><label for="kb-ed-title">Title</label><input id="kb-ed-title" type="text" value="${esc(task.title)}" /></div>
      <div class="form-grid">
        <div class="field"><label for="kb-ed-status">Status</label>
          <select id="kb-ed-status">
            ${[["todo", "To Do"], ["in_progress", "In Progress"], ["blocked", "Blocked"], ["done", "Done"]]
              .map(([k, l]) => `<option value="${k}" ${task.status === k ? "selected" : ""}>${l}</option>`)
              .join("")}
          </select>
        </div>
        <div class="field"><label for="kb-ed-prio">Priority</label>
          <select id="kb-ed-prio">
            ${["low", "medium", "high", "urgent"]
              .map((p) => `<option value="${p}" ${task.priority === p ? "selected" : ""}>${p}</option>`)
              .join("")}
          </select>
        </div>
        <div class="field"><label for="kb-ed-target">Target Chat Window</label>
          <select id="kb-ed-target">
            ${targetOpts.map((o) => `<option value="${esc(o.value)}" ${curTarget === o.value ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
            ${curTarget && !targetOpts.some((o) => o.value === curTarget) ? `<option value="${esc(curTarget)}" selected>${esc(formatTargetLabel(curTarget))}</option>` : ""}
          </select>
        </div>
      </div>
      <div class="field"><label for="kb-ed-desc">Prompt / Card Details</label><textarea id="kb-ed-desc" rows="6">${esc(task.description || "")}</textarea></div>
      ${(task.result_summary || split.output) ? `
        <div class="field">
          <label>Latest ${esc(split.outputKind || "Result")}</label>
          <div class="modal-pre">${esc(split.output || task.result_summary)}</div>
        </div>` : ""}
      ${task.artifact_path ? `<div class="card-foot-meta">Reference: <span class="mono">${esc(task.artifact_path)}</span></div>` : ""}
    `,
    `
      <button class="ghost-btn" data-action="kb-save-mem" data-id="${task.id}">Save to Memory</button>
      <button class="ghost-btn" data-action="kb-handoff" data-id="${task.id}">Handoff</button>
      <button class="ghost-btn" data-action="kb-modal-send" data-id="${task.id}">Send to Chat</button>
      <button class="primary-btn" data-action="kb-modal-save" data-id="${task.id}">Save Changes</button>
      <button class="ghost-btn" data-action="close-modal">Close</button>
    `
  );
}

function openMemoryInspectModal(mem) {
  openModal(
    `Memory · ${mem.key}`,
    `
      <div class="form-grid">
        <div class="field"><label for="mem-ed-key">Key</label><input id="mem-ed-key" class="mono" type="text" value="${esc(mem.key)}" readonly /></div>
        <div class="field"><label for="mem-ed-cat">Category</label><input id="mem-ed-cat" type="text" value="${esc(mem.category || "general")}" /></div>
      </div>
      <div class="field"><label for="mem-ed-val">Content</label><textarea id="mem-ed-val" rows="10">${esc(mem.content || "")}</textarea></div>
    `,
    `
      <button class="ghost-btn" data-action="copy-raw" data-text="${esc(mem.content || "")}">Copy</button>
      <button class="primary-btn" data-action="mem-modal-save">Save Memory</button>
      <button class="ghost-btn" data-action="close-modal">Close</button>
    `
  );
}

function openHubEditorModal(entry = null) {
  const e = entry || { id: "", type: "agent", name: "", url: "http://127.0.0.1:3000", enabled: true, sign_in_command: [] };
  openModal(
    entry ? `Edit ${entry.name}` : "Add Agent / Web App",
    `
      <div class="field"><label for="hub-type">Type</label>
        <select id="hub-type">
          <option value="agent" ${e.type !== "web_app" ? "selected" : ""}>AI Agent (MCP / Automation target)</option>
          <option value="web_app" ${e.type === "web_app" ? "selected" : ""}>Embedded Web App (Isolated Chat Tab)</option>
        </select>
      </div>
      <div class="field"><label for="hub-name">Display Name</label><input id="hub-name" type="text" value="${esc(e.name)}" placeholder="Open WebUI" /></div>
      <div class="field"><label for="hub-url">URL (https:// or http://localhost)</label><input id="hub-url" type="text" value="${esc(e.url)}" /></div>
      <div class="field"><label for="hub-cmd">Sign-in Command (Agents only, optional)</label><input id="hub-cmd" type="text" value="${esc((e.sign_in_command || []).join(" "))}" /></div>
      <input id="hub-orig-id" type="hidden" value="${esc(e.id || "")}" />
    `,
    `<button class="ghost-btn" data-action="close-modal">Cancel</button>
     <button class="primary-btn" data-action="hub-save">Save Entry</button>`
  );
}

/* ---------------- Event Listeners ---------------- */
document.addEventListener("click", async (ev) => {
  const navBtn = ev.target.closest("[data-nav]");
  if (navBtn) {
    navigateTo(navBtn.dataset.nav, false);
    return;
  }
  const aiBtn = ev.target.closest("[data-ai-tab]");
  if (aiBtn) {
    navigateTo(aiBtn.dataset.aiTab, true);
    return;
  }
  const subBtn = ev.target.closest("[data-subtab]");
  if (subBtn) {
    uiState.subTabs[subBtn.dataset.subtabGroup] = subBtn.dataset.subtab;
    renderCurrentView();
    return;
  }
  const logBtn = ev.target.closest("[data-log-filter]");
  if (logBtn) {
    uiState.logFilter = logBtn.dataset.logFilter;
    document.querySelectorAll("#console-filters .chip").forEach((c) => c.classList.toggle("active", c === logBtn));
    renderConsole();
    return;
  }
  const kbFilterBtn = ev.target.closest("[data-kb-filter]");
  if (kbFilterBtn) {
    uiState.kbFilter = kbFilterBtn.dataset.kbFilter;
    renderCurrentView();
    return;
  }
  const palBtn = ev.target.closest("[data-pal-idx]");
  if (palBtn) {
    const list = document.getElementById("palette-list");
    const cmd = list._cmds?.[Number(palBtn.dataset.palIdx)];
    closePalette(false);
    if (cmd) cmd.run();
    return;
  }

  const actEl = ev.target.closest("[data-action]");
  if (!actEl) return;
  const act = actEl.dataset.action;

  if (act === "close-modal") return closeModal();
  if (act === "jump-security") {
    uiState.subTabs.settings = "security";
    return navigateTo("settings", false);
  }
  if (act === "copy-connector") return doCopyConnector(actEl.dataset.client);
  if (act === "refresh-url") { await handleRpcAction("refresh_url"); toast("Endpoint URL refreshed", "success"); return; }
  if (act === "sync-qwen-cli") return doSyncQwenCli();
  if (act === "sync-qwen-desktop") return doSyncQwenDesktop();
  if (act === "launch-qwen-cli") {
    const r = await handleRpcAction("launch_qwen_cli");
    if (r?.status === "not_installed") toast(r.message, "warn");
    else if (r) toast("Launched Qwen Code CLI", "success");
    return;
  }
  if (act === "sync-claude") {
    const r = await handleRpcAction("sync_claude_code", { cloud: true });
    if (r) toast("Claude Code CLI MCP config synced", "success");
    return;
  }
  if (act === "launch-claude") return handleRpcAction("launch_claude_code", { cloud: true });
  if (act === "save-mc") {
    await handleRpcAction("save_mammouth_code", {
      model: document.getElementById("mc-model")?.value || "",
      api_key: document.getElementById("mc-key")?.value || "",
    });
    toast("Mammouth Code CLI saved", "success");
    return;
  }
  if (act === "launch-mc") return handleRpcAction("launch_mammouth_code");
  if (act === "open-console") { uiState.consoleOpen = true; renderConsole(); return; }
  if (act === "open-quickstart") {
    const res = await handleRpcAction("open_quickstart");
    if (res) {
      openModal("Defrostr AI Quickstart", `<pre class="mono" style="white-space:pre-wrap;">${esc(res.content)}</pre>`, `<button class="primary-btn" data-action="copy-raw" data-text="${esc(res.content)}">Copy Quickstart</button><button class="ghost-btn" data-action="close-modal">Close</button>`);
    }
    return;
  }
  if (act === "copy-raw") {
    await handleRpcAction("prompt_copy", { prompt: actEl.dataset.text || "" });
    toast("Copied to clipboard", "success");
    return;
  }
  if (act === "prompt-copy") {
    await handleRpcAction("prompt_copy", { prompt: actEl.dataset.text || "" });
    toast("Prompt copied", "success");
    return;
  }
  if (act === "prompt-send") {
    const res = await handleRpcAction("prompt_send", { prompt: actEl.dataset.text || "" });
    toast(res?.sent ? "Sent to active chat" : res?.message || "Copied to clipboard", res?.sent ? "success" : "info");
    return;
  }
  if (act === "kb-create") {
    const title = document.getElementById("kb-title")?.value.trim();
    if (!title) return toast("Enter a task title first.", "warn");
    const target = document.getElementById("kb-target")?.value || "active";
    clearDraftInputs(["kb-title", "kb-desc"]);
    await handleRpcAction("kanban_create", {
      title,
      description: document.getElementById("kb-desc")?.value || "",
      priority: document.getElementById("kb-prio")?.value || "medium",
      target: target === "active" ? "" : target,
    });
    toast("Task added", "success");
    return;
  }
  if (act === "kb-quick-dispatch") {
    const title = document.getElementById("kb-title")?.value.trim();
    const desc = document.getElementById("kb-desc")?.value.trim();
    const prompt = desc || title;
    if (!prompt) return toast("Enter a task title or prompt first.", "warn");
    const target = document.getElementById("kb-target")?.value || "active";
    clearDraftInputs(["kb-title", "kb-desc"]);
    const res = await handleRpcAction("tab_dispatch", { target, prompt, title: title || "" });
    if (res?.error) toast(res.error, "warn");
    else if (res?.sent) toast(`Sent to ${formatTargetLabel(res.target || target)} (${res.mode})`, "success");
    else if (res?.message) toast(res.message, "info");
    return;
  }
  if (act === "kb-inspect") {
    const tid = Number(actEl.dataset.id);
    const local = (uiState.data?.kanban || []).find((t) => Number(t.id) === tid);
    if (local) openKanbanInspectModal(local);
    else {
      const res = await handleRpcAction("kanban_get", { id: tid });
      if (res?.task && !res.task.error) openKanbanInspectModal(res.task);
    }
    return;
  }
  if (act === "kb-modal-save") {
    const tid = Number(actEl.dataset.id);
    const tgt = document.getElementById("kb-ed-target")?.value || "";
    const res = await handleRpcAction("kanban_update", {
      id: tid,
      title: document.getElementById("kb-ed-title")?.value || "",
      status: document.getElementById("kb-ed-status")?.value || "todo",
      priority: document.getElementById("kb-ed-prio")?.value || "medium",
      target: tgt === "active" ? "" : tgt,
      description: document.getElementById("kb-ed-desc")?.value || "",
    });
    if (res) {
      closeModal();
      toast(`Saved Task #${tid}`, "success");
    }
    return;
  }
  if (act === "kb-modal-send" || act === "kb-send-chat") {
    const tid = Number(actEl.dataset.id);
    const modalTarget = act === "kb-modal-send" ? document.getElementById("kb-ed-target")?.value : null;
    const modalDesc = act === "kb-modal-send" ? document.getElementById("kb-ed-desc")?.value : null;
    const selectedTarget = modalTarget || document.getElementById("kb-target")?.value || "";
    const res = await handleRpcAction("kanban_send_to_chat", {
      id: tid,
      target: selectedTarget || undefined,
      prompt: modalDesc ? splitCardPromptAndOutput(modalDesc).prompt : undefined,
    });
    if (act === "kb-modal-send") closeModal();
    if (res?.error) toast(res.error, "warn");
    else if (res?.sent) toast(`Task #${tid} dispatched to ${formatTargetLabel(res.target || selectedTarget || "chat")}`, "success");
    else if (res?.message) toast(res.message, "info");
    return;
  }
  if (act === "kb-save-mem") {
    const tid = Number(actEl.dataset.id);
    const res = await handleRpcAction("kanban_save_to_memory", { id: tid });
    if (res?.key) toast(`Saved Task #${tid} to Memory Vault (${res.key})`, "success");
    return;
  }
  if (act === "kb-move") return handleRpcAction("kanban_update", { id: Number(actEl.dataset.id), status: actEl.dataset.status });
  if (act === "kb-delete") return handleRpcAction("kanban_delete", { id: Number(actEl.dataset.id) });
  if (act === "kb-handoff") {
    const res = await handleRpcAction("kanban_handoff", { id: Number(actEl.dataset.id), include_description: true });
    if (res) {
      const targetOpts = chatTargetOptions(uiState.data || {});
      openModal(
        "Kanban Handoff Draft",
        `
          <textarea id="handoff-ta" rows="9">${esc(res.draft)}</textarea>
          <div class="field">
            <label for="handoff-target">Optional Target Chat Window</label>
            <select id="handoff-target">${targetOpts.map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("")}</select>
          </div>
        `,
        `<button class="ghost-btn" data-action="send-handoff-ta">Send to Chat</button><button class="primary-btn" data-action="copy-handoff-ta">Copy Draft</button><button class="ghost-btn" data-action="close-modal">Close</button>`
      );
    }
    return;
  }
  if (act === "send-handoff-ta") {
    const prompt = document.getElementById("handoff-ta")?.value || "";
    const target = document.getElementById("handoff-target")?.value || "active";
    if (!prompt.trim()) return toast("Handoff draft is empty.", "warn");
    const res = await handleRpcAction("tab_dispatch", { target, prompt, title: "Handoff" });
    closeModal();
    if (res?.error) toast(res.error, "warn");
    else if (res?.sent) toast(`Handoff sent to ${formatTargetLabel(res.target || target)}`, "success");
    return;
  }
  if (act === "copy-handoff-ta") {
    await handleRpcAction("prompt_copy", { prompt: document.getElementById("handoff-ta")?.value || "" });
    toast("Handoff draft copied", "success");
    return;
  }
  if (act === "kb-cleanup-modal") {
    const prev = await handleRpcAction("kanban_cleanup_preview", { days: 30 });
    const rows = prev?.rows || [];
    openModal(
      "Cleanup Completed Kanban Cards (>30 days)",
      rows.length ? rows.map((r) => `<div class="mono">#${r.id} ${esc(r.title)} (${esc(r.updated_at)})</div>`).join("") : `<p class="card-desc">No done cards older than 30 days found.</p>`,
      `<button class="ghost-btn" data-action="close-modal">Cancel</button>${rows.length ? `<button class="danger-btn" data-action="kb-cleanup-confirm">Delete ${rows.length} Cards</button>` : ""}`
    );
    return;
  }
  if (act === "kb-cleanup-confirm") {
    const res = await handleRpcAction("kanban_cleanup_delete", { days: 30 });
    closeModal();
    if (res) toast(`Deleted ${res.deleted} completed cards`, "success");
    return;
  }
  if (act === "sch-create") {
    const name = document.getElementById("sch-name")?.value.trim();
    const prompt = document.getElementById("sch-prompt")?.value.trim();
    if (!name || !prompt) return toast("Enter name and prompt.", "warn");
    clearDraftInputs(["sch-name", "sch-prompt"]);
    await handleRpcAction("scheduler_create", {
      name,
      prompt,
      interval_seconds: Number(document.getElementById("sch-int")?.value || 300),
      target: document.getElementById("sch-target")?.value || "mammouth_web",
    });
    toast("Scheduled task created", "success");
    return;
  }
  if (act === "sch-run") { await handleRpcAction("scheduler_run_now", { id: Number(actEl.dataset.id) }); toast("Triggered task run", "success"); return; }
  if (act === "sch-toggle") return handleRpcAction("scheduler_toggle", { id: Number(actEl.dataset.id), active: actEl.dataset.active === "1" });
  if (act === "sch-delete") return handleRpcAction("scheduler_delete", { id: Number(actEl.dataset.id) });
  if (act === "mem-save") {
    const key = document.getElementById("mem-key")?.value.trim();
    if (!key) return toast("Memory key required.", "warn");
    clearDraftInputs(["mem-key", "mem-val"]);
    await handleRpcAction("memory_save", {
      key,
      category: document.getElementById("mem-cat")?.value || "general",
      content: document.getElementById("mem-val")?.value || "",
    });
    toast("Memory saved", "success");
    return;
  }
  if (act === "mem-inspect") {
    const mem = (uiState.data?.memory || []).find((m) => m.key === actEl.dataset.key);
    if (mem) openMemoryInspectModal(mem);
    return;
  }
  if (act === "mem-copy") {
    const mem = (uiState.data?.memory || []).find((m) => m.key === actEl.dataset.key);
    await handleRpcAction("prompt_copy", { prompt: mem?.content || "" });
    toast("Memory copied to clipboard", "success");
    return;
  }
  if (act === "mem-modal-save") {
    const key = document.getElementById("mem-ed-key")?.value.trim();
    if (!key) return;
    const res = await handleRpcAction("memory_save", {
      key,
      category: document.getElementById("mem-ed-cat")?.value || "general",
      content: document.getElementById("mem-ed-val")?.value || "",
    });
    if (res) {
      closeModal();
      toast(`Saved memory '${key}'`, "success");
    }
    return;
  }
  if (act === "mem-delete") return handleRpcAction("memory_delete", { key: actEl.dataset.key });
  if (act === "set-profile") return handleRpcAction("set_tool_profile", { profile_id: actEl.dataset.id });
  if (act === "allowlist-save") {
    const selected = Array.from(document.querySelectorAll(".tool-allow-cb:checked")).map((el) => el.dataset.tool);
    await handleRpcAction("set_tool_allowlist", { allowlist: selected });
    toast(`Saved custom tool selection (${selected.length} tools)`, "success");
    return;
  }
  if (act === "allowlist-reset") {
    await handleRpcAction("set_tool_allowlist", { allowlist: null });
    toast("Reset to active profile defaults", "success");
    return;
  }
  if (act === "ssh-save") {
    const alias = document.getElementById("ssh-alias")?.value.trim();
    const host = document.getElementById("ssh-host")?.value.trim();
    if (!alias || !host) return toast("Alias and host required.", "warn");
    await handleRpcAction("ssh_save", {
      alias,
      host,
      username: document.getElementById("ssh-user")?.value || "root",
      port: Number(document.getElementById("ssh-port")?.value || 22),
      password: document.getElementById("ssh-pass")?.value || "",
    });
    toast("SSH host saved (DPAPI protected)", "success");
    return;
  }
  if (act === "ssh-open") return handleRpcAction("ssh_open", { alias: actEl.dataset.alias });
  if (act === "ssh-delete") return handleRpcAction("ssh_delete", { alias: actEl.dataset.alias });
  if (act === "reveal-token") {
    if (uiState.revealedToken !== null) {
      uiState.revealedToken = null;
      renderCurrentView();
    } else {
      const res = await handleRpcAction("reveal_token");
      if (res) {
        uiState.revealedToken = res.token || "";
        renderCurrentView();
      }
    }
    return;
  }
  if (act === "gen-token") {
    const res = await handleRpcAction("generate_token");
    if (res) {
      uiState.revealedToken = res.token || null;
      toast("Generated new Bearer API token", "success");
    }
    return;
  }
  if (act === "add-oauth-host") return commitDraftExtraHostInput();
  if (act === "remove-oauth-host") {
    uiState.draftExtraHosts = uiState.draftExtraHosts.filter((h) => h !== actEl.dataset.host);
    renderCurrentView();
    return;
  }
  if (act === "pick-workspace") return handleRpcAction("pick_workspace_folder");
  if (act === "grant-consent") { await handleRpcAction("grant_screen_consent"); toast("Screen capture consent granted for session", "success"); return; }
  if (act === "save-security") {
    commitDraftExtraHostInput();
    const res = await handleRpcAction("save_security", {
      enforce_auth: document.getElementById("sec-enforce-auth")?.checked,
      allow_query_token: document.getElementById("sec-query-token")?.checked,
      extra_oauth_redirect_hosts: uiState.draftExtraHosts,
      workspace_root: document.getElementById("sec-workspace")?.value,
      enforce_workspace_sandbox: document.getElementById("sec-sandbox")?.checked,
      protect_secret_files: document.getElementById("sec-secret-shield")?.checked,
      allow_admin_shell: document.getElementById("sec-admin-shell")?.checked,
      allow_shell_downloads: document.getElementById("sec-shell-dl")?.checked,
      require_screen_consent: document.getElementById("sec-screen-consent")?.checked,
      enable_tls: document.getElementById("sec-tls")?.checked,
      expose_tool_annotations: document.getElementById("sec-annotations")?.checked,
      auto_track_chat_tasks: document.getElementById("sec-auto-track")?.checked,
    });
    if (res?.invalid_hosts?.length) {
      toast(`Saved, rejected invalid OAuth hosts: ${res.invalid_hosts.join(", ")}`, "warn");
    } else if (res) {
      toast("Security & OAuth settings saved", "success");
    }
    return;
  }
  if (act === "save-network") {
    const hidden = Array.from(document.querySelectorAll(".vis-builtin-app")).filter((el) => !el.checked).map((el) => el.dataset.app);
    const existingNonWebHidden = (uiState.data?.ui?.hidden_shortcuts || []).filter((k) => !document.querySelector(`.vis-builtin-app[data-app="${CSS.escape(k)}"]`));
    const res = await handleRpcAction("save_network_ui", {
      host: document.getElementById("net-host")?.value,
      port: Number(document.getElementById("net-port")?.value || 8742),
      endpoint_path: document.getElementById("net-path")?.value,
      tunnel_mode: document.getElementById("net-tunnel")?.value,
      custom_public_url: document.getElementById("net-custom-url")?.value,
      auto_tunnel: document.getElementById("net-auto-tunnel")?.checked,
      auto_start_server: document.getElementById("net-auto-start")?.checked,
      appearance_mode: document.getElementById("net-theme")?.value,
      modern_ui: document.getElementById("net-modern-ui")?.checked,
      startup_tab: document.getElementById("net-startup")?.value,
      provider_tabs: {
        chatgpt: document.getElementById("vis-cg")?.checked,
        claude: document.getElementById("vis-cl")?.checked,
        gemini: document.getElementById("vis-gm")?.checked,
        mammouth: document.getElementById("vis-mm")?.checked,
      },
      hidden_shortcuts: [...existingNonWebHidden, ...hidden],
    });
    if (res) toast("Network & UI settings saved", "success");
    return;
  }
  if (act === "check-updates") { await handleRpcAction("check_updates"); toast("Checking for updates...", "info"); return; }
  if (act === "hub-add-modal") return openHubEditorModal(null);
  if (act === "hub-edit-modal") {
    const entry = (uiState.data?.agent_hub?.agents || []).find((a) => a.id === actEl.dataset.id);
    if (entry) openHubEditorModal(entry);
    return;
  }
  if (act === "hub-save") {
    const res = await handleRpcAction("agent_hub_save", {
      original_id: document.getElementById("hub-orig-id")?.value || null,
      entry: {
        type: document.getElementById("hub-type")?.value || "agent",
        name: document.getElementById("hub-name")?.value || "",
        url: document.getElementById("hub-url")?.value || "",
        sign_in_command: document.getElementById("hub-cmd")?.value || "",
      },
    });
    if (res) {
      closeModal();
      toast("Agent Hub entry saved", "success");
    }
    return;
  }
  if (act === "hub-delete") { await handleRpcAction("agent_hub_remove", { id: actEl.dataset.id }); toast("Removed entry", "success"); return; }
  if (act === "hub-signin") { await handleRpcAction("agent_hub_sign_in", { id: actEl.dataset.id }); toast("Running sign-in command...", "info"); }
});

document.addEventListener("change", (ev) => {
  if (ev.target.classList.contains("mod-toggle")) {
    handleRpcAction("set_module_enabled", { module: ev.target.dataset.module, enabled: ev.target.checked });
  } else if (ev.target.id === "hub-enabled-cb") {
    handleRpcAction("save_network_ui", { provider_tabs: { agent_hub: ev.target.checked } });
  }
});

document.addEventListener("input", (ev) => {
  if (ev.target.id === "tool-search") {
    uiState.toolQuery = ev.target.value;
    renderCurrentView();
  } else if (ev.target.id === "mem-search") {
    uiState.memQuery = ev.target.value;
    renderCurrentView();
  } else if (ev.target.id === "kb-search") {
    uiState.kbQuery = ev.target.value;
    renderCurrentView();
  } else if (ev.target.id === "palette-input") {
    uiState.paletteIdx = 0;
    renderPaletteList();
  }
});

document.addEventListener("keydown", (ev) => {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
    ev.preventDefault();
    if (uiState.paletteOpen) closePalette();
    else openPalette(uiState.mode === "rail" ? uiState.data?.ui?.active_tab : null);
    return;
  }
  const modal = document.getElementById("modal-backdrop");
  if (ev.key === "Escape" && modal && !modal.classList.contains("hidden")) {
    closeModal();
    return;
  }
  if (uiState.paletteOpen) {
    const list = document.getElementById("palette-list");
    const cmds = list._cmds || [];
    if (ev.key === "Escape") { closePalette(true); return; }
    if (ev.key === "ArrowDown" && cmds.length) { ev.preventDefault(); uiState.paletteIdx = (uiState.paletteIdx + 1) % cmds.length; renderPaletteList(); return; }
    if (ev.key === "ArrowUp" && cmds.length) { ev.preventDefault(); uiState.paletteIdx = (uiState.paletteIdx - 1 + cmds.length) % cmds.length; renderPaletteList(); return; }
    if (ev.key === "Enter" && cmds[uiState.paletteIdx]) {
      ev.preventDefault();
      const cmd = cmds[uiState.paletteIdx];
      closePalette(false);
      cmd.run();
    }
    return;
  }
  if (ev.key === "Enter" && ev.target.id === "sec-oauth-host-input") {
    ev.preventDefault();
    commitDraftExtraHostInput();
  }
});

const brandImg = document.getElementById("brand-logo-img");
if (brandImg) {
  brandImg.addEventListener("error", () => {
    const parent = brandImg.parentElement;
    if (parent) {
      brandImg.remove();
      const fallback = document.createElement("span");
      fallback.className = "brand-fallback-letter";
      fallback.textContent = "D";
      parent.appendChild(fallback);
    }
  });
}

document.getElementById("btn-collapse-rail").addEventListener("click", () => handleRpcAction("toggle_rail"));
document.getElementById("btn-cmd-palette").addEventListener("click", () => openPalette(uiState.mode === "rail" ? uiState.data?.ui?.active_tab : null));
document.getElementById("btn-rail-server").addEventListener("click", () => handleRpcAction("toggle_server"));
document.getElementById("btn-topbar-server").addEventListener("click", () => handleRpcAction("toggle_server"));
document.getElementById("topbar-endpoint-pill").addEventListener("click", () => doCopyConnector("url"));
document.getElementById("topbar-profile-select").addEventListener("change", (ev) => handleRpcAction("set_tool_profile", { profile_id: ev.target.value }));
document.getElementById("btn-topbar-screenshot").addEventListener("click", async () => {
  const res = await handleRpcAction("take_screenshot");
  if (res?.path) toast(`Screenshot copied: ${res.path}`, "success");
});
document.getElementById("btn-topbar-theme").addEventListener("click", toggleThemeNow);
document.getElementById("btn-rail-zen").addEventListener("click", () => handleRpcAction("toggle_zen"));
document.getElementById("btn-rail-console").addEventListener("click", () => {
  if (uiState.mode === "rail") navigateTo("overview", false);
  uiState.consoleOpen = !uiState.consoleOpen;
  renderConsole();
});
document.getElementById("btn-toggle-console").addEventListener("click", () => { uiState.consoleOpen = !uiState.consoleOpen; renderConsole(); });
document.getElementById("btn-clear-logs").addEventListener("click", () => handleRpcAction("clear_logs"));
document.getElementById("btn-copy-logs").addEventListener("click", () => {
  const txt = document.getElementById("console-output").innerText || "";
  handleRpcAction("prompt_copy", { prompt: txt });
  toast("Console logs copied", "success");
});
document.getElementById("btn-modal-close").addEventListener("click", closeModal);
document.getElementById("modal-backdrop").addEventListener("click", (ev) => { if (ev.target.id === "modal-backdrop") closeModal(); });
document.getElementById("palette-backdrop").addEventListener("click", (ev) => { if (ev.target.id === "palette-backdrop") closePalette(true); });

setInterval(() => {
  if (uiState.mode !== "full" || uiState.activeView !== "overview" || !uiState.data) return;
  rpc("get_telemetry")
    .then((tel) => {
      if (!tel || typeof tel !== "object") return;
      uiState.data.telemetry = tel;
      const cpuRam = document.getElementById("kpi-cpu-ram");
      if (cpuRam) {
        const c = Number(tel.cpu_percent ?? 0).toFixed(1);
        const r = Number(tel.ram_percent ?? 0).toFixed(1);
        cpuRam.innerHTML = `${c}% <span style="font-size:12px; font-weight:600; color:var(--text-muted);">CPU · ${r}% RAM</span>`;
      }
      const bar = document.getElementById("kpi-cpu-bar");
      if (bar) bar.style.width = `${Math.min(100, Number(tel.cpu_percent ?? 0))}%`;
      const upEl = document.getElementById("kpi-uptime");
      if (upEl && uiState.data.server?.running) {
        upEl.textContent = `Bridge uptime ${formatUptime(tel.uptime_sec)}`;
      }
    })
    .catch(() => {});
}, 3000);

rpc("get_state").then(applyServerState).catch(() => {});
