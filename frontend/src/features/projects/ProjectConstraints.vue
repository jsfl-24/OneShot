<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  cameraMovements, getConstraints, saveConstraints,
  type ConstraintValues, type ProjectConstraints,
} from '../../services/constraints'
import SceneConstraints from './SceneConstraints.vue'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ projectId: number; sceneId?: number }>()
const pinned = defineModel<boolean>('pinned', { default: false })
const emit = defineEmits<{
  readiness: [confirmed: boolean]
  'edit-state': [dirty: boolean, saving: boolean]
  'review-needed': []
  saved: []
  close: []
}>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

type LimitMode = 'unanswered' | 'any' | 'limited'
type Movement = typeof cameraMovements[number]
const notes = [
  ['location_constraints', 'Location limits'],
  ['equipment_constraints', 'Equipment limits'],
  ['director_preferences', 'Director preferences'],
  ['additional_notes', 'Additional notes'],
] as const

const saved = ref<ProjectConstraints>()
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const lensMode = ref<LimitMode>('unanswered')
const lensText = ref('')
const movementMode = ref<LimitMode>('unanswered')
const movements = ref<Movement[]>([])
const high = ref<boolean | null>(null)
const low = ref<boolean | null>(null)
const noteFields = ref({ location_constraints: '', equipment_constraints: '', director_preferences: '', additional_notes: '' })
const scope = ref<'project' | 'scene'>('project')
const sceneEdits = ref(new Map<number, { dirty: boolean; saving: boolean }>())
const recovery = useRecoveryDraft(
  () => `project:${props.projectId}:constraints`,
  () => saved.value,
  () => ({
    lensMode: lensMode.value, lensText: lensText.value,
    movementMode: movementMode.value, movements: [...movements.value],
    high: high.value, low: low.value, notes: { ...noteFields.value },
  }),
  (draft) => {
    lensMode.value = draft.lensMode
    lensText.value = draft.lensText
    movementMode.value = draft.movementMode
    movements.value = draft.movements
    high.value = draft.high
    low.value = draft.low
    noteFields.value = draft.notes
  },
)
const { stale } = recovery

function setSceneEditState(sceneId: number, dirty: boolean, saving: boolean) {
  if (dirty || saving) sceneEdits.value.set(sceneId, { dirty, saving })
  else sceneEdits.value.delete(sceneId)
}

function limitMode(list: unknown[] | null): LimitMode {
  return list === null ? 'unanswered' : list.length ? 'limited' : 'any'
}

function populate(value: ProjectConstraints) {
  saved.value = value
  lensMode.value = limitMode(value.available_lenses)
  lensText.value = value.available_lenses?.join('\n') ?? ''
  movementMode.value = limitMode(value.camera_movement_allowed)
  movements.value = [...(value.camera_movement_allowed ?? [])]
  high.value = value.high_angle_possible
  low.value = value.low_angle_possible
  for (const [key] of notes) noteFields.value[key] = value[key] ?? ''
}

const lenses = computed(() => lensText.value.split(/\r?\n/).map((lens) => lens.trim()).filter(Boolean))
const invalidLimit = computed(() =>
  (lensMode.value === 'limited' && !lenses.value.length)
  || (movementMode.value === 'limited' && !movements.value.length),
)
const complete = computed(() =>
  !invalidLimit.value
  && lensMode.value !== 'unanswered'
  && movementMode.value !== 'unanswered'
  && high.value !== null
  && low.value !== null,
)

