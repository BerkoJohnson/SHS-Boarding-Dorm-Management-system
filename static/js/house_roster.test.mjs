import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import vm from "node:vm";

describe("house roster Alpine component", () => {
  it("parses without syntax errors and initializes manager correctly", () => {
    const html = readFileSync(new URL("../../templates/core/students/house_roster.html", import.meta.url), "utf8");

    // Extract the script containing window.houseRosterManager
    const scriptMatch = html.match(/<script nonce="\{\{ request\.csp_nonce \}\}">([\s\S]*?)<\/script>/g);
    assert.ok(scriptMatch && scriptMatch.length > 0, "Script tag must exist in house_roster.html");

    // Find the one with houseRosterManager
    const targetScript = scriptMatch.find(s => s.includes("houseRosterManager"));
    assert.ok(targetScript, "Script containing houseRosterManager must exist");

    const code = targetScript.replace(/<script[^>]*>/, "").replace(/<\/script>/, "");

    const context = {
      window: {},
      document: {
        body: { addEventListener: () => {} },
        addEventListener: () => {}
      },
      Alpine: { data: () => {} }
    };
    vm.createContext(context);

    // This throws if there is any syntax error in the script
    vm.runInContext(code, context);

    assert.equal(typeof context.window.houseRosterManager, "function");

    const instance = context.window.houseRosterManager({
      bulkUrl: "/test/bulk/",
      autoPlacementUrl: "/test/auto/"
    });

    assert.equal(instance.placementModalOpen, false);
    assert.equal(instance.selectedStudentIds.length, 0);
    assert.equal(typeof instance.isAllOnPageSelected, "function");
    assert.equal(typeof instance.toggleAllOnPage, "function");
    assert.equal(typeof instance.clearSelection, "function");
    assert.equal(typeof instance.openBulkRoomModal, "function");
    assert.equal(typeof instance.removeSelectedStudent, "function");
    assert.equal(typeof instance.selectGenderOnPage, "function");
    assert.equal(typeof instance.refreshRosterWorkspace, "function");
  });

  it("keeps house_roster_workspace.html tags balanced so Alpine x-data scope is never closed early", () => {
    const html = readFileSync(
      new URL("../../templates/core/students/partials/house_roster_workspace.html", import.meta.url),
      "utf8"
    );

    for (const tag of ["div", "form", "select", "section"]) {
      const opens = (html.match(new RegExp(`<${tag}\\b`, "gi")) || []).length;
      const closes = (html.match(new RegExp(`</${tag}>`, "gi")) || []).length;
      assert.equal(
        opens,
        closes,
        `Expected balanced <${tag}> tags in house_roster_workspace.html (found ${opens} open, ${closes} close)`
      );
    }

    assert.doesNotMatch(
      html,
      /<\/form>\s*<option\b/i,
      "Found orphaned <option> tags after </form> in house_roster_workspace.html"
    );

    const filterIds = Array.from(html.matchAll(/id="(roster-filter-[^"]+)"/g), m => m[1]);
    assert.equal(
      filterIds.length,
      new Set(filterIds).size,
      `Duplicate filter select IDs found in house_roster_workspace.html: ${filterIds.join(", ")}`
    );
  });
});
