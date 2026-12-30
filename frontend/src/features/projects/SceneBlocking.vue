<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ storageKey: string; planName: string }>()
const labels = { actor: 'Actor', prop: 'Prop', camera: 'Camera' } as const
type MarkerKind = keyof typeof labels
type Marker = { id: number; kind: MarkerKind; name: string; x: number; y: number; angle: number }
type Position = Pick<Marker, 'x' | 'y'>
const markers = ref<Marker[]>([])
const selectedId = ref<number>()
const grid = ref<HTMLElement>()
const loadingFailed = ref(false)
const saved = ref(false)
const saveFailed = ref(false)
const draftPosition = ref<Position>()
let drag: { id: number; pointer: number; startX: number; startY: number; x: number; y: number } | undefined
const selected = computed(() => markers.value.find((item) => item.id === selectedId.value))

function validMarker(value: unknown): value is Marker {
  if (!value || typeof value !== 'object') return false
  const marker = value as Marker
  return Number.isSafeInteger(marker.id) && marker.id > 0 && Object.hasOwn(labels, marker.kind)
    && typeof marker.name === 'string' && marker.name.length > 0 && marker.name.length <= 40
    && [marker.x, marker.y].every((axis) => Number.isInteger(axis) && axis >= 0 && axis <= 100)
    && Number.isInteger(marker.angle) && marker.angle >= 0 && marker.angle <= 359
}

try {
  const setup: unknown = JSON.parse(localStorage.getItem(props.storageKey) ?? '[]')
  if (!Array.isArray(setup) || !setup.every(validMarker)
    || new Set(setup.map(({ id }) => id)).size !== setup.length) throw new Error('Invalid setup')
  markers.value = setup
} catch {
  loadingFailed.value = true
}

function save(next: Marker[]) {
  if (loadingFailed.value) return false
  try {
    localStorage.setItem(props.storageKey, JSON.stringify(next))
    markers.value = next
    saved.value = true
    saveFailed.value = false
    return true
  } catch {
    saved.value = false
    saveFailed.value = true
    return false
  }
}

function add(kind: MarkerKind) {
  const id = Math.max(0, ...markers.value.map((item) => item.id)) + 1
  const offset = (markers.value.length % 5) * 8
  if (save([...markers.value, { id, kind, name: labels[kind], x: 34 + offset, y: 50 + offset, angle: 0 }])) {
    selectedId.value = id
  }
}

function update(marker: Marker, change: Partial<Pick<Marker, 'name' | 'x' | 'y' | 'angle'>>) {
  return save(markers.value.map((item) => item.id === marker.id ? { ...item, ...change } : item))
}

function remove(id: number) {
  const remaining = markers.value.filter((item) => item.id !== id)
  if (save(remaining)) selectedId.value = remaining.at(-1)?.id
}

function clamp(value: number, limit = 100) {
  return Math.round(Math.max(0, Math.min(limit, value)))
}

function changeField(marker: Marker, field: 'name' | 'x' | 'y' | 'angle', event: Event) {
  const input = event.target as HTMLInputElement
  const text = input.value.trim()
  const value = field === 'name' ? text : clamp(Number(text), field === 'angle' ? 359 : 100)
  if (!text || !input.validity.valid || !update(marker, { [field]: value })) input.value = String(marker[field])
  else input.value = String(value)
}

function startMove(marker: Marker, event: PointerEvent) {
  if (event.button !== 0 || drag) return
  selectedId.value = marker.id
  drag = { id: marker.id, pointer: event.pointerId, startX: event.clientX, startY: event.clientY, x: marker.x, y: marker.y }
  const button = event.currentTarget as HTMLButtonElement
  button.setPointerCapture(event.pointerId)
}

function move(event: PointerEvent) {
  if (!drag || drag.pointer !== event.pointerId || !grid.value) return
  const { width, height } = grid.value.getBoundingClientRect()
  if (!width || !height) return
  draftPosition.value = {
    x: clamp(drag.x + (event.clientX - drag.startX) * 100 / width),
    y: clamp(drag.y + (event.clientY - drag.startY) * 100 / height),
  }
}

function finishMove(event: PointerEvent) {
  if (!drag || drag.pointer !== event.pointerId) return
  const marker = markers.value.find((item) => item.id === drag?.id)
  if (event.type === 'pointerup' && marker && draftPosition.value) update(marker, draftPosition.value)
  drag = undefined
  draftPosition.value = undefined
}

function position(marker: Marker) {
  const { x, y } = drag?.id === marker.id && draftPosition.value ? draftPosition.value : marker
  return { left: `${x}%`, top: `${y}%` }
}
</script>

