import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

// Load the same browser ES module without requiring Node for the application.
const source = await readFile(new URL("../web/review.js", import.meta.url));
const { suggestFromExcerpt } = await import("data:text/javascript;base64," + source.toString("base64"));

test("a single explicit source line proposes editable fields", () => {
  assert.deepEqual(suggestFromExcerpt("Voltage: 208 V"), {key:"Voltage", value:"208", unit:"V"});
  assert.deepEqual(suggestFromExcerpt("Finish: epoxy"), {key:"Finish", value:"epoxy", unit:""});
});

test("ambiguous prose produces no numeric requirement", () => {
  assert.equal(suggestFromExcerpt("The supplier expects a voltage selection later."), null);
  assert.equal(suggestFromExcerpt("Model: 10-LV\nModel: 10-HV"), null);
});
