<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { cameraMovements } from '../../services/constraints'
import { getOpening, openingShotTypes, reviewOpening, shotCanEstablish, type OpeningDraft, type OpeningState } from '../../services/scene-opening'
import { cameraAngles, listShots, type Shot } from '../../services/shots'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { listRecoveryDrafts, useRecoveryDraft, useRecoveryKey } from './useRecoveryDraft'

const recoveryKey = useRecoveryKey()

const props = defineProps<{ sceneId: number; firstShot?: Shot; disabled?: boolean; revision?: number }>()
const emit = defineEmits<{ busy: [busy: boolean]; refresh: []; approve: [shot: Shot] }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const checking = ref(false)
const saving = ref(false)
const opening = ref<OpeningState>()
const checkedShot = ref<Shot>()
const inserting = ref(false)
const error = ref('')
const message = ref('')

function emptyDraft() {
  return {
    shot_type: 'Wide' as OpeningDraft['shot_type'],
    camera_angle: 'Eye Level',
    camera_movement: 'Static',
    lens: '',
    duration: '' as number | '',
    action: '',
    visual_description: '',
    characters: '',
    dialogue: '',
    continuity_notes: '',
    director_notes: '',
  }
}

const draft = ref(emptyDraft())
const recovery = useRecoveryDraft(
  () => `opening:${props.sceneId}`,
  () => fingerprint(checkedShot.value),
  () => ({ ...draft.value }),
  (value) => { draft.value = value },
)
const busy = computed(() => checking.value || saving.value || props.disabled)
const eligible = computed(() => shotCanEstablish(checkedShot.value))
const validOpening = computed(() => eligible.value && checkedShot.value?.is_establishing === true)
const alreadyApproved = computed(() => props.firstShot?.status === 'approved'
  && props.firstShot.is_establishing === true && shotCanEstablish(props.firstShot))
const complete = computed(() => {
  const value = draft.value
  return value.lens.trim() && value.action.trim() && value.visual_description.trim()
    && Number.isInteger(value.duration) && Number(value.duration) >= 1 && Number(value.duration) <= 120
})
const canInsert = computed(() => !alreadyApproved.value && !opening.value?.approved && !validOpening.value)

function fingerprint(shot?: Shot) {
  return shot ? JSON.stringify(shot, Object.keys(shot).sort()) : ''
}

function resetReview() {
  opening.value = undefined
  checkedShot.value = undefined
  inserting.value = false
}

watch([() => fingerprint(props.firstShot), () => props.revision], () => {
  if (!opening.value) return
  resetReview()
  error.value = alreadyApproved.value ? '' : 'The first shot changed. Review the updated opening before continuing.'
})

async function check() {
  if (busy.value) return
  resetReview()
  checking.value = true
  error.value = ''
  message.value = ''
  emit('busy', true)
  let refresh = false
  try {
    const signal = lifetime.signal
    const result = await getOpening(props.sceneId, signal)
    const [first] = await listShots(props.sceneId, signal)
    if (signal.aborted) return
    if (result.first_shot_id !== (first?.id ?? null)
      || fingerprint(first) !== fingerprint(props.firstShot)) {
      refresh = true
      error.value = 'The first shot changed. Review the updated opening before continuing.'
      return
    }
    opening.value = result
    checkedShot.value = first
    const key = recoveryKey(`opening:${props.sceneId}`)
    if (listRecoveryDrafts(key).some((entry) => entry.key === key)) startDraft()
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t check the opening shot.'
    }
  } finally {
    checking.value = false
    if (!lifetime.signal.aborted) {
      emit('busy', false)
      if (refresh) emit('refresh')
    }
  }
}

function startDraft() {
  draft.value = emptyDraft()
  recovery.load()
  inserting.value = true
  error.value = ''
}

async function apply(newShot: OpeningDraft | null) {
  if (busy.value || !opening.value || (newShot && (!canInsert.value || recovery.stale.value))) return
  saving.value = true
  error.value = ''
  emit('busy', true)
  let refresh = false
  try {
    await reviewOpening(props.sceneId, opening.value, newShot, lifetime.signal)
    if (lifetime.signal.aborted) return
    if (newShot) recovery.clear()
    resetReview()
    refresh = true
    message.value = newShot ? 'Opening draft inserted.' : 'First shot confirmed as establishing.'
  } catch (cause) {
    if (lifetime.signal.aborted) return
    if (cause instanceof TypeError) {
      resetReview()
      refresh = true
      error.value = 'Couldn’t confirm the opening change. Check the saved shots before trying again.'
    } else {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t save the opening shot.'
      if (/\bstale\b/i.test(error.value)) {
        resetReview()
        refresh = true
      }
    }
  } finally {
    saving.value = false
    if (!lifetime.signal.aborted) {
      emit('busy', false)
      if (refresh) emit('refresh')
    }
  }
}