<template>
  <section class="blocking" aria-label="2D Blocking">
    <header class="blocking-tools">
      <h4>{{ planName }}</h4>
      <button v-for="(label, kind) in labels" :key="kind" type="button" class="quiet" :disabled="loadingFailed"
        @click="add(kind)">Add {{ label.toLowerCase() }}</button>
    </header>
    <p v-if="loadingFailed" role="alert">Couldn’t open the local setup.</p>
    <p v-else-if="saveFailed" role="alert">Couldn’t save the change locally. The last saved setup is still shown.</p>
    <p v-else-if="saved" role="status">Setup saved on this device.</p>
    <div class="blocking-board" role="group" aria-label="Top-down blocking grid">
      <div ref="grid" class="blocking-grid">
        <span v-for="camera in markers.filter((item) => item.kind === 'camera')" :key="camera.id"
          class="blocking-cone" aria-hidden="true" :style="{ ...position(camera), rotate: `${camera.angle}deg` }" />
        <button v-for="marker in markers" :key="marker.id" type="button" class="blocking-marker"
          :class="marker.kind" :style="position(marker)" :aria-label="`${labels[marker.kind]}: ${marker.name}`"
          :aria-pressed="selectedId === marker.id" @click="selectedId = marker.id"
          @pointerdown="startMove(marker, $event)" @pointermove="move"
          @pointerup="finishMove" @pointercancel="finishMove" @lostpointercapture="finishMove">
          <span class="marker-pin" aria-hidden="true" />
          <span class="marker-name">{{ marker.name }}</span>
        </button>
      </div>
    </div>
    <div v-if="selected" class="blocking-properties" :key="selected.id">
      <label>Marker name
        <input :value="selected.name" maxlength="40" required @change="changeField(selected, 'name', $event)" />
      </label>
      <label v-for="(label, axis) in { x: 'Horizontal %', y: 'Vertical %' }" :key="axis">{{ label }}
        <input type="number" min="0" max="100" step="1" required :value="selected[axis]"
          @change="changeField(selected, axis, $event)" />
      </label>
      <label v-if="selected.kind === 'camera'">Direction (°)
        <input type="number" min="0" max="359" step="1" required :value="selected.angle"
          @change="changeField(selected, 'angle', $event)" />
      </label>
      <button type="button" class="quiet" @click="remove(selected.id)">Remove marker</button>
    </div>
    <p v-else-if="!loadingFailed && !markers.length">Add an actor, prop or camera to start the setup.</p>
  </section>
</template>

<style scoped>
.blocking { margin-block: var(--space-4); }
.blocking-tools, .blocking-properties {
  display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2);
}
.blocking-tools h4 { margin: 0 auto 0 0; }
.blocking-board {
  position: relative; aspect-ratio: 16 / 9; min-height: 12rem; max-height: 52vh;
  margin-block: var(--space-2); overflow: hidden; border: 1px solid var(--shell-line); border-radius: 8px;
  background: var(--shell-surface);
  background-image: linear-gradient(to right, var(--shell-line) 1px, transparent 1px),
    linear-gradient(to bottom, var(--shell-line) 1px, transparent 1px);
  background-size: 5% 10%;
}
.blocking-grid { position: absolute; inset: 1.25rem 2.5rem 2.25rem; }
.blocking-marker {
  position: absolute; transform: translate(-50%, -50%); display: grid; place-items: center;
  width: 30px; height: 30px; padding: 0; border-radius: 50%; border: 1px solid transparent;
  color: var(--text); background: var(--shell-surface); cursor: grab; touch-action: none;
}
.blocking-marker:is(:focus-visible, [aria-pressed='true']) {
  z-index: 1; outline: 2px solid var(--accent); outline-offset: 2px;
}
.marker-pin { width: 13px; height: 13px; border: 1.5px solid var(--text); background: var(--shell-surface); }
.actor .marker-pin { border-radius: 50%; }
.camera .marker-pin { background: var(--accent); }
.marker-name {
  position: absolute; inset-block-start: 100%; max-width: 7rem; width: max-content; padding-inline: 3px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .75rem; background: var(--shell-surface);
}
.blocking-cone {
  position: absolute; width: 6rem; height: 8rem; transform: translate(-50%, -100%);
  transform-origin: top left; clip-path: polygon(50% 100%, 0 0, 100% 0);
  background: color-mix(in srgb, var(--accent) 26%, transparent); pointer-events: none;
}
.blocking-properties label { display: grid; gap: 4px; }
.blocking-properties input { font: inherit; max-width: 10rem; }
.blocking-properties input[type='number'] { width: 5rem; }
</style>
