<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { cameraMovements } from '../../services/constraints'
import {
  cameraAngles, listCameraPresets, shotTypes,
  type CameraPreset, type DraftEdit, type Shot, type ShotNoteField, type ShotTableField,
} from '../../services/shots'

const props = withDefaults(defineProps<{ shots: Shot[]; locked: boolean; canReorder?: boolean }>(), { canReorder: true })
const emit = defineEmits<{
  edit: [ids: number[], edit: DraftEdit]
  move: [id: number, targetId: number]
}>()

const fields: { key: ShotTableField; label: string; options?: readonly string[] }[] = [
  { key: 'shot_type', label: 'Size', options: shotTypes },
  { key: 'camera_angle', label: 'Angle', options: cameraAngles },
  { key: 'lens', label: 'Lens' },
  { key: 'camera_movement', label: 'Movement', options: cameraMovements },
  { key: 'duration', label: 'Seconds' },
  { key: 'action', label: 'Action' },
  { key: 'visual_description', label: 'Description' },
]
const noteFields = [
  { key: 'lighting_notes', label: 'Lighting notes' },
  { key: 'director_notes', label: 'Shot annotations' },
] as const
const selected = ref<number[]>([])
const drafts = computed(() => props.shots.filter((shot) => shot.status !== 'approved'))
const selectedDrafts = computed(() => drafts.value.filter((shot) => selected.value.includes(shot.id)).map((shot) => shot.id))
const bulkField = ref<ShotTableField | 'preset'>('lens')
const bulkValue = ref('')
const bulkOptions = computed(() => fields.find((field) => field.key === bulkField.value)?.options)
const dragged = ref<number>()
const presetRequest = new AbortController()
const presets = ref<CameraPreset[]>()
const loadingPresets = ref(false)
const presetError = ref(false)
onUnmounted(() => presetRequest.abort())

async function loadPresets() {
  if (presets.value || loadingPresets.value) return
  loadingPresets.value = true
  presetError.value = false
  try {
    presets.value = await listCameraPresets(presetRequest.signal)
  } catch {
    if (!presetRequest.signal.aborted) presetError.value = true
  } finally {
    loadingPresets.value = false
  }
}

function changeBulkField() {
  bulkValue.value = ''
  if (bulkField.value === 'preset') void loadPresets()
}

function edit(ids: number[], field: ShotTableField | 'preset', raw: string) {
  const value = raw.trim()
  if (props.locked || !ids.length || !value) return
  if (field === 'preset') {
    if (presets.value?.some((preset) => preset.key === value)) emit('edit', ids, { preset: value })
  } else {
    emit('edit', ids, { changes: { [field]: field === 'duration' ? Number(value) : value } })
  }
}

function editCell(shot: Shot, field: ShotTableField, event: Event) {
  const input = event.target as HTMLInputElement | HTMLSelectElement
  const { value } = input
  const valid = input.validity.valid
  input.value = String(shot[field])
  if (valid && value !== String(shot[field]) && shot.status !== 'approved') edit([shot.id], field, value)
}

function saveNote(shot: Shot, field: ShotNoteField, event: Event) {
  const input = event.target as HTMLTextAreaElement
  const note = input.value.trim() || null
  input.value = shot[field] ?? ''
  if (!props.locked && shot.status !== 'approved' && note !== (shot[field] ?? null)) {
    emit('edit', [shot.id], { changes: { [field]: note } })
  }
}

function neighbor(id: number, delta: number) {
  const index = drafts.value.findIndex((draft) => draft.id === id)
  return drafts.value[index + delta]
}

function drag(id: number, event: DragEvent) {
  if (props.locked || !event.dataTransfer) return
  dragged.value = id
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', String(id))
}

function canDrop(shot: Shot) {
  return !props.locked && dragged.value !== undefined && dragged.value !== shot.id && shot.status !== 'approved'
}

function drop(shot: Shot) {
  if (canDrop(shot) && dragged.value !== undefined) emit('move', dragged.value, shot.id)
  dragged.value = undefined
}
</script>

