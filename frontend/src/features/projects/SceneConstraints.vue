<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import {
  cameraMovements, getSceneConstraints, saveSceneConstraints, type ConstraintValues,
  type SceneConstraints,
} from '../../services/constraints'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ projectId: number; sceneId: number; defaults?: ConstraintValues }>()
const emit = defineEmits<{
  'edit-state': [sceneId: number, dirty: boolean, saving: boolean]
  saved: []
}>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

type Mode = 'inherit' | 'any' | 'limited'
const empty: ConstraintValues = {
  available_lenses: null,
  camera_movement_allowed: null,
  high_angle_possible: null,
  low_angle_possible: null,
  location_constraints: null,
  equipment_constraints: null,
  director_preferences: null,
  additional_notes: null,
}
const angles = [
  ['high_angle_possible', 'High angles'],
  ['low_angle_possible', 'Low angles'],
] as const
const notes = [
  ['location_constraints', 'Location limits'],
  ['equipment_constraints', 'Equipment limits'],
  ['director_preferences', 'Director preferences'],
  ['additional_notes', 'Additional notes'],
] as const
const original = ref<ConstraintValues>()
const draft = reactive<ConstraintValues>({ ...empty })
const lensMode = ref<Mode>('inherit')
const lensText = ref('')
const movementMode = ref<Mode>('inherit')
const movements = ref<NonNullable<ConstraintValues['camera_movement_allowed']>>([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const recovery = useRecoveryDraft(
  () => `project:${props.projectId}:scene:${props.sceneId}:constraints`,
  () => original.value,
  () => ({
    fields: { ...draft }, lensMode: lensMode.value, lensText: lensText.value,
    movementMode: movementMode.value, movements: [...movements.value],
  }),
  (snapshot) => {
    Object.assign(draft, snapshot.fields)
    lensMode.value = snapshot.lensMode
    lensText.value = snapshot.lensText
    movementMode.value = snapshot.movementMode
    movements.value = snapshot.movements
  },
)
const { stale } = recovery

function mode(items: unknown[] | null): Mode {
  return items === null ? 'inherit' : items.length ? 'limited' : 'any'
}

function populate(result: SceneConstraints) {
  const overrides = { ...empty, ...result.overrides }
  original.value = overrides
  Object.assign(draft, overrides)
  lensMode.value = mode(overrides.available_lenses)
  lensText.value = overrides.available_lenses?.join('\n') ?? ''
  movementMode.value = mode(overrides.camera_movement_allowed)
  movements.value = [...(overrides.camera_movement_allowed ?? [])]
}

const lenses = computed(() => lensText.value.split(/\r?\n/).map((lens) => lens.trim()).filter(Boolean))
const invalid = computed(() =>
  (lensMode.value === 'limited' && !lenses.value.length)
  || (movementMode.value === 'limited' && !movements.value.length),
)
const changed = computed(() => {
  const edits: Partial<ConstraintValues> = {}
  const baseline = original.value
  if (!baseline) return edits
  function compare<K extends keyof ConstraintValues>(key: K, value: ConstraintValues[K]) {
    if (JSON.stringify(baseline?.[key]) !== JSON.stringify(value)) edits[key] = value
  }
  compare('available_lenses', lensMode.value === 'inherit' ? null : lensMode.value === 'any' ? [] : lenses.value)
  compare('camera_movement_allowed', movementMode.value === 'inherit' ? null : movementMode.value === 'any' ? [] : movements.value)
  for (const [key] of [...angles, ...notes]) compare(key, draft[key])
  return edits
})
const dirty = computed(() => !!original.value && (invalid.value || Object.keys(changed.value).length > 0))
const hasUnsavedEdits = computed(() => dirty.value && !recovery.matchesSaved.value)
watch([hasUnsavedEdits, saving], ([edited, pending]) => emit('edit-state', props.sceneId, edited, pending))

function inherited(key: keyof ConstraintValues): string {
  const value = props.defaults?.[key]
  if (value === undefined || value === null) return 'Not set'
  if (typeof value === 'boolean') return value ? 'Allowed' : 'Not allowed'
  if (Array.isArray(value)) return value.join(', ') || 'Unrestricted'
  return value || 'None'
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await getSceneConstraints(props.projectId, props.sceneId, lifetime.signal)
    if (!lifetime.signal.aborted) {
      populate(result)
      recovery.load()
    }
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t load scene overrides.'
    }
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value || stale.value || invalid.value || !dirty.value) return
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const result = await saveSceneConstraints(props.projectId, props.sceneId, changed.value, lifetime.signal)
    if (lifetime.signal.aborted) return
    populate(result)
    if (recovery.clear()) recovery.load()
    message.value = 'Scene overrides saved.'
    emit('saved')
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t save scene overrides.'
    }
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <section aria-labelledby="scene-override-heading">
    <h3 id="scene-override-heading">Scene overrides</h3>
    <p v-if="loading" role="status">Loading scene overrides…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="!loading && !original" type="button" @click="load">Retry</button>
    <form v-if="original" @submit.prevent="save">
      <fieldset :disabled="saving">
        <legend>Camera setup</legend>
        <label for="scene-lens-mode">Available lenses</label>
        <select id="scene-lens-mode" v-model="lensMode">
          <option value="inherit">Inherit · {{ inherited('available_lenses') }}</option>
          <option value="any">Any lens</option>
          <option value="limited">Only listed lenses</option>
        </select>
        <template v-if="lensMode === 'limited'">
          <label for="scene-lens-list">Allowed lenses, one per line</label>
          <textarea id="scene-lens-list" v-model="lensText" rows="3" />
        </template>

        <label for="scene-movement-mode">Camera movement</label>
        <select id="scene-movement-mode" v-model="movementMode">
          <option value="inherit">Inherit · {{ inherited('camera_movement_allowed') }}</option>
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

        <template v-for="[key, label] in angles" :key="key">
          <label :for="`scene-${key}`">{{ label }}</label>
          <select :id="`scene-${key}`" v-model="draft[key]">
            <option :value="null">Inherit · {{ inherited(key) }}</option>
            <option :value="true">Allowed</option>
            <option :value="false">Not allowed</option>
          </select>
        </template>

        <details class="notes">
          <summary>Optional guidance</summary>
          <template v-for="[key, label] in notes" :key="key">
            <label :for="`scene-${key}-mode`">{{ label }}</label>
            <select
              :id="`scene-${key}-mode`"
              :value="draft[key] === null ? 'inherit' : 'override'"
              @change="draft[key] = ($event.target as HTMLSelectElement).value === 'inherit' ? null : ''"
            >
              <option value="inherit">Inherit project guidance</option>
              <option value="override">Set scene guidance</option>
            </select>
            <p v-if="draft[key] === null" class="inherited-note">{{ inherited(key) }}</p>
            <textarea v-else v-model="draft[key]" :aria-label="`Scene ${label.toLowerCase()}`" rows="2" />
          </template>
        </details>
      </fieldset>
      <p v-if="invalid">Add at least one item to each restricted list.</p>
      <div class="form-row">
        <RecoveryDraftActions :recovery="recovery" :disabled="saving" />
        <button type="submit" :disabled="saving || stale || invalid || !dirty">Save scene overrides</button>
      </div>
      <p v-if="saving" role="status">Saving scene overrides…</p>
      <p v-else-if="message && !dirty" role="status">{{ message }}</p>
    </form>
  </section>
</template>

<style scoped>
h3 { margin-block: 16px 12px; }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; }
legend, summary { font-weight: 700; }
summary { cursor: pointer; }
label { display: block; margin-block: 12px 4px; }
select, textarea {
  font: inherit;
  box-sizing: border-box;
  max-width: 100%;
  padding: 8px;
  border-radius: 8px;
}
textarea { display: block; width: 100%; margin-block-start: 4px; }
.movement-options, .notes { margin-block-start: 16px; }
.movement-options label { display: inline-flex; align-items: center; gap: 4px; margin-inline-end: 14px; }
.inherited-note { margin-block: 4px 0; overflow-wrap: anywhere; }
</style>
