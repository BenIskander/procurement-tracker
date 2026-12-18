/* Smoke-test and photograph the extracted v0.1.0 tracking release. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { spawn, execFileSync } = require("node:child_process");
const { once } = require("node:events");
const { createInterface } = require("node:readline");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function verify() {
  const root = path.resolve(__dirname, "..");
  const temp = await fs.mkdtemp(path.join(os.tmpdir(), "tracker-release-"));
  const name = "procurement-tracker-0.1.0";
  const python = process.env.PYTHON || "python";
  let browser, server;
  try {
    execFileSync(python, ["-m", "zipfile", "-e", path.join(root, "releases", name+".zip"), temp]);
    server = spawn(python, [path.join(__dirname,"test_server.py"),"app.py","--no-browser","--port","0","--data-dir",path.join(temp,"data")],
      { cwd:path.join(temp,name), stdio:["pipe","pipe","inherit"], windowsHide:true });
    const [line] = await once(createInterface({input:server.stdout}), "line");
    const url = line.match(/http:\/\/127\.0\.0\.1:\d+/)[0];
    browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_EXE || undefined});
    const page = await browser.newPage({viewport:{width:1440,height:960}});
    await page.goto(url);
    await page.getByRole("heading",{name:"What should I chase today?"}).waitFor();
    assert.equal(await page.getByRole("button",{name:"Submittal reviews",exact:true}).count(),0);
    const state = await (await page.request.get(url+"/api/state")).json();
    assert.equal(state.release, "0.1.0");
    assert.equal(state.project.items.length, 8);
    await page.getByRole("button",{name:"Procurement log",exact:true}).click();
    await page.getByRole("button",{name:"Entry canopy embed plates",exact:true}).waitFor();
    const output = path.join(root,"docs","screenshots");
    await fs.mkdir(output,{recursive:true});
    await page.screenshot({path:path.join(output,"tracking-v0.1.png")});
    console.log("PASS: packaged v0.1.0 action board, eight-item procurement log and release-specific navigation.");
  } finally {
    await browser?.close();
    if (server && server.exitCode === null) {
      const closed = once(server,"close");
      server.stdin.end();
      await closed;
    }
    if (path.dirname(path.resolve(temp)) === path.resolve(os.tmpdir()) && path.basename(temp).startsWith("tracker-release-")) {
      await fs.rm(temp,{recursive:true,force:true});
    }
  }
}
verify().catch(error => {console.error(error);process.exitCode=1;});
