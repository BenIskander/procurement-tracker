const pageRoot = () => document.querySelector("#planReading");
const project = (ctx) => ctx.state.project;
const doc = (ctx, id) => project(ctx).documents.find((d) => d.id === id);
const input = (ctx, key, label, value = "", required = false) =>
  `<label>${ctx.esc(label)}<input name="${key}" value="${ctx.esc(value)}" ${required ? "required" : ""}></label>`;

function show(ctx, title, html) {
  if (!document.querySelector("[data-plan-style]")) {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "/plan-reading.css";
    css.dataset.planStyle = "1";
    document.head.append(css);
  }
  ctx.modal(
    title,
    `<div id="planReading">${html}<p id="planError" role="alert"></p></div>`,
  );
}

function error(e) {
  const target = document.querySelector("#planError");
  if (target) {
    target.textContent = e.message || String(e);
    target.tabIndex = -1;
    target.scrollIntoView({ block: "nearest" });
    target.focus({ preventScroll: true });
  }
}

function bind(selector, event, action) {
  pageRoot()
    .querySelectorAll(selector)
    .forEach((el) =>
      el.addEventListener(event, async (e) => {
        if (event === "submit") e.preventDefault();
        try {
          await action(el, e);
        } catch (problem) {
          error(problem);
        }
      }),
    );
}

async function read(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Local request failed.");
  return data;
}

