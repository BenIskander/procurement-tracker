const $ = (q, root = document) => root.querySelector(q);
const $$ = (q, root = document) => [...root.querySelectorAll(q)];
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
let state,
  page = "log",
  filterOpen = false,
  mobileOpen = false,
  toastTimer;
const filters = {
  flag: "",
  q: "",
  trade: "",
  contractor: "",
  supplier: "",
  owner: "",
};
const flags = {
  overdue: "Overdue",
  soon: "Due soon",
  forecast: "Forecast late",
  promise: "Promise late",
  missing: "Missing information",
  hold: "On hold",
  delivered: "Delivered",
  sequence: "Check sequence",
};
const order = [
  "overdue",
  "forecast",
  "promise",
  "sequence",
  "hold",
  "soon",
  "missing",
  "delivered",
];
const icons = {
  mark: '<path d="m3 8 9-5 9 5-9 5-9-5Zm0 5 9 5 9-5M3 18l9 5 9-5"/>',
  board:
    '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="4" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="11" width="7" height="10" rx="1"/>',
  log: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M8 9v11m0-6h13"/>',
  review: '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 14l2 2 4-4"/>',
  docs: '<path d="M3 7h7l2 2h9v11H3zM4 7V4h7l2 2h6v3"/>',
  report: '<path d="M5 3h10l4 4v14H5zM14 3v5h5M8 17v-3m4 3v-6m4 6v-4"/>',
  settings:
    '<path d="M4 6h10m4 0h2M4 12h4m4 0h8M4 18h9m4 0h3"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="15" cy="18" r="2"/>',
  archive:
    '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v12h14V8m-10 4h6"/>',
  import: '<path d="M12 3v12m-4-4 4 4 4-4M4 15v5h16v-5"/>',
  plus: '<path d="M12 4v16M4 12h16"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11s-7-6-7-11a7 7 0 0 1 14 0Z"/><circle cx="12" cy="10" r="2"/>',
  date: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  alert: '<path d="m12 3 10 17H2L12 3Z"/><path d="M12 9v5m0 2v.5"/>',
  truck:
    '<path d="M2 6h12v11H2zM14 10h4l4 4v3h-8"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
  info: '<rect x="5" y="3" width="14" height="18" rx="1"/><path d="M9 8h6m-6 4h6m-6 4h2"/>',
  search: '<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/>',
  filter: '<path d="M3 6h18M6 12h12m-9 6h6"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  project:
    '<path d="M3 20h18M5 20V7l10-4v17m0-12h4v12M8 9v2m3-3v2m-3 4v2m3-3v2"/>',
  save: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m8 12 3 3 5-6"/>',
  link: '<path d="M10 5h9v9m-1-8L7 17"/>',
};
const ic = (name) =>
  `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${icons[name] || ""}</svg>`;
const btn = (action, label, icon, extra = "") =>
  `<button type="button" class="btn ${extra}" data-action="${esc(action)}">${icon ? ic(icon) : ""}${esc(label)}</button>`;
const project = () => state.project;
const isReview = () => !/^(?:v)?0\.1(?:\.|$)/.test(state.release);
const reportDate = () => project().settings.asOf || state.today;
const dateLabel = (value, opts) => {
  if (!value) return "—";
  const d = new Date(`${value}T12:00:00Z`);
  return Number.isNaN(+d)
    ? esc(value)
    : esc(
        d.toLocaleDateString("en-US", {
          timeZone: "UTC",
          month: "short",
          day: "numeric",
          ...opts,
        }),
      );
};
function modal(title, html) {
  const d = $("#dialog");
  $("#modalTitle").textContent = title;
  $("#modalBody").innerHTML = html;
  if (!d.open) d.showModal();
  d.scrollTop = 0;
}
function close() {
  if ($("#dialog").open) $("#dialog").close();
}
function toast(message) {
  $("#toast").textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 5500);
}
function errorMessage(err) {
  if ($("#dialog").open) {
    let e = $("#modalError");
    if (!e) {
      e = document.createElement("p");
      e.id = "modalError";
      e.className = "formError";
      e.setAttribute("role", "alert");
      $("#modalBody").prepend(e);
    }
    e.textContent = err.message;
    e.scrollIntoView({ block: "nearest" });
  } else toast(err.message);
}
async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok)
    throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}
