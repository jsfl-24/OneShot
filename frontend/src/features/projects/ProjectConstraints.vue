<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  cameraMovements, getConstraints, saveConstraints,
  type ConstraintValues, type ProjectConstraints,
} from '../../services/constraints'
import SceneConstraints from './SceneConstraints.vue'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ projectId: number; sceneId?: number; sceneNumber?: number }>()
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
const lensMode = ref<LimitMode>('unanswered')
const lensText = ref('')
const movementMode = ref<LimitMode>('unanswered')
const movements = ref<Movement[]>([])
const high = ref<boolean | null>(null)
const low = ref<boolean | null>(null)
const noteFields = ref({ location_constraints: '', equipment_constraints: '', director_preferences: '', additional_notes: '' })
const scope = defineModel<'project' | 'scene'>('scope', { default: 'project' })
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
const missingLens = computed(() => lensMode.value === 'limited' && !lenses.value.length)
const missingMovement = computed(() => movementMode.value === 'limited' && !movements.value.length)
const remaining = computed(() => [
  lensMode.value === 'unanswered' || missingLens.value,
  movementMode.value === 'unanswered' || missingMovement.value,
  high.value === null,
  low.value === null,
].filter(Boolean).length)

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
  && (missingLens.value || missingMovement.value || Object.keys(changedValues(saved.value)).length > 0))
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
  if (!saved.value || saving.value || stale.value || remaining.value) return
  saving.value = true
  error.value = ''
  try {
    const result = await saveConstraints(props.projectId, changedValues(saved.value), true, lifetime.signal)
    if (lifetime.signal.aborted) return
    populate(result)
    if (recovery.clear()) recovery.load()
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
      <button type="button" :aria-pressed="scope === 'scene'" @click="scope = 'scene'">Scene overrides</button>
    </div>
    <div v-show="scope === 'project'">
    <p v-if="loading" role="status">Loading production constraints…</p>
    <template v-else>
      <p v-if="error && !saved" role="alert">{{ error }}</p>
      <button v-if="!saved" type="button" @click="load">Retry</button>
      <form v-else @submit.prevent="save">
        <fieldset :disabled="saving">
          <legend>Camera setup</legend>
          <p class="constraint-status">Applies to all scenes unless overridden.</p>
          <label for="lens-mode">Available lenses</label>
          <select id="lens-mode" v-model="lensMode">
            <option value="unanswered">Choose a lens limit</option>
            <option value="any">Any lens</option>
            <option value="limited">Only listed lenses</option>
          </select>
          <template v-if="lensMode === 'limited'">
            <label for="lens-list">Allowed lenses, one per line</label>
            <textarea id="lens-list" v-model="lensText" rows="3" :aria-invalid="missingLens" />
            <p v-if="missingLens" class="constraint-error" role="alert">Enter at least one lens.</p>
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
          <p v-if="missingMovement" class="constraint-error" role="alert">Select at least one movement.</p>

          <div class="angles">
            <div>
              <label for="high-angle">High angles</label>
              <select id="high-angle" v-model="high">
                <option :value="null">Choose</option>
                <option :value="true">Allowed</option>
                <option :value="false">Not allowed</option>
              </select>
            </div>
            <div>
              <label for="low-angle">Low angles</label>
              <select id="low-angle" v-model="low">
                <option :value="null">Choose</option>
                <option :value="true">Allowed</option>
                <option :value="false">Not allowed</option>
              </select>
            </div>
          </div>

          <details class="notes">
            <summary>Optional guidance</summary>
            <template v-for="[key, label] in notes" :key="key">
              <label :for="key">{{ label }}</label>
              <textarea :id="key" v-model="noteFields[key]" rows="2" />
            </template>
          </details>
        </fieldset>
        <p v-if="error" role="alert" class="constraint-error">{{ error }}</p>
        <p v-else class="constraint-status" role="status">
          <template v-if="saving">Saving constraints…</template>
          <template v-else-if="remaining">{{ remaining }} of 4 choices left</template>
          <template v-else-if="ready">Project defaults confirmed.</template>
          <template v-else>Confirm project defaults to generate shots.</template>
        </p>
        <div class="constraint-actions">
          <button type="submit" :disabled="saving || stale || remaining > 0">Save and confirm</button>
          <RecoveryDraftActions :recovery="recovery" :disabled="saving" />
        </div>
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
        :scene-number="sceneNumber"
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
.constraint-status { margin-block: 6px 0; font-size: .875rem; }
.angles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.secondary { background: transparent; color: var(--accent); border-color: currentColor; }
.constraint-scope { margin-block: var(--space-4); gap: 4px; }
.constraint-scope button { flex: 1; padding-inline: 4px; color: var(--text); background: transparent; border-color: var(--shell-line); }
.constraint-scope button[aria-pressed="true"] { background: var(--text); color: var(--bg); }
.constraints :deep(fieldset) { border: 0; margin: 0; padding: 0; min-width: 0; }
.constraints :deep(:is(legend, summary)) { font-weight: 700; }
.constraints :deep(label) { display: block; margin-block: 10px 4px; font-size: .9rem; }
.constraints :deep(:is(select, textarea)) {
  display: block;
  font: inherit;
  font-size: .9rem;
  box-sizing: border-box;
  width: 100%;
  padding: 8px;
  border: 1px solid var(--shell-line);
  border-radius: 8px;
}
.constraints :deep(.movement-options), .constraints :deep(.notes) { margin-block: var(--space-3); }
.constraints :deep(.movement-options label) { display: inline-flex; align-items: center; gap: 4px; margin: 4px 10px 0 0; }
.constraints :deep(.constraint-error) { margin: 4px 0; font-size: .9rem; color: var(--accent); }
.constraints :deep(.constraint-actions) { margin-top: var(--space-2); }
.constraints :deep(.constraint-actions button) { font-size: .9rem; padding: 7px 10px; }
.constraints :deep(.constraint-actions button[type="submit"]) { width: 100%; }
.constraints :deep(.constraint-actions > div) { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.constraints :deep(.constraint-actions p) { width: 100%; margin: 0; font-size: .875rem; }
.constraints :deep(.constraint-actions .quiet) { background: transparent; color: var(--text); border-color: var(--shell-line); }
</style>