function insert() {
  if (!complete.value) return
  const value = draft.value
  void apply({
    is_establishing: true,
    shot_type: value.shot_type,
    camera_angle: value.camera_angle,
    lens: value.lens.trim(),
    camera_movement: value.camera_movement,
    duration: Number(value.duration),
    characters: value.characters.split(',').map((name) => name.trim()).filter(Boolean),
    action: value.action.trim(),
    visual_description: value.visual_description.trim(),
    dialogue: value.dialogue.trim() || null,
    continuity_notes: value.continuity_notes.trim() || null,
    director_notes: value.director_notes.trim() || null,
  })
}
</script>

<template>
  <div class="opening-review">
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="checking" role="status">Checking the opening shot…</p>
    <p v-if="alreadyApproved">Opening shot approved.</p>
    <template v-else-if="!opening">
      <p>Establish this location in a Wide or Extreme Wide shot before approving later shots.</p>
      <button type="button" :disabled="busy" @click="check">Review establishing shot</button>
    </template>
    <template v-else>
      <p v-if="opening.reason">{{ opening.reason }}</p>
      <p v-else-if="opening.approved">Opening shot approved.</p>
      <p v-if="checkedShot?.visual_description"><strong>Opening view</strong> {{ checkedShot.visual_description }}</p>
      <button v-if="!opening.approved && validOpening && checkedShot && !inserting"
        type="button" :disabled="busy" @click="emit('approve', checkedShot)">
        Approve establishing shot
      </button>
      <template v-if="!opening.approved && !validOpening && !inserting">
        <p v-if="eligible">Check that the first shot establishes the setting and how the spaces relate.</p>
        <div class="opening-actions">
          <button v-if="eligible" type="button" :disabled="busy" @click="apply(null)">Confirm first shot as establishing</button>
          <button type="button" :disabled="busy" @click="startDraft">Add opening draft</button>
        </div>
      </template>
      <form v-if="inserting" @submit.prevent="insert">
        <fieldset :disabled="busy">
          <legend>New opening draft</legend>
          <div class="opening-fields">
            <label>Framing
              <select v-model="draft.shot_type">
                <option v-for="value in openingShotTypes" :key="value">{{ value }}</option>
              </select>
            </label>
            <label>Camera angle
              <select v-model="draft.camera_angle">
                <option v-for="value in cameraAngles" :key="value">{{ value }}</option>
              </select>
            </label>
            <label>Movement
              <select v-model="draft.camera_movement">
                <option v-for="value in cameraMovements" :key="value">{{ value }}</option>
              </select>
            </label>
            <label>Lens <input v-model="draft.lens" required /></label>
            <label>Duration (seconds)
              <input v-model.number="draft.duration" required type="number" min="1" max="120" step="1" />
            </label>
          </div>
          <label>Action <textarea v-model="draft.action" rows="2" required /></label>
          <label>Visual description <textarea v-model="draft.visual_description" rows="3" required /></label>
          <details>
            <summary>Optional shot details</summary>
            <label>Characters (comma separated) <input v-model="draft.characters" /></label>
            <label>Dialogue <textarea v-model="draft.dialogue" rows="2" /></label>
            <label>Continuity notes <textarea v-model="draft.continuity_notes" rows="2" /></label>
            <label>Director notes <textarea v-model="draft.director_notes" rows="2" /></label>
          </details>
          <div class="opening-actions">
            <RecoveryDraftActions :recovery="recovery" :disabled="busy" />
            <button type="submit" :disabled="!complete || !canInsert || recovery.stale.value">Insert opening draft</button>
            <button type="button" @click="inserting = false">Cancel</button>
          </div>
        </fieldset>
      </form>
      <p v-if="saving" role="status">Saving the opening shot…</p>
    </template>
  </div>
</template>

<style scoped>
.opening-review {
  border: 1px solid var(--shell-line);
  background: var(--shell-surface);
  padding: 12px;
  margin-block: 12px;
  border-radius: 8px;
}
.opening-review p:first-child { margin-block-start: 0; }
fieldset { border: 0; min-width: 0; padding: 0; margin: 12px 0 0; }
legend { font-weight: 700; }
label { display: grid; gap: 4px; margin-block: 8px; }
select, input, textarea {
  border: 1px solid var(--shell-line);
  border-radius: 6px;
  background: var(--bg);
  box-sizing: border-box;
  color: var(--text);
  font: inherit;
  padding: 6px;
  width: 100%;
}
.opening-fields { display: grid; gap: 0 8px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr)); }
.opening-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-block-start: 10px; }
summary { cursor: pointer; }
</style>