function changedValues(previous: ConstraintValues): Partial<ConstraintValues> {
  const draft: ConstraintValues = {
    available_lenses: lensMode.value === 'unanswered' ? null : lensMode.value === 'any' ? [] : lenses.value,
    camera_movement_allowed: movementMode.value === 'unanswered' ? null : movementMode.value === 'any' ? [] : movements.value,
    high_angle_possible: high.value,
    low_angle_possible: low.value,
    location_constraints: noteFields.value.location_constraints || null,
    equipment_constraints: noteFields.value.equipment_constraints || null,
    director_preferences: noteFields.value.director_preferences || null,
    additional_notes: noteFields.value.additional_notes || null,
  }
  const changed: Partial<ConstraintValues> = {}
  function addIfChanged<K extends keyof ConstraintValues>(key: K) {
    if (JSON.stringify(draft[key]) !== JSON.stringify(previous[key])) changed[key] = draft[key]
  }
  for (const key of Object.keys(draft) as (keyof ConstraintValues)[]) {
    addIfChanged(key)
  }
  return changed
}

const dirty = computed(() => saved.value !== undefined
  && (invalidLimit.value || Object.keys(changedValues(saved.value)).length > 0))
const ready = computed(() => saved.value?.confirmed === true && !dirty.value && !saving.value && !error.value)
watch(ready, (confirmed) => emit('readiness', confirmed), { immediate: true })
const hasEdits = computed(() => (dirty.value && !recovery.matchesSaved.value)
  || Array.from(sceneEdits.value.values()).some((item) => item.dirty))
