/* Exercise plan-reading through normal application entry points on fictional data. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const os = require("node:os");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { createInterface } = require("node:readline");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function verify() {
  const root = path.resolve(__dirname, "..");
  const temp = await fs.mkdtemp(path.join(os.tmpdir(), "plan-reading-ui-"));
  const output = path.join(root, "docs", "screenshots", "plan-reading");
  await fs.mkdir(output, { recursive: true });
  const server = spawn(process.env.PYTHON || "python", ["-B", path.join(__dirname, "test_server.py"),
    path.join(root, "app.py"), "--no-browser", "--port", "0", "--data-dir", path.join(temp, "projects")],
    { windowsHide:true, stdio:["pipe", "pipe", "inherit"],
      env:{...process.env, PROCUREMENT_ANALYSIS_CACHE:path.join(temp, "empty-analysis-cache")} });
  const lines = createInterface({ input:server.stdout });
  const [first] = await once(lines, "line");
  const url = first.match(/http:\/\/127\.0\.0\.1:\d+/)[0];
  let browser;
  try {
    browser = await chromium.launch({ headless:true, executablePath:process.env.CHROMIUM_EXE || undefined });
    const page = await browser.newPage({ viewport:{ width:1440, height:1000 } });
    page.setDefaultTimeout(15000);
    const errors = [];
    const nonlocal = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", request => {
      if (!request.url().startsWith(url + "/") && !request.url().startsWith("data:")) nonlocal.push(request.url());
    });
    let state = await (await page.request.get(url + "/api/state")).json();
    const api = async (op, payload) => {
      const response = await page.request.post(url + "/api/" + op, { data:{
        projectId:state.project.id, revision:state.project.revision, ...payload,
      } });
      assert.equal(response.status(), 200, await response.text());
      const result = await response.json();
      if (result.project) state = result;
      return result;
    };
    await api("project-new", { name:"Fictional Plan Verification Fieldhouse", number:"PV-01" });
    await api("item-save", { item:{ identifier:"AHU-01", description:"Fictional plan-reading air handler",
      model:"PV-480-X", manufacturer:"Fictional Valley Air" } });
    const itemId = state.project.items[0].id;
    for (const [filename, revision] of [["M-401.pdf", "A"], ["A-099-ambiguous.pdf", "B"]]) {
      const raw = await fs.readFile(path.join(root, "samples", "plan-reading", filename));
      await api("document-add", { title:filename.replace(".pdf", ""), documentRevision:revision,
        kind:"Drawing", itemId, filename, data:raw.toString("base64") });
    }
    const projectId = state.project.id;
    const mechanical = state.project.documents.find(d => d.filename === "M-401.pdf");
    const ambiguous = state.project.documents.find(d => d.filename.includes("ambiguous"));
    assert.ok(mechanical.planReading.proposals.length > 0);
    assert.equal(ambiguous.planReading.pages[0].identity.state, "confirmation-required");
    await page.goto(url);
    await page.locator("#projectSwitch").selectOption(projectId);
    await page.locator('[data-action="documents"]').first().click();
    await page.locator('[data-plan-document="' + mechanical.id + '"]').click();
    await page.locator("#planReading").waitFor();
    assert.match(await page.locator("#planReading").innerText(), /[Ll]ocal|this computer/);
    const identity = page.locator('[data-plan-identity="1"]');
    await identity.locator('[name="reviewer"]').fill("Independent Fictional Reviewer");
    await identity.getByRole("button", { name:"Confirm identity and revision" }).click();
    await page.waitForFunction(() => document.querySelector(".planIdentity summary")?.textContent.includes("confirmed"));
    await page.locator("[data-plan-proposal]").filter({ hasText:"Supply voltage" }).first().click();
    await page.waitForFunction(() => {
      const image = document.querySelector("[data-plan-region]");
      return image?.complete && image.naturalWidth > 0;
    });
    const selected = page.locator("#planSelected");
    assert.match(await selected.innerText(), /M-401/);
    assert.match(await selected.innerText(), /PDF page 1|p\. 1|page 1/);
    await page.screenshot({ path:path.join(output, "requirement-highlight.png") });
    await selected.locator('[name="uncertainty"]').fill("Verify the selected suffix against the issued source.");
    await selected.locator('[name="itemId"]').selectOption(itemId);
    await selected.locator("[data-plan-accept]").click();
    await page.waitForFunction(async ({ url, projectId }) => {
      const state = await (await fetch(url + "/api/state?project=" + projectId)).json();
      return state.project.requirements.some(r => r.key === "Supply voltage");
    }, { url, projectId });
    state = await (await page.request.get(url + "/api/state?project=" + projectId)).json();
    const requirement = state.project.requirements.find(r => r.key === "Supply voltage");
    assert.ok(requirement.citation.bbox);
    assert.equal(requirement.citation.sheetId, "M-401");
    assert.ok(requirement.uncertainty.some(text => text.includes("Verify the selected suffix")));
    assert.equal(state.project.items[0].released || "", "");
    await page.getByText("Correct the source transcription", { exact:true }).click();
    await page.locator('#planTranscription [name="reviewer"]').fill("Independent Fictional Reviewer");
    await page.locator('#planTranscription [name="confirmed"]').check();
    await page.locator("#planTranscription").getByRole("button", { name:"Record reviewer transcription" }).click();
    await page.getByText("Reviewer transcription by Independent Fictional Reviewer", { exact:false }).waitFor();
    let transcribed = await (await page.request.get(url + "/api/state?project=" + projectId)).json();
    let transcribedProposal = transcribed.project.documents.find(d => d.id === mechanical.id).planReading.proposals
      .find(p => p.requirementId === requirement.id);
    assert.equal(transcribedProposal.status, "proposed");
    assert.match(transcribedProposal.citation.method, /Reviewer transcription/);
    assert.equal(transcribedProposal.transcriptions[0].reviewer, "Independent Fictional Reviewer");
    const originalSource = await page.request.get(url + "/api/file?" + new URLSearchParams({
      project:projectId, id:mechanical.id,
    }));
    assert.deepEqual(await originalSource.body(), await fs.readFile(path.join(root, "samples/plan-reading/M-401.pdf")));
    await page.locator('#planAccept [name="itemId"]').selectOption(itemId);
    await page.locator("[data-plan-accept]").click();
    await page.waitForFunction(async ({ url, projectId, proposalId }) => {
      const s = await (await fetch(url + "/api/state?project=" + projectId)).json();
      return s.project.documents.flatMap(d => d.planReading?.proposals || []).some(p => p.id === proposalId && p.status === "accepted");
    }, { url, projectId, proposalId:transcribedProposal.id });
    await page.locator("#planAnalyze [data-plan-analyze]").click();
    await page.waitForFunction(() => !document.querySelector("#planAnalyze button")?.disabled);
    const revisedState = await (await page.request.get(url + "/api/state?project=" + projectId)).json();
    const corrected = revisedState.project.documents.find(d => d.id === mechanical.id).planReading.proposals
      .find(p => p.requirementId === requirement.id);
    assert.equal(corrected.status, "accepted");
    assert.ok(corrected.corrections.uncertainty.some(text => text.includes("Verify the selected suffix")));
    assert.equal(corrected.transcriptions[0].reviewer, "Independent Fictional Reviewer");
    await page.keyboard.press("Escape");
    await page.locator('[data-plan-document="' + ambiguous.id + '"]').click();
    await page.locator("[data-plan-proposal]").first().click();
    await page.locator('#planAccept [name="itemId"]').selectOption(itemId);
    await page.locator("[data-plan-accept]").click();
    await page.locator("#planError").filter({ hasText:/[Cc]onfirm/ }).waitFor();
    await page.screenshot({ path:path.join(output, "ambiguous-identity.png") });
    await page.keyboard.press("Escape");
    await page.locator('[data-action="settings"]').first().click();
    await page.locator('[data-action="analysis-settings"]').click();
    await page.locator("#modelInstall").waitFor();
    assert.match(await page.locator("#planReading").innerText(), /one-time download|[Ss]etup downloads/);
    assert.match(await page.locator("#planReading").innerText(), /[Dd]ocument processing/);
    assert.ok((await page.locator("#modelExisting").count()) > 0);
    await page.screenshot({ path:path.join(output, "local-setup.png") });
    await page.keyboard.press("Escape");
    const review = await page.request.get(url + "/api/export?" + new URLSearchParams({
      project:projectId, type:"review", item:itemId,
    }));
    assert.equal(review.status(), 200);
    assert.ok((await review.body()).subarray(0, 5).equals(Buffer.from("%PDF-")));
    assert.deepEqual(nonlocal, []);
    assert.deepEqual(errors, []);
    console.log("PASS: native document analysis, original highlighted region, reviewer identity and transcription, corrected requirement acceptance, reanalysis preservation, ambiguity gate, local setup, PDF report, and no browser external requests.");
  } finally {
    await browser?.close();
    const closed = once(server, "close");
    server.stdin.end();
    await closed;
    lines.close();
    if (path.dirname(path.resolve(temp)) === path.resolve(os.tmpdir()) &&
        path.basename(temp).startsWith("plan-reading-ui-")) {
      await fs.rm(temp, { recursive:true, force:true });
    }
  }
}

verify().catch(error => { console.error(error); process.exitCode = 1; });