async function job(ctx, op, payload) {
  const projectId = project(ctx).id;
  const status = document.querySelector("#planProgress");
  const started = await ctx.api(op, payload);
  let state = started;
  while (["running", "queued"].includes(state.status)) {
    if (status?.isConnected) {
      status.textContent =
        state.message + " Processing remains on this computer.";
      if (op === "model-install") {
        const device = await read("/api/local-model");
        if (device.progress)
          status.textContent =
            device.progress.artifact +
            " · " +
            Math.round(device.progress.receivedBytes / 1048576) +
            " / " +
            Math.round(device.progress.totalBytes / 1048576) +
            " MB downloaded.";
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
    state = await read("/api/job?" + new URLSearchParams({ id: started.id }));
  }
  if (state.status === "failed") throw Error(state.message);
  if (project(ctx).id === projectId) await ctx.refresh(projectId);
  return state;
}

function exportLink(ctx, id, type, label) {
  const url =
    "/api/export?" +
    new URLSearchParams({ project: project(ctx).id, document: id, type });
  return `<a class="btn" href="${ctx.esc(url)}" download>${label}</a>`;
}

export async function openPlanReading(
  ctx,
  documentId,
  itemId = "",
  proposalId = "",
) {
  const originProject = project(ctx).id;
  const d = doc(ctx, documentId);
  if (!d) throw Error("Select a project document.");
  const E = ctx.esc,
    reading = d.planReading || {},
    pages = reading.pages || [];
  const modelStatus = await read("/api/local-model");
  if (project(ctx).id !== originProject) return;
  const identities = pages
    .map((p) => {
      const i = p.identity || {};
      return `<details class="planIdentity" ${i.state === "confirmed" ? "" : "open"}><summary>Sheet ${E(i.sheetId || "?")} · PDF page ${E(p.number)} · ${E(i.state || "unconfirmed")}</summary>
      ${(i.questions || []).map((q) => `<p class="planQuestion">${E(q)}</p>`).join("")}
      <form data-plan-identity="${E(p.number)}" class="planIdentityForm"><div class="planFields">
      ${input(ctx, "sheetId", "Printed sheet identifier", i.sheetId, true)}${input(ctx, "title", "Drawing title", i.title, true)}
      ${input(ctx, "discipline", "Discipline", i.discipline, true)}${input(ctx, "revision", "Printed revision", i.revision, true)}
      ${input(ctx, "issueDate", "Issue date (YYYY-MM-DD)", i.issueDate, true)}${input(ctx, "reviewer", "Confirmed by", i.confirmedBy || "", true)}
      </div><button class="btn" type="submit">Confirm identity and revision</button></form>
      <details><summary>Legends, notes and references</summary>
      ${(p.context || []).map((c) => `<p><strong>${E(c.kind)}</strong> · ${E(c.text)}</p>`).join("")}
      ${(p.references || []).map((r) => `<p>${E(r.target)} · ${E(r.status)}</p>`).join("") || "<p>No explicit references recorded.</p>"}</details></details>`;
    })
    .join("");
  const rows = (reading.proposals || [])
    .map((p) => {
      const c = p.citation || {};
      return `<button type="button" class="planProposal" data-plan-proposal="${E(p.id)}">
      <span><strong>${E(p.tag || "Unassigned tag")} · ${E(p.key)}</strong><small>${E(p.operator)} ${E(p.value)} ${E(p.unit)}${p.condition ? " at " + E(p.condition) : ""}</small>
      <small>Sheet ${E(c.sheetId || "?")} · PDF page ${E(c.page)} · ${E(p.submissionPhase)}</small></span>
      <span class="planState">${E(p.status || "proposed")}${p.recheck ? " · Recheck" : ""}</span></button>`;
    })
    .join("");
  show(
    ctx,
    "Plan reading",
    `<header class="planHeader"><div><h3>${E(d.title)}</h3><p>${E(d.kind)} · Revision ${E(d.revision)} · Workflow ${E(reading.version || "1.0.0")}</p></div><div>${reading.proposals ? exportLink(ctx, documentId, "plan", "Evidence PDF") + exportLink(ctx, documentId, "plan-json", "Evidence JSON") : ""}</div></header>
    <form id="planAnalyze"><label><input type="checkbox" name="ocr"> Use local OCR for image regions</label>
    <label><input type="checkbox" name="useModel" ${modelStatus.installed ? "" : "disabled"}> Include Qwen3-VL image proposals ${modelStatus.installed ? "" : "(set up in Settings)"}</label>
    <button class="btn primary" type="submit" data-plan-analyze>Analyze document locally</button><output id="planProgress" role="status"></output></form>
    <p class="helpText">Check the identity and source before using a proposal. Printed dimensions, model suffixes, selected options and operating conditions require the same supporting evidence as other review findings.</p>
    ${reading.recheck ? '<p class="planQuestion">The original source changed. Recheck the evidence.</p>' : ""}
    <details ${pages.some((p) => p.identity?.state !== "confirmed") ? "open" : ""}><summary>Drawing identity and context · ${pages.length} pages</summary>${identities || "<p>Run the local analysis to identify pages.</p>"}</details>
    <div class="planWork"><section aria-label="Proposed requirements"><h3>Proposed requirements · ${(reading.proposals || []).length}</h3>${rows || "<p>No supported explicit requirements extracted. Inspect the source and add cited evidence manually where needed.</p>"}</section><section id="planSelected" aria-label="Selected plan evidence"><p>Select a proposal to inspect its source and corrections.</p></section></div>
    <details><summary>Unresolved questions and processing record</summary>${(reading.questions || []).map((q) => `<p>${E(q)}</p>`).join("")}<pre>${E(JSON.stringify(reading.metrics || {}, null, 2))}</pre></details>
    ${reading.proposals ? '<button class="btn" type="button" id="planClear">Clear derived proposals</button>' : ""}`,
  );
  bind("#planAnalyze", "submit", async (form) => {
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await job(ctx, "plan-analyze", {
        documentId,
        ocr: form.elements.ocr.checked,
        useModel: form.elements.useModel.checked,
      });
      if (
        project(ctx).id === originProject &&
        doc(ctx, documentId) &&
        document.querySelector("#dialog")?.open &&
        document.querySelector("#planAnalyze") === form
      )
        openPlanReading(ctx, documentId, itemId);
    } finally {
      button.disabled = false;
    }
  });
  bind("[data-plan-identity]", "submit", async (form) => {
    const fields = Object.fromEntries(new FormData(form));
    await ctx.mutate("plan-identity", {
      documentId,
      page: Number(form.dataset.planIdentity),
      confirmed: true,
      reviewer: fields.reviewer,
      identity: fields,
    });
    openPlanReading(ctx, documentId, itemId);
  });
  bind("[data-plan-proposal]", "click", (el) =>
    selectProposal(ctx, documentId, el.dataset.planProposal, itemId),
  );
  bind("#planClear", "click", async () => {
    if (
      confirm(
        "Clear derived proposals for this document? Accepted requirements remain in the item review and will require recheck.",
      )
    ) {
      await ctx.mutate("analysis-clear", { documentId, confirm: true });
      openPlanReading(ctx, documentId, itemId);
    }
  });
  if (proposalId && (reading.proposals || []).some((p) => p.id === proposalId))
    selectProposal(ctx, documentId, proposalId, itemId);
}

function selectProposal(ctx, documentId, proposalId, itemId) {
  const d = doc(ctx, documentId),
    p = d.planReading.proposals.find((p) => p.id === proposalId),
    E = ctx.esc;
  const c = p.citation;
  const page = d.planReading.pages.find((pg) => pg.number === c.page);
  const crop = c.bbox && [
    Math.max(0, c.bbox[0] - 60),
    Math.max(0, c.bbox[1] - 60),
    Math.min(page.width, c.bbox[2] + 60),
    Math.min(page.height, c.bbox[3] + 60),
  ];
  const imageUrl = (full) =>
    "/api/region?" +
    new URLSearchParams({
      project: project(ctx).id,
      id: documentId,
      page: c.page,
      ...(c.bbox ? { highlight: c.bbox.join(",") } : {}),
      ...(!full && crop ? { bbox: crop.join(",") } : {}),
    });
  const selected = document.querySelector("#planSelected");
  pageRoot()
    .querySelectorAll("[data-plan-proposal]")
    .forEach((el) =>
      el.classList.toggle("selected", el.dataset.planProposal === proposalId),
    );
  selected.innerHTML = `<h3>${E(p.tag || "")} · ${E(p.key)}</h3>
    <p>Sheet ${E(c.sheetId || "?")} · PDF page ${E(c.page)} · Document revision ${E(c.revision || d.revision)}${c.sheetRevision ? " · Printed revision " + E(c.sheetRevision) : ""}${c.issueDate ? " · Issued " + E(c.issueDate) : ""}</p>
    <a href="${E("/api/file?" + new URLSearchParams({ project: project(ctx).id, id: documentId }))}#page=${Number(c.page)}" target="_blank" rel="noopener">Open original PDF</a>
    ${crop ? '<button class="btn" type="button" id="planImageToggle" aria-pressed="false">Show full sheet</button>' : ""}
    <img class="planSource" data-plan-region src="${E(imageUrl(false))}" alt="Original source context with the supporting region highlighted">
    <blockquote>${E(c.excerpt)}</blockquote><p>${E(c.method)} · ${E(p.origin || "")}</p>
    <p class="planQuestion">${E(Array.isArray(p.uncertainty) && p.uncertainty.length ? p.uncertainty.join("\n") : "Verify the cited value against the original page.")}</p>
    <p>${E(Array.isArray(p.context) ? p.context.map((c) => c.kind + " · " + c.text).join("\n") : p.context || "")}</p>
    <details><summary>Correct the source transcription</summary><p>Check the highlighted original before recording a corrected supporting line. The extracted text and prior evidence remain in the audit record.</p>
    <form id="planTranscription"><label>Supporting line checked against the source<textarea name="text" required>${E(c.excerpt)}</textarea></label>
    ${input(ctx, "reviewer", "Checked by", "", true)}
    <label><input name="confirmed" type="checkbox" required> I checked this line against the original source region.</label><button class="btn" type="submit">Record reviewer transcription</button></form></details>
    ${p.transcriptions?.length ? "<p>Reviewer transcription by " + E(p.transcriptions.at(-1).reviewer) + " · " + E(p.transcriptions.at(-1).at) + "</p>" : ""}
    <form id="planAccept"><label>Procurement item<select name="itemId" required><option value="">Select an item</option>${project(
      ctx,
    )
      .items.map(
        (i) =>
          `<option value="${E(i.id)}" ${(p.itemId || itemId) === i.id ? "selected" : ""}>${E(i.identifier)} · ${E(i.description)}</option>`,
      )
      .join("")}</select></label>
    <div class="planFields">${["tag", "key", "value", "unit", "condition"].map((k) => input(ctx, k, { key: "Characteristic", value: "Original value", condition: "Operating conditions", uncertainty: "Uncertainty or reviewer note", tag: "Equipment tag", unit: "Unit" }[k], p[k], ["key", "value"].includes(k))).join("")}
    <label>Comparison<select name="operator">${["eq", "min", "max", "technical"].map((v) => `<option value="${v}" ${p.operator === v ? "selected" : ""}>${E(v)}</option>`).join("")}</select></label>
    <label>Submission phase<select name="submissionPhase">${["unspecified", "bid", "construction", "closeout"].map((v) => `<option value="${v}" ${p.submissionPhase === v ? "selected" : ""}>${E(v)}</option>`).join("")}</select></label></div>
    <label>Questions and reviewer notes (one per line)<textarea name="uncertainty">${E(Array.isArray(p.uncertainty) ? p.uncertainty.join("\n") : p.uncertainty || "")}</textarea></label><div class="planButtons"><button class="btn primary" type="submit" data-plan-accept>Use as requirement</button><button class="btn" type="button" id="planReject">Reject proposal</button></div></form>`;
  bind("#planAccept", "submit", async (form) => {
    const fields = Object.fromEntries(new FormData(form)),
      target = fields.itemId;
    delete fields.itemId;
    fields.uncertainty = String(fields.uncertainty || "")
      .split(/\n/)
      .map((q) => q.trim())
      .filter(Boolean);
    await ctx.mutate("plan-proposal", {
      documentId,
      proposalId,
      status: "accepted",
      itemId: target,
      corrections: fields,
    });
    await openPlanReading(ctx, documentId, target);
    selectProposal(ctx, documentId, proposalId, target);
  });
  bind("#planTranscription", "submit", async (form) => {
    const fields = Object.fromEntries(new FormData(form));
    await ctx.mutate("plan-transcription", {
      documentId,
      proposalId,
      text: fields.text,
      reviewer: fields.reviewer,
      confirmed: form.elements.confirmed.checked,
    });
    await openPlanReading(ctx, documentId, itemId, proposalId);
  });
  bind("#planImageToggle", "click", (button) => {
    const full = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(full));
    button.textContent = full ? "Show context crop" : "Show full sheet";
    selected.querySelector("[data-plan-region]").src = imageUrl(full);
  });
  bind("#planReject", "click", async () => {
    if (
      p.status === "accepted" &&
      !confirm(
        "Withdraw this plan-generated requirement from the item review and retain its proposal record?",
      )
    )
      return;
    await ctx.mutate("plan-proposal", {
      documentId,
      proposalId,
      status: "rejected",
    });
    await openPlanReading(ctx, documentId, itemId);
  });
}

