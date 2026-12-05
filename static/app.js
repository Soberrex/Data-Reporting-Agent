"use strict";

const el = (id) => document.getElementById(id);

const rail = el("rail");
const railIdle = el("rail-idle");
const briefing = el("briefing");

let stageCount = 0;
let lastRun = null;

/* ---------- formatting ---------- */

// Raw aggregates arrive as full float precision (78.50166666666667), which
// is noise in a readout. Trim without touching the underlying value.
function fmt(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number" && !Number.isInteger(value)) {
    return value.toFixed(2);
  }
  const text = String(value);
  // Collapse midnight timestamps to plain dates.
  const date = text.match(/^(\d{4}-\d{2}-\d{2})[ T]00:00:00/);
  return date ? date[1] : text;
}

const isNum = (v) => typeof v === "number" && !Number.isNaN(v);

/* ---------- pipeline rail ---------- */

function resetRail() {
  stageCount = 0;
  rail.innerHTML = "";
  railIdle.hidden = true;
  briefing.hidden = true;
  el("chart-empty").hidden = true;
  Plotly.purge("chart");
  el("table").innerHTML = "";
  el("sql").textContent = "—";
  el("audit").innerHTML = "";
  el("verdicts").querySelectorAll(".error-note").forEach((n) => n.remove());
}

function addStage(stage) {
  stageCount += 1;
  const li = document.createElement("li");
  li.className = "stage";
  if (stage.status === "error") li.classList.add("is-error");
  if (stage.status === "anomaly") li.classList.add("is-anomaly");
  if (stage.attempt > 1) li.classList.add("is-retry");

  const index = document.createElement("div");
  index.className = "stage-index";
  index.textContent = String(stageCount).padStart(2, "0");

  const label = document.createElement("div");
  label.className = "stage-label";
  label.textContent = stage.label || stage.node;

  const detail = document.createElement("div");
  detail.className = "stage-detail";
  detail.textContent = stage.error ? stage.error.split("\n")[0] : (stage.detail || "");

  li.append(index, label, detail);

  if (stage.attempt > 1) {
    const arc = document.createElement("span");
    arc.className = "retry-arc";
    arc.textContent = "↺ self-heal · attempt " + stage.attempt;
    li.append(arc);
  }

  if (stage.node === "critic" && stage.status === "ok") {
    const pass = document.createElement("span");
    pass.className = "badge badge-pass";
    pass.textContent = "guardrail pass";
    li.append(pass);
    if (stage.limit_injected) {
      const lim = document.createElement("span");
      lim.className = "badge badge-limit";
      lim.textContent = "limit 1000 added";
      li.append(document.createTextNode(" "), lim);
    }
  }

  if (stage.status === "error" && stage.retry_count < stage.max_retries) {
    const arc = document.createElement("span");
    arc.className = "retry-arc";
    arc.textContent = "↩ returning to generator";
    li.append(arc);
  }

  rail.append(li);

  if (stage.node === "critic" && stage.status === "ok") {
    renderTable(stage.columns, stage.rows, null);
    el("sql").textContent = stage.sanitized_sql || "—";
  }
}

/* ---------- results ---------- */

function renderTable(columns, rows, anomalyStamps) {
  const table = el("table");
  table.innerHTML = "";
  if (!columns || !columns.length) return;

  const head = table.createTHead().insertRow();
  columns.forEach((c) => {
    const th = document.createElement("th");
    th.textContent = c;
    head.append(th);
  });

  const body = table.createTBody();
  rows.forEach((row) => {
    const tr = body.insertRow();
    const stamped = (anomalyStamps || []).some((s) =>
      row.some((cell) => String(cell) === String(s))
    );
    if (stamped) tr.className = "is-anomaly";
    row.forEach((cell) => {
      const td = tr.insertCell();
      td.textContent = fmt(cell);
      if (isNum(cell)) td.className = "num";
    });
  });
}

function renderChart(spec, anomaly) {
  const host = el("chart");
  if (!spec || !spec.data || !spec.data.length) {
    Plotly.purge(host);
    el("chart-empty").hidden = false;
    el("chart-empty").textContent = "This result has no numeric column to plot.";
    return;
  }
  el("chart-empty").hidden = true;

  const data = JSON.parse(JSON.stringify(spec.data));
  const layout = Object.assign({}, spec.layout, {
    font: { color: "#8B95A5", family: "JetBrains Mono, monospace", size: 11 },
    paper_bgcolor: "#111827",
    plot_bgcolor: "#1F2937",
    showlegend: false,
    hoverlabel: { bgcolor: "#1F2937", bordercolor: "#2A3340",
                  font: { family: "JetBrains Mono, monospace" } },
  });

  // Mark each flagged point on the series itself, so the anomaly is visible
  // in the chart rather than only named in the summary.
  const flagged = (anomaly && anomaly.anomalies) || [];
  if (flagged.length && data[0] && data[0].x) {
    const xs = data[0].x.map(String);
    const points = { x: [], y: [], text: [] };
    flagged.forEach((a) => {
      const i = xs.findIndex((x) => x === String(a.timestamp));
      if (i >= 0) {
        points.x.push(data[0].x[i]);
        points.y.push(data[0].y[i]);
        points.text.push("z " + a.z_score + " · " + a.deviation_pct + "%");
      }
    });
    if (points.x.length) {
      data.push({
        x: points.x, y: points.y, text: points.text,
        type: "scatter", mode: "markers", hoverinfo: "text",
        marker: { color: "#D98A2B", size: 13, symbol: "circle-open",
                  line: { width: 2.5, color: "#D98A2B" } },
      });
      layout.annotations = points.x.map((x, i) => ({
        x: x, y: points.y[i], text: flagged[i].type.toLowerCase() + " " +
             flagged[i].deviation_pct + "%",
        font: { color: "#D98A2B", family: "JetBrains Mono, monospace", size: 10 },
        showarrow: true, arrowhead: 0, arrowcolor: "#D98A2B", ax: 0, ay: -34,
      }));
    }
  }

  Plotly.newPlot(host, data, layout, {
    displayModeBar: false, responsive: true,
  });
}

