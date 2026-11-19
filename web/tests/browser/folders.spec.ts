import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { downloadedBytes, playNames, ready, waitForRecovery } from "./helpers";

const fixture = fileURLToPath(new URL("../../../rust/core/tests/fixtures/folders.json", import.meta.url));
async function openFolders(page: Page): Promise<void> {
  await page.goto("./");
  await ready(page);
  await page.getByTestId("open-files").setInputFiles(fixture);
  await expect(playNames(page)).toHaveText(["Deep", "Example", "Loose"]);
}

test("folders, best flags and current filters survive refresh and save export", async ({ page }) => {
  await openFolders(page);
  await page.getByRole("button", { name: "Folder Free Safety Deep", exact: true }).click();
  await expect(playNames(page)).toHaveText(["Deep", "Example"]);
  await page.getByRole("button", { name: "★ Best plays", exact: true }).click();
  await expect(playNames(page)).toHaveText(["Deep"]);
  await waitForRecovery(page);
  await page.reload();
  await expect(playNames(page)).toHaveText(["Deep"]);
  await expect(page.getByRole("button", { name: "★ Best plays", exact: true })).toHaveAttribute("aria-pressed", "true");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download .sav", exact: true }).click();
  const bytes = await downloadedBytes(await download);
  await page
    .getByTestId("open-files")
    .setInputFiles({ name: "roundtrip.sav", mimeType: "application/octet-stream", buffer: bytes });
  await expect(playNames(page)).toHaveText(["Deep", "Example", "Loose"]);
  await expect(page.getByRole("button", { name: "Folder Empty", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Unmark Deep as best play", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  await page.screenshot({ path: ".tools/folders-editor.png", fullPage: true });
});

test("create, rename and delete a folder keep plays and support undo", async ({ page }) => {
  await openFolders(page);
  await page.getByRole("button", { name: "New folder", exact: true }).click();
  await page.getByLabel("Folder", { exact: true }).fill("Coverage/Deep");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(playNames(page)).toHaveCount(0);
  await page.getByRole("button", { name: "New play", exact: true }).click();
  await page.getByLabel("Play name", { exact: true }).fill("New coverage");
  await page
    .getByRole("dialog", { name: "New play", exact: true })
    .getByRole("button", { name: "Create play", exact: true })
    .click();
  await expect(playNames(page)).toHaveText(["New coverage"]);
  await expect(page.getByLabel("Play folder", { exact: true })).toHaveValue("Coverage/Deep");
  await page.getByRole("button", { name: "Rename", exact: true }).click();
  await page.getByLabel("Folder", { exact: true }).fill("Coverage/Zone");
  await page
    .getByRole("dialog", { name: "Rename folder", exact: true })
    .getByRole("button", { name: "Rename", exact: true })
    .click();
  await expect(page.getByLabel("Play folder", { exact: true })).toHaveValue("Coverage/Zone");
  await page.getByRole("button", { name: "Delete folder", exact: true }).click();
  await page
    .getByRole("dialog", { name: "Delete folder", exact: true })
    .getByRole("button", { name: "Delete folder", exact: true })
    .click();
  await expect(page.getByRole("button", { name: "Folder Coverage/Zone", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Folder Coverage", exact: true }).click();
  await expect(playNames(page)).toHaveText(["New coverage"]);
  await expect(page.getByLabel("Play folder", { exact: true })).toHaveValue("Coverage");
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(page.getByRole("button", { name: "Folder Coverage/Zone", exact: true })).toBeVisible();
});

test("dragging plays to a folder and toggling best are undoable", async ({ page }) => {
  await openFolders(page);
  await page
    .getByTestId("play-row")
    .filter({ has: page.getByTestId("play-name").filter({ hasText: "Loose" }) })
    .dragTo(page.getByRole("button", { name: "Folder Empty", exact: true }));
  await expect(playNames(page)).toHaveText(["Loose"]);
  await expect(page.getByLabel("Play folder", { exact: true })).toHaveValue("Empty");
  await page.getByRole("button", { name: "Mark Loose as best play", exact: true }).click();
  await expect(page.getByRole("button", { name: "Unmark Loose as best play", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(page.getByRole("button", { name: "Mark Loose as best play", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await page.getByRole("button", { name: "Unfiled", exact: false }).first().click();
  await expect(playNames(page)).toHaveText(["Loose"]);
});

for (const precision of ["Exact", "1 mm", "1 cm"]) {
  test(`folder share at ${precision} imports the subtree and best flags`, async ({ page, browser }) => {
    await openFolders(page);
    await page.getByRole("button", { name: "Folder Free Safety Deep", exact: true }).click();
    await page.getByRole("button", { name: "Share folder", exact: true }).click();
    await page.getByRole("radio", { name: precision, exact: true }).check();
    await expect(page.getByRole("button", { name: "Copy link", exact: true })).toBeEnabled();
    const link = await page.getByLabel("Share link", { exact: true }).inputValue();
    await expect(page.getByTestId("share-length")).toHaveText(`${link.length.toLocaleString()} characters`);
    const downloading = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download share file", exact: true }).click();
    const bytes = await downloadedBytes(await downloading);
    expect(bytes).toEqual(Buffer.from(link.split("#v1/")[1]!, "base64url"));
    const context = await browser.newContext();
    try {
      const recipient = await context.newPage();
      await recipient.goto(link);
      await expect(recipient.getByRole("listbox", { name: "Shared plays" }).getByRole("option")).toHaveCount(2);
      await recipient.getByRole("button", { name: "Import folder", exact: true }).click();
      await expect(playNames(recipient)).toHaveText(["Deep", "Example"]);
      await expect(
        recipient.getByRole("button", { name: "Folder Free Safety Deep/example", exact: true })
      ).toBeVisible();
      await expect(recipient.getByRole("button", { name: "Folder Empty", exact: true })).toHaveCount(0);
      await expect(recipient.getByRole("button", { name: "Unmark Deep as best play", exact: true })).toBeVisible();
      const tabs = await recipient.getByRole("tab").count();
      await recipient
        .getByTestId("open-files")
        .setInputFiles({ name: "folder.gridironshare", mimeType: "application/octet-stream", buffer: bytes });
      await recipient.getByRole("button", { name: "Import folder", exact: true }).click();
      await expect(playNames(recipient)).toHaveText(["Deep", "Example", "Deep", "Example"]);
      await expect(recipient.getByRole("tab")).toHaveCount(tabs);
    } finally {
      await context.close();
    }
  });
}

test("an empty folder can be shared, previewed and imported", async ({ page, browser }) => {
  await openFolders(page);
  await page.getByRole("button", { name: "Folder Empty", exact: true }).click();
  await page.getByRole("button", { name: "Share folder", exact: true }).click();
  await expect(page.getByRole("button", { name: "Copy link", exact: true })).toBeEnabled();
  const link = await page.getByLabel("Share link", { exact: true }).inputValue();
  const context = await browser.newContext();
  try {
    const recipient = await context.newPage();
    await recipient.goto(link);
    await expect(recipient.getByRole("dialog", { name: "Quickshare", exact: true })).toContainText("Empty folder");
    await recipient.getByRole("button", { name: "Import folder", exact: true }).click();
    await expect(recipient.getByRole("button", { name: "Folder Empty", exact: true })).toBeVisible();
    await expect(playNames(recipient)).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test("creating under the best-play filter selects the new play", async ({ page }) => {
  await openFolders(page);
  await page.getByRole("button", { name: "★ Best plays", exact: true }).click();
  await page.getByRole("button", { name: "New play", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "New play", exact: true });
  await dialog.getByLabel("Play name", { exact: true }).fill("Fresh play");
  await dialog.getByRole("button", { name: "Create play", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Play name", { exact: true })).toHaveValue("Fresh play");
});

test("reordering a child play in its parent view preserves its folder", async ({ page }) => {
  await openFolders(page);
  await page.getByRole("button", { name: "Folder Free Safety Deep", exact: true }).click();
  await page.getByTestId("play-row").nth(1).dragTo(page.getByTestId("play-row").nth(0));
  await ready(page);
  await page.getByTestId("play-name").filter({ hasText: "Example" }).click();
  await expect(page.getByLabel("Play folder", { exact: true })).toHaveValue("Free Safety Deep/example");
});

test("moving into a populated folder keeps the moved play selected", async ({ page }) => {
  await openFolders(page);
  await page.getByRole("button", { name: /^Unfiled/ }).click();
  await page.getByRole("button", { name: "Folder…", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Move to folder", exact: true });
  await dialog.getByLabel("Folder", { exact: true }).selectOption("Free Safety Deep");
  await dialog.getByRole("button", { name: "Move", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Play name", { exact: true })).toHaveValue("Loose");
});

test("importing a play under the best-play filter selects the imported play", async ({ page }) => {
  await openFolders(page);
  await page.getByTestId("play-name").filter({ hasText: "Loose" }).click();
  await page.getByRole("button", { name: "Share play", exact: true }).click();
  await expect(page.getByRole("button", { name: "Copy link", exact: true })).toBeEnabled();
  const link = await page.getByLabel("Share link", { exact: true }).inputValue();
  await page.getByRole("dialog").getByRole("button", { name: "Close dialog", exact: true }).click();
  await page.getByRole("button", { name: "★ Best plays", exact: true }).click();
  await page.getByTestId("open-files").setInputFiles({
    name: "loose.gridironshare",
    mimeType: "application/octet-stream",
    buffer: Buffer.from(link.split("#v1/")[1]!, "base64url"),
  });
  await page.getByRole("button", { name: "Import play", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Play name", { exact: true })).toHaveValue("Loose");
});
