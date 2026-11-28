<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from "vue";
import type { Formation, NodeSelection, Play, Point } from "../types";
import type { Draft } from "../workspace";
import { mergeNodeSelections, nodeKey, nodesInBox, routeWithMostNodes } from "../nodeSelection";
import { fitViewport, initialViewport, useFieldViewport, zoomViewport } from "../fieldViewport";
import { fieldTransform, insertionOnRoute, markerLabel, positionLabel, routeColor, type FieldPoint } from "../field";

const props = withDefaults(
  defineProps<{
    play: Play;
    formation?: Formation;
    selected: number | null;
    draft: Draft | null;
    readonly?: boolean;
  }>(),
  { readonly: false }
);
const emit = defineEmits<{
  select: [index: number | null];
  start: [slot: number];
  draft: [points: Point[]];
  finish: [];
  cancel: [];
  moveNodes: [nodes: NodeSelection[], offset: Pick<Point, "x" | "y">];
  insert: [index: number, point: Point];
  deleteNodes: [nodes: NodeSelection[]];
  deleteRoute: [];
  block: [index: number];
}>();
const field = ref<SVGSVGElement>();
const id = useId().replaceAll(":", "");
const editingTransform = shallowRef(fieldTransform(props.play, props.formation));
const transform = computed(() =>
  props.readonly ? fieldTransform(props.play, props.formation) : editingTransform.value
);
const camera = useFieldViewport(field, (point) => updatePointer(pointerAt(point[0], point[1])));
const viewport = camera.view;
const panMode = ref(false);
const panning = ref<{ pointer: number; client: FieldPoint } | null>(null);
const selectedRoute = computed(() => (props.selected === null ? undefined : props.play.routes[props.selected]));
const selectedNodes = ref<NodeSelection[]>([]);
const selectedKeys = computed(() => new Set(selectedNodes.value.map(nodeKey)));
let pendingRoute: number | null = null;
let suppressClick = false;
const addingNode = ref(false);
const preview = ref<FieldPoint | null>(null);
const insertion = ref<{ index: number; position: FieldPoint } | null>(null);
const undone = ref<Point[]>([]);
const drag = ref<
  | {
      kind: "nodes";
      pointer: number;
      start: FieldPoint;
      offset: FieldPoint;
      nodes: NodeSelection[];
      wholeRoute: boolean;
    }
  | {
      kind: "box";
      pointer: number;
      start: FieldPoint;
      position: FieldPoint;
      before: NodeSelection[];
      additive: boolean;
    }
  | null
>(null);
const nodeRoutes = computed(() => {
  if (drag.value?.kind === "box") return props.play.routes.map((_, index) => index);
  return [
    ...new Set([
      ...(props.selected === null ? [] : [props.selected]),
      ...selectedNodes.value.map((node) => node.route_index),
    ]),
  ];
});
const selectionBox = computed(() => {
  const current = drag.value;
  if (current?.kind !== "box") return null;
  return {
    x: Math.min(current.start[0], current.position[0]),
    y: Math.min(current.start[1], current.position[1]),
    width: Math.abs(current.start[0] - current.position[0]),
    height: Math.abs(current.start[1] - current.position[1]),
  };
});
const routeOrder = computed(() =>
  props.play.routes.map((_, i) => i).sort((a, b) => Number(a === props.selected) - Number(b === props.selected))
);
const draftPoints = computed(() => props.draft?.points.map(transform.value.project) ?? []);
const minimumPoints = computed(() => (props.draft && origin(props.draft.slot) ? 1 : 2));
const originY = computed(() => transform.value.project({ x: 0, y: 0 })[1]);
const draftLabel = computed(() => positionLabel(props.formation, props.draft?.slot ?? -1));
const blockTarget = computed(() =>
  selectedNodes.value.length === 1 ? selectedNodes.value[0]!.point_index : (selectedRoute.value?.points.length ?? 0) - 1
);

