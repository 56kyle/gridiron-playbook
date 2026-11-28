import assert from "node:assert/strict";
import test from "node:test";
import { edgeVelocity, fitViewport, initialViewport, zoomViewport } from "../src/fieldViewport";

test("zoom keeps its anchor stationary and limits magnification", () => {
  const before = initialViewport();
  const after = zoomViewport(before, 0.5, [120, 80]);
  assert.equal((120 - after.x) / after.width, 120 / before.width);
  assert.equal((80 - after.y) / after.height, 80 / before.height);
  assert.equal(zoomViewport(before, 0.001, [0, 0]).width, 200);
  assert.equal(zoomViewport(before, 100, [0, 0]).width, 12800);
});

test("fit includes offscreen geometry with padding and the field aspect ratio", () => {
  const points = [
    [-500, -4000],
    [1200, 600],
  ] as const;
  const view = fitViewport([...points]);
  for (const [x, y] of points) {
    assert.ok(x > view.x && x < view.x + view.width);
    assert.ok(y > view.y && y < view.y + view.height);
  }
  assert.equal(view.width / view.height, 800 / 630);
  assert.deepEqual(fitViewport([]), initialViewport());
});

test("edge scroll accelerates toward the edge and stops outside the field", () => {
  assert.equal(edgeVelocity(400, 0, 800), 0);
  assert.equal(edgeVelocity(-1, 0, 800), 0);
  assert.equal(edgeVelocity(801, 0, 800), 0);
  assert.equal(edgeVelocity(0, 0, 800), -420);
  assert.equal(edgeVelocity(800, 0, 800), 420);
  assert.ok(edgeVelocity(10, 0, 800) < edgeVelocity(30, 0, 800));
});
