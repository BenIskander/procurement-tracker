const KINDS = [
  "Drawing",
  "Specification",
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
    " · p. " +
    Number(c.page) +
    "</button>"
  );
}

function viewer(ctx, documentId, page = 1, excerpt = "", back = null, citedPage = page) {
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
      source +
      '">Open PDF at page ' +
      pg.number +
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
            p.number +
            '" ' +
            (p.number === pg.number ? "selected" : "") +
            ">" +
            p.number +
            " of " +
            d.pages.length +
            "</option>",
        )
        .join("") +
      "</select></label>" +
      (pg.number === citedPage && excerpt ? "<blockquote>" + E(excerpt) + "</blockquote>" : "") +
      '<div class="rv-view"><div><h4>Indexed page · ' +
      E(pg.method) +
      "</h4><pre>" +
      indexText +
      '</pre></div><div><h4>Original page · ' + pg.number + '</h4>' +
      '<img class="rv-original-page" alt="' + E(d.title + ", revision " + d.revision + ", page " + pg.number) +
      '"><p class="rv-page-fallback" hidden role="status">The page preview is unavailable. ' +
      '<a target="_blank" rel="noopener" href="' + source + '">Open the original PDF at page ' +
      pg.number + '</a>.</p></div></div>',
  );
  const image = by(".rv-original-page");
  const fallback = by(".rv-page-fallback");
  image.onerror = () => {
    image.hidden = true;
    fallback.hidden = false;
  };
  image.src = "/api/page?" + new URLSearchParams({project: project(ctx).id, id: d.id, page: pg.number});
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
            d.pages.length +
            " pages" +
            (unread ? " · " + unread + " unreadable" : "") +
            '</small></div><div class="rv-bar"><button data-view="' +
            E(d.id) +
            '">Read source</button>' +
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
export function openReview(ctx, itemId) {
  const p = project(ctx),
    item = findItem(ctx, itemId),
    r = item?.review,
    E = ctx.esc,
    citations = [];
  if (!item || !r) return;
  const cite = (c) => citationButton(ctx, c, citations);
  const finding = (f) =>
    '<tr><th scope="row">' +
    E(f.key) +
    "</th><td>" +
    E(f.required) +
    cite(f.requirementCitation) +
    "</td><td>" +
    E(f.submitted || "—") +
    (f.productModel
      ? "<small>" +
        E(f.productModel) +
        (f.productSelected ? " · selected" : " · outside selected evidence") +
        "</small>"
      : "") +
    (f.sourceStatement ? "<small>Manufacturer statement</small>" : "") +
    cite(f.productCitation) +
    '</td><td><b class="rv-result ' +
    palette(f.result) +
    '">' +
    E(f.result) +
    "</b><p>" +
    E(f.explanation) +
    "</p>" +
    (f.recheck
      ? '<button type="button" data-edit="' +
        E(f.id) +
        '" data-coll="requirements">Recheck cited evidence</button>'
      : "") +
    (f.relatedCitations || []).map(cite).join("") +
    "</td></tr>";
  const decisions = (r.decisions || [])
    .map(
      (d) =>
        "<article><strong>" +
        E(d.decision) +
        "</strong> · " +
        E(d.reviewer) +
        " · " +
        E(d.date) +
        (d.recheck
          ? ' <b class="rv-result pending">Recheck required</b>'
          : "") +
        "<p>" +
        E(d.explanation) +
        "</p>" +
        cite(d.citation) +
        "</article>",
    )
    .join("");
  const evidence = ["requirements", "characteristics"]
    .flatMap((coll) =>
      (p[coll] || [])
        .filter((v) => v.itemId === itemId)
        .map(
          (v) =>
            "<article><span>" +
            E(v.key) +
            " · " +
            E(v.value) +
            " " +
            E(v.unit || "") +
            " <small>" +
            (coll === "requirements" ? "Requirement" : "Product data") +
            '</small></span><button data-edit="' +
            E(v.id) +
            '" data-coll="' +
            coll +
            '">Edit</button></article>',
        ),
    )
    .join("");
  show(
    ctx,
    "Product review",
    '<div class="rv-kicker">' +
      E(item.identifier) +
      " / " +
      E(item.spec || "Unassigned section") +
      "</div><h3>" +
      E(item.description) +
      "</h3><p>" +
      E(
        [item.manufacturer, item.model, item.options]
          .filter(Boolean)
          .join(" · ") || "Submitted configuration is missing.",
      ) +
      "</p>" +
      '<div class="rv-summary"><strong>' +
      E(r.status) +
      "</strong><span>" +
      E(r.scope) +
      "</span></div>" +
      '<div class="rv-bar">' +
      helperBtn("docs", "Applicable documents") +
      helperBtn("req", "Add requirement") +
      helperBtn("char", "Add product evidence") +
      '<a class="rv-link" href="/api/export?' +
      new URLSearchParams({ project: p.id, item: itemId, type: "review" }) +
      '">Export review PDF ↓</a></div>' +
      '<div class="rv-table"><table><thead><tr><th>Characteristic</th><th>Required</th><th>Submitted</th><th>Result &amp; evidence</th></tr></thead><tbody>' +
      (r.findings.map(finding).join("") ||
        '<tr><td colspan="4">Add a cited requirement and product evidence to begin checking this configuration.</td></tr>') +
      "</tbody></table></div>" +
      (r.unresolved.length
        ? '<details class="rv-box" open><summary>Clarifications &amp; unresolved items (' +
          r.unresolved.length +
          ")</summary><ul>" +
          r.unresolved.map((s) => "<li>" + E(s) + "</li>").join("") +
          "</ul></details>"
        : "") +
      '<details class="rv-box"><summary>Recorded evidence</summary><div class="rv-docs">' +
      (evidence || "No evidence recorded.") +
      "</div></details>" +
      '<section class="rv-box"><div class="rv-bar"><h4>Reviewer decisions</h4>' +
      helperBtn("decision", "Record decision") +
      "</div>" +
      (decisions || '<p class="rv-muted">No reviewer decision recorded.</p>') +
      "</section>",
  );
  onClick("[data-cite]", (el) => {
    const c = citations[Number(el.dataset.cite)];
    viewer(ctx, c.documentId, c.page, c.excerpt, () => openReview(ctx, itemId));
  });
  onClick('[data-do="docs"]', () => openDocuments(ctx, itemId));
  onClick('[data-do="req"]', () => editEvidence(ctx, itemId, "requirements"));
  onClick('[data-do="char"]', () =>
    editEvidence(ctx, itemId, "characteristics"),
  );
  onClick('[data-do="decision"]', () => editEvidence(ctx, itemId, "decisions"));
  onClick("[data-edit]", (el) =>
    editEvidence(
      ctx,
      itemId,
      el.dataset.coll,
      p[el.dataset.coll].find((v) => v.id === el.dataset.edit),
    ),
  );
}
function editEvidence(ctx, itemId, coll, v = {}) {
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
      link(ctx, d, page.number) +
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
          pg.number +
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