watch(
  () => props.selected,
  (selected) => {
    if (selected !== null && selected === pendingRoute) {
      pendingRoute = null;
      return;
    }
    pendingRoute = null;
    cancelDrag();
    selectedNodes.value = [];
    addingNode.value = false;
    insertion.value = null;
  }
);

watch([() => props.draft?.slot, () => props.play.formation_name], () => {
  cancelDrag();
  if (props.draft) panMode.value = false;
  selectedNodes.value = [];
  addingNode.value = false;
  insertion.value = null;
  preview.value = null;
  undone.value = [];
});
watch(
  () => props.play.formation_name,
  () => {
    editingTransform.value = fieldTransform(props.play, props.formation);
    viewport.value = initialViewport();
  }
);
onMounted(() => window.addEventListener("blur", cancelInteraction));
onBeforeUnmount(() => window.removeEventListener("blur", cancelInteraction));
watch(
  () => props.play.routes.map((route) => route.points.length).join(","),
  () => {
    cancelDrag();
    selectedNodes.value = [];
  }
);

function origin(slot: number): FieldPoint | undefined {
  const position = props.formation?.positions.find((player) => player.slot === slot);
  return position && transform.value.project(position);
}
function points(index: number): FieldPoint[] {
  return props.play.routes[index]!.points.map((point, pointIndex) => {
    const projected = transform.value.project(point);
    return drag.value?.kind === "nodes" && isSelected(index, pointIndex)
      ? [projected[0] + drag.value.offset[0], projected[1] + drag.value.offset[1]]
      : projected;
  });
}
function isSelected(route_index: number, point_index: number): boolean {
  return selectedKeys.value.has(nodeKey({ route_index, point_index }));
}
function activateSelection(): void {
  const route = routeWithMostNodes(selectedNodes.value, props.selected);
  if (route !== null && route !== props.selected) {
    pendingRoute = route;
    emit("select", route);
  }
}
function selectNode(route_index: number, point_index: number, additive = false): void {
  const node = { route_index, point_index };
  selectedNodes.value = additive
    ? isSelected(route_index, point_index)
      ? selectedNodes.value.filter((candidate) => nodeKey(candidate) !== nodeKey(node))
      : [...selectedNodes.value, node]
    : [node];
  activateSelection();
}
function polyline(route: FieldPoint[], start?: FieldPoint): string {
  return (start ? [start, ...route] : route).map((point) => point.join(",")).join(" ");
}
function color(slot: number): string {
  return routeColor(positionLabel(props.formation, slot));
}
function focus(): void {
  field.value?.focus({ preventScroll: true });
}
function hasFocus(): boolean {
  return field.value?.parentElement?.contains(document.activeElement) ?? false;
}
function choosePlayer(slot: number): void {
  if (props.readonly || props.draft || addingNode.value) return;
  const route = props.play.routes.findIndex((candidate) => candidate.slot === slot);
  route < 0 ? emit("start", slot) : chooseRoute(route);
  focus();
}
function chooseRoute(index: number): void {
  if (!props.readonly && !props.draft && !addingNode.value) {
    selectedNodes.value = [];
    emit("select", index);
    focus();
  }
}
function pointer(event: MouseEvent | PointerEvent): FieldPoint | null {
  return pointerAt(event.clientX, event.clientY);
}
function pointerAt(x: number, y: number): FieldPoint | null {
  const matrix = field.value?.getScreenCTM();
  if (!matrix) return null;
  const point = new DOMPoint(Math.floor(x), Math.floor(y)).matrixTransform(matrix.inverse());
  return [point.x, point.y];
}
function nearest(position: FieldPoint): { index: number; position: FieldPoint } | null {
  if (!selectedRoute.value || props.selected === null) return null;
  const matrix = field.value?.getScreenCTM();
  return insertionOnRoute(
    points(props.selected),
    origin(selectedRoute.value.slot),
    position,
    12 / (matrix ? Math.hypot(matrix.a, matrix.b) : 1)
  );
}
function place(event: MouseEvent): void {
  if (props.readonly || panMode.value || event.button !== 0) return;
  const position = pointer(event);
  if (!position) return;
  if (addingNode.value) {
    const target = nearest(position);
    if (target) {
      emit("insert", target.index, transform.value.unproject(target.position));
      addingNode.value = false;
      insertion.value = null;
      camera.stop();
    }
  } else if (props.draft) {
    emit("draft", [...props.draft.points, transform.value.unproject(position)]);
    undone.value = [];
    preview.value = null;
  }
  focus();
}
function movePointer(event: PointerEvent): void {
  if (props.readonly) return;
  if (panning.value?.pointer === event.pointerId) {
    const matrix = field.value?.getScreenCTM();
    if (matrix) {
      viewport.value.x -= (event.clientX - panning.value.client[0]) / matrix.a;
      viewport.value.y -= (event.clientY - panning.value.client[1]) / matrix.d;
      panning.value.client = [event.clientX, event.clientY];
    }
    return;
  }
  if (panMode.value) {
    camera.stop();
    return;
  }
  if (drag.value && drag.value.pointer !== event.pointerId) return;
  updatePointer(pointer(event));
  if (props.draft || addingNode.value || drag.value?.kind === "nodes") camera.track([event.clientX, event.clientY]);
}
function updatePointer(position: FieldPoint | null): void {
  if (!position) return;
  if (props.draft) preview.value = position;
  else if (addingNode.value) insertion.value = nearest(position);
  else if (drag.value) {
    const current = drag.value;
    if (current.kind === "nodes") {
      current.offset = [position[0] - current.start[0], position[1] - current.start[1]];
    } else {
      current.position = position;
      const inside = nodesInBox(props.play, transform.value, current.start, position);
      selectedNodes.value = current.additive ? mergeNodeSelections(current.before, inside) : inside;
    }
  }
}
function startPan(event: PointerEvent): void {
  suppressClick = false;
  if (props.readonly || (event.button !== 1 && !(panMode.value && event.button === 0))) return;
  event.preventDefault();
  event.stopPropagation();
  camera.stop();
  focus();
  field.value?.setPointerCapture(event.pointerId);
  panning.value = { pointer: event.pointerId, client: [event.clientX, event.clientY] };
}
function cancelInteraction(): void {
  camera.stop();
  const pan = panning.value;
  panning.value = null;
  if (pan && field.value?.hasPointerCapture(pan.pointer)) field.value.releasePointerCapture(pan.pointer);
  cancelDrag();
}
function zoom(factor: number, anchor?: FieldPoint): void {
  if (drag.value || panning.value) return;
  camera.stop();
  const view = viewport.value;
  viewport.value = zoomViewport(view, factor, anchor ?? [view.x + view.width / 2, view.y + view.height / 2]);
  preview.value = null;
}
function wheel(event: WheelEvent): void {
  if (props.readonly || drag.value || panning.value) return;
  event.preventDefault();
  camera.stop();
  const matrix = field.value?.getScreenCTM();
  if (!matrix) return;
  if (event.ctrlKey || event.metaKey)
    zoom(Math.exp(Math.max(-1, Math.min(1, event.deltaY / 400))), pointer(event) ?? undefined);
  else {
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 400 : 1;
    viewport.value.x += ((event.shiftKey ? event.deltaY : event.deltaX) * unit) / matrix.a;
    viewport.value.y += ((event.shiftKey ? 0 : event.deltaY) * unit) / matrix.d;
    preview.value = null;
  }
}
function fit(): void {
  camera.stop();
  viewport.value = fitViewport(
    [
      ...(props.formation?.positions ?? []),
      ...props.play.routes.flatMap((route) => route.points),
      ...(props.draft?.points ?? []),
    ].map(transform.value.project)
  );
  preview.value = null;
}
function startRouteDrag(event: PointerEvent, route: number): void {
  if (props.readonly || props.draft || addingNode.value || event.button !== 0) return;
  const position = pointer(event);
  if (!position) return;
  focus();
  pendingRoute = route;
  emit("select", route);
  selectedNodes.value = props.play.routes[route]!.points.map((_, point_index) => ({ route_index: route, point_index }));
  field.value?.setPointerCapture(event.pointerId);
  drag.value = {
    kind: "nodes",
    pointer: event.pointerId,
    start: position,
    offset: [0, 0],
    nodes: [...selectedNodes.value],
    wholeRoute: true,
  };
}
function startBox(event: PointerEvent): void {
  if (props.readonly || props.draft || addingNode.value || event.button !== 0) return;
  const position = pointer(event);
  if (!position) return;
  event.preventDefault();
  focus();
  field.value?.setPointerCapture(event.pointerId);
  drag.value = {
    kind: "box",
    pointer: event.pointerId,
    start: position,
    position,
    before: [...selectedNodes.value],
    additive: event.shiftKey || event.ctrlKey || event.metaKey,
  };
}
function startDrag(event: PointerEvent, route: number, index: number): void {
  if (props.readonly || props.draft || addingNode.value || event.button !== 0) return;
  const position = pointer(event);
  if (!position) return;
  focus();
  if (event.shiftKey || event.ctrlKey || event.metaKey) {
    selectNode(route, index, true);
    return;
  }
  if (!isSelected(route, index)) selectNode(route, index);
  field.value?.setPointerCapture(event.pointerId);
  drag.value = {
    kind: "nodes",
    pointer: event.pointerId,
    start: position,
    offset: [0, 0],
    nodes: [...selectedNodes.value],
    wholeRoute: false,
  };
}
function releaseDrag(): void {
  const current = drag.value;
  drag.value = null;
  if (current && field.value?.hasPointerCapture(current.pointer)) field.value.releasePointerCapture(current.pointer);
}
function cancelDrag(): void {
  camera.stop();
  const current = drag.value;
  if (current?.kind === "nodes" && current.wholeRoute) selectedNodes.value = [];
  if (current?.kind === "box") selectedNodes.value = current.before;
  if (current) suppressClick = true;
  releaseDrag();
}
function endDrag(event: PointerEvent): void {
  camera.stop();
  if (panning.value?.pointer === event.pointerId) {
    suppressClick = true;
    cancelInteraction();
    return;
  }
  if (drag.value?.pointer !== event.pointerId) return;
  movePointer(event);
  camera.stop();
  const current = drag.value;
  releaseDrag();
  suppressClick = true;
  if (current.kind === "box") {
    if (selectedNodes.value.length) activateSelection();
    else if (!current.additive) emit("select", null);
  } else if (Math.hypot(...current.offset) > 0.01) {
    emit("moveNodes", current.nodes, {
      x: -current.offset[1] / transform.value.scale,
      y: current.offset[0] / transform.value.scale,
    });
  }
  if (current.kind === "nodes" && current.wholeRoute) selectedNodes.value = [];
}
function consumeClick(event: MouseEvent): void {
  if (suppressClick && event.detail > 0) {
    suppressClick = false;
    event.stopPropagation();
    event.preventDefault();
  }
}
function undoPoint(): void {
  if (!props.draft?.points.length) return;
  const remaining = [...props.draft.points];
  undone.value.push(remaining.pop()!);
  emit("draft", remaining);
}
function redoPoint(): void {
  const point = undone.value.pop();
  if (point && props.draft) emit("draft", [...props.draft.points, point]);
}
function finish(): void {
  if (props.draft && props.draft.points.length >= minimumPoints.value) emit("finish");
}
function toggleNode(): void {
  camera.stop();
  panMode.value = false;
  selectedNodes.value = [];
  addingNode.value = !addingNode.value;
  insertion.value = null;
  focus();
}
function deleteSelection(): void {
  if (drag.value || addingNode.value) return;
  if (selectedNodes.value.length) emit("deleteNodes", [...selectedNodes.value]);
  else if (selectedRoute.value) emit("deleteRoute");
}
function handleKey(event: KeyboardEvent): boolean {
  if (props.readonly || event.altKey) return false;
  const key = event.key.toLowerCase(),
    modifier = event.ctrlKey || event.metaKey;
  if (key === "escape" && (drag.value || panning.value)) {
    cancelInteraction();
    event.preventDefault();
    return true;
  }
  if (props.draft) {
    if (modifier && key === "z") event.shiftKey ? redoPoint() : undoPoint();
    else if (event.ctrlKey && key === "y") redoPoint();
    else if (!modifier && ["backspace", "delete"].includes(key)) undoPoint();
    else if (!modifier && key === "enter") finish();
    else if (key === "escape") emit("cancel");
    else return false;
  } else if (key === "escape") {
    if (drag.value) cancelDrag();
    else if (addingNode.value) toggleNode();
    else if (selectedNodes.value.length) selectedNodes.value = [];
    else if (props.selected !== null) emit("select", null);
    else return false;
  } else if (drag.value && modifier && key === "z") cancelDrag();
  else if (key === "delete" && !modifier && hasFocus() && (selectedNodes.value.length || selectedRoute.value))
    deleteSelection();
  else if (key === "b" && !modifier && selectedRoute.value && selectedNodes.value.length <= 1)
    emit("block", blockTarget.value);
  else if (key === "n" && !modifier && selectedRoute.value) toggleNode();
  else return false;
  event.preventDefault();
  return true;
}
defineExpose({ handleKey, selectRoute: chooseRoute, focus, hasFocus });
</script>

