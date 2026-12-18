/* Import controls never place raw worksheet text into the DOM. */
export function openImport(ctx) {
  if (!document.querySelector('link[href="/import.css"]')) {
    const style = Object.assign(document.createElement("link"), {
      rel: "stylesheet",
      href: "/import.css",
    });
    document.head.append(style);
  }
  const e = (v) => ctx.esc(String(v ?? ""));
  const project = ctx.state.project;
  const history = (project.imports ?? []).slice().reverse();
  ctx.modal(
    "Import procurement log",
    `
    <div class="importPanel">
      <p>Import into <strong>${e(project.name)}</strong>. Review the worksheet and proposed edits before saving.</p>
      <label class="importFile">Source spreadsheet
        <input type="file" accept=".xlsx,.csv" id="logFile">
        <small>Excel workbook (.xlsx) or CSV · up to 16 MiB</small>
      </label>
      <div id="importStatus" role="status"></div><div id="importConfig"></div>
      ${
        history.length
          ? `<details class="importHistory"><summary>Previous imports (${history.length})</summary>
        <ul>${history
          .map(
            (
              f,
            ) => `<li><a download href="/api/file?project=${encodeURIComponent(project.id)}&amp;id=${encodeURIComponent(f.id)}">${e(f.filename)}</a>
          · ${e(f.sheet)} · ${e((f.importedAt || "").slice(0, 10))}
          · ${e(f.summary?.add ?? 0)} added · ${e(f.summary?.change ?? 0)} changed · ${e(f.summary?.rejected ?? 0)} rejected
          ${f.issues?.length ? `<details><summary>${f.issues.length} issue(s)</summary><ul>${f.issues.map((i) => `<li>Row ${e(i.row)} · ${e(i.field)} · ${e(i.message)}</li>`).join("")}</ul></details>` : ""}</li>`,
          )
          .join("")}</ul></details>`
          : ""
      }
    </div>`,
  );
  const panel = document.querySelector("#modalBody .importPanel");
  const fileInput = panel.querySelector("#logFile");
  const config = panel.querySelector("#importConfig");
  const status = panel.querySelector("#importStatus");
  let payload = null;
  let preview = null;
  let sequence = 0;

  const message = (text, error = false) => {
    status.textContent = text;
    status.className = error ? "importError" : "";
  };
  function columns(p) {
    const options = (key) =>
      p.headers
        .map(
          (h, i) =>
            `<option value="${i}" ${p.mapping[key] === i ? "selected" : ""}>${i + 1} · ${e(h)}</option>`,
        )
        .join("");
    return Object.entries(p.fields)
      .map(
        ([key, label]) =>
          `<label>${e(label)}<select data-field="${e(key)}"><option value="">Skip</option>${options(key)}</select></label>`,
      )
      .join("");
  }
  function render(p, expanded = false) {
    const s = p.summary;
    const grid = p.rows.length
      ? `<div class="importScroll"><table><thead><tr>${p.headers.map((h) => `<th>${e(h)}</th>`).join("")}</tr></thead>
      <tbody>${p.rows.map((r) => `<tr>${p.headers.map((_, i) => `<td>${e(r[i])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
      : "<p>No rows after this header.</p>";
    config.innerHTML = `<div class="importGrid importSource">
      <label>Worksheet<select id="logSheet">${p.sheets.map((s) => `<option ${s === p.sheet ? "selected" : ""}>${e(s)}</option>`).join("")}</select></label>
      <label>Header row<input id="logHeader" type="number" min="1" max="25000" step="1" value="${p.header}"></label>
      <button id="reloadSheet" type="button">Read worksheet</button></div>
      <details><summary>Worksheet preview · first ${p.rows.length} data rows</summary>${grid}</details>
      <details ${expanded || (!p.mapping.identifier && !p.mapping.id) ? "open" : ""}><summary>Column mapping · ${Object.keys(p.mapping).length} fields</summary>
        <p>Match an item identifier and description for new items. Blank cells keep existing values. Notes on existing items stay as entered.</p>
        <div class="importGrid">${columns(p)}</div><button type="button" id="remap">Preview mapping</button></details>
      <h3>Proposed changes</h3><p class="importCounts"><strong>${s.add} additions</strong> · ${s.change} changes · ${s.unchanged} unchanged · ${s.rejected} rejected · ${s.corrections} field corrections</p>
      ${s.corrections ? "<p>Fields needing correction are skipped. Other valid fields in the same row can be applied.</p>" : ""}
      ${
        p.issues.length
          ? `<details open><summary>Import issues (${p.issues.length})</summary><div class="importScroll"><table><thead><tr><th>Row</th><th>Field</th><th>Source value</th><th>Correction</th></tr></thead>
        <tbody>${p.issues.map((i) => `<tr><td>${e(i.row)}</td><td>${e(i.field)}</td><td>${e(i.value)}</td><td>${e(i.message)}</td></tr>`).join("")}</tbody></table></div></details>`
          : ""
      }
      <details ${s.change ? "open" : ""}><summary>Review row details (${p.proposals.length})</summary>
        <div class="importScroll"><table><thead><tr><th>Row</th><th>Item</th><th>Result</th><th>Changes</th></tr></thead>
        <tbody>${p.proposals
          .map(
            (
              row,
            ) => `<tr><td>${e(row.row)}</td><td>${e(row.identifier)} ${e(row.description)}</td><td>${e(row.status)}</td>
        <td>${
          e(row.reason) ||
          Object.entries(row.changes)
            .map(
              ([key, c]) =>
                `<div><strong>${e(p.fields[key])}</strong> ${e(c.old || (c.old === 0 ? "0" : "—"))} → ${e(c.new)}</div>`,
            )
            .join("") ||
          "—"
        }</td></tr>`,
          )
          .join("")}</tbody></table></div></details>
      <div class="importApply"><button type="button" class="primary" id="applyLog" ${s.add + s.change + s.unchanged === 0 ? "disabled" : ""}>Apply reviewed import</button></div>`;
    const apply = config.querySelector("#applyLog");
    const disable = () => {
      apply.disabled = true;
      message("Update the preview to apply these selections.");
    };
    config
      .querySelectorAll("input, select")
      .forEach((control) => control.addEventListener("input", disable));
    const settings = () => ({
      sheet: config.querySelector("#logSheet").value,
      header: Number(config.querySelector("#logHeader").value),
    });
    config.querySelector("#logSheet").onchange = () =>
      read({ sheet: config.querySelector("#logSheet").value, header: 1 });
    config.querySelector("#reloadSheet").onclick = () => read(settings());
    config.querySelector("#remap").onclick = () => {
      const mapping = {};
      config.querySelectorAll("[data-field]").forEach((select) => {
        if (select.value !== "")
          mapping[select.dataset.field] = Number(select.value);
      });
      read({ ...settings(), mapping }, true);
    };
    apply.onclick = async () => {
      if (!preview) return;
      apply.disabled = true;
      try {
        await ctx.mutate("import-apply", {
          ...payload,
          accept: true,
          revision: preview.projectRevision,
        });
        ctx.close();
        ctx.toast(
          `Imported ${s.add} new and ${s.change} changed items. ${s.rejected} rows rejected.`,
        );
      } catch (err) {
        message(err.message, true);
        apply.disabled = false;
      }
    };
  }
  async function read(settings, expanded = false) {
    const token = ++sequence;
    const draft = {
      filename: payload.filename,
      data: payload.data,
      ...settings,
    };
    config.inert = true;
    message("Reading local spreadsheet…");
    try {
      const projectRevision = ctx.state.project.revision;
      const p = await ctx.api("import-preview", draft);
      if (token !== sequence || !panel.isConnected) return;
      payload = {
        ...draft,
        header: p.header,
        sheet: p.sheet,
        mapping: p.mapping,
      };
      preview = { ...p, projectRevision };
      render(p, expanded);
      message("");
    } catch (err) {
      if (token !== sequence) return;
      preview = null;
      const btn = config.querySelector("#applyLog");
      if (btn) btn.disabled = true;
      message(err.message, true);
    } finally {
      if (token === sequence) config.inert = false;
    }
  }
  fileInput.onchange = async () => {
    const f = fileInput.files[0];
    const token = ++sequence;
    payload = preview = null;
    config.replaceChildren();
    if (!f) return;
    if (f.size > 16 * 1024 * 1024) {
      message("Choose a file up to 16 MiB.", true);
      return;
    }
    try {
      const uri = await new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result));
        r.onerror = () => reject(new Error("The file could not be read."));
        r.readAsDataURL(f);
      });
      if (token !== sequence) return;
      payload = { filename: f.name, data: uri.slice(uri.indexOf(",") + 1) };
      await read({});
    } catch (err) {
      message(err.message, true);
    }
  };
}
