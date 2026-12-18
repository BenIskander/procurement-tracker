const KINDS = [
  "Drawing",
  "Specification",
  "Bidding manual",
  "Procurement requirements",
  "Addendum",
  "Submittal",
  "Manufacturer data",
  "Clarification",
  "Accepted deviation",
];
const FORMATS = ["eq", "min", "max", "technical"];
const OPERATORS = ["Exactly", "At least", "At most", "Technical judgment"];
const root = () => document.querySelector("#modalBody");
const by = (s) => root().querySelector(s);
const all = (s) => [...root().querySelectorAll(s)];
const project = (ctx) => ctx.state.project;
const findItem = (ctx, id) => project(ctx).items.find((i) => i.id === id);
const link = (ctx, d, page = 1) =>
  "/api/file?" +
  new URLSearchParams({ project: project(ctx).id, id: d.id }) +
  "#page=" +
  Number(page);
const opts = (ctx, values, selected) =>
  values
    .map(
      (v) =>
        "<option " +
        (selected === v ? "selected" : "") +
        ">" +
        ctx.esc(v) +
        "</option>",
    )
    .join("");

function show(ctx, title, html) {
  if (!document.querySelector("link[data-review-style]")) {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = new URL("./review.css", import.meta.url).href;
    css.dataset.reviewStyle = "1";
    document.head.append(css);
  }
  ctx.modal(
    title,
    '<div class="rv">' +
      html +
      '<output class="rv-error" role="alert"></output></div>',
  );
}
function failure(e) {
  const target = root()?.querySelector(".rv-error");
  if (target) {
    target.textContent = e.message || String(e);
    target.scrollIntoView({ block: "nearest" });
  }
}
function onClick(selector, func) {
  all(selector).forEach((el) =>
    el.addEventListener("click", async () => {
      try {
        await func(el);
      } catch (e) {
        failure(e);
      }
    }),
  );
}
function onSubmit(selector, func) {
  by(selector).addEventListener("submit", async (e) => {
    e.preventDefault();
    const submit = e.submitter;
    if (submit) submit.disabled = true;
    try {
      await func(e.target);
    } catch (err) {
      failure(err);
    } finally {
      if (submit) submit.disabled = false;
    }
  });
}
function helperBtn(id, label) {
  return '<button type="button" data-do="' + id + '">' + label + "</button>";
}
function citationButton(ctx, c, citations) {
  if (!c) return '<span class="rv-muted">No cited value</span>';
  const ix = citations.push(c) - 1;
  return (
    '<button class="rv-cite" type="button" data-cite="' +
    ix +
    '">' +
    ctx.esc(c.title || c.documentId) +
    " · " +
    ctx.esc(c.revision || "") +
    (c.sheetId ? " · Sheet " + ctx.esc(c.sheetId) : "") +
    (c.sheetRevision && c.sheetRevision !== c.revision
      ? " · Printed rev " + ctx.esc(c.sheetRevision)
      : "") +
    " · p. " +
    ctx.esc(c.page) +
    "</button>"
  );
}

