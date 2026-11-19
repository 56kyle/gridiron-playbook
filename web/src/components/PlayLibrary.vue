<script setup lang="ts">
import { computed } from "vue";
import type { Formation } from "../types";
import type { PlaybookTab } from "../workspace";
import PlayThumbnail from "./PlayThumbnail.vue";
import { folderTree, inFolder, visiblePlays } from "../folders";

const props = defineProps<{ tab: PlaybookTab; formations: Formation[]; busy: boolean; canTransfer: boolean }>();
const emit = defineEmits<{
  select: [index: number, extend: boolean, toggle: boolean];
  search: [value: string];
  create: [];
  duplicate: [];
  delete: [];
  transfer: [mode: "copy" | "move" | "merge"];
  reorder: [direction: -1 | 1];
  share: [];
  folder: [path: string | null];
  bestFilter: [];
  best: [index: number, value: boolean];
  folderAction: [action: "create" | "rename" | "delete" | "assign" | "share"];
  selectVisible: [indices: number[]];
  dropFolder: [event: DragEvent, folder: string];
  drag: [event: DragEvent, index: number];
  drop: [event: DragEvent, index: number];
}>();
const visible = computed(() =>
  visiblePlays(props.tab.view.plays, props.tab.folder, props.tab.bestOnly, props.tab.search).map((index) => ({
    play: props.tab.view.plays[index]!,
    index,
  }))
);
const tree = computed(() => folderTree(props.tab.view.folders));
const count = (path: string): number => props.tab.view.plays.filter((play) => inFolder(path, play.folder)).length;
const marker = computed(() => (props.tab.selection.length === 1 ? props.tab.selection[0] : null));
function formation(name: string): Formation | undefined {
  return props.formations.find((value) => value.name === name);
}
function select(event: MouseEvent, index: number): void {
  emit("select", index, event.shiftKey, event.ctrlKey || event.metaKey);
}
function rowDrop(event: DragEvent, index: number): void {
  const bounds = (event.currentTarget as HTMLElement).getBoundingClientRect();
  emit("drop", event, index + Number(event.clientY > bounds.top + bounds.height / 2));
}
</script>
<template>
  <aside class="play-library" aria-label="Plays">
    <header class="panel-heading">
      <h2>
        Plays <span>{{ tab.view.plays.length }}</span>
      </h2>
      <button class="primary" :disabled="busy" @click="emit('create')">New play</button>
    </header>
    <div class="folder-heading">
      <button
        :aria-pressed="tab.bestOnly"
        :class="{ 'best-mark': tab.bestOnly }"
        :disabled="busy"
        @click="emit('bestFilter')"
      >
        ★ Best plays
      </button>
      <button :disabled="busy" @click="emit('folderAction', 'create')">New folder</button>
    </div>
    <nav class="folder-list" aria-label="Play folders">
      <button :aria-current="tab.folder === null ? 'true' : undefined" :disabled="busy" @click="emit('folder', null)">
        <span>All plays</span><span>{{ tab.view.plays.length }}</span>
      </button>
      <button
        :aria-current="tab.folder === '' ? 'true' : undefined"
        :disabled="busy"
        @click="emit('folder', '')"
        @dragover.prevent
        @drop.prevent.stop="emit('dropFolder', $event, '')"
      >
        <span>Unfiled</span><span>{{ count("") }}</span>
      </button>
      <button
        v-for="entry in tree"
        :key="entry.path"
        :aria-label="`Folder ${entry.path}`"
        :title="entry.path"
        :aria-current="tab.folder === entry.path ? 'true' : undefined"
        :style="{ paddingLeft: `${12 + entry.depth * 16}px` }"
        :disabled="busy"
        @click="emit('folder', entry.path)"
        @dragover.prevent
        @drop.prevent.stop="emit('dropFolder', $event, entry.path)"
      >
        <span>▱ {{ entry.name }}</span
        ><span>{{ count(entry.path) }}</span>
      </button>
    </nav>
    <div v-if="tab.folder" class="folder-actions" role="toolbar" aria-label="Folder actions">
      <button :disabled="busy" @click="emit('folderAction', 'rename')">Rename</button>
      <button :disabled="busy" @click="emit('folderAction', 'delete')">Delete folder</button>
      <button :disabled="busy" @click="emit('folderAction', 'share')">Share folder</button>
    </div>
    <input
      class="play-search"
      type="search"
      aria-label="Search plays"
      placeholder="Search plays"
      :disabled="busy"
      :value="tab.search"
      @input="emit('search', ($event.target as HTMLInputElement).value)"
    />
    <div class="selection-actions" role="toolbar" aria-label="Play actions">
      <input
        type="checkbox"
        aria-label="Select visible plays"
        title="Select visible plays"
        :disabled="busy || !visible.length"
        :checked="!!visible.length && visible.every(({ index }) => tab.selection.includes(index))"
        @change="emit('selectVisible', ($event.target as HTMLInputElement).checked ? visible.map(({ index }) => index) : [])"
      />
      <button
        class="icon-button"
        aria-label="Duplicate play"
        title="Duplicate play"
        :disabled="busy || tab.selection.length !== 1"
        @click="emit('duplicate')"
      >
        ⧉
      </button>
      <button
        class="icon-button"
        aria-label="Delete plays"
        title="Delete plays"
        :disabled="busy || !tab.selection.length"
        @click="emit('delete')"
      >
        ×
      </button>
      <button
        class="icon-button"
        aria-label="Move up"
        title="Move up"
        :disabled="busy || !tab.selection.length || !visible.some(({ index }) => index < tab.selection[0]!)"
        @click="emit('reorder', -1)"
      >
        ↑
      </button>
      <button
        class="icon-button"
        aria-label="Move down"
        title="Move down"
        :disabled="busy || !tab.selection.length || !visible.some(({ index }) => index > tab.selection.at(-1)!)"
        @click="emit('reorder', 1)"
      >
        ↓
      </button>
      <span class="toolbar-break" />
      <button :disabled="busy || !tab.selection.length" @click="emit('folderAction', 'assign')">Folder…</button>
      <button :disabled="busy || !canTransfer || !tab.selection.length" @click="emit('transfer', 'copy')">
        Copy to…
      </button>
      <button :disabled="busy || !canTransfer || !tab.selection.length" @click="emit('transfer', 'move')">
        Move to…
      </button>
    </div>
    <div
      class="play-list"
      role="listbox"
      aria-label="Play list"
      aria-multiselectable="true"
      @dragover.prevent
      @drop.self="emit('drop', $event, tab.view.plays.length)"
    >
      <div
        v-for="{ play, index } in visible"
        :key="index"
        data-testid="play-row"
        :data-play-index="index"
        class="play-row"
        :class="{ selected: tab.selection.includes(index), current: marker === index }"
        role="option"
        :aria-selected="tab.selection.includes(index)"
        tabindex="0"
        :draggable="!busy"
        @dragstart="emit('drag', $event, index)"
        @dragover.prevent
        @drop.stop.prevent="rowDrop($event, index)"
        @click="select($event, index)"
        @keydown.enter.prevent="emit('select', index, false, false)"
        @keydown.space.prevent="emit('select', index, false, true)"
      >
        <input
          type="checkbox"
          :aria-label="`Select ${play.play_name}`"
          :checked="tab.selection.includes(index)"
          @click.stop
          @change="emit('select', index, false, true)"
        />
        <PlayThumbnail :play="play" :formation="formation(play.formation_name)" />
        <span class="play-row-text"
          ><strong data-testid="play-name">{{ play.play_name || "Untitled play" }}</strong
          ><span>{{ play.formation_name }}</span></span
        >
        <button
          class="icon-button best-toggle"
          :class="{ 'best-mark': play.is_best }"
          :aria-label="`${play.is_best ? 'Unmark' : 'Mark'} ${play.play_name} as best play`"
          :aria-pressed="play.is_best"
          :disabled="busy"
          @click.stop="emit('best', index, !play.is_best)"
          @keydown.stop
        >
          {{ play.is_best ? "★" : "☆" }}
        </button>
      </div>
      <div v-if="!visible.length" class="empty-list">{{ tab.search ? "No matching plays" : "No plays yet" }}</div>
    </div>
    <footer class="library-footer">
      <button
        :disabled="busy || !canTransfer || (!tab.view.plays.length && !tab.view.folders.length)"
        @click="emit('transfer', 'merge')"
      >
        Merge into…</button
      ><button :disabled="busy || !tab.view.plays.length" @click="emit('share')">Share playbook</button>
    </footer>
  </aside>
</template>
