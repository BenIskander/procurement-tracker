/* Additional register acceptance checks. Called by verify_ui.cjs in an isolated browser context. */
const assert = require("node:assert/strict");
const path = require("node:path");

const sampleName="Alder Creek Fieldhouse";
const denseName="Cypress Crossing Performing Arts Center — East Wing Renovation and Mechanical Plant";
const longTitle="Acoustic transfer plenum with service-side access door and field-adjustable return damper";

function command(page, key) {
  return page.locator('[data-action="'+key+'"]:visible').first().click();
}

async function checkFit(page) {
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Viewport-level horizontal overflow");
}

async function seedDense(page, url) {
  const state = await (await page.request.get(url+"/api/state")).json();
  async function change(project,op,more) {
    const result=await page.request.post(url+"/api/"+op,{data:{projectId:project.id,revision:project.revision,...more}});
    assert.equal(result.status(),200,await result.text());
    return (await result.json()).project;
  }
  let project=await change(state.project,"project-new",{name:denseName,number:"CC-024-MEP"});
  project=await change(project,"project-edit",{settings:{mode:"calendar",dueSoon:7,asOf:"2026-06-01"}});
  const header="Item ID,Item description,Specification section,Current stage,Responsible contractor,Supplier,Action owner,Required onsite date,Review and approval allowance,Resubmission allowance,Manufacturing duration,Shipping duration,Notes,Actual submission date,Actual approval date,Actual purchase order or release date,Supplier-promised delivery date,Actual delivery date,Follow-up date";
  // Six independently varied equipment packages repeat across fifteen production lots.
  const packages=[
    ["Awaiting submittal","2026-06-30",21,"","","","","",""],
    ["On hold","2026-08-10",21,"","","","","","2026-06-05"],
    ["Manufacturing","2026-07-17",18,"2026-05-04","2026-05-12","2026-05-15","2026-07-22","","2026-06-03"],
    ["Awaiting quotation","2026-08-14","","","","","","",""],
    ["Delivered","2026-05-25",14,"2026-04-09","2026-04-16","2026-04-20","2026-05-21","2026-05-21",""],
    ["Approved","2026-07-28",18,"2026-05-11","2026-05-24","","","","2026-06-05"],
  ];
  const rows=Array.from({length:90},(_,i)=>{
    const n=String(i+1).padStart(3,"0");
    const location=["return air gallery","performance studio","east plant"][i%3];
    const [stage,required,days,...actuals]=packages[i%packages.length];
    return ["PLN-"+n,longTitle+" — "+location+" "+n,"23 33 00",stage,"East Basin Mechanical and Architectural Services","Mountain Reach Equipment Manufacturing","Ari Reed",required,7,0,days,3,"Verify route with logistics coordinator.",...actuals].join(",");
  });
  return change(project,"import-apply",{accept:true,filename:"dense-field-log.csv",data:Buffer.from([header,...rows].join("\n")).toString("base64")});
}

async function registerScroll(page,row,action) {
  return row.evaluate((el,op)=>{
    let scroller=el.parentElement;
    while (scroller) {
      const overflow=getComputedStyle(scroller).overflowY;
      if ((overflow==="auto" || overflow==="scroll") && scroller.scrollHeight>scroller.clientHeight+10) break;
      scroller=scroller.parentElement;
    }
    scroller=scroller||document.scrollingElement;
    if(op==="set") scroller.scrollTop=Math.min(scroller.scrollHeight-scroller.clientHeight,600);
    return scroller.scrollTop;
  },action);
}