export async function openAnalysisSettings(ctx) {
  const E = ctx.esc,
    state = await read("/api/local-model");
  show(
    ctx,
    "Private local analysis",
    `<h3>Qwen3-VL-2B-Instruct</h3>
    <p>Setup downloads the pinned model, vision component and local runtime. Document processing uses installed files on this device. Model proposals require source validation and reviewer confirmation.</p>
    <div class="planStatus"><strong>${E(state.installed ? "Installed and verified" : state.installState || "Setup required")}</strong>
    <p>${state.ready ? "Local inference is running." : "Local inference is stopped."} Native PDF reading works independently of this optional model.</p>
    ${state.error ? '<p class="planQuestion">' + E(state.error) + "</p>" : ""}
    <details><summary>Verified files, cache location and processing metrics</summary><pre>${E(JSON.stringify(state, null, 2))}</pre></details></div>
    <form id="modelInstall"><p>The one-time download is approximately 1.6 GB. Keep this window open to see its result.</p><button type="submit" class="btn primary">Download verified model and runtime</button></form>
    <form id="modelExisting"><label>Existing verified model package directory<input name="existingDirectory" required placeholder="Folder containing the pinned local analysis assets"></label><button class="btn" type="submit">Use existing local assets</button></form>
    <div class="planButtons"><button class="btn" id="modelStart" type="button">Start local inference</button><button class="btn" id="modelStop" type="button">Stop inference</button><button class="btn" id="modelClear" type="button">Remove model cache</button></div>
    <output id="planProgress" role="status"></output>`,
  );
  bind("#modelInstall", "submit", async (form) => {
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await job(ctx, "model-install", { acceptDownload: true });
      await openAnalysisSettings(ctx);
    } finally {
      button.disabled = false;
    }
  });
  bind("#modelExisting", "submit", async (form) => {
    await job(ctx, "model-install", {
      existingDirectory: form.elements.existingDirectory.value,
    });
    openAnalysisSettings(ctx);
  });
  bind("#modelStart", "click", async () => {
    await job(ctx, "model-start", {});
    openAnalysisSettings(ctx);
  });
  bind("#modelStop", "click", async () => {
    await ctx.api("model-stop");
    openAnalysisSettings(ctx);
  });
  bind("#modelClear", "click", async () => {
    if (
      confirm(
        "Remove the installed analysis model and its cache? Project documents remain saved.",
      )
    ) {
      await ctx.api("model-clear", { confirm: true });
      openAnalysisSettings(ctx);
    }
  });
}
