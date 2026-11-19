import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { folderTree, inFolder, visiblePlays } from "../src/folders";
import { Workspace, type WorkspaceEngine } from "../src/workspace";
import { initSync, inspect_document, apply_edit, transfer_plays, new_document } from "../src/wasm/gridiron_wasm.js";
import type { DocumentView, TransferredPlays } from "../src/types";

initSync({
  module: new WebAssembly.Module(readFileSync(new URL("../src/wasm/gridiron_wasm_bg.wasm", import.meta.url))),
});
const fixture = readFileSync(new URL("../../rust/core/tests/fixtures/folders.json", import.meta.url), "utf8");
const api: WorkspaceEngine = {
  inspectDocument: async (document) => JSON.parse(inspect_document(document)) as DocumentView,
  applyEdit: async (document, command) => apply_edit(document, JSON.stringify(command)),
  transferPlays: async (source, target, indices, insertion, mode) =>
    JSON.parse(transfer_plays(source, target, JSON.stringify(indices), insertion, mode)) as TransferredPlays,
};

test("folder filters use path boundaries and combine best and search", async () => {
  assert.equal(inFolder("Cover", "Coverage"), false);
  assert.equal(inFolder("Cover", "Cover/Deep"), true);
  assert.equal(inFolder("", "Cover"), false);
  const view = await api.inspectDocument(fixture);
  assert.deepEqual(visiblePlays(view.plays, "Free Safety Deep", false, ""), [0, 1]);
  assert.deepEqual(visiblePlays(view.plays, "Free Safety Deep", true, ""), [0]);
  assert.deepEqual(visiblePlays(view.plays, null, false, "example"), [1]);
  assert.deepEqual(visiblePlays(view.plays, "", false, ""), [2]);
  assert.deepEqual(
    folderTree(["A", "B", "A/Child"]).map((entry) => entry.path),
    ["A", "A/Child", "B"]
  );
});

test("shift-select in a folder never includes hidden plays", async () => {
  const workspace = new Workspace(api);
  const tab = await workspace.open(fixture, "folders.sav");
  await workspace.edit({ type: "reorder_plays", indices: [1], insertion: 3 });
  workspace.filter("Free Safety Deep", false, "");
  workspace.select(0);
  workspace.select(2, true);
  assert.deepEqual(tab.selection, [0, 2]);
});

test("moving across books into a folder is one reversible transaction", async () => {
  const workspace = new Workspace(api);
  const source = await workspace.open(fixture, "source.sav");
  const target = await workspace.open(
    await api.applyEdit(new_document(), { type: "create_folder", folder: "Target" }),
    "target.sav"
  );
  const original = target.document;
  await workspace.transfer(source.id, target.id, [0, 1], 0, "move", "Target");
  assert.deepEqual(
    target.view.plays.map((play) => play.folder),
    ["Target", "Target"]
  );
  assert.equal(target.view.plays[0]?.is_best, true);
  assert.equal(source.view.plays.length, 1);
  await workspace.undo();
  assert.equal(source.document, fixture);
  assert.equal(target.document, original);
  await workspace.redo();
  assert.equal(source.view.plays.length, 1);
  assert.equal(target.view.plays.length, 2);
});

test("recovery retains filters and accepts workspaces predating folders", async () => {
  const workspace = new Workspace(api);
  await workspace.open(fixture, "folders.sav");
  workspace.filter("Free Safety Deep", true, "Deep");
  const restored = new Workspace(api);
  await restored.restore(workspace.serialize());
  assert.equal(restored.active?.folder, "Free Safety Deep");
  assert.equal(restored.active?.bestOnly, true);
  const legacy = JSON.parse(workspace.serialize()) as { tabs: { folder?: string; bestOnly?: boolean }[] };
  delete legacy.tabs[0]!.folder;
  delete legacy.tabs[0]!.bestOnly;
  await restored.restore(JSON.stringify(legacy));
  assert.equal(restored.active?.folder, null);
  assert.equal(restored.active?.bestOnly, false);
});

test("recovering a hidden route draft keeps it attached to its original play", async () => {
  const workspace = new Workspace(api);
  const tab = await workspace.open(fixture, "folders.sav");
  tab.search = "Loose";
  tab.draft = { slot: 4, points: [{ x: 100, y: 200, z: 0 }] };
  const restored = new Workspace(api);
  await restored.restore(workspace.serialize());
  assert.equal(restored.play?.play_name, "Deep");
  assert.deepEqual(restored.active?.draft, tab.draft);
});
