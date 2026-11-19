import type { Play } from "./types";

export function inFolder(folder: string, path: string): boolean {
  return path === folder || (folder !== "" && path.startsWith(`${folder}/`));
}

export function visiblePlays(plays: Play[], folder: string | null, bestOnly: boolean, search: string): number[] {
  const query = search.toLowerCase();
  return plays.flatMap((play, index) =>
    (folder === null || inFolder(folder, play.folder)) &&
    (!bestOnly || play.is_best) &&
    `${play.play_name} ${play.formation_name} ${play.folder}`.toLowerCase().includes(query)
      ? [index]
      : []
  );
}

export function folderTree(folders: string[]): { path: string; name: string; depth: number }[] {
  const entries: { path: string; name: string; depth: number }[] = [];
  const visit = (parent: string): void => {
    for (const path of folders) {
      const parts = path.split("/");
      if (parts.slice(0, -1).join("/") !== parent) continue;
      entries.push({ path, name: parts.at(-1)!, depth: parts.length - 1 });
      visit(path);
    }
  };
  visit("");
  return entries;
}