function viewer(
  ctx,
  documentId,
  page = 1,
  excerpt = "",
  back = null,
  citedPage = page,
) {
  const d = project(ctx).documents.find((d) => d.id === documentId);
  if (!d) throw new Error("This source document is unavailable.");
  const pg = d.pages.find((p) => p.number === Number(page)) || d.pages[0];
  const E = ctx.esc;
  const source = link(ctx, d, pg.number);
  let indexText = E(
    pg.text ||
      "No readable text on this page. Supply a legible revision or try local OCR on import.",
  );
  if (pg.number === citedPage && excerpt && pg.text.includes(excerpt)) {
    const start = pg.text.indexOf(excerpt);
    indexText =
      E(pg.text.slice(0, start)) +
      "<mark>" +
      E(excerpt) +
      "</mark>" +
      E(pg.text.slice(start + excerpt.length));
  }
  show(
    ctx,
    "Source document",
    '<div class="rv-bar">' +
      (back ? helperBtn("back", "← Back") : "") +
      '<a class="rv-link" target="_blank" rel="noopener" href="' +
      E(source) +
      '">Open PDF at page ' +
      E(pg.number) +
      " ↗</a></div><h3>" +
      E(d.title) +
      "</h3><p>" +
      E(d.kind) +
      " · Revision " +
      E(d.revision) +
      " · " +
      (d.active ? "Applicable revision" : "Archived revision") +
      '</p><label>Page<select id="rvPage">' +
      d.pages
        .map(
          (p) =>
            '<option value="' +
            E(p.number) +
            '" ' +
            (p.number === pg.number ? "selected" : "") +
            ">" +
            E(p.number) +
            " of " +
            E(d.pages.length) +
            "</option>",
        )
        .join("") +
      "</select></label>" +
      (pg.number === citedPage && excerpt
        ? "<blockquote>" + E(excerpt) + "</blockquote>"
        : "") +
      '<div class="rv-view"><div><h4>Indexed page · ' +
      E(pg.method) +
      "</h4><pre>" +
      indexText +
      "</pre></div><div><h4>Original page · " +
      E(pg.number) +
      "</h4>" +
      '<img class="rv-original-page" alt="' +
      E(d.title + ", revision " + d.revision + ", page " + pg.number) +
      '"><p class="rv-page-fallback" hidden role="status">The page preview is unavailable. ' +
      '<a target="_blank" rel="noopener" href="' +
      E(source) +
      '">Open the original PDF at page ' +
      E(pg.number) +
      "</a>.</p></div></div>",
  );
  const image = by(".rv-original-page");
  const fallback = by(".rv-page-fallback");
  image.onerror = () => {
    image.hidden = true;
    fallback.hidden = false;
  };
  image.src =
    "/api/page?" +
    new URLSearchParams({
      project: project(ctx).id,
      id: d.id,
      page: pg.number,
    });
  if (back) onClick('[data-do="back"]', back);
  by("#rvPage").onchange = (e) =>
    viewer(ctx, d.id, Number(e.target.value), excerpt, back, citedPage);
}

function fileData(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onerror = () => reject(new Error("The PDF could not be read."));
    r.onload = () => resolve(String(r.result).split(",")[1]);
    r.readAsDataURL(file);
  });
}
export function openDocuments(ctx, itemId = "") {
  const p = project(ctx),
    item = findItem(ctx, itemId),
    E = ctx.esc;
  show(
    ctx,
    item ? "Item documents" : "Document register",
    '<div class="rv-bar">' +
      (item ? helperBtn("review", "← Product review") : "") +
      '<span class="rv-muted">' +
      (item ? E(item.identifier) + " · " + E(item.description) : E(p.name)) +
      "</span></div>" +
      '<div class="rv-docs">' +
      (p.documents
        .map((d) => {
          const unread = d.pages.filter((pg) => !pg.text).length;
          return (
            "<article><div><strong>" +
            E(d.title) +
            "</strong><small>" +
            E(d.kind) +
            " · " +
            E(d.revision) +
            " · " +
            E(d.pages.length) +
            " pages" +
            (unread ? " · " + unread + " unreadable" : "") +
            '</small></div><div class="rv-bar"><button data-view="' +
            E(d.id) +
            '">Read source</button>' +
            '<button type="button" data-plan="' +
            E(d.id) +
            '">Plan reading</button>' +
            (item
              ? '<label><input type="checkbox" data-link="' +
                E(d.id) +
                '" ' +
                (item.documentIds?.includes(d.id) ? "checked" : "") +
                "> Applies to item</label>"
              : "") +
            '<label><input type="checkbox" data-active="' +
            E(d.id) +
            '" ' +
            (d.active ? "checked" : "") +
            "> Active in project</label></div></article>"
          );
        })
        .join("") || "<p>No documents in this project yet.</p>") +
      "</div>" +
      '<details class="rv-box" ' +
      (!p.documents.length ? "open" : "") +
      '><summary>Add a PDF revision</summary><form id="rvUpload"><div class="rv-grid"><label>Document title<input name="title" required></label><label>Revision<input name="revision" required placeholder="Rev A"></label><label>Document type<select name="kind">' +
      opts(ctx, KINDS) +
      '</select></label><label>Source PDF<input name="file" type="file" accept="application/pdf,.pdf" required></label></div><label><input name="ocr" type="checkbox"> Try local English OCR on pages without text</label><p class="rv-muted">Adding a revision keeps its original PDF. Select the active revisions above after comparing them.</p><button class="rv-primary">Index document</button></form></details>',
  );
  if (item) onClick('[data-do="review"]', () => openReview(ctx, itemId));
  onClick("[data-view]", (el) =>
    viewer(ctx, el.dataset.view, 1, "", () => openDocuments(ctx, itemId)),
  );
  onClick("[data-plan]", async (el) =>
    (await import("./plan-reading.js")).openPlanReading(
      ctx,
      el.dataset.plan,
      itemId,
    ),
  );
  const change = async (el) => {
    try {
      if (el.dataset.active)
        await ctx.mutate("document-active", {
          documentId: el.dataset.active,
          active: el.checked,
        });
      else
        await ctx.mutate("document-link", {
          documentId: el.dataset.link,
          linked: el.checked,
          itemId,
        });
      openDocuments(ctx, itemId);
    } catch (e) {
      el.checked = !el.checked;
      failure(e);
    }
  };
  all("[data-link],[data-active]").forEach(
    (el) => (el.onchange = () => change(el)),
  );
  onSubmit("#rvUpload", async (form) => {
    const f = new FormData(form),
      file = f.get("file");
    if (file.size > 30 * 1024 * 1024)
      throw new Error("Choose a PDF up to 30 MiB.");
    by(".rv-error").textContent = "Indexing pages locally…";
    await ctx.mutate("document-add", {
      itemId,
      title: f.get("title"),
      documentRevision: f.get("revision"),
      kind: f.get("kind"),
      ocr: f.has("ocr"),
      filename: file.name,
      data: await fileData(file),
    });
    openDocuments(ctx, itemId);
  });
}
function palette(result) {
  return result.startsWith("Conflicts")
    ? "conflict"
    : result.startsWith("Matches")
      ? "match"
      : "pending";
}