async function api(op, payload = {}) {
  return request(`/api/${op}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      projectId: project().id,
      revision: project().revision,
      ...payload,
    }),
  });
}
function accept(next) {
  state = next;
  if (preferenceProject !== project().id) loadPreferences();
  try {
    localStorage.setItem("procurement-tracker:project", next.project.id);
  } catch {
    /* Browser storage is optional. */
  }
  $("#app").setAttribute("aria-busy", "false");
  render();
}
async function refresh(id) {
  accept(
    await request(
      "/api/state" +
        (id || state?.project?.id
          ? "?project=" + encodeURIComponent(id || state.project.id)
          : ""),
    ),
  );
}
async function mutate(op, payload) {
  const next = await api(op, payload);
  accept(next);
  return next;
}
const ctx = {
  get state() {
    return state;
  },
  api,
  mutate,
  modal,
  close,
  esc,
  refresh,
  toast,
  openItem,
};
const fileUrl = (id) =>
  "/api/file?" + new URLSearchParams({ project: project().id, id });
const exportUrl = (type, more = {}) => {
  const f =
    type === "backup"
      ? {}
      : Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
  return (
    "/api/export?" +
    new URLSearchParams({ project: project().id, type, ...f, ...more })
  );
};
const download = (type, label, more = {}, style = "btn") =>
  `<a class="${style}" href="${esc(exportUrl(type, more))}" download>${ic("import")} ${esc(label)}</a>`;
const tag = (kind, label) =>
  `<span class="pill ${esc(kind)}">${esc(label || flags[kind] || kind)}</span>`;
const flagList = (i) =>
  (i.schedule?.flags || [])
    .slice()
    .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind));
const views = {
  dashboard: ["Overview", "board"],
  log: ["Procurement", "log"],
  reviews: ["Submittal Review", "review"],
  documents: ["Documents", "docs"],
  reports: ["Reports", "report"],
  settings: ["Settings", "settings"],
};
let selectedItem = "",
  preferenceProject = "",
  preferences,
  selectedView = "";
const registerColumns = {
  status: "Timing status",
  stage: "Stage",
  required: "Required onsite",
  forecast: "Forecast",
  party: "Responsible party",
  action: "Next action",
  supplier: "Supplier",
  trade: "Trade",
  followup: "Follow-up",
  promised: "Supplier promise",
  review: "Product review",
};
const defaultColumns = [
  "status",
  "stage",
  "required",
  "forecast",
  "party",
  "action",
];
function loadPreferences() {
  preferenceProject = project().id;
  selectedItem = "";
  selectedView = "";
  resetFilters();
  let saved;
  try {
    saved = JSON.parse(
      localStorage.getItem(
        "procurement-tracker:workspace:" + preferenceProject,
      ) || "{}",
    );
  } catch {}
  preferences = {
    columns: Array.isArray(saved?.columns)
      ? validColumns(saved.columns)
      : [...defaultColumns],
    views: Array.isArray(saved?.views)
      ? saved.views.filter(
          (v) =>
            v &&
            typeof v.name === "string" &&
            Array.isArray(v.columns) &&
            v.filters,
        )
      : [],
  };
  if (saved?.current) applyView(saved.current);
}
function validColumns(columns) {
  return Object.keys(registerColumns).filter(
    (k) => columns.includes(k) && (isReview() || k !== "review"),
  );
}
function persistPreferences() {
  try {
    localStorage.setItem(
      "procurement-tracker:workspace:" + preferenceProject,
      JSON.stringify({ ...preferences, current: selectedView }),
    );
  } catch {
    toast("This browser could not save the view preferences.");
  }
}
function applyView(name) {
  const view = preferences.views.find((v) => v.name === name);
  resetFilters();
  if (view) {
    for (const k of Object.keys(filters))
      filters[k] = typeof view.filters[k] === "string" ? view.filters[k] : "";
    preferences.columns = validColumns(view.columns);
    selectedView = view.name;
  } else preferences.columns = [...defaultColumns];
}
function resetFilters() {
  for (const k of Object.keys(filters)) filters[k] = "";
  filterOpen = false;
  selectedView = "";
}
function leaveSavedView() {
  if (selectedView) {
    selectedView = "";
    persistPreferences();
  }
}
function setPage(next) {
  page = next;
  selectedItem = "";
  mobileOpen = false;
  close();
  history.replaceState(null, "", "#" + next);
  render();
  $("#main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
function navLink(k, label, icon) {
  return `<button class="railLink ${page === k ? "active" : ""}" ${page === k ? 'aria-current="page"' : ""} data-action="${k}">${ic(icon)} ${esc(label)}</button>`;
}
function shell(body) {
  const p = project(),
    section = views[page][0];
  return `<div class="shell"><aside class="rail ${mobileOpen ? "shown" : ""}" id="rail"><div class="brand"><span class="brandMark">${ic("mark")}</span><span>Procurement<br>Tracker</span></div><div class="railProject"><label for="projectSwitch">Project</label><select id="projectSwitch" aria-label="Switch project">${state.projects.map((x) => `<option value="${esc(x.id)}" ${x.id === p.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}<option value="__new">＋ New project…</option></select><small>${esc([p.number, p.location].filter(Boolean).join(" · "))}</small></div><nav aria-label="Workspace navigation">${Object.entries(
    views,
  )
    .filter(([k]) => isReview() || !["reviews", "documents"].includes(k))
    .map(([k, [label, icon]]) => navLink(k, label, icon))
    .join(
      "",
    )}</nav><div class="railFoot"><span class="led"></span> Local workspace · v${esc(state.release.replace(/^v/, ""))}</div></aside><div class="stage"><header class="topbar"><div class="crumb"><button class="btn mobileNav" data-action="menu" aria-label="Workspace navigation" aria-controls="rail" aria-expanded="${mobileOpen}">${ic("menu")}</button>${ic("project")}<span class="trail">${esc(p.name)}</span><span class="trail" aria-hidden="true">/</span><strong>${esc(section)}</strong></div><span class="localStatus">${ic("save")} Saved locally</span></header><main class="content" id="main" tabindex="-1">${body}</main></div></div>`;
}
function relevant(item, skipFlag = false) {
  for (const k of ["trade", "contractor", "supplier", "owner"])
    if (filters[k] && item[k] !== filters[k]) return false;
  if (
    filters.q &&
    !Object.entries(item)
      .filter(([, v]) => typeof v === "string" || typeof v === "number")
      .map(([, v]) => v)
      .concat(item.schedule?.nextAction || "")
      .join(" ")
      .toLowerCase()
      .includes(filters.q.toLowerCase())
  )
    return false;
  return (
    skipFlag ||
    !filters.flag ||
    flagList(item).some((f) => f.kind === filters.flag)
  );
}
function filterBar() {
  const active = ["trade", "contractor", "supplier", "owner"].filter(
    (k) => filters[k],
  ).length;
  return `<div class="toolbar"><div class="toolset"><label class="search">${ic("search")}<input id="search" type="search" placeholder="Find an item…" aria-label="Find an item" value="${esc(filters.q)}"></label><select id="flag" aria-label="Filter by procurement status"><option value="">All statuses</option>${Object.entries(
    flags,
  )
    .map(
      ([k, v]) =>
        `<option value="${k}" ${filters.flag === k ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join(
      "",
    )}</select></div><button class="btn quiet" data-action="filters" aria-expanded="${filterOpen}">${ic("filter")} Filters${active ? " · " + active : ""}</button></div>${
    filterOpen
      ? `<div class="filters">${Object.entries({
          trade: "Trade",
          contractor: "Contractor",
          supplier: "Supplier",
          owner: "Action owner",
        })
          .map(
            ([k, label]) =>
              `<label>${label}<select data-filter="${k}"><option value="">All</option>${[
                ...new Set(
                  project()
                    .items.map((i) => i[k])
                    .filter(Boolean),
                ),
              ]
                .sort()
                .map(
                  (v) =>
                    `<option ${filters[k] === v ? "selected" : ""}>${esc(v)}</option>`,
                )
                .join("")}</select></label>`,
          )
          .join("")}${btn("clear-filters", "Clear filters", "")}</div>`
      : ""
  }`;
}
const importButton = () => btn("import", "Import log", "import", "primary");
const addButton = () => btn("new-item", "Add item", "plus");
function head(title, sub, buttons = "", single = true) {
  return `<div class="pageHead ${single ? "single" : ""}"><div><h1>${esc(title)}</h1>${sub ? `<p>${esc(sub)}</p>` : ""}</div><div class="buttons">${buttons}</div></div>`;
}
function metrics() {
  const items = project().items.filter((i) => relevant(i, true));
  return `<div class="metrics">${[
    ["overdue", "Overdue actions", "alert", "red"],
    ["soon", "Due soon", "clock", "gold"],
    ["forecast", "Late forecasts", "truck", "blue"],
    ["missing", "Missing inputs", "info", "slate"],
  ]
    .map(
      ([k, title, icon, color]) =>
        `<button class="metric ${color} ${filters.flag === k ? "selected" : ""}" data-flag="${k}" aria-pressed="${filters.flag === k}"><span class="cardLabel">${title}</span><span class="metricIcon">${ic(icon)}</span><strong>${items.filter((i) => flagList(i).some((f) => f.kind === k)).length}</strong></button>`,
    )
    .join("")}</div>`;
}
function reviewClass(s) {
  return s === "Discrepancies identified"
    ? "conflict"
    : s === "No discrepancy found in checked characteristics"
      ? "match"
      : "missing";
}
function itemCell(i, forReview = false) {
  return `<button class="itemLink" ${forReview ? "data-review" : "data-item"}="${esc(i.id)}">${esc(i.description || i.identifier || "Untitled item")}</button><span class="sub ref">${esc([i.identifier, i.spec].filter(Boolean).join("  /  ") || "No identifier")}</span>`;
}
function reasons(i) {
  const all = flagList(i);
  const f = all.find((f) => f.kind === filters.flag) || all[0];
  if (!f) return tag("normal", "No timing flag");
  return `${tag(f.kind)}<details class="reasons"><summary>Reason${all.length > 1 ? "s (" + all.length + ")" : ""}</summary>${all.map((x) => `<p>${esc(x.reason)}</p>`).join("")}</details>`;
}
function activeList(mode) {
  let items = project().items.filter((i) => relevant(i));
  if (mode === "dashboard") {
    items = items.filter((i) =>
      filters.flag
        ? true
        : flagList(i).some((f) => f.kind !== "delivered") && !i.delivered,
    );
    items.sort((a, b) => {
      const rank = (i) => order.indexOf(flagList(i)[0]?.kind);
      return (
        rank(a) - rank(b) ||
        String(a.schedule?.actionDate || "9999").localeCompare(
          b.schedule?.actionDate || "9999",
        ) ||
        a.description.localeCompare(b.description)
      );
    });
  }
  return items;
}
function dataTable(mode) {
  const items = activeList(mode),
    review = mode === "reviews",
    board = mode === "dashboard";
  const headers = review
    ? [
        "Procurement item",
        "Submitted model",
        "Review status",
        "Checked",
        "Procurement timing",
      ]
    : board
      ? ["Procurement item", "Priority", "Next action / owner", "Action due"]
      : [
          "Procurement item",
          "Stage / timing",
          "Required onsite",
          "Forecast",
          "Supplier / contractor",
          "Action owner",
        ];
  return `<section class="panel">${filterBar()}<div class="tableWrap"><table><thead><tr>${headers.map((t) => `<th scope="col">${t}</th>`).join("")}</tr></thead><tbody>${items
    .map((i) => {
      const s = i.schedule || {};
      if (review) {
        const status = i.review?.status || "Insufficient information";
        return `<tr data-review="${esc(i.id)}"><td>${itemCell(i, true)}</td><td>${esc(i.model || "Unspecified")}<span class="sub">${esc(i.manufacturer)}</span></td><td><span class="pill ${reviewClass(status)}" style="white-space:normal">${esc(status)}</span></td><td>${i.review?.findings?.length || 0}</td><td>${reasons(i)}</td></tr>`;
      }
      if (board)
        return `<tr data-item="${esc(i.id)}"><td>${itemCell(i)}</td><td class="reason">${reasons(i)}</td><td>${esc(i.nextAction || s.nextAction || "Set next action")}<span class="sub">${esc(i.owner || i.contractor || "Owner unassigned")}</span></td><td class="date">${dateLabel(s.actionDate)}<span class="sub">${i.followup && s.actionDate === i.followup ? "Follow-up" : i.released ? "Delivery check" : "Planning date"}</span></td></tr>`;
      return `<tr data-item="${esc(i.id)}"><td>${itemCell(i)}</td><td>${esc(i.stage || "Stage unspecified")}<div class="sub">${reasons(i)}</div></td><td class="date">${dateLabel(i.required, { year: "numeric" })}</td><td class="date">${dateLabel(s.forecast, { year: "numeric" })}</td><td>${esc(i.supplier || "—")}<span class="sub">${esc(i.contractor)}</span></td><td>${esc(i.owner || "Unassigned")}</td></tr>`;
    })
    .join(
      "",
    )}</tbody></table></div>${!items.length ? `<div class="empty"><strong>${project().items.length ? "No items in this view" : "Your procurement log is empty"}</strong>${project().items.length ? (Object.values(filters).some(Boolean) ? btn("clear-filters", "Clear filters", "") : "Open the procurement log to see all items.") : "Import a spreadsheet or add your first item."}</div>` : ""}<div class="tableFooter"><span>${items.length} ${items.length === 1 ? "item" : "items"}${board ? " in queue" : ` of ${project().items.length}`}</span>${board ? '<button class="textBtn" data-action="log">Open procurement log →</button>' : `<span>${esc(project().name)}</span>`}</div></section>`;
}
function dashboard() {
  return (
    head(
      "What should I chase today?",
      `Procurement actions as of ${dateLabel(reportDate(), { year: "numeric" })}.`,
      importButton(),
      false,
    ) +
    metrics() +
    `<div class="sectionHead"><h2>Action queue <span class="count">${activeList("dashboard").length}</span></h2>${download("meeting", "Project meeting report")}</div>` +
    dataTable("dashboard")
  );
}
function reports() {
  const entries = [
    [
      "xlsx",
      "Updated Excel log",
      "Sortable procurement data with planning dates, supplier commitments, and open actions.",
      "Download XLSX",
      "log",
    ],
    [
      "csv",
      "CSV procurement log",
      "Filtered item data for spreadsheet and reporting tools.",
      "Download CSV",
      "log",
    ],
    [
      "meeting",
      "Procurement meeting",
      "Printable report with action owners, timing assumptions, and missing inputs.",
      "Download PDF",
      "report",
    ],
  ];
  return (
    head(
      "Reports & exports",
      `Report date · ${dateLabel(reportDate(), { year: "numeric" })}`,
    ) +
    `<section class="panel">${filterBar()}<div class="tableFooter"><span>${project().items.filter((i) => relevant(i)).length} items match the active filters</span></div></section><div class="sectionHead"><h2>Procurement reports</h2></div><div class="reportList">${entries.map(([type, title, desc, action, icon]) => `<article class="reportCard">${ic(icon)}<h3>${title}</h3><p>${desc}</p>${download(type, action)}</article>`).join("")}</div>${
      isReview()
        ? `<div class="sectionHead"><h2>Submittal review report</h2></div><div class="card"><label for="reportItem">Procurement item</label> <select id="reportItem">${project()
            .items.filter((i) => relevant(i))
            .map(
              (i) =>
                `<option value="${esc(i.id)}">${esc(i.identifier)} · ${esc(i.description)}</option>`,
            )
            .join(
              "",
            )}</select> ${btn("review-pdf", "Download review PDF", "import")}</div>`
        : ""
    }`
  );
}
function docsPage() {
  const docs = project().documents || [];
  return (
    head(
      "Document library",
      `${docs.length} source revisions in this project.`,
      btn("doc-workspace", "Manage documents", "docs", "primary"),
    ) +
    `<section class="panel"><div class="tableWrap"><table><thead><tr>${["Document", "Discipline / type", "Revision", "Applicability", "Pages", "Plan reading"].map((s) => `<th>${s}</th>`).join("")}</tr></thead><tbody>${docs.map((d) => `<tr><td><a class="itemLink" href="${esc(fileUrl(d.id))}#page=1" target="_blank" rel="noopener">${esc(d.title)}</a><span class="sub">${esc(d.filename)}</span></td><td>${esc(d.kind)}</td><td>${esc(d.revision || "—")}</td><td>${tag(d.active ? "match" : "missing", d.active ? "Active" : "Superseded / inactive")}</td><td>${Array.isArray(d.pages) ? d.pages.length : 0}</td><td><button class="btn" data-action="plan-reading" data-plan-document="${esc(d.id)}" data-id="${esc(d.id)}">Read requirements</button></td></tr>`).join("")}</tbody></table></div>${docs.length ? "" : '<div class="empty">Add a drawing, specification, or product submittal to begin.</div>'}</section>`
  );
}
function settingsPage() {
  const p = project(),
    settings = p.settings;
  return (
    head("Settings", p.name) +
    `<div class="settingGrid"><article class="card"><div class="sectionIcon">${ic("settings")}</div><h3>Project & planning</h3><dl class="kv">${kv("Project number", p.number)}${kv("Duration basis", settings.mode + " days")}${kv("Due soon", settings.dueSoon + " calendar days")}${kv("Report date", reportDate())}</dl>${btn("project-edit", "Edit project settings", "settings")}</article><article class="card"><div class="sectionIcon">${ic("archive")}</div><h3>Storage & recovery</h3><p>Projects and original source files are stored locally. A backup includes the complete project.</p><p class="sub">Last saved · ${esc(p.savedAt || "Unavailable")}</p>${btn("recovery", "Backup & restore", "archive")} ${btn("delete-project", "Remove project data", "")}</article>${isReview() ? `<article class="card"><div class="sectionIcon">${ic("review")}</div><h3>Local review engine</h3><dl class="kv">${kv("Comparisons", "Deterministic text and numeric rules")}${kv("PDF extraction", "On-device page text")}${kv("OCR", "Opt in per PDF upload; requires local OCR tools.")}${kv("Generative model", "Optional Qwen3-VL image proposals. Check device installation below.")}</dl>${btn("analysis-settings", "Set up private local analysis", "settings")}</article>` : ""}<article class="card"><div class="sectionIcon">${ic("log")}</div><h3>Workspace preferences</h3><p>Saved views and visible columns are stored in this browser for this project.</p>${btn("log", "Open procurement", "log")}</article></div>`
  );
}
function registerCell(key, i) {
  const s = i.schedule || {};
  switch (key) {
    case "status":
      return reasons(i);
    case "required":
    case "promised":
    case "followup":
      return `<span class="date">${dateLabel(i[key], { year: "numeric" })}</span>`;
    case "forecast":
      return `<span class="date">${dateLabel(s.forecast, { year: "numeric" })}</span>`;
    case "party":
      return `${esc(i.owner || i.contractor || "Unassigned")}${i.owner && i.contractor ? '<span class="sub">' + esc(i.contractor) + "</span>" : ""}`;
    case "action":
      return esc(i.nextAction || s.nextAction || "Set next action");
    case "review":
      return esc(i.review?.status || "Insufficient information");
    default:
      return esc(i[key] || "—");
  }
}
function register() {
  const items = activeList("log"),
    cols = preferences.columns,
    n = project().items.length;
  const viewsSelect = `<label class="savedViewLabel">${ic("log")}<select id="savedView" aria-label="Saved views"><option value="">${Object.values(filters).some(Boolean) ? "Custom view" : "All procurement items"}</option>${preferences.views.map((v) => `<option value="${esc(v.name)}" ${v.name === selectedView ? "selected" : ""}>${esc(v.name)}</option>`).join("")}</select></label>`;
  return (
    head(
      "Procurement",
      `${n} procurement items · ${project().settings.asOf ? "Report date" : "Today"} ${dateLabel(reportDate(), { year: "numeric" })}`,
      btn("import", "Import", "import") +
        btn("export", "Export", "report") +
        btn("new-item", "Add item", "plus", "primary"),
    ) +
    metrics() +
    `<div class="registerSplit ${selectedItem ? "hasSelection" : ""}"><section class="panel registerPanel" aria-label="Procurement register"><div class="viewToolbar">${viewsSelect}<div class="toolset">${btn("save-view", "Save view", "save")}${btn("columns", "Columns", "settings")}</div></div>${filterBar()}<div class="tableWrap registerScroll" tabindex="0" aria-label="Scrollable procurement register"><table><thead><tr><th scope="col">Procurement item</th>${cols.map((k) => `<th scope="col">${registerColumns[k]}</th>`).join("")}</tr></thead><tbody>${items.map((i) => `<tr data-item="${esc(i.id)}" class="${i.id === selectedItem ? "selected" : ""}"><td>${itemCell(i)}</td>${cols.map((k) => `<td>${registerCell(k, i)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>${items.length ? "" : `<div class="empty"><strong>${n ? "No items match this view" : "Your procurement log is empty"}</strong>${n ? btn("clear-filters", "Clear filters", "") : btn("import", "Import a spreadsheet", "import")}</div>`}<footer class="tableFooter"><span>${items.length} of ${n} items</span><span>${esc(project().number || project().name)}</span></footer></section></div>`
  );
}
function columnEditor() {
  modal(
    "Visible columns",
    `<form id="columnForm"><p class="helpText">The procurement item always stays visible.</p><div class="prefChecks">${Object.entries(
      registerColumns,
    )
      .filter(([k]) => isReview() || k !== "review")
      .map(
        ([k, v]) =>
          `<label><input type="checkbox" name="column" value="${k}" ${preferences.columns.includes(k) ? "checked" : ""}> ${v}</label>`,
      )
      .join(
        "",
      )}</div><div class="formActions">${btn("close", "Cancel", "")}<button type="submit" class="btn primary">Apply columns</button></div></form>`,
  );
}
function saveViewDialog() {
  modal(
    "Save procurement view",
    `<form id="saveViewForm">${inputField("name", "View name", "text", "", true)}<p class="helpText">Save the active search, filters and columns for this project on this browser.</p><div class="formActions">${btn("close", "Cancel", "")}<button type="submit" class="btn primary">Save view</button></div></form>${selectedView ? "<hr>" + btn("delete-view", "Delete current saved view", "") : ""}`,
  );
}
function render() {
  const old = $("#app .tableWrap"),
    top = old?.scrollTop || 0,
    left = old?.scrollLeft || 0;
  const body =
    page === "dashboard"
      ? dashboard()
      : page === "log"
        ? register()
        : page === "settings"
          ? settingsPage()
          : page === "reports"
            ? reports()
            : page === "documents"
              ? docsPage()
              : head(
                  "Submittal Review",
                  "Select a procurement item to compare cited requirements and product evidence.",
                  btn("documents", "Documents", "docs"),
                ) + dataTable("reviews");
  $("#app").innerHTML = shell(body);
  const table = $("#app .tableWrap");
  if (table) {
    table.scrollTop = top;
    table.scrollLeft = left;
  }
  if (selectedItem) mountDrawer(false);
  document.title = `${views[page][0]} · Procurement Tracker`;
}
const itemFields = [
  [
    "Identification",
    [
      ["identifier", "Item identifier"],
      ["description", "Item description"],
      ["spec", "Specification section"],
      ["trade", "Trade / bid package"],
      ["contractor", "Responsible contractor"],
      ["supplier", "Supplier"],
    ],
  ],
  [
    "Workflow",
    [
      ["stage", "Current stage"],
      ["nextAction", "Next action"],
      ["owner", "Action owner"],
      ["followup", "Follow-up date", "date"],
      ["required", "Required onsite", "date"],
      ["promised", "Supplier-promised delivery", "date"],
    ],
  ],
  [
    "Actual milestones",
    [
      ["submitted", "Submission", "date"],
      ["approved", "Approval", "date"],
      ["released", "Purchase order / release", "date"],
      ["delivered", "Onsite delivery", "date"],
    ],
  ],
  [
    "Sequential planning allowances",
    [
      ["reviewDays", "Review and approval (days)", "number"],
      ["resubmitDays", "Resubmission (days)", "number"],
      ["manufacturingDays", "Manufacturing (days)", "number"],
      ["shippingDays", "Shipping (days)", "number"],
    ],
  ],
  [
    "Submitted product",
    [
      ["manufacturer", "Manufacturer"],
      ["model", "Exact model and suffix"],
      ["options", "Selected options"],
    ],
  ],
  ["Field notes", [["notes", "Notes", "textarea"]]],
];
function inputField(k, label, type = "text", value = "", required = false) {
  const attributes = `name="${esc(k)}" ${required ? "required" : ""}`;
  if (type === "textarea")
    return `<label class="wide">${esc(label)}<textarea ${attributes}>${esc(value)}</textarea></label>`;
  return `<label>${esc(label)}<input type="${esc(type)}" ${attributes} ${type === "number" ? 'min="0" step="1"' : ""} ${k === "stage" ? 'list="stageList"' : ""} value="${esc(value)}"></label>`;
}
const section = (name, html) =>
  `<fieldset class="formSection"><legend>${esc(name)}</legend><div class="formGrid">${html}</div></fieldset>`;
const kv = (k, v) => `<dt>${esc(k)}</dt><dd>${esc(v || "—")}</dd>`;
function editItem(id) {
  const i = project().items.find((x) => x.id === id) || {};
  const docs = project().documents || [];
  modal(
    id ? "Edit procurement item" : "Add procurement item",
    `<form id="itemEdit" data-id="${esc(id || "")}">${itemFields
      .filter(([name]) => isReview() || name !== "Submitted product")
      .map(([name, fields]) =>
        section(
          name,
          fields
            .map(([k, l, t]) => inputField(k, l, t, i[k], k === "description"))
            .join(""),
        ),
      )
      .join(
        "",
      )}<datalist id="stageList">${["Pre-submittal", "Submitted", "Under review", "Approved", "Released", "Manufacturing", "In transit", "On hold", "Delivered"].map((v) => `<option>${v}</option>`).join("")}</datalist>${isReview() && docs.length ? section("Related source revisions", docs.map((d) => `<label class="check"><input type="checkbox" name="doc" value="${esc(d.id)}" ${(i.documentIds || []).includes(d.id) ? "checked" : ""}>${esc(d.title)} · ${esc(d.revision || "Unnumbered")}</label>`).join("")) : ""}<div class="formActions"><button type="button" class="btn" data-action="${id ? "back-item" : "close"}" data-id="${esc(id || "")}">Cancel</button><button class="btn primary" type="submit">Save item</button></div></form>`,
  );
}
function detailContent(id) {
  const i = project().items.find((x) => x.id === id);
  if (!i) return;
  const s = i.schedule || {},
    meta = [
      ["Required onsite", i.required],
      ["Calculated forecast", s.forecast],
      ["Supplier promise", i.promised],
      ["Actual delivery", i.delivered],
    ];
  const related = (project().documents || []).filter((d) =>
    i.documentIds?.includes(d.id),
  );
  const attachments = (project().attachments || []).filter((d) =>
    i.attachmentIds?.includes(d.id),
  );
  return `<div class="detailTop"><div><div class="projectCode" style="color:var(--muted)">${esc(i.identifier || "Item")} · ${esc(i.spec || "No specification section")}</div><h3>${esc(i.description)}</h3></div><div class="buttons"><button class="btn" data-action="edit-item" data-id="${esc(id)}">Edit item</button>${isReview() ? `<button class="btn primary" data-review="${esc(id)}">${ic("review")} Review submittal</button>` : ""}</div></div><div class="infoRow">${meta.map(([k, v]) => `<div><div class="metaLabel">${k}</div><strong>${dateLabel(v, { year: "numeric" })}</strong></div>`).join("")}</div><section class="detailSection"><h3>Next action</h3><dl class="kv">${kv("Action", i.nextAction || s.nextAction || "Set next action")}${kv("Responsible party", i.owner || i.contractor || "Unassigned")}${kv("Action due", s.actionDate)}${kv("Current stage", i.stage)}</dl>${flagList(
    i,
  )
    .map(
      (f) =>
        `<div class="flagLine">${tag(f.kind)} <span>${esc(f.reason)}</span></div>`,
    )
    .join(
      "",
    )}</section><section class="detailSection"><h3>Planning deadlines</h3><dl class="kv">${kv("Latest submission", s.latestSubmission)}${kv("Latest approval / purchase order", s.latestApproval)}${kv("Latest manufacturing release", s.latestRelease)}${kv("Latest shipment", s.latestShipment)}</dl><p class="helpText">Submission → review and approval → order release → manufacturing → shipping → onsite arrival. Durations use ${project().settings.mode === "working" ? "working" : "calendar"} days. These deadlines identify procurement risk. Critical-path impact requires project schedule review.</p>${s.missing?.length ? `<p class="helpText"><strong>Missing information</strong> · ${esc(s.missing.join(", "))}</p>` : ""}${s.forecastBasis ? `<p class="helpText">${esc(s.forecastBasis)}</p>` : ""}</section><section class="detailSection"><h3>Actual progress and allowances</h3><dl class="kv">${itemFields
    .slice(2, 4)
    .flatMap(([, fields]) => fields)
    .map(([k, l]) => kv(l, String(i[k] ?? "")))
    .join(
      "",
    )}</dl></section>${isReview() ? `<section class="detailSection"><h3>Product review</h3><dl class="kv">${kv("Submitted product", [i.manufacturer, i.model, i.options].filter(Boolean).join(" · "))}${kv("Checked characteristics", String(i.review?.findings?.length || 0))}${kv("Review status", i.review?.status || "Insufficient information")}</dl>${(i.review?.findings || []).length ? `<details><summary>Checked findings (${i.review.findings.length})</summary><ul>${i.review.findings.map((f) => `<li>${esc(f.key)} · ${esc(f.result)}</li>`).join("")}</ul></details>` : ""}</section>` : ""}<section class="detailSection"><h3>Related documents</h3>${related.length ? related.map((d) => `<a class="fileLink" target="_blank" rel="noopener" href="${esc(fileUrl(d.id))}">${esc(d.title)} · ${esc(d.revision)}</a>`).join("") : '<p class="helpText">No source documents linked.</p>'}</section><section class="detailSection"><h3>Notes & attachments</h3><p class="detailsText">${esc(i.notes || "No field notes recorded.")}</p>${attachments.map((d) => `<a class="fileLink" href="${esc(fileUrl(d.id))}" target="_blank" rel="noopener">${esc(d.title || d.filename)}${d.revision ? " · " + esc(d.revision) : ""}</a>`).join("")}<form id="attachmentForm" data-id="${esc(id)}" class="buttons"><label>Attach a local file<input type="file" name="attachment" required></label><button type="submit" class="btn">Save attachment</button></form></section>`;
}
function updateSelectedRows() {
  $$("tr[data-item]").forEach((row) =>
    row.classList.toggle("selected", row.dataset.item === selectedItem),
  );
}
function closeItem(restoreFocus = true) {
  const id = selectedItem;
  selectedItem = "";
  $("#itemDrawer")?.remove();
  $(".registerSplit")?.classList.remove("hasSelection");
  updateSelectedRows();
  if (restoreFocus) {
    const origin =
      document.querySelector(`button[data-item="${CSS.escape(id)}"]`) ||
      $("#main");
    origin?.focus({ preventScroll: true });
  }
}
function mountDrawer(focus) {
  if (!project().items.some((i) => i.id === selectedItem)) {
    closeItem(false);
    return;
  }
  const anchor = $(".registerSplit") || $("#main");
  let panel = $("#itemDrawer");
  if (!panel) {
    panel = document.createElement("aside");
    panel.id = "itemDrawer";
    panel.setAttribute("aria-label", "Procurement item detail");
    anchor.append(panel);
  }
  if (anchor.matches(".registerSplit")) anchor.classList.add("hasSelection");
  panel.innerHTML = `<div class="drawerTop"><span>Item details</span><button type="button" class="iconButton" data-action="close-item" aria-label="Close item details">×</button></div><div class="drawerBody">${detailContent(selectedItem)}</div>`;
  updateSelectedRows();
  if (focus) {
    panel.scrollTop = 0;
    panel
      .querySelector("[data-action=close-item]")
      .focus({ preventScroll: true });
  }
}
function openItem(id) {
  if (!id) return;
  close();
  selectedItem = id;
  mountDrawer(true);
}
function projectForm(fresh = false) {
  const p = fresh ? {} : project(),
    s = p.settings || {};
  modal(
    fresh ? "Create project" : "Project settings",
    `<form id="projectForm" data-new="${fresh}">${section("Project information", inputField("name", "Project name", "text", p.name, true) + inputField("number", "Project number", "text", p.number) + inputField("location", "Location", "text", p.location))}${fresh ? "" : section("Planning calendar", `<label>Duration basis<select name="mode"><option value="calendar">Calendar days</option><option value="working" ${s.mode === "working" ? "selected" : ""}>Working days</option></select></label>${inputField("dueSoon", "Due-soon window (calendar days)", "number", s.dueSoon, true)}${inputField("asOf", "Fixed report date (blank uses today)", "date", s.asOf)}<div class="wide"><p>Working week</p><div class="checks">${["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((d, i) => `<label><input type="checkbox" name="weekday" value="${i}" ${(s.weekdays || []).includes(i) ? "checked" : ""}>${d}</label>`).join("")}</div></div>${inputField("holidays", "Nonworking holidays (YYYY-MM-DD, one per line)", "textarea", (s.holidays || []).join("\n"))}`)}${fresh ? "" : `<div class="helpPanel"><h3>Counting conventions</h3><p class="helpText" id="counting">${esc(countingText())}</p></div>`}<div class="formActions">${!fresh ? btn("new-project", "New project", "plus") : ""}<button type="button" class="btn" data-action="close">Cancel</button><button class="btn primary" type="submit">${fresh ? "Create project" : "Save settings"}</button></div></form>`,
  );
}
function countingText() {
  return "The planning sequence runs from submission through approval, release, manufacturing, shipping, and arrival. A positive duration counts elapsed days after its starting milestone. In working-day mode, a nonworking onsite deadline moves back to the preceding workday. Only configured weekdays outside the holiday list count. A pending release rolls forward from a closed date. Zero-day stages consume no elapsed time.";
}
function recovery() {
  const p = project();
  const issues = state.storageIssues?.length
    ? `<section class="helpPanel"><h3>Project files needing attention</h3><p class="helpText">These files remain in the local project directory.</p><ul>${state.storageIssues.map((issue) => `<li><strong>${esc(issue.file)}</strong> · ${esc(issue.reason)}</li>`).join("")}</ul></section>`
    : "";
  modal(
    "Backup & restore",
    `${issues}<div class="helpPanel"><h3>Local project storage</h3><p class="helpText">Project data and original files are saved on this device. Each saved project can use up to 96 MiB of encoded data, subject to available disk space. Download a backup to move this project or recover after disk loss.</p><p class="helpText">Last saved · ${esc(p.savedAt || "No save timestamp")}</p></div><section class="detailSection"><h3>Back up ${esc(p.name)}</h3><p class="helpText">Includes all project items, original imports, attachments, documents, and review records.</p>${download("backup", "Download project backup")}</section><section class="detailSection"><h3>Restore a project</h3><p class="helpText">Choose a Procurement Tracker JSON backup. Review its project name and confirm before creating a local copy.</p><form id="restoreRead"><label>Project backup<input type="file" name="backup" accept=".json,application/json" required></label><div class="formActions"><button type="submit" class="btn">Preview backup</button></div></form></section>${p.imports?.length ? `<section class="detailSection"><h3>Original procurement logs</h3>${p.imports.map((d) => `<a class="fileLink" href="${esc(fileUrl(d.id))}" download>${esc(d.filename || d.name || "Imported log")}</a>`).join("")}</section>` : ""}`,
  );
}
let restoreCandidate = null;
function confirmRestore(data) {
  restoreCandidate = data;
  const p = data.project || data;
  modal(
    "Confirm project restore",
    `<p>Restore <strong>${esc(p.name || "Unnamed project")}</strong> as a new local project?</p><p class="helpText">${Array.isArray(p.items) ? p.items.length : 0} procurement items · Format ${esc(p.version || "unknown")}. Your existing project stays available.</p><div class="formActions">${btn("recovery", "Choose another backup", "")}${btn("restore-confirm", "Restore project copy", "archive", "primary")}</div>`,
  );
}
async function fileBase64(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1]);
    r.onerror = () => reject(Error("Could not read the selected file."));
    r.readAsDataURL(file);
  });
}
async function runAction(action, id) {
  if (views[action]) {
    setPage(action);
    return;
  }
  switch (action) {
    case "close":
      close();
      return;
    case "close-item":
      closeItem();
      return;
    case "columns":
      columnEditor();
      return;
    case "save-view":
      saveViewDialog();
      return;
    case "delete-view":
      preferences.views = preferences.views.filter(
        (v) => v.name !== selectedView,
      );
      selectedView = "";
      persistPreferences();
      close();
      render();
      return;
    case "export":
      modal(
        "Export procurement register",
        `<p>${activeList("log").length} items match the current filters. Exports include the complete procurement fields.</p><div class="reportActions">${download("xlsx", "Excel log")}${download("csv", "CSV log")}${download("meeting", "Meeting report PDF")}</div>`,
      );
      return;
    case "menu":
      mobileOpen = !mobileOpen;
      render();
      return;
    case "project-edit":
      projectForm();
      return;
    case "new-project":
      projectForm(true);
      return;
    case "recovery":
      recovery();
      return;
    case "new-item":
      editItem();
      return;
    case "back-item":
      openItem(id);
      return;
    case "edit-item":
      editItem(id);
      return;
    case "doc-workspace":
      await (await import("./review.js")).openDocuments(ctx);
      return;
    case "plan-reading":
      await (await import("./plan-reading.js")).openPlanReading(ctx, id);
      return;
    case "analysis-settings":
      await (await import("./plan-reading.js")).openAnalysisSettings(ctx);
      return;
    case "delete-project":
      if (
        confirm(
          "Remove " +
            project().name +
            " and its embedded source documents from this device? Download a backup first if you need to keep them.",
        )
      ) {
        const removed = project().id;
        await mutate("project-delete", { confirm: true });
        try {
          localStorage.removeItem("procurement-tracker:workspace:" + removed);
        } catch {}
        resetFilters();
        setPage("log");
        toast("Project data removed from this device.");
      }
      return;
    case "import":
      await (await import("./import.js")).openImport(ctx);
      return;
    case "filters":
      filterOpen = !filterOpen;
      render();
      return;
    case "clear-filters":
      resetFilters();
      persistPreferences();
      closeItem(false);
      render();
      return;
    case "review-pdf": {
      const id = $("#reportItem")?.value;
      if (!id) {
        toast("Select a procurement item first.");
        return;
      }
      const a = document.createElement("a");
      a.href = exportUrl("review", { item: id });
      a.download = "";
      a.click();
      return;
    }
    case "restore-confirm":
      if (!restoreCandidate) return;
      await mutate("restore", { backup: restoreCandidate, confirm: true });
      restoreCandidate = null;
      resetFilters();
      setPage("log");
      toast("Restored a new local project.");
      return;
  }
}
document.addEventListener("click", async (e) => {
  const trigger = e.target.closest("button,a,summary,input,select");
  try {
    if (trigger?.matches("[data-action]")) {
      await runAction(trigger.dataset.action, trigger.dataset.id);
      return;
    }
    if (trigger?.matches("[data-flag]")) {
      filters.flag =
        filters.flag === trigger.dataset.flag ? "" : trigger.dataset.flag;
      leaveSavedView();
      closeItem(false);
      render();
      return;
    }
    if (trigger?.matches("summary,input,select,a")) return;
    const cell = e.target.closest("[data-item],[data-review]");
    if (!cell || e.target.closest(".reasons")) return;
    if (cell.dataset.review && isReview())
      await (await import("./review.js")).openReview(ctx, cell.dataset.review);
    else if (cell.dataset.item) openItem(cell.dataset.item);
  } catch (err) {
    errorMessage(err);
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id !== "search") return;
  filters.q = e.target.value;
  leaveSavedView();
  closeItem(false);
  const start = e.target.selectionStart,
    end = e.target.selectionEnd;
  render();
  const search = $("#search");
  search?.focus();
  if (search && start != null) search.setSelectionRange(start, end);
});
document.addEventListener("change", async (e) => {
  try {
    if (e.target.id === "savedView") {
      applyView(e.target.value);
      persistPreferences();
      closeItem(false);
      render();
      return;
    }
    if (e.target.id === "projectSwitch") {
      if (e.target.value === "__new") {
        render();
        projectForm(true);
      } else {
        resetFilters();
        await refresh(e.target.value);
      }
    } else if (e.target.id === "flag") {
      filters.flag = e.target.value;
      leaveSavedView();
      closeItem(false);
      render();
    } else if (e.target.matches("[data-filter]")) {
      filters[e.target.dataset.filter] = e.target.value;
      leaveSavedView();
      closeItem(false);
      render();
    }
  } catch (err) {
    errorMessage(err);
  }
});
document.addEventListener("submit", async (e) => {
  const form = e.target,
    id = form.id;
  if (
    ![
      "itemEdit",
      "projectForm",
      "restoreRead",
      "attachmentForm",
      "columnForm",
      "saveViewForm",
    ].includes(id)
  )
    return;
  e.preventDefault();
  const fd = new FormData(form),
    button = form.querySelector("[type=submit]");
  if (button.disabled) return;
  button.disabled = true;
  try {
    if (id === "columnForm") {
      preferences.columns = validColumns(fd.getAll("column"));
      selectedView = "";
      persistPreferences();
      close();
      render();
      return;
    }
    if (id === "saveViewForm") {
      const name = String(fd.get("name")).trim();
      if (!name) throw Error("Enter a view name.");
      if (preferences.views.some((v) => v.name === name))
        throw Error(
          "A view with this name already exists. Choose another name.",
        );
      preferences.views.push({
        name,
        filters: { ...filters },
        columns: [...preferences.columns],
      });
      selectedView = name;
      persistPreferences();
      close();
      render();
      return;
    }
    if (id === "restoreRead") {
      const file = fd.get("backup");
      confirmRestore(JSON.parse(await file.text()));
      return;
    }
    if (id === "attachmentForm") {
      const source = project();
      const itemId = form.dataset.id;
      const file = fd.get("attachment");
      // Reading a large file can outlive the selected project or drawer.
      const identity = {
        projectId: source.id,
        revision: source.revision,
        itemId,
      };
      const next = await api("attachment-add", {
        ...identity,
        filename: file.name,
        data: await fileBase64(file),
      });
      if (
        project().id === identity.projectId &&
        project().revision <= next.project.revision
      ) {
        const focusAfterSave =
          selectedItem === itemId && form.contains(document.activeElement);
        accept(next);
        if (focusAfterSave)
          $("#itemDrawer [data-action=close-item]")?.focus({
            preventScroll: true,
          });
      }
      toast("Attachment saved to " + source.name + ".");
      return;
    }
    if (id === "itemEdit") {
      const item = Object.fromEntries([...fd].filter(([k]) => k !== "doc"));
      for (const [, fields] of itemFields)
        for (const [k, , type] of fields)
          if (type === "number")
            item[k] = item[k] === "" ? null : Number(item[k]);
      const existing = project().items.find((i) => i.id === form.dataset.id);
      if (existing) item.id = existing.id;
      if (isReview()) item.documentIds = fd.getAll("doc");
      const oldIds = new Set(project().items.map((i) => i.id));
      await mutate("item-save", { item });
      const savedId =
        existing?.id || project().items.find((i) => !oldIds.has(i.id))?.id;
      close();
      if (savedId) openItem(savedId);
      toast("Procurement item saved.");
      return;
    }
    const fresh = form.dataset.new === "true",
      payload = {
        name: fd.get("name"),
        number: fd.get("number"),
        location: fd.get("location"),
      };
    if (!fresh) {
      const weekdays = fd.getAll("weekday").map(Number),
        holidays = [
          ...new Set(
            String(fd.get("holidays"))
              .split(/[\s,]+/)
              .filter(Boolean),
          ),
        ];
      if (!weekdays.length) throw Error("Select at least one working weekday.");
      if (holidays.some((d) => !/^\d{4}-\d{2}-\d{2}$/.test(d)))
        throw Error("Use YYYY-MM-DD for each holiday.");
      payload.settings = {
        ...project().settings,
        weekdays,
        holidays,
        mode: fd.get("mode"),
        asOf: fd.get("asOf"),
        dueSoon: Number(fd.get("dueSoon")),
      };
    }
    await mutate(fresh ? "project-new" : "project-edit", payload);
    close();
    if (fresh) {
      resetFilters();
      setPage("log");
    }
    toast(fresh ? "Project created locally." : "Project settings saved.");
  } catch (err) {
    errorMessage(err);
  } finally {
    button.disabled = false;
  }
});
document.addEventListener("keydown", (e) => {
  const drawer = $("#itemDrawer");
  if (!drawer || $("#dialog").open) return;
  if (e.key === "Escape") {
    e.preventDefault();
    closeItem();
    return;
  }
  if (e.key !== "Tab" || getComputedStyle(drawer).position !== "fixed") return;
  const controls = $$(
    "button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex='0']",
    drawer,
  ).filter((el) => el.getClientRects().length);
  const first = controls[0],
    last = controls.at(-1);
  const outside = !drawer.contains(document.activeElement);
  const atEnd = e.shiftKey
    ? document.activeElement === first
    : document.activeElement === last;
  if (first && (outside || atEnd)) {
    e.preventDefault();
    (e.shiftKey ? last : first).focus();
  }
});
$("#closeModal").onclick = close;
$("#dialog").addEventListener("close", () => {
  restoreCandidate = null;
});
async function start() {
  try {
    let selected;
    try {
      selected = localStorage.getItem("procurement-tracker:project");
    } catch {
      /* Private browsing may disable persistent preferences. */
    }
    if (selected) {
      try {
        state = await request(
          "/api/state?project=" + encodeURIComponent(selected),
        );
      } catch {
        state = await request("/api/state");
      }
    } else {
      state = await request("/api/state");
    }
    const route = location.hash.slice(1);
    page =
      Object.hasOwn(views, route) &&
      (isReview() || !["documents", "reviews"].includes(route))
        ? route
        : "log";
    accept(state);
  } catch (err) {
    $("#app").innerHTML =
      `<section class="errorBox"><h1>Project could not be opened</h1><p>${esc(err.message)}</p><button class="btn" id="retry">Try again</button></section>`;
    $("#retry").onclick = start;
  }
}
start();
