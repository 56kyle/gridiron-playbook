import { nextTick, onBeforeUnmount, ref, type Ref } from "vue";
import { FIELD_HEIGHT, FIELD_WIDTH, type FieldPoint } from "./field";

export interface Viewport {
  x: number;
  y: number;
  width: number;
  height: number;
}
export const initialViewport = (): Viewport => ({ x: 0, y: 0, width: FIELD_WIDTH, height: FIELD_HEIGHT });

export function zoomViewport(view: Viewport, factor: number, anchor: FieldPoint): Viewport {
  const width = Math.max(200, Math.min(12800, view.width * factor));
  const ratio = width / view.width;
  return {
    x: anchor[0] - (anchor[0] - view.x) * ratio,
    y: anchor[1] - (anchor[1] - view.y) * ratio,
    width,
    height: view.height * ratio,
  };
}

export function fitViewport(points: FieldPoint[]): Viewport {
  if (!points.length) return initialViewport();
  let left = Infinity,
    right = -Infinity,
    top = Infinity,
    bottom = -Infinity;
  for (const [x, y] of points) {
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  const width = Math.max(FIELD_WIDTH, (right - left) * 1.2, ((bottom - top) * 1.2 * FIELD_WIDTH) / FIELD_HEIGHT);
  const height = (width * FIELD_HEIGHT) / FIELD_WIDTH;
  return { x: (left + right - width) / 2, y: (top + bottom - height) / 2, width, height };
}

export function edgeVelocity(position: number, start: number, end: number): number {
  if (position < start || position > end) return 0;
  const band = Math.min(40, (end - start) / 4);
  if (position < start + band) return -420 * (1 - (position - start) / band);
  if (position > end - band) return 420 * (1 - (end - position) / band);
  return 0;
}

export function useFieldViewport(field: Ref<SVGSVGElement | undefined>, updatePointer: (point: FieldPoint) => void) {
  const view = ref(initialViewport());
  let frame = 0,
    lastTime = 0;
  let cursor: FieldPoint | null = null;
  function stop(): void {
    cancelAnimationFrame(frame);
    frame = 0;
    lastTime = 0;
    cursor = null;
  }
  function velocity(): FieldPoint {
    const matrix = field.value?.getScreenCTM();
    if (!matrix || !cursor) return [0, 0];
    const start = new DOMPoint(view.value.x, view.value.y).matrixTransform(matrix);
    const end = new DOMPoint(view.value.x + view.value.width, view.value.y + view.value.height).matrixTransform(matrix);
    if (cursor[0] < start.x || cursor[0] > end.x || cursor[1] < start.y || cursor[1] > end.y) return [0, 0];
    return [edgeVelocity(cursor[0], start.x, end.x) / matrix.a, edgeVelocity(cursor[1], start.y, end.y) / matrix.d];
  }
  function tick(time: number): void {
    const delta = lastTime ? Math.min(32, time - lastTime) / 1000 : 0;
    lastTime = time;
    const [x, y] = velocity();
    if (!cursor || (!x && !y)) {
      stop();
      return;
    }
    view.value = { ...view.value, x: view.value.x + x * delta, y: view.value.y + y * delta };
    void nextTick(() => {
      if (cursor) updatePointer(cursor);
    });
    frame = requestAnimationFrame(tick);
  }
  function track(point: FieldPoint): void {
    cursor = point;
    if (!frame) frame = requestAnimationFrame(tick);
  }
  onBeforeUnmount(stop);
  return { view, stop, track };
}
