from __future__ import annotations


def dashboard_html() -> str:
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LLM Outer Loop</title>
  <style>
    :root {
      --bg: #0e0f12;
      --panel: rgba(23, 25, 31, 0.92);
      --panel-2: rgba(30, 33, 41, 0.88);
      --line: rgba(246, 194, 94, 0.18);
      --line-strong: rgba(246, 194, 94, 0.45);
      --text: #f6ecd7;
      --muted: #b8a98a;
      --accent: #f6c25e;
      --accent-2: #ff8d41;
      --good: #7fd89a;
      --bad: #ff9078;
      --shadow: 0 22px 60px rgba(0, 0, 0, 0.35);
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: "Iowan Old Style", "Palatino Linotype", serif;
      background:
        radial-gradient(circle at top left, rgba(246, 194, 94, 0.14), transparent 33%),
        radial-gradient(circle at top right, rgba(255, 141, 65, 0.14), transparent 28%),
        linear-gradient(160deg, #0b0c0f, #12141a 45%, #0d0f14);
      color: var(--text);
      letter-spacing: 0.01em;
    }

    body::before {
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background:
        linear-gradient(rgba(255,255,255,0.015) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.015) 1px, transparent 1px);
      background-size: 28px 28px;
      mask-image: linear-gradient(180deg, rgba(0,0,0,0.9), transparent 90%);
    }

    .shell {
      max-width: 1360px;
      margin: 0 auto;
      padding: 28px 18px 40px;
    }

    .hero {
      display: grid;
      grid-template-columns: 2.2fr 1fr;
      gap: 16px;
      margin-bottom: 18px;
    }

    .card {
      background: var(--panel);
      border: 1px solid var(--line);
      box-shadow: var(--shadow);
      backdrop-filter: blur(10px);
      border-radius: 18px;
      overflow: hidden;
    }

    .hero-main {
      padding: 24px 24px 22px;
      position: relative;
    }

    .hero-main::after {
      content: "";
      position: absolute;
      inset: auto -22px -40px auto;
      width: 140px;
      height: 140px;
      border-radius: 24px;
      background: linear-gradient(180deg, rgba(246,194,94,0.3), rgba(255,141,65,0.06));
      transform: rotate(18deg);
      filter: blur(2px);
    }

    .eyebrow {
      color: var(--accent);
      text-transform: uppercase;
      font-size: 12px;
      letter-spacing: 0.28em;
      margin-bottom: 12px;
    }

    h1 {
      margin: 0;
      font-size: clamp(32px, 6vw, 56px);
      line-height: 0.95;
      max-width: 10ch;
    }

    .sub {
      margin-top: 12px;
      max-width: 54ch;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.6;
    }

    .summary {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
      padding: 18px;
    }

    .metric {
      padding: 16px;
      border-radius: 16px;
      border: 1px solid var(--line);
      background: var(--panel-2);
      min-height: 110px;
    }

    .metric-label {
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.16em;
    }

    .metric-value {
      margin-top: 10px;
      font-size: 34px;
      line-height: 1;
    }

    .status-row {
      margin-top: 10px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      color: var(--muted);
      font-size: 13px;
    }

    .content {
      display: grid;
      grid-template-columns: 1.45fr 0.95fr;
      gap: 16px;
    }

    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 16px 18px;
      border-bottom: 1px solid var(--line);
      background: linear-gradient(180deg, rgba(246,194,94,0.05), transparent);
    }

    .section-head h2 {
      margin: 0;
      font-size: 20px;
    }

    .section-body {
      padding: 18px;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      border-radius: 999px;
      border: 1px solid var(--line-strong);
      padding: 7px 12px;
      color: var(--accent);
      font-size: 12px;
      letter-spacing: 0.12em;
      text-transform: uppercase;
    }

    .list {
      display: grid;
      gap: 12px;
    }

    .task {
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 15px;
      background: rgba(18, 20, 26, 0.85);
      transition: transform 180ms ease, border-color 180ms ease;
    }

    .task:hover {
      transform: translateY(-2px);
      border-color: var(--line-strong);
    }

    .task-top {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 10px;
    }

    .task-id {
      font-family: "Courier New", monospace;
      font-size: 13px;
      letter-spacing: 0.08em;
      color: var(--accent);
    }

    .task-status {
      font-family: "Courier New", monospace;
      font-size: 12px;
      text-transform: uppercase;
      color: var(--muted);
    }

    .task-desc {
      margin: 0;
      font-size: 18px;
      line-height: 1.35;
    }

    .task-meta {
      margin-top: 10px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px 12px;
      color: var(--muted);
      font-size: 13px;
    }

    .task-actions {
      margin-top: 14px;
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }

    button {
      appearance: none;
      border: 1px solid var(--line-strong);
      background: linear-gradient(180deg, rgba(246,194,94,0.18), rgba(246,194,94,0.08));
      color: var(--text);
      border-radius: 999px;
      padding: 9px 14px;
      font-size: 13px;
      cursor: pointer;
      transition: transform 140ms ease, border-color 140ms ease, background 140ms ease;
    }

    button:hover { transform: translateY(-1px); }
    button.secondary {
      background: transparent;
      color: var(--muted);
    }
    button.danger {
      border-color: rgba(255,144,120,0.5);
      background: linear-gradient(180deg, rgba(255,144,120,0.18), rgba(255,144,120,0.08));
      color: var(--bad);
    }

    textarea, pre {
      width: 100%;
      border-radius: 16px;
      border: 1px solid var(--line);
      background: rgba(14, 15, 18, 0.9);
      color: var(--text);
      font-family: "Courier New", monospace;
    }

    textarea {
      min-height: 280px;
      resize: vertical;
      padding: 16px;
      font-size: 13px;
      line-height: 1.55;
    }

    pre {
      margin: 0;
      padding: 14px;
      min-height: 136px;
      overflow: auto;
      font-size: 12px;
      line-height: 1.5;
      color: #d8d0be;
    }

    .stack {
      display: grid;
      gap: 16px;
    }

    .small {
      color: var(--muted);
      font-size: 13px;
      line-height: 1.6;
    }

    .notice-good { color: var(--good); }
    .notice-bad { color: var(--bad); }

    @media (max-width: 980px) {
      .hero, .content { grid-template-columns: 1fr; }
      .summary { grid-template-columns: 1fr 1fr; }
    }

    @media (max-width: 640px) {
      .summary { grid-template-columns: 1fr; }
      .shell { padding: 18px 12px 30px; }
      .hero-main { padding: 20px 18px; }
      .section-body { padding: 14px; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <article class="card hero-main">
        <div class="eyebrow">Single Project Orchestrator</div>
        <h1>LLM Outer Loop</h1>
        <p class="sub">围绕一份 task.json 持续同步、调度、执行与恢复。页面每 2 秒刷新一次，并保留最近执行尾日志与整份任务文件替换入口。</p>
      </article>
      <aside class="card summary" id="summary"></aside>
    </section>

    <section class="content">
      <article class="card">
        <div class="section-head">
          <h2>任务总览</h2>
          <button class="secondary" onclick="syncNow()">立即同步</button>
        </div>
        <div class="section-body">
          <div class="list" id="task-list"></div>
        </div>
      </article>

      <div class="stack">
        <article class="card">
          <div class="section-head">
            <h2>任务文件</h2>
            <span class="pill" id="task-file-meta">读取中</span>
          </div>
          <div class="section-body">
            <textarea id="task-file-input" spellcheck="false"></textarea>
            <div class="task-actions">
              <button onclick="replaceTaskFile()">替换 task.json</button>
              <button class="secondary" onclick="loadTaskFile()">重新载入</button>
            </div>
            <p class="small" id="task-file-error"></p>
          </div>
        </article>

        <article class="card">
          <div class="section-head">
            <h2>最近运行</h2>
            <span class="pill" id="run-count">0 Runs</span>
          </div>
          <div class="section-body stack" id="run-list"></div>
        </article>
      </div>
    </section>
  </div>

  <script>
    async function fetchJSON(url, options) {
      const response = await fetch(url, options);
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: response.statusText }));
        throw new Error(payload.detail || response.statusText);
      }
      return response.json();
    }

    function renderSummary(summary) {
      const counts = summary.counts || {};
      const totalRunning = counts.running || 0;
      const syncError = summary.task_file.last_error || "";
      document.getElementById("summary").innerHTML = `
        <div class="metric">
          <div class="metric-label">Active Tasks</div>
          <div class="metric-value">${summary.active_tasks}</div>
          <div class="status-row">${Object.entries(counts).map(([key, value]) => `<span>${key}: ${value}</span>`).join("") || "<span>暂无任务</span>"}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Running</div>
          <div class="metric-value">${totalRunning}</div>
          <div class="status-row">
            <span>上次同步：${summary.task_file.last_sync_at || "未同步"}</span>
            <span class="${syncError ? "notice-bad" : "notice-good"}">${syncError ? "存在同步错误" : "同步正常"}</span>
          </div>
        </div>
      `;
    }

    function renderTasks(tasks) {
      const container = document.getElementById("task-list");
      if (!tasks.length) {
        container.innerHTML = '<div class="small">当前没有活跃任务。</div>';
        return;
      }
      container.innerHTML = tasks.map((task) => `
        <section class="task">
          <div class="task-top">
            <div class="task-id">${task.id}</div>
            <div class="task-status">${task.status}</div>
          </div>
          <p class="task-desc">${escapeHtml(task.description)}</p>
          <div class="task-meta">
            <span>priority ${task.priority}</span>
            <span>depends_on ${task.depends_on.length ? task.depends_on.join(", ") : "-"}</span>
            <span>retry ${task.retry_count}</span>
          </div>
          <div class="task-meta">${task.finish_criteria}</div>
          ${task.last_error ? `<div class="task-meta notice-bad">${escapeHtml(task.last_error)}</div>` : ""}
          <div class="task-actions">
            ${task.status === "running" ? `<button class="danger" onclick="cancelTask('${task.id}')">停止</button>` : ""}
            ${["failed", "cancelled"].includes(task.status) ? `<button onclick="retryTask('${task.id}')">重试</button>` : ""}
          </div>
        </section>
      `).join("");
    }

    function renderRuns(runs) {
      document.getElementById("run-count").textContent = `${runs.length} Runs`;
      const container = document.getElementById("run-list");
      if (!runs.length) {
        container.innerHTML = '<div class="small">当前没有运行记录。</div>';
        return;
      }
      container.innerHTML = runs.map((run) => `
        <section class="task">
          <div class="task-top">
            <div class="task-id">${run.task_id} / #${run.run_number}</div>
            <div class="task-status">${run.status}</div>
          </div>
          <div class="task-meta">
            <span>started ${run.started_at}</span>
            <span>exit ${run.exit_code === null ? "-" : run.exit_code}</span>
          </div>
          <pre>${escapeHtml((run.stdout_tail || "").trim() || "(stdout 空)")}</pre>
          <pre>${escapeHtml((run.stderr_tail || "").trim() || "(stderr 空)")}</pre>
        </section>
      `).join("");
    }

    async function loadTaskFile() {
      const payload = await fetchJSON("/api/task-file");
      document.getElementById("task-file-input").value = payload.content;
      document.getElementById("task-file-meta").textContent = payload.state.last_hash ? payload.state.last_hash.slice(0, 10) : "未同步";
      document.getElementById("task-file-error").textContent = payload.state.last_error || "";
      document.getElementById("task-file-error").className = `small ${payload.state.last_error ? "notice-bad" : ""}`;
    }

    async function refresh() {
      const [summary, tasks, runs] = await Promise.all([
        fetchJSON("/api/summary"),
        fetchJSON("/api/tasks"),
        fetchJSON("/api/runs?limit=8"),
      ]);
      renderSummary(summary);
      renderTasks(tasks);
      renderRuns(runs);
    }

    async function replaceTaskFile() {
      const raw = document.getElementById("task-file-input").value;
      await fetchJSON("/api/task-file/replace", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: raw }),
      });
      await Promise.all([refresh(), loadTaskFile()]);
    }

    async function retryTask(taskId) {
      await fetchJSON(`/api/tasks/${taskId}/retry`, { method: "POST" });
      await refresh();
    }

    async function cancelTask(taskId) {
      await fetchJSON(`/api/tasks/${taskId}/cancel`, { method: "POST" });
      await refresh();
    }

    async function syncNow() {
      await fetchJSON("/api/sync", { method: "POST" });
      await Promise.all([refresh(), loadTaskFile()]);
    }

    function escapeHtml(text) {
      return String(text)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
    }

    async function boot() {
      await Promise.all([refresh(), loadTaskFile()]);
      setInterval(refresh, 2000);
    }

    boot().catch((error) => {
      document.body.innerHTML = `<pre>${escapeHtml(error.message)}</pre>`;
    });
  </script>
</body>
</html>
"""