function paneSizes(container, projectId) {
  const key = "procurement-tracker:review-panes:" + projectId;
  let widths = [22, 29];
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (
      Array.isArray(saved) &&
      saved.length === 2 &&
      saved.every((n) => Number.isFinite(n))
    )
      widths = saved;
  } catch {}
  const handles = [...container.querySelectorAll("[role=separator]")];
  function apply() {
    widths = widths.map((v) => Math.max(16, Math.min(36, v)));
    container.style.setProperty("--findings-width", widths[0] + "%");
    container.style.setProperty("--comparison-width", widths[1] + "%");
    handles.forEach((el, i) =>
      el.setAttribute("aria-valuenow", String(Math.round(widths[i]))),
    );
  }
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(widths));
    } catch {}
  }
  for (const [idx, el] of handles.entries()) {
    let drag = null;
    el.onpointerdown = (e) => {
      if (e.button !== 0) return;
      drag = { x: e.clientX, width: widths[idx] };
      el.setPointerCapture(e.pointerId);
      e.preventDefault();
    };
    el.onpointermove = (e) => {
      if (!drag) return;
      widths[idx] =
        drag.width +
        ((idx === 0 ? 1 : -1) * (e.clientX - drag.x) * 100) /
          container.clientWidth;
      apply();
    };
    el.onlostpointercapture = () => {
      drag = null;
      save();
    };
    el.onkeydown = (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      widths[idx] =
        e.key === "Home"
          ? 16
          : e.key === "End"
            ? 36
            : widths[idx] +
              (idx === 0 ? 1 : -1) * (e.key === "ArrowRight" ? 2 : -2);
      apply();
      save();
    };
  }
  apply();
}
function reviewSource(ctx, citation, displayPage) {
  const pane = by(".rv-source"),
    d = project(ctx).documents.find((doc) => doc.id === citation?.documentId),
    E = ctx.esc;
  if (!d || !d.pages.length) {
    pane.innerHTML =
      '<h4>Source document</h4><p class="rv-muted">Choose a cited requirement or product source to read its page.</p>';
    return;
  }
  const pg =
    d.pages.find((p) => p.number === Number(displayPage || citation.page)) ||
    d.pages[0];
  const excerpt = pg.number === citation.page ? citation.excerpt : "",
    text = pg.text || "",
    ix = excerpt ? text.indexOf(excerpt) : -1;
  const highlighted =
    ix >= 0
      ? E(text.slice(0, ix)) +
        "<mark>" +
        E(excerpt) +
        "</mark>" +
        E(text.slice(ix + excerpt.length))
      : E(text || "No readable text on this page.");
  const src = link(ctx, d, pg.number);
  pane.innerHTML = `<header class="rv-source-head"><div class="rv-kicker">Source document</div><h4>${E(d.title)}</h4><small>${E(d.kind)} · Rev ${E(d.revision)} · ${E(pg.method)}</small></header><div class="rv-controls"><label>Page <select id="rvPage">${d.pages.map((p) => `<option value="${E(p.number)}" ${p.number === pg.number ? "selected" : ""}>${E(p.number)} / ${E(d.pages.length)}</option>`).join("")}</select></label><label>Zoom <select id="rvZoom"><option value="100">Fit width</option><option value="125">125%</option><option value="160">160%</option><option value="200">200%</option></select></label><a class="rv-link" href="${E(src)}" target="_blank" rel="noopener">Original PDF ↗</a></div><div class="rv-paper" tabindex="0" aria-label="Original PDF page"><img class="rv-original-page" alt="${E(d.title + ", revision " + d.revision + ", page " + pg.number)}"><p class="rv-page-fallback" hidden role="status">Page preview unavailable. <a href="${E(src)}" target="_blank" rel="noopener">Open the original PDF</a>.</p></div>${excerpt ? `<blockquote><span>Supporting excerpt</span>${E(excerpt)}</blockquote>` : ""}<details class="rv-index"><summary>Indexed page text</summary><pre>${highlighted}</pre></details>`;
  const img = pane.querySelector("img");
  img.onerror = () => {
    img.hidden = true;
    pane.querySelector(".rv-page-fallback").hidden = false;
  };
  const sourceRegion =
    pg.number === citation.page && Array.isArray(citation.bbox)
      ? citation.bbox
      : null;
  img.src =
    (sourceRegion ? "/api/region?" : "/api/page?") +
    new URLSearchParams({
      project: project(ctx).id,
      id: d.id,
      page: pg.number,
      ...(sourceRegion ? { highlight: sourceRegion.join(",") } : {}),
    });
  by("#rvPage").onchange = (e) => {
    reviewSource(ctx, citation, Number(e.target.value));
    by("#rvPage").focus({ preventScroll: true });
  };
  by("#rvZoom").onchange = (e) => (img.style.width = e.target.value + "%");
}