function renderAudit(audit, generations) {
  const dl = el("audit");
  dl.innerHTML = "";
  const rows = [
    ["Status", audit.status],
    ["Guardrail", audit.guardrail_status],
    ["Tables used", (audit.tables_used || []).join(", ")],
    ["Rows returned", audit.rows_scanned],
    ["Query latency", audit.execution_latency_ms != null ? audit.execution_latency_ms + " ms" : ""],
    ["SQL attempts", generations],
    ["Self-heal retries", audit.retry_count],
    ["Result check", audit.result_verification],
  ];
  rows.forEach(([k, v]) => {
    if (v === undefined || v === null || v === "") return;
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = String(v);
    dl.append(dt, dd);
  });

  const note = document.createElement("p");
  note.className = "audit-note";
  note.textContent =
    "The guardrail proves this query was read-only and row-bounded. It does " +
    "not check that the SQL answers the question asked, so the figures above " +
    "are not independently verified.";
  dl.append(note);
}

function renderBriefing(summary, anomaly) {
  briefing.innerHTML = "";
  briefing.hidden = false;
  if (anomaly && anomaly.anomalies && anomaly.anomalies.length) {
    const a = anomaly.anomalies[0];
    const line = document.createElement("span");
    line.className = "alert";
    line.textContent =
      "Anomaly · " + fmt(a.timestamp) + " · observed " +
      fmt(a.observed_value) + " vs baseline " + anomaly.baseline_mean +
      " (" + a.deviation_pct + "%, z " + a.z_score + ")";
    briefing.append(line);
  }
  // The summary repeats the table verbatim; the headline is what matters here.
  const text = document.createElement("div");
  text.textContent = summary.split("**Top Findings:**")[0]
    .replace(/\*\*/g, "")
    .replace(/🚨/g, "")
    .trim();
  briefing.append(text);
}

/* ---------- streaming ---------- */

async function ask(question) {
  const button = el("run");
  button.disabled = true;
  resetRail();

  try {
    const res = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question }),
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE frames are separated by a blank line; keep any partial tail.
      const frames = buffer.split("\n\n");
      buffer = frames.pop();

      for (const frame of frames) {
        const evMatch = frame.match(/^event: (.+)$/m);
        const dataMatch = frame.match(/^data: (.+)$/m);
        if (!evMatch || !dataMatch) continue;
        handle(evMatch[1], JSON.parse(dataMatch[1]));
      }
    }
  } catch (err) {
    showError("Could not reach the agent: " + err.message);
  } finally {
    button.disabled = false;
  }
}

function handle(event, payload) {
  if (event === "start") {
    el("meta-model").textContent = payload.model;
  } else if (event === "stage") {
    addStage(payload);
  } else if (event === "done") {
    lastRun = payload;
    const stamps = ((payload.anomaly && payload.anomaly.anomalies) || [])
      .map((a) => a.timestamp);
    renderTable(payload.columns, payload.rows, stamps);
    renderChart(payload.chart, payload.anomaly);
    renderAudit(payload.audit || {}, payload.generations);
    renderBriefing(payload.summary || "", payload.anomaly);
    el("sql").textContent = payload.sql || "—";
  } else if (event === "failed") {
    showError(payload.error);
  }
}

function showError(message) {
  const note = document.createElement("div");
  note.className = "error-note";
  note.textContent = message;
  rail.append(note);
}

/* ---------- guardrail probe ---------- */

async function probe(sql) {
  const button = el("probe-run");
  button.disabled = true;
  try {
    const res = await fetch("/api/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql: sql }),
    });
    const verdict = await res.json();

    const row = document.createElement("div");
    row.className = "verdict " + (verdict.valid ? "is-allowed" : "is-blocked");

    const tag = document.createElement("span");
    tag.className = "verdict-tag";
    tag.textContent = verdict.valid ? "allowed" : "blocked";

    const body = document.createElement("div");
    body.className = "verdict-body";
    const line = document.createElement("div");
    line.className = "verdict-sql";
    line.textContent = sql;
    const msg = document.createElement("div");
    msg.className = "verdict-msg";
    msg.textContent = verdict.valid
      ? "Read-only SELECT. Rewritten as: " + verdict.sanitized_sql
      : verdict.error_type + " · " + verdict.message;
    body.append(line, msg);

    row.append(tag, body);
    el("verdicts").prepend(row);
  } catch (err) {
    showError("Guardrail check failed: " + err.message);
  } finally {
    button.disabled = false;
  }
}

/* ---------- wiring ---------- */

el("ask-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const question = el("question").value.trim();
  if (question) ask(question);
});

el("probe-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const sql = el("probe-sql").value.trim();
  if (sql) probe(sql);
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.remove("is-active");
      t.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("is-active"));
    tab.classList.add("is-active");
    tab.setAttribute("aria-selected", "true");
    el("panel-" + tab.dataset.panel).classList.add("is-active");
    if (tab.dataset.panel === "chart" && lastRun) {
      Plotly.Plots.resize(el("chart"));
    }
  });
});

fetch("/api/presets")
  .then((r) => r.json())
  .then((presets) => {
    const host = el("presets");
    presets.forEach((p) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "preset";
      b.textContent = p.label;
      b.addEventListener("click", () => {
        el("question").value = p.question;
        ask(p.question);
      });
      host.append(b);
    });
  })
  .catch(() => {});