<template>
  <section class="play-diagram" aria-label="Play diagram">
    <div v-if="!readonly" class="field-navigation" role="toolbar" aria-label="Field view">
      <button
        :aria-pressed="panMode"
        :disabled="!!drag || !!panning"
        :class="{ primary: panMode }"
        title="Drag to pan; middle-drag also pans"
        @click="
          panMode = !panMode;
          camera.stop();
        "
      >
        Pan
      </button>
      <button
        aria-label="Zoom out"
        title="Zoom out (Ctrl/⌘ + wheel)"
        :disabled="!!drag || !!panning"
        @click="zoom(1.25)"
      >
        −
      </button>
      <button aria-label="Zoom in" title="Zoom in (Ctrl/⌘ + wheel)" :disabled="!!drag || !!panning" @click="zoom(0.8)">
        +
      </button>
      <button :disabled="!!drag || !!panning" @click="fit">Fit play</button>
    </div>
    <svg
      ref="field"
      data-testid="play-field"
      class="play-field"
      :viewBox="`${viewport.x} ${viewport.y} ${viewport.width} ${viewport.height}`"
      :role="readonly ? 'img' : 'group'"
      :aria-label="readonly ? 'Route diagram' : 'Route editing field'"
      :tabindex="readonly ? undefined : 0"
      :class="{ 'is-panning': panMode || panning, 'is-dragging': !!drag || !!panning }"
      :style="{ cursor: panning ? 'grabbing' : panMode ? 'grab' : draft || addingNode ? 'crosshair' : 'default' }"
      @click="place"
      @click.capture="consumeClick"
      @pointerdown.capture="startPan"
      @pointermove="movePointer"
      @pointerup="endDrag"
      @lostpointercapture="cancelInteraction"
      @pointercancel="cancelInteraction"
      @wheel="wheel"
      @pointerleave="
        preview = null;
        insertion = null;
        camera.stop();
      "
      @contextmenu.prevent="draft && undoPoint()"
    >
      <defs>
        <pattern :id="`${id}-grid`" width="800" height="96" patternUnits="userSpaceOnUse" :y="originY">
          <rect width="800" height="96" fill="var(--field)" />
          <path d="M0 0H800" stroke="var(--grid)" stroke-width="2" />
          <path d="M0 48H800" stroke="var(--grid-minor)" />
          <path d="M267 0V96 M533 0V96" stroke="var(--grid)" stroke-width="9" stroke-dasharray="1 8" />
        </pattern>
        <marker
          :id="`${id}-arrow`"
          viewBox="0 0 12 12"
          refX="10"
          refY="6"
          markerWidth="4"
          markerHeight="4"
          orient="auto"
        >
          <path d="M1 1L11 6L1 11" fill="none" stroke="context-stroke" stroke-width="2.2" stroke-linejoin="round" />
        </marker>
      </defs>
      <rect v-bind="viewport" :fill="`url(#${id}-grid)`" @pointerdown="startBox" />
      <path
        :d="`M18 ${viewport.y}v${viewport.height} M782 ${viewport.y}v${viewport.height}`"
        stroke="var(--grid)"
        pointer-events="none"
      />
      <path
        :d="`M${viewport.x} ${originY}h${viewport.width}`"
        stroke="var(--baseline)"
        stroke-width="1.5"
        pointer-events="none"
      >
        <title>Line of scrimmage</title>
      </path>
      <g
        v-for="index in routeOrder"
        :key="index"
        :data-route-index="index"
        :role="readonly ? undefined : 'button'"
        :tabindex="readonly || draft || addingNode ? undefined : 0"
        :aria-label="`Select ${positionLabel(formation, play.routes[index]!.slot)} route ${index + 1}`"
        :aria-pressed="selected === index"
        :opacity="draft || (selected !== null && !nodeRoutes.includes(index)) ? 0.5 : 1"
        @click="chooseRoute(index)"
        @pointerdown.stop.prevent="startRouteDrag($event, index)"
        @keydown.enter.prevent="chooseRoute(index)"
        @keydown.space.prevent="chooseRoute(index)"
      >
        <polyline
          :points="polyline(points(index), origin(play.routes[index]!.slot))"
          fill="none"
          stroke="transparent"
          stroke-width="24"
          pointer-events="stroke"
        />
        <polyline
          :points="polyline(points(index), origin(play.routes[index]!.slot))"
          fill="none"
          :stroke="color(play.routes[index]!.slot)"
          :stroke-width="selected === index ? 4 : 3"
          stroke-linecap="round"
          stroke-linejoin="round"
          :marker-end="play.routes[index]!.points.length && !play.routes[index]!.ends_with_block ? `url(#${id}-arrow)` : undefined"
        />
      </g>
      <g v-if="draft" pointer-events="none" :stroke="color(draft.slot)">
        <polyline
          data-draft-path
          :points="polyline(draftPoints, origin(draft.slot))"
          fill="none"
          stroke-width="3.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <polyline
          v-if="preview"
          data-draft-preview
          :points="polyline([preview], draftPoints.at(-1) ?? origin(draft.slot))"
          fill="none"
          stroke-width="3.5"
          stroke-dasharray="7 5"
          :marker-end="`url(#${id}-arrow)`"
        />
        <circle
          v-for="(point, index) in draftPoints"
          :key="index"
          :cx="point[0]"
          :cy="point[1]"
          r="5"
          :fill="color(draft.slot)"
          stroke="var(--field)"
          stroke-width="2"
        />
      </g>
      <g
        v-for="player in formation?.positions ?? []"
        :key="player.slot"
        :data-lineup-slot="player.slot"
        :transform="`translate(${transform.project(player).join(' ')})`"
        :role="readonly ? undefined : 'button'"
        :tabindex="readonly || draft || addingNode ? undefined : 0"
        :aria-label="`${play.routes.some((route) => route.slot === player.slot) ? 'Select' : 'Draw'} ${
          player.label
        } route, slot ${player.slot}`"
        @click.stop="choosePlayer(player.slot)"
        @keydown.enter.prevent="choosePlayer(player.slot)"
        @keydown.space.prevent="choosePlayer(player.slot)"
      >
        <title>{{ player.label }} · Slot {{ player.slot }}</title>
        <rect
          :x="-Math.max(30, markerLabel(player.label).length * 8 + 10) / 2"
          y="-13"
          :width="Math.max(30, markerLabel(player.label).length * 8 + 10)"
          height="26"
          rx="12"
          fill="var(--input)"
          :stroke="color(player.slot)"
          :stroke-width="draft?.slot === player.slot || selectedRoute?.slot === player.slot ? 3 : 1.8"
        />
        <text text-anchor="middle" dy="5" font-size="14" font-weight="750" fill="var(--ink)">
          {{ markerLabel(player.label) }}
        </text>
      </g>
      <g v-if="!readonly && !draft">
        <g v-for="route in nodeRoutes" :key="route" :data-node-route="route">
          <g
            v-for="(point, index) in points(route)"
            :key="index"
            :data-point-index="index"
            :transform="`translate(${point.join(' ')})`"
            role="button"
            :tabindex="addingNode ? -1 : 0"
            :aria-label="`Select node ${index + 1} on route ${route + 1}`"
            :aria-pressed="isSelected(route, index)"
            @pointerdown.stop.prevent="startDrag($event, route, index)"
            @click.stop
            @focus="!isSelected(route, index) && selectNode(route, index)"
            @keydown.enter.prevent="selectNode(route, index, $event.shiftKey || $event.ctrlKey || $event.metaKey)"
            @keydown.space.prevent="selectNode(route, index, $event.shiftKey || $event.ctrlKey || $event.metaKey)"
          >
            <circle r="12" fill="transparent" />
            <circle
              :r="isSelected(route, index) ? 6 : 4"
              :fill="isSelected(route, index) ? color(play.routes[route]!.slot) : 'var(--field)'"
              :stroke="isSelected(route, index) ? 'var(--ink)' : color(play.routes[route]!.slot)"
              stroke-width="2"
            />
          </g>
        </g>
      </g>
      <rect
        v-if="selectionBox"
        data-selection-box
        v-bind="selectionBox"
        fill="var(--accent)"
        fill-opacity="0.15"
        stroke="var(--accent)"
        stroke-width="1.5"
        stroke-dasharray="6 4"
        pointer-events="none"
      />
      <g v-if="addingNode" pointer-events="none">
        <circle
          v-if="insertion"
          :cx="insertion.position[0]"
          :cy="insertion.position[1]"
          r="6"
          fill="var(--field)"
          stroke="var(--accent)"
          stroke-width="2.5"
        />
      </g>
    </svg>
    <div v-if="draft && !readonly" class="field-tools">
      <strong>{{ markerLabel(draftLabel) }}</strong>
      <button :disabled="!draft.points.length" title="Undo point (Ctrl/⌘ Z or Backspace)" @click="undoPoint">
        Undo point
      </button>
      <button :disabled="!undone.length" title="Redo point (Ctrl/⌘ Shift Z)" @click="redoPoint">Redo point</button>
      <button
        class="primary"
        :disabled="draft.points.length < minimumPoints"
        title="Finish route (Enter)"
        @click="finish"
      >
        Finish route
      </button>
      <button title="Cancel route (Esc)" @click="emit('cancel')">Cancel</button>
    </div>
    <div v-else-if="selectedRoute && !readonly" class="field-tools">
      <button
        :class="{ primary: addingNode }"
        :aria-pressed="addingNode"
        title="Insert on a segment or extend the route (N)"
        @click="toggleNode"
      >
        Add node
      </button>
      <button
        :disabled="addingNode || !!drag"
        :title="selectedNodes.length ? 'Delete selected nodes (Delete)' : 'Delete route (Delete)'"
        @click="deleteSelection"
      >
        {{ selectedNodes.length > 1 ? "Delete nodes" : selectedNodes.length ? "Delete node" : "Delete route" }}
      </button>
      <button
        :disabled="blockTarget < 0 || addingNode || selectedNodes.length > 1"
        title="Add a block at the selected node or route end (B)"
        @click="emit('block', blockTarget)"
      >
        Add block
      </button>
    </div>
  </section>
</template>