async function verifyWorkspace(browser, url, output) {
  const ctx=await browser.newContext({viewport:{width:1440,height:960},deviceScaleFactor:1});
  const page=await ctx.newPage();
  page.setDefaultTimeout(7500);
  const uncaught=[];
  page.on("pageerror",e=>uncaught.push(e.message));
  try {
    await page.goto(url);
    await page.getByRole("heading",{name:"Procurement",exact:true}).waitFor();
    await page.locator("#projectSwitch").selectOption("alder-creek");
    await page.getByRole("button",{name:"North annex air-handling unit",exact:true}).waitFor();
    await checkFit(page);
    const initial = await (await page.request.get(url+"/api/state?project=alder-creek")).json();
    const expected=initial.project.items.find(i=>i.identifier==="AHU-01");
    assert.equal(expected.schedule.latestSubmission,"2026-05-18");
    assert.equal(expected.schedule.forecast,"2026-09-07");
    assert.equal(initial.project.version,2);
    assert.equal(expected.review.status,"Discrepancies identified");
    await page.screenshot({path:path.join(output,"register.png")});
    await command(page,"dashboard");
    await page.getByText(/overdue/i).first().waitFor();
    await command(page,"documents");
    await page.getByText(/document/i).first().waitFor();
    await command(page,"reports");
    await page.locator('a[href*="type=xlsx"]').first().waitFor();
    const href=await page.locator('a[href*="type=xlsx"]').first().getAttribute("href");
    const download=await page.request.get(new URL(href,url).href);
    assert.equal(download.status(),200);
    assert.equal((await download.body()).subarray(0,2).toString(),"PK");
    await command(page,"settings");
    await page.getByText("Local review engine",{exact:true}).waitFor();
    assert.match(await page.locator("main").innerText(),/No model configured/i);
    assert.match(await page.locator("main").innerText(),/deterministic/i);
    if(await page.locator("#dialog[open]").count())await page.keyboard.press("Escape");
    await command(page,"log");
    await command(page,"columns");
    const columns=page.locator("#columnForm");
    const toggle=columns.locator('input[type=checkbox]:not([disabled])').last();
    const checked=await toggle.isChecked();
    const columnLabel=(await toggle.locator("..").innerText()).trim();
    await toggle.setChecked(!checked);
    await columns.locator('[type=submit]').click();
    const shown=await page.getByRole("columnheader",{name:columnLabel,exact:true}).count();
    assert.equal(shown,checked?0:1);
    await command(page,"filters");
    await page.locator('[data-filter="trade"]').selectOption("Mechanical");
    await page.locator("#search").fill("hydronic");
    await command(page,"save-view");
    await page.locator('#saveViewForm [name=name]').fill("Pump follow-up");
    await page.locator('#saveViewForm [type=submit]').click();
    await page.locator("#search").fill("unmatched-word-string");
    assert.equal(await page.locator("tbody tr[data-item]").count(),0);
    await page.locator("#savedView").selectOption({label:"Pump follow-up"});
    assert.equal(await page.locator("#search").inputValue(),"hydronic");
    await page.getByRole("button",{name:"Hydronic circulation pump",exact:true}).waitFor();
    await page.reload();
    const saved=page.locator("#savedView");
    await saved.selectOption({label:"Pump follow-up"});
    assert.equal(await page.locator("#search").inputValue(),"hydronic");
    assert.equal(await page.getByRole("columnheader",{name:columnLabel,exact:true}).count(),checked?0:1);
    await command(page,"export");
    const csv=await page.locator('#modalBody a[href*="type=csv"]').getAttribute("href");
    const exportUrl=new URL(csv,url);
    assert.equal(exportUrl.searchParams.get("q"),"hydronic");
    assert.equal(exportUrl.searchParams.get("trade"),"Mechanical");
    const register=await (await page.request.get(exportUrl.href)).text();
    assert.match(register,/P-02/);
    assert.doesNotMatch(register,/AHU-01/);
    await page.keyboard.press("Escape");
    await page.locator("#savedView").selectOption("");
    await page.getByRole("button",{name:"North annex air-handling unit",exact:true}).focus();
    await page.keyboard.press("Enter");
    await page.locator("#itemDrawer").waitFor();
    assert.match(await page.locator("#itemDrawer").innerText(),/air-handling unit/i);
    await page.screenshot({path:path.join(output,"item-panel.png")});
    await command(page,"close-item");
    await page.locator("#itemDrawer").waitFor({state:"hidden"});
    assert.match(await page.evaluate(()=>document.activeElement.textContent),/air-handling unit/i);

    const dense = await seedDense(page,url);
    await page.reload();
    await page.locator("#projectSwitch").selectOption(dense.id);
    await page.getByRole("button",{name:longTitle+" — return air gallery 001",exact:true}).waitFor();
    await page.locator("#search").fill("plenum");
    assert.equal(await page.locator("tbody tr[data-item]").count(),90);
    const row = page.locator("tbody tr[data-item]").nth(27).locator("button[data-item]").first();
    await row.scrollIntoViewIfNeeded();
    const before=await registerScroll(page,row,"get");
    assert.ok(before>0,"Dense register must actually scroll to open the test row");
    await row.click();
    await page.locator("#itemDrawer").waitFor();
    await command(page,"close-item");
    assert.equal(await page.locator("#search").inputValue(),"plenum");
    assert.ok(Math.abs(await registerScroll(page,row,"get")-before)<=2,"Closing the panel changed the register scroll position");
    await checkFit(page);
    let releaseState;
    const delayed=new Promise(resolve=>{releaseState=resolve});
    await page.route("**/api/state*",async route=>{
      await delayed;
      await route.fulfill({status:503,contentType:"application/json",body:JSON.stringify({error:"Local register could not be read."})});
    });
    await page.reload({waitUntil:"domcontentloaded"});
    await page.locator('#app[aria-busy="true"]').waitFor();
    assert.equal(await page.getByText("Saved locally",{exact:true}).count(),0);
    releaseState();
    await page.getByRole("heading",{name:"Project could not be opened"}).waitFor();
    await page.getByText("Local register could not be read.",{exact:true}).waitFor();
    await page.unroute("**/api/state*");
    await page.getByRole("button",{name:"Try again"}).click();
    await page.getByRole("heading",{name:"Procurement",exact:true}).waitFor();
    await page.setViewportSize({width:390,height:844});
    await checkFit(page);
    await page.screenshot({path:path.join(output,"narrow.png")});
    await page.setViewportSize({width:1280,height:800});
    await page.locator("#projectSwitch").selectOption({label:sampleName});
    await checkFit(page);
    assert.deepEqual(uncaught,[]);
    console.log("PASS workspace: register entry, navigation, XLSX, saved view, columns, keyboard, 90 items, retained filter/scroll, laptop and narrow layouts");
  } finally {
    await ctx.close();
  }
}

