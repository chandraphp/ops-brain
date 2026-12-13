const $ = (selector) => document.querySelector(selector);

function setText(selector, value) {
  const element = $(selector);
  if (element) element.textContent = value;
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Dashboard request failed: ${response.status}`);
  return response.json();
}

function drawChart(activity) {
  const canvas = $("#activityChart");
  if (!canvas) return;

  const ratio = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width * ratio;
  canvas.height = rect.height * ratio;

  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  const width = rect.width;
  const height = rect.height;
  const padding = { left: 42, right: 42, top: 12, bottom: 28 };
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;

  context.clearRect(0, 0, width, height);
  context.font = "10px Avenir Next, Trebuchet MS, sans-serif";
  context.fillStyle = "#9da39d";
  context.strokeStyle = "rgba(255,255,255,.07)";
  context.lineWidth = 1;

  for (let index = 0; index <= 4; index += 1) {
    const y = padding.top + (plotHeight * index / 4);
    context.beginPath();
    context.moveTo(padding.left, y);
    context.lineTo(width - padding.right, y);
    context.stroke();
  }

  const labels = activity.labels;
  for (let index = 0; index < labels.length; index += 4) {
    const x = padding.left + (plotWidth * index / (labels.length - 1));
    context.fillText(labels[index].replace(":00", ""), x - 6, height - 7);
  }

  function drawSeries(values, maxValue, color) {
    context.beginPath();
    context.strokeStyle = color;
    context.lineWidth = 2;
    values.forEach((value, index) => {
      const x = padding.left + (plotWidth * index / (values.length - 1));
      const y = padding.top + plotHeight - (value / maxValue * plotHeight);
      if (index === 0) {
        context.moveTo(x, y);
      } else {
        context.lineTo(x, y);
      }
    });
    context.stroke();
  }

  drawSeries(activity.error_rate, 6, "#e66d62");
  drawSeries(activity.latency_ms, 350, "#c8ef58");
}

async function loadSummary() {
  const summary = await getJson("/api/dashboard/summary");
  setText("#openIncidents", summary.open_incidents);
  setText("#mttr", `${summary.mttr_minutes}m`);
  setText("#availability", `${summary.availability}%`);
  setText("#sources", summary.evidence_sources);
  setText("#severityTotal", Object.values(summary.severity_counts).reduce((sum, value) => sum + value, 0));

  const colors = { critical: "#e66d62", high: "#f2ba6f", medium: "#57b9b2", low: "#c8ef58" };
  $("#severityList").innerHTML = Object.entries(summary.severity_counts).map(([name, value]) => `
    <div class="severity-row"><i style="background:${colors[name]}"></i><span>${name}</span><span>${value}</span></div>
  `).join("");
}

async function loadIncidents() {
  const data = await getJson("/api/dashboard/incidents");
  $("#incidentRows").innerHTML = data.incidents.map((incident) => `
    <tr>
      <td class="incident-name"><strong>${incident.id}</strong><small>${incident.title}</small></td>
      <td>${incident.service}</td>
      <td><span class="badge ${incident.severity}">${incident.severity}</span></td>
      <td><span class="status ${incident.status}">${incident.status}</span></td>
      <td>${incident.owner}</td>
      <td>${incident.age_minutes}m</td>
      <td>${Math.round(incident.confidence * 100)}%</td>
    </tr>
  `).join("");
}

function renderServiceAndSourceLists() {
  const services = [
    ["CH", "Checkout", "Healthy", "99.92%"],
    ["PY", "Payments", "Degraded", "98.74%"],
    ["AU", "Authentication", "Healthy", "99.99%"],
    ["DB", "Postgres", "Monitoring", "99.81%"],
  ];
  $("#serviceList").innerHTML = services.map(([code, name, state, uptime]) => `
    <div class="service-row"><span class="service-code">${code}</span><div><strong>${name}</strong><small>${state}</small></div><span>${uptime}</span></div>
  `).join("");

  const sources = [
    ["SP", "Splunk", "Connected"],
    ["DD", "Datadog", "Connected"],
    ["PM", "Prometheus", "Connected"],
    ["LK", "Loki", "Degraded"],
  ];
  $("#sourceList").innerHTML = sources.map(([code, name, state]) => `
    <div class="source-row"><span class="service-code">${code}</span><div><strong>${name}</strong><small>${state}</small></div><span class="source-state">${state === "Connected" ? "Live" : "Partial"}</span></div>
  `).join("");
}

async function loadActivity() {
  const activity = await getJson("/api/dashboard/activity");
  drawChart(activity);
}

async function initialize() {
  await Promise.all([loadSummary(), loadIncidents(), loadActivity()]);
  renderServiceAndSourceLists();
}

$("#investigateButton")?.addEventListener("click", () => {
  const toast = $("#toast");
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 2200);
});

$("#menuButton")?.addEventListener("click", () => {
  $("#sidebar")?.classList.toggle("open");
});

window.addEventListener("resize", () => {
  getJson("/api/dashboard/activity").then(drawChart).catch(() => {});
});

initialize().catch((error) => console.error(error));