const isSaving = computed(() => saving.value || Array.from(sceneEdits.value.values()).some((item) => item.saving))
watch([hasEdits, isSaving], ([edited, pending]) => emit('edit-state', edited, pending))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await getConstraints(props.projectId, lifetime.signal)
    if (!lifetime.signal.aborted) {
      populate(result)
      recovery.load()
      if (!result.confirmed) emit('review-needed')
    }
  } catch {
    if (!lifetime.signal.aborted) {
      error.value = 'Couldn’t load production constraints.'
      emit('review-needed')
    }
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!saved.value || saving.value || stale.value || !complete.value) return
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const result = await saveConstraints(props.projectId, changedValues(saved.value), true, lifetime.signal)
    if (lifetime.signal.aborted) return
    populate(result)
    if (recovery.clear()) recovery.load()
    message.value = result.confirmed ? 'Production constraints are confirmed.' : 'Changes saved. Confirm them before generating shots.'
    emit('saved')
  } catch (cause) {
    if (lifetime.signal.aborted) return
    error.value = cause instanceof TypeError
      ? 'Couldn’t confirm that your changes were saved. Try saving again.'
      : `Couldn’t save production constraints. ${cause instanceof Error ? cause.message : 'Try again.'}`
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <aside id="production-constraints" class="constraints" aria-labelledby="constraints-heading">
    <div class="inspector-header">
      <h2 id="constraints-heading" tabindex="-1">Production constraints</h2>
      <div class="inspector-actions">
        <button class="secondary" type="button" :aria-pressed="pinned" title="Keep open when switching workspaces" @click="pinned = !pinned">
          {{ pinned ? 'Unpin' : 'Pin' }}
        </button>
        <button class="secondary" type="button" @click="emit('close')">Close</button>
      </div>
    </div>
    <div class="form-row constraint-scope" role="group" aria-label="Constraint scope">
      <button type="button" :aria-pressed="scope === 'project'" @click="scope = 'project'">Project defaults</button>
      <button type="button" :aria-pressed="scope === 'scene'" @click="scope = 'scene'">Selected scene</button>
    </div>
    <div v-show="scope === 'project'">
    <p v-if="saved" class="constraint-status">{{ dirty ? 'Unconfirmed edits' : ready ? 'Confirmed' : 'Confirmation needed' }}</p>
    <p v-if="loading" role="status">Loading production constraints…</p>
    <template v-else>
      <p v-if="error" role="alert">{{ error }}</p>
      <button v-if="!saved" type="button" @click="load">Retry</button>
      <form v-else @submit.prevent="save">
        <p>These settings apply across the project. Choose lenses, movement and both angles before confirming.</p>
        <fieldset :disabled="saving">
          <legend>Camera setup</legend>
          <label for="lens-mode">Available lenses</label>
          <select id="lens-mode" v-model="lensMode">
            <option value="unanswered">Choose a lens limit</option>
            <option value="any">Any lens</option>
            <option value="limited">Only listed lenses</option>
          </select>
          <template v-if="lensMode === 'limited'">
            <label for="lens-list">Allowed lenses, one per line</label>
            <textarea id="lens-list" v-model="lensText" rows="3" />
          </template>

          <label for="movement-mode">Camera movement</label>
          <select id="movement-mode" v-model="movementMode">
            <option value="unanswered">Choose a movement limit</option>
            <option value="any">Any movement</option>
            <option value="limited">Only selected movements</option>
          </select>
          <fieldset v-if="movementMode === 'limited'" class="movement-options">
            <legend>Allowed movements</legend>
            <label v-for="movement in cameraMovements" :key="movement">
              <input v-model="movements" type="checkbox" :value="movement" />
              {{ movement }}
            </label>
          </fieldset>

          <label for="high-angle">High angles</label>
          <select id="high-angle" v-model="high">
            <option :value="null">Choose an option</option>
            <option :value="true">Allowed</option>
            <option :value="false">Not allowed</option>
          </select>
          <label for="low-angle">Low angles</label>
          <select id="low-angle" v-model="low">
            <option :value="null">Choose an option</option>
            <option :value="true">Allowed</option>
            <option :value="false">Not allowed</option>
          </select>

          <details class="notes">
            <summary>Optional guidance</summary>
            <template v-for="[key, label] in notes" :key="key">
              <label :for="key">{{ label }}</label>
              <textarea :id="key" v-model="noteFields[key]" rows="2" />
            </template>
          </details>
        </fieldset>
        <p v-if="invalidLimit">Enter at least one lens or select at least one movement for any list you chose to limit.</p>
        <div class="form-row">
          <RecoveryDraftActions :recovery="recovery" :disabled="saving" />
          <button type="submit" :disabled="saving || stale || !complete">Save and confirm</button>
        </div>
        <p v-if="saving" role="status">Saving constraints…</p>
        <p v-else-if="message && !dirty" role="status">{{ message }}</p>
      </form>
    </template>
    </div>
    <p v-if="scope === 'scene' && sceneId === undefined">Select a scene in the workspace to edit its overrides.</p>
    <KeepAlive>
      <SceneConstraints
        v-if="scope === 'scene' && sceneId !== undefined"
        :key="sceneId"
        :project-id="projectId"
        :scene-id="sceneId"
        :defaults="saved"
        @edit-state="setSceneEditState"
        @saved="emit('saved')"
      />
    </KeepAlive>
  </aside>
</template>

<style scoped>
.constraints {
  padding: var(--space-4);
  background: var(--shell-surface);
  border: 1px solid var(--shell-line);
  border-radius: 12px;
}
.inspector-header { display: flex; align-items: start; gap: 12px; justify-content: space-between; }
.inspector-header h2 { margin: 0; font: 700 1.125rem var(--font-heading); }
.inspector-actions { display: flex; gap: 6px; white-space: nowrap; }
.inspector-actions button, .constraint-scope button { padding: 6px 8px; font-size: .875rem; }
.inspector-actions button[aria-pressed="true"] { background: var(--accent); color: white; }
.constraint-status { margin-block: 8px 0; }
.secondary { background: transparent; color: var(--accent); border-color: currentColor; }
.constraint-scope { margin-block-start: var(--space-4); gap: var(--space-2); }
.constraint-scope button { flex: 1; }
.constraint-scope button { color: var(--text); background: transparent; border-color: var(--shell-line); }
.constraint-scope button[aria-pressed="true"] { color: var(--accent); border-color: currentColor; }
summary { cursor: pointer; font-weight: 700; }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; }
legend { font-weight: 700; }
label { display: block; margin-block: 12px 4px; }
select, textarea { display: block; font: inherit; box-sizing: border-box; width: 100%; padding: 8px; border-radius: 8px; }
.movement-options, .notes { margin-block-start: 16px; }
.movement-options label { display: inline-flex; align-items: center; gap: 4px; margin-inline-end: 14px; }
</style>