async function verifyAttachmentAndFocus(page, url) {
  const switcher=page.locator("#projectSwitch");
  const restored=await switcher.inputValue();
  const stateUrl=id=>url+"/api/state?project="+encodeURIComponent(id);
  const state=await (await page.request.get(stateUrl(restored))).json();
  const original=state.projects.find(p=>p.name==="Stone Run Test").id;
  assert.notEqual(original,restored);
  const restoredItem=state.project.items.find(i=>i.identifier==="AHU-01");
  await switcher.selectOption(original);
  await page.waitForFunction(id=>localStorage.getItem("procurement-tracker:project")===id,original);
  const opener=page.getByRole("button",{name:"North annex air-handling unit",exact:true});
  await opener.click();
  assert.equal(await page.locator("#attachmentForm").getAttribute("data-id"),restoredItem.id);
  // Hold the actual browser reader until after the selected project changes.
  await page.evaluate(()=>{
    const nativeRead=FileReader.prototype.readAsDataURL;
    FileReader.prototype.readAsDataURL=function(file){
      FileReader.prototype.readAsDataURL=nativeRead;
      window.finishFixtureRead=()=>nativeRead.call(this,file);
    };
  });
  const name="Stone Run original receiving note.txt";
  const bytes=Buffer.from("Fictional field note for the original Stone Run project.");
  await page.locator('#attachmentForm input[type="file"]').setInputFiles({name,mimeType:"text/plain",buffer:bytes});
  await page.locator('#attachmentForm button[type="submit"]').click();
  await page.waitForFunction(()=>typeof window.finishFixtureRead==="function");
  await switcher.selectOption(restored);
  await page.waitForFunction(id=>localStorage.getItem("procurement-tracker:project")===id,restored);
  const [write]=await Promise.all([
    page.waitForResponse(r=>r.url().endsWith("/api/attachment-add")),
    page.evaluate(()=>window.finishFixtureRead())
  ]);
  assert.equal(write.status(),200);
  assert.equal(write.request().postDataJSON().projectId,original);
  const recorded=(await write.json()).project;
  const attachment=recorded.attachments.find(f=>f.filename===name);
  assert.ok(attachment && recorded.items.find(i=>i.id===restoredItem.id).attachmentIds.includes(attachment.id));
  const saved=await page.request.get(url+"/api/file?"+new URLSearchParams({project:original,id:attachment.id}));
  assert.deepEqual(await saved.body(),bytes);
  const after=(await (await page.request.get(stateUrl(restored))).json()).project;
  assert.deepEqual(after.attachments,state.project.attachments);
  assert.equal(await switcher.inputValue(),restored);
  assert.equal(await page.locator("#itemDrawer").count(),0);

  await page.setViewportSize({width:390,height:844});
  await opener.click();
  const close=page.locator('#itemDrawer [data-action="close-item"]');
  await close.focus();
  const visiblyFocused=()=>page.waitForFunction(()=>{
    const active=document.activeElement;
    if (!active || !active.closest("#itemDrawer"))return false;
    const box=active.getBoundingClientRect();
    const x=Math.max(0,box.left)+Math.min(innerWidth-box.left,box.width)/2;
    const y=Math.max(0,box.top)+Math.min(innerHeight-box.top,box.height)/2;
    return box.width>0 && box.height>0 && active.contains(document.elementFromPoint(x,y));
  },null,{timeout:3000});
  await page.keyboard.press("Shift+Tab");
  await visiblyFocused();
  await page.keyboard.press("Tab");
  await visiblyFocused();
  assert.ok(await close.evaluate(el=>el===document.activeElement));
  await page.keyboard.press("Escape");
  await page.locator("#itemDrawer").waitFor({state:"hidden"});
  assert.ok(await opener.evaluate(el=>el===document.activeElement));
  console.log("PASS delayed attachment retained original project across restore switch; overlay keyboard wrap and Escape focus return");
}

module.exports={verifyWorkspace,verifyAttachmentAndFocus};