<template>
  <form v-if="drafts.length" class="bulk-edit" @submit.prevent="edit(selectedDrafts, bulkField, String(bulkValue))">
    <span>{{ selectedDrafts.length }} drafts selected</span>
    <label>Field <select v-model="bulkField" :disabled="locked" @change="changeBulkField">
      <option v-for="field in fields" :key="field.key" :value="field.key">{{ field.label }}</option>
      <option value="preset">Camera and lens preset</option>
    </select></label>
    <label>Value
      <select v-if="bulkField === 'preset'" v-model="bulkValue" :disabled="locked || !presets" required>
        <option disabled value="">{{ loadingPresets ? 'Loading presets…' : 'Choose a preset' }}</option>
        <option v-for="preset in presets" :key="preset.key" :value="preset.key">{{ preset.label }}</option>
      </select>
      <select v-else-if="bulkOptions" v-model="bulkValue" :disabled="locked" required>
        <option disabled value="">Choose a value</option>
        <option v-for="option in bulkOptions" :key="option">{{ option }}</option>
      </select>
      <input v-else v-model="bulkValue" :type="bulkField === 'duration' ? 'number' : 'text'"
        min="1" max="120" :disabled="locked" required>
    </label>
    <span v-if="bulkField === 'preset' && presetError" role="alert">Couldn’t load presets.
      <button type="button" :disabled="locked" @click="loadPresets">Retry</button>
    </span>
    <button type="submit" :disabled="locked || !selectedDrafts.length || !String(bulkValue).trim()">Apply to selected</button>
  </form>
  <div class="table-scroll" tabindex="0" role="region" aria-label="Shot table">
    <table>
      <thead><tr>
        <th scope="col">Select</th><th scope="col">Shot</th>
        <th v-if="$slots.favourite" scope="col">Favourite</th>
        <th v-for="field in fields" :key="field.key" scope="col">{{ field.label }}</th>
        <th v-for="field in noteFields" :key="field.key" scope="col">{{ field.label }}</th>
        <th v-if="$slots.references" scope="col">References</th>
        <th v-if="canReorder" scope="col">Draft order</th>
      </tr></thead>
      <tbody>
        <tr v-for="shot in shots" :key="shot.id"
          @dragover="canDrop(shot) && $event.preventDefault()" @drop.prevent="drop(shot)">
          <td><input v-if="shot.status !== 'approved'" v-model="selected" type="checkbox" :value="shot.id"
            :aria-label="'Select ' + shot.ref" :disabled="locked"></td>
          <th scope="row">{{ shot.ref }} <small>{{ shot.status }}</small></th>
          <td v-if="$slots.favourite"><slot name="favourite" :shot="shot" /></td>
          <td v-for="field in fields" :key="field.key">
            <span v-if="shot.status === 'approved'">{{ shot[field.key] }}</span>
            <select v-else-if="field.options" :value="shot[field.key]" :disabled="locked"
              :aria-label="field.label + ' for ' + shot.ref" @change="editCell(shot, field.key, $event)">
              <option v-if="!field.options.includes(shot[field.key] as string)">{{ shot[field.key] }}</option>
              <option v-for="option in field.options" :key="option">{{ option }}</option>
            </select>
            <input v-else :value="shot[field.key]" :disabled="locked" :aria-label="field.label + ' for ' + shot.ref"
              :type="field.key === 'duration' ? 'number' : 'text'" min="1" max="120"
              @change="editCell(shot, field.key, $event)" @keydown.enter.prevent="($event.target as HTMLInputElement).blur()">
          </td>
          <td v-for="field in noteFields" :key="field.key" class="shot-table-note" :data-field="field.key">
            <span v-if="shot.status === 'approved'">{{ shot[field.key] }}</span>
            <textarea v-else :value="shot[field.key] ?? ''" :disabled="locked" rows="2"
              :aria-label="field.label + ' for ' + shot.ref" @change="saveNote(shot, field.key, $event)" />
          </td>
          <td v-if="$slots.references"><slot name="references" :shot="shot" /></td>
          <td v-if="canReorder" class="order-controls">
            <template v-if="shot.status !== 'approved'">
              <span class="drag-handle" :draggable="!locked && drafts.length > 1"
                title="Drag to reorder draft" aria-hidden="true" @dragstart="drag(shot.id, $event)" @dragend="dragged = undefined">⠿</span>
              <button v-for="delta in [-1, 1]" :key="delta" type="button" :disabled="locked || !neighbor(shot.id, delta)"
                :aria-label="'Move ' + shot.ref + (delta < 0 ? ' earlier' : ' later')"
                @click="emit('move', shot.id, neighbor(shot.id, delta).id)">{{ delta < 0 ? '↑' : '↓' }}</button>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.bulk-edit { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); margin-block: 12px; }
.table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 6px; border-bottom: 1px solid var(--shell-line); text-align: start; vertical-align: top; }
th small { display: block; font-weight: 400; }
input, select, textarea { font: inherit; color: var(--text); background: var(--shell-surface); border: 1px solid var(--shell-line); border-radius: 6px; padding: 4px 6px; }
td input[type='text'] { width: 9rem; }
td input[type='number'] { width: 5rem; }
.shot-table-note { min-width: 11rem; overflow-wrap: anywhere; white-space: pre-wrap; }
.shot-table-note textarea { box-sizing: border-box; width: 100%; resize: vertical; }
.order-controls { white-space: nowrap; }
.order-controls button { padding: 3px 6px; margin-inline-start: 3px; }
.drag-handle[draggable='true'] { cursor: grab; }
</style>
