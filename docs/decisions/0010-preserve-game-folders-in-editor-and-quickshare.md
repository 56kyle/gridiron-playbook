---
status: accepted
date: 2026-11-10
---

# Preserve game folders and best-play flags

## Context and problem statement

The current game save adds `Folders_0` to the root properties and `Folder_0`
and `bBestPlay_0` to each completed play. Folder paths can be nested: the supplied
save contains `Free Safety Deep` and `Free Safety Deep/example`. Route slots,
point coordinates, and the Unreal save class have not changed. The existing
editor preserves unknown properties in documents but does not expose this
metadata, and Quickshare discards it. Strict Python schemas reject it.

## Decision drivers

- Retain folders, empty folders, play order, and best-play flags through export.
- Make folders useful for navigation, organization, and sharing.
- Read existing saves, recovered workspaces, and v1/v2 Quickshare payloads.
- Keep compact route encoding and lossless Exact-mode block compression.
- Keep the supplied game save unchanged until the user explicitly installs a save.

## Considered options

- Preserve the new fields only as opaque properties.
- Add folder controls but keep Quickshare limited to names and routes.
- Model the new fields and extend the existing compact share format.
- Replace binary shares with compressed JSON documents.

## Decision outcome

Model `folder` and `is_best` on plays, and `folders` on playbooks. Legacy values
default to an empty path, false, and an empty list. Python also accepts the play
fields on an incomplete last drawing, which uses the same Unreal struct. Unset
defaults remain absent from legacy Python JSON exports.

Folders are case-sensitive game identifiers separated by `/`; they are not
filesystem paths. A subtree contains the folder itself and paths beginning with
its name followed by `/`. Keep declaration order and infer missing ancestors and
referenced folders for navigation. Each path is limited to 1,024 characters and
each book to 2,000 folders. Reject empty path components and `.`/`..` components.
The empty play folder means Unfiled. The best-play flag is independent per play;
the supplied save does not establish an exclusivity rule.

The shared Rust core owns folder creation, subtree renaming, folder assignment,
and best-play edits. Removing a folder removes its descendants and moves their
plays to the deleted folder's parent. It never deletes those plays. Copying and
moving plays retain their metadata; merging a whole book also retains empty
folders. Dragging plays into a destination folder commits the transfer and folder
assignment as one undo transaction.

Folder navigation, a best-play filter, and search combine in the browser. Range
selection uses only visible plays. New plays use the current folder. Folder and
best-play filters join existing local working-copy recovery, with defaults for
workspaces saved before these fields existed.

Use GQS wire version 3 for shares with folders or best-play flags. Keep wire v2
unchanged when no new metadata is needed. V3 retains the existing formation
dictionary, coordinate deltas, precision modes, omitted zero heights, and block
instructions. It adds a folder dictionary, an optional shared-root reference,
and a folder reference plus one flags byte per play. Readers accept v1 through
v3. The logical snapshot version and `#v1/` URL envelope remain unchanged; the
compressed payload carries its wire version.

A folder share includes its root and descendants, their plays, and empty folders.
It keeps full game paths and excludes ancestors outside the shared root. Import
adds plays at the top of the current book and merges matching folder paths
without replacing existing plays. A folder may contain no plays, so its formation
dictionary can be empty. Play and playbook shares still require completed plays.
Whole-playbook shares continue to open as a new editor tab.

Complete Unreal property descriptors and register referenced folders at the native
export boundary. Both bindings use this boundary, including Python
`playbook_to_sav()`. This permits metadata edits on legacy saves without maintaining
a second descriptor table in Python and keeps imported plays' folders available
in the game.

### Consequences

- Good, because the editor and exported saves retain the game's organization.
- Good, because metadata-free links have no added size overhead.
- Good, because empty folders and nested shares have explicit validation rules.
- Bad, because older deployed readers cannot open v3 until updated.
- Bad, because Python and the standalone viewer must maintain v3 decoding parity.
- Neutral, because folder names can collide on import; matching paths coalesce,
  while every imported play remains a separate play.

### Confirmation

Tests cover legacy descriptor completion, Unreal save round trips, folder edits,
atomic transfers, filtered selection, working-copy recovery, 150-play books,
empty and nested shares, malformed metadata, and Python/Rust/browser exchange.
Existing wire fixtures continue to pin metadata-free encoding and block behavior.
A reduced synthetic fixture uses the observed game schema; tests do not write
to the user's installed game save.

## Pros and cons of the options

### Preserve opaque properties only

- Good, because document round trips need few changes.
- Bad, because folders are unusable and shares still lose them.

### Add controls without share metadata

- Good, because the current share format stays unchanged.
- Bad, because sharing a folder silently removes its hierarchy and best flags.

### Extend the compact format

- Good, because new metadata travels with the existing optimized geometry.
- Bad, because all supported readers need another wire version.

### Use compressed JSON documents

- Good, because arbitrary save properties can be included.
- Bad, because links become larger and expose unrelated save metadata.

## More information

This extends ADR 0006's shared Rust boundary and ADR 0004's independent working
copies. The folder fixture is `rust/core/tests/fixtures/folders.json`.