export function openReview(ctx, itemId) {
  const p = project(ctx),
    item = findItem(ctx, itemId),
    r = item?.review,
    E = ctx.esc;
  if (!r) return;
  const refs = [];
  const cite = (c) => citationButton(ctx, c, refs);
  const evidence = ["requirements", "characteristics"]
    .flatMap((coll) =>
      (p[coll] || [])
        .filter((v) => v.itemId === itemId)
        .map(
          (v) =>
            `<article><span>${E(v.key)} · ${E(v.value)} ${E(v.unit)}<small>${coll === "requirements" ? "Requirement" : "Product data"}</small></span><button data-edit="${E(v.id)}" data-coll="${coll}">Edit</button></article>`,
        ),
    )
    .join("");
  const decisions = () =>
    r.decisions
      .map(
        (d) =>
          `<article><strong>${E(d.decision)}</strong><small>${E(d.reviewer)} · ${E(d.date)}</small>${d.recheck ? '<b class="rv-result pending">Recheck required</b>' : ""}<p>${E(d.explanation)}</p>${cite(d.citation)}</article>`,
      )
      .join("");
  const splitter = (label, id) =>
    `<div class="rv-divider" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize ${label} pane" aria-controls="${id}" aria-valuemin="16" aria-valuemax="36" title="Drag or use arrow keys to resize"></div>`;
  const findingButtons = r.findings
    .map(
      (f, i) =>
        `<button class="rv-finding" data-finding="${i}"><span>${E(f.key)}</span><small class="rv-result ${palette(f.result)}">${E(f.result)}</small></button>`,
    )
    .join("");
  show(
    ctx,
    "Submittal review",
    `<header class="rv-title"><div><div class="rv-kicker">${E(item.identifier)} / ${E(item.spec || "Unassigned section")}</div><h3>${E(item.description)}</h3><small>${E([item.manufacturer, item.model, item.options].filter(Boolean).join(" · ") || "Submitted model unspecified")}</small></div><div><strong>${E(r.status)}</strong><small>${E(r.scope)}</small></div></header><div class="rv-bar rv-actions">${helperBtn("docs", "Applicable documents")}${helperBtn("req", "Add requirement")}${helperBtn("char", "Add product evidence")}<a class="rv-link" href="${E("/api/export?" + new URLSearchParams({ project: p.id, item: itemId, type: "review" }))}">Export review PDF ↓</a></div><div class="rv-pane-jumps"><button data-pane="findings">Findings</button><button data-pane="source">Source</button><button data-pane="comparison">Comparison</button></div><div class="rv-workspace"><section class="rv-findings" id="rvFindings" tabindex="-1" aria-label="Findings"><h4>Findings <span>${r.findings.length}</span></h4><div class="rv-finding-list">${findingButtons || "<p>Add a cited requirement to start.</p>"}</div></section>${splitter("findings", "rvFindings")}<section class="rv-source" id="rvSource" tabindex="-1" aria-label="Source document"></section>${splitter("comparison", "rvComparison")}<section class="rv-comparison" id="rvComparison" tabindex="-1" aria-label="Selected comparison"></section></div>`,
  );
  const compare = by(".rv-comparison"),
    container = by(".rv-workspace");
  const changed = (idx, focus = false) => {
    refs.length = 0;
    const f = r.findings[idx];
    all("[data-finding]").forEach((btn, i) =>
      btn.setAttribute("aria-pressed", String(i === idx)),
    );
    const side = (label, value, source) =>
      `<section class="rv-value"><h5>${label}</h5><p>${E(value || "No cited value")}</p>${cite(source)}</section>`;
    compare.innerHTML =
      (f
        ? `<header><div class="rv-kicker">Comparison</div><h4>${E(f.key)}</h4>${f.planProposalId ? "<small>Submission phase · " + E(f.submissionPhase) + "</small>" : ""}<span class="rv-result ${palette(f.result)}">${E(f.result)}</span></header>${side("Required characteristic", f.required, f.requirementCitation)}${side("Submitted characteristic", f.submitted, f.productCitation)}${f.productModel ? `<small>${E(f.productModel)} · ${f.productSelected ? "Selected configuration" : "Outside selected evidence"}</small>` : ""}${f.sourceStatement ? "<small>Manufacturer statement</small>" : ""}<p>${E(f.explanation)}</p>${(f.relatedCitations || []).map(cite).join("")}${f.clarification ? `<section class="rv-question"><h5>Clarification needed</h5><p>${E(f.clarification)}</p></section>` : ""}${f.recheck ? `<button data-edit="${E(f.id)}" data-coll="requirements">Recheck cited evidence</button>` : ""}`
        : "<h4>Comparison</h4><p>No characteristic has been checked.</p>") +
      `<section class="rv-box"><h4>Reviewer decisions</h4>${decisions() || '<p class="rv-muted">No reviewer decision recorded.</p>'}${helperBtn("decision", "Record decision")}</section><details class="rv-box"><summary>Recorded evidence</summary><div class="rv-docs">${evidence || "No evidence recorded."}</div></details>${r.unresolved.length ? `<details class="rv-box"><summary>All clarifications (${r.unresolved.length})</summary><ul>${r.unresolved.map((s) => "<li>" + E(s) + "</li>").join("")}</ul></details>` : ""}`;
    onClick("[data-cite]", (el) => {
      const c = refs[Number(el.dataset.cite)];
      reviewSource(ctx, c);
      by(".rv-source").focus({ preventScroll: true });
      if (innerWidth <= 820)
        by(".rv-source").scrollIntoView({ block: "start" });
    });
    onClick('[data-do="decision"]', () =>
      editEvidence(ctx, itemId, "decisions"),
    );
    onClick("[data-edit]", (el) =>
      editEvidence(
        ctx,
        itemId,
        el.dataset.coll,
        p[el.dataset.coll].find((v) => v.id === el.dataset.edit),
      ),
    );
    reviewSource(ctx, f?.requirementCitation || f?.productCitation);
    compare.scrollTop = 0;
    if (focus) by(`[data-finding="${idx}"]`)?.focus({ preventScroll: true });
  };
  onClick("[data-finding]", (b) => changed(Number(b.dataset.finding), true));
  onClick("[data-pane]", (b) => {
    const el = by(".rv-" + b.dataset.pane);
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
  });
  onClick('[data-do="docs"]', () => openDocuments(ctx, itemId));
  onClick('[data-do="req"]', () => editEvidence(ctx, itemId, "requirements"));
  onClick('[data-do="char"]', () =>
    editEvidence(ctx, itemId, "characteristics"),
  );
  paneSizes(container, p.id);
  changed(0);
}
function editEvidence(ctx, itemId, coll, v = {}) {
  if (v.planProposalId) {
    const source = project(ctx).documents.find(
      (d) => d.id === v.citation.documentId,
    );
    if (
      source?.planReading?.proposals?.some((p) => p.id === v.planProposalId)
    ) {
      return import("./plan-reading.js").then((m) =>
        m.openPlanReading(ctx, v.citation.documentId, itemId, v.planProposalId),
      );
    }
  }
  const p = project(ctx),
    item = findItem(ctx, itemId),
    E = ctx.esc,
    req = coll === "requirements",
    decision = coll === "decisions";
  const docs = p.documents.filter(
    (d) =>
      d.active &&
      item.documentIds?.includes(d.id) &&
      (decision ||
        (req
          ? !["Manufacturer data", "Submittal"].includes(d.kind)
          : ["Manufacturer data", "Submittal", "Clarification"].includes(
              d.kind,
            ))),
  );
  const c = v.citation || {},
    title = decision
      ? "Record reviewer decision"
      : req
        ? "Requirement evidence"
        : "Submitted product evidence";
  const input = (key, label, value = "", required = false, type = "text") =>
    "<label>" +
    label +
    '<input type="' +
    type +
    '" name="' +
    key +
    '" value="' +
    E(String(value ?? "")) +
    '" ' +
    (required ? "required" : "") +
    "></label>";
  const checked = (key, label) =>
    '<label><input type="checkbox" name="' +
    key +
    '" ' +
    (v[key] ? "checked" : "") +
    "> " +
    label +
    "</label>";
  const cfg = decision
    ? '<div class="rv-grid">' +
      input("reviewer", "Reviewer", "", true) +
      input("date", "Decision date", ctx.state.today, true, "date") +
      '<label>Decision<select name="decision">' +
      opts(ctx, [
        "Clarification requested",
        "Reviewed",
        "Accepted deviation",
        "Rejected",
        "Accepted by authorized reviewer",
      ]) +
      '</select></label></div><label>Explanation<textarea name="explanation" required></textarea></label>'
    : '<div class="rv-grid">' +
      input("key", "Characteristic", v.key, true) +
      input("value", "Value in source", v.value, true) +
      input("unit", "Unit", v.unit) +
      input("condition", "Operating conditions", v.condition) +
      (req
        ? '<label>Comparison<select name="operator">' +
          FORMATS.map(
            (key, i) =>
              '<option value="' +
              key +
              '" ' +
              ((v.operator || "eq") === key ? "selected" : "") +
              ">" +
              OPERATORS[i] +
              "</option>",
          ).join("") +
          "</select></label>" +
          input("tolerance", "Documented ± tolerance", v.tolerance)
        : input(
            "manufacturer",
            "Manufacturer",
            v.manufacturer ?? item.manufacturer,
          ) +
          input(
            "model",
            "Exact model incl. suffix",
            v.model ?? item.model,
            true,
          ) +
          input("option", "Required selected option", v.option)) +
      "</div>" +
      (req
        ? checked(
            "performance",
            "Performance requires matching operating conditions",
          )
        : checked(
            "selected",
            "Source confirms inclusion in submitted configuration",
          ) + checked("statement", "Manufacturer compliance statement"));
  show(
    ctx,
    title,
    '<div class="rv-bar">' +
      helperBtn("back", "← Review") +
      "<span>" +
      E(item.identifier) +
      "</span></div>" +
      (!docs.length
        ? "<p>No applicable sources of this type. Link or add a revision to this item.</p>" +
          helperBtn("docs", "Manage sources")
        : '<form id="rvEvidence"><div class="rv-grid"><label>Source revision<select name="doc">' +
          docs
            .map(
              (d) =>
                '<option value="' +
                E(d.id) +
                '" ' +
                (c.documentId === d.id ? "selected" : "") +
                ">" +
                E(d.title) +
                " · " +
                E(d.revision) +
                "</option>",
            )
            .join("") +
          '</select></label><label>Page<select name="page"></select></label></div>' +
          '<div id="rvExtract"></div><label>Supporting excerpt<textarea name="excerpt" required placeholder="Select text above or copy a verbatim excerpt.">' +
          E(c.excerpt || "") +
          "</textarea></label>" +
          (!decision
            ? helperBtn("suggest", "Suggest fields from excerpt")
            : "") +
          cfg +
          (req
            ? '<label>Tolerance excerpt from the same page<textarea name="toleranceExcerpt">' +
              E(v.toleranceCitation?.excerpt || "") +
              "</textarea></label>"
            : "") +
          '<div class="rv-bar"><button class="rv-primary">' +
          (decision ? "Record decision" : "Save cited evidence") +
          "</button>" +
          (v.id ? helperBtn("remove", "Remove evidence") : "") +
          "</div></form>"),
  );
  onClick('[data-do="back"]', () => openReview(ctx, itemId));
  onClick('[data-do="docs"]', () => openDocuments(ctx, itemId));
  if (!docs.length) return;
  const form = by("#rvEvidence"),
    fields = form.elements,
    doc = () => docs.find((d) => d.id === fields.doc.value);
  const updatePage = () => {
    const d = doc(),
      page = d.pages.find((pg) => pg.number === Number(fields.page.value));
    by("#rvExtract").innerHTML =
      '<div class="rv-bar"><strong>Indexed text · ' +
      E(page.method) +
      '</strong><a target="_blank" rel="noopener" href="' +
      E(link(ctx, d, page.number)) +
      '">Read PDF ↗</a></div><pre tabindex="0">' +
      E(page.text || "No indexed text. Choose a readable revision.") +
      "</pre>" +
      helperBtn("select", "Use selected text");
    onClick('[data-do="select"]', () => {
      const sel = window.getSelection(),
        excerpt = sel?.toString() || "";
      if (!excerpt || !page.text.includes(excerpt))
        throw new Error("Select a passage from this indexed page.");
      fields.excerpt.value = excerpt;
    });
  };
  const updateDoc = (page = 1) => {
    fields.page.innerHTML = doc()
      .pages.map(
        (pg) =>
          "<option " +
          (pg.number === page ? "selected" : "") +
          ">" +
          E(pg.number) +
          "</option>",
      )
      .join("");
    updatePage();
  };
  updateDoc(c.page || 1);
  fields.doc.onchange = () => {
    fields.excerpt.value = "";
    updateDoc();
  };
  fields.page.onchange = () => {
    fields.excerpt.value = "";
    updatePage();
  };
  onClick('[data-do="suggest"]', () => {
    const proposed = suggestFromExcerpt(fields.excerpt.value);
    if (!proposed)
      throw new Error(
        "Select a single explicit “characteristic: value” line or enter the fields manually.",
      );
    for (const [k, val] of Object.entries(proposed)) fields[k].value = val;
    by(".rv-error").textContent =
      "Proposed fields are editable. Check the value, units, comparison and conditions before saving.";
  });
  onClick('[data-do="remove"]', async () => {
    if (
      window.confirm("Remove this evidence record and recalculate the review?")
    ) {
      await ctx.mutate("evidence-delete", {
        itemId,
        collection: coll,
        evidence: { id: v.id },
      });
      openReview(ctx, itemId);
    }
  });
  onSubmit("#rvEvidence", async () => {
    const f = Object.fromEntries(new FormData(form)),
      citation = {
        documentId: f.doc,
        page: Number(f.page),
        excerpt: f.excerpt,
      };
    if (decision) await ctx.mutate("decision-add", { itemId, ...f, citation });
    else {
      const evidence = {
        ...f,
        id: v.id,
        citation,
        selected: !!fields.selected?.checked,
        statement: !!fields.statement?.checked,
        performance: !!fields.performance?.checked,
      };
      if (f.tolerance)
        evidence.toleranceCitation = {
          ...citation,
          excerpt: f.toleranceExcerpt,
        };
      await ctx.mutate("evidence-save", { itemId, collection: coll, evidence });
    }
    openReview(ctx, itemId);
  });
}
// Optional extraction adapters can propose editable fields only. Saving always cites the source page.
export function suggestFromExcerpt(excerpt) {
  const line = excerpt.trim().match(/^([^:\n]{1,70}):\s*([^:\n]+)$/);
  if (!line) return null;
  const key = line[1].trim(),
    text = line[2].trim();
  const numeric = text.match(
    /^([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*([a-zA-Z³/%]+)?$/,
  );
  return numeric
    ? { key, value: numeric[1], unit: numeric[2] || "" }
    : { key, value: text, unit: "" };
}
