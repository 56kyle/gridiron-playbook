---
status: accepted
date: 2026-11-28
---

# Separate field navigation from route edits

## Context and problem statement

The editor clamps pointer coordinates and node movement to an 800 × 630 drawing
rectangle. Its projection also changes when saved geometry changes. Extending a
route beyond the screen therefore takes repeated edits, and the field moves after
each commit. Users need continuous upfield drawing and whole-route movement.

## Decision drivers

- Keep route geometry under the pointer throughout an edit.
- Allow drawing beyond the currently visible area.
- Preserve formations, block geometry, and the existing atomic undo contract.
- Provide visible controls without adding instructional text to the main canvas.
- Keep read-only previews fitted to their contents.

## Considered options

- Enlarge the fixed drawing rectangle.
- Refit the projection continuously during pointer movement.
- Separate a stable editing projection from a movable SVG viewBox.

## Decision outcome

Use a stable projection for the mounted editable field and a separate camera
viewBox. Opening another play or changing formation establishes its projection;
ordinary edits do not refit it. Read-only previews retain automatic fitting.
Fit play frames saved routes, formation positions, and the current draft.
Camera state is local to the mounted field and is not saved in the game document
or included in workspace undo history.

Remove the screen-boundary clamp on node movement. An animation-frame loop pans
the camera while drawing, inserting, or dragging nodes within a narrow edge band.
Speed increases toward the edge. Refresh the pointer's world position after each
camera update, including when the mouse is stationary. Stop on pointer departure,
cancellation, focus loss, or component removal.

Dragging a route line translates every saved point through the existing atomic
move-nodes command. Formation positions remain fixed. This preserves relative
geometry, block patterns, and point heights. A click still selects a route;
Escape discards a pending drag. Node and marquee selection retain their meanings.

Provide Pan, zoom, and Fit play controls above the field. Scrolling pans;
Ctrl/Command-wheel zooms around the pointer. Middle-drag also pans. During a
geometry drag, disable other camera controls to avoid competing gestures.
The delete action names its current target: selected nodes or the whole route.

### Consequences

- Good, because long routes can be drawn in one continuous editing session.
- Good, because route movement and node movement use the same tested save command.
- Good, because navigation does not create document changes or undo entries.
- Bad, because the user can navigate away from the play; Fit play provides recovery.
- Neutral, because the first segment changes when points move while a player stays fixed.

### Confirmation

Unit tests pin zoom anchors, camera fitting, and edge-speed behavior. Browser tests
cover whole-route translation, stationary-pointer scrolling, offscreen node
movement, cancellation, undo, camera-only navigation, and existing selections.

## Pros and cons of the options

### Enlarge a fixed rectangle

- Good, because it requires little interaction code.
- Bad, because another finite boundary still interrupts long-route editing.

### Continuously refit the projection

- Good, because all geometry remains visible.
- Bad, because the coordinate mapping moves beneath an active pointer.

### Separate projection and camera

- Good, because the pointer mapping stays stable while the view can move.
- Bad, because pointer capture and animation cancellation need explicit handling.

## More information

This extends ADR 0009's atomic node-group edits. It requires no save-schema or
Quickshare-format changes.
