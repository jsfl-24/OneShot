<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import { cameraMovements } from '../../services/constraints'
import { cameraAngles, shotTypes, type Shot, type ShotFields } from '../../services/shots'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ sceneId: number; shot?: Shot; busy: boolean; error: string }>()
const emit = defineEmits<{ save: [changes: Partial<ShotFields>, clearDraft: () => void]; dismiss: [] }>()
const heading = ref<HTMLElement>()
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const source = props.shot ?? {
  is_establishing: false,
  shot_type: 'Medium',
  camera_angle: 'Eye Level',
  lens: '',
  camera_movement: 'Static',
  duration: 4,
  characters: [],
  dialogue: null,
  action: '',
  visual_description: '',
  continuity_notes: null,
  director_notes: null,
}
const form = reactive({
  is_establishing: source.is_establishing ?? null,
  shot_type: source.shot_type,
  camera_angle: source.camera_angle,
  lens: source.lens,
  camera_movement: source.camera_movement,
  duration: source.duration,
  characters: (source.characters ?? []).join('\n'),
  dialogue: source.dialogue ?? '',
  action: source.action,
  visual_description: source.visual_description,
  continuity_notes: source.continuity_notes ?? '',
  director_notes: source.director_notes ?? '',
})
const recovery = useRecoveryDraft(
  () => props.shot ? `shot:${props.sceneId}:${props.shot.id}` : `new-shot:${props.sceneId}`,
  () => props.shot ?? source,
  () => ({ ...form }),
  (value) => Object.assign(form, value),
  () => props.busy,
)

const changes = computed(() => {
  const patch: Partial<ShotFields> = {}
  const cameraFields = ['shot_type', 'camera_angle', 'lens', 'camera_movement', 'action', 'visual_description'] as const
  for (const field of cameraFields) {
    if (!props.shot || form[field] !== source[field]) patch[field] = form[field].trim()
  }
  const noteFields = ['dialogue', 'continuity_notes', 'director_notes'] as const
  for (const field of noteFields) {
    if (form[field] !== (source[field] ?? '')) patch[field] = form[field].trim() || null
  }
  if (!props.shot || form.duration !== source.duration) patch.duration = Number(form.duration)
  if (form.is_establishing !== null && (!props.shot || form.is_establishing !== source.is_establishing)) {
    patch.is_establishing = form.is_establishing
  }
  if (form.characters !== (source.characters ?? []).join('\n')) {
    patch.characters = form.characters.split(/\r?\n/).map((name) => name.trim()).filter(Boolean)
  }
  return patch
})

const canSave = computed(() => props.shot
  ? Object.keys(changes.value).length > 0
  : !!(form.lens.trim() && form.action.trim() && form.visual_description.trim()))

function save() {
  if (!props.busy && !recovery.stale.value && canSave.value) {
    emit('save', changes.value, () => { recovery.clear() })
  }
}

async function dismiss(event?: Event) {
  event?.preventDefault()
  if (!props.busy && (!recovery.dirty.value || await requestDraftLeave())) emit('dismiss')
}

onMounted(() => {
  recovery.load()
  heading.value?.focus()
})
</script>

<template>
  <aside class="shot-editor" aria-labelledby="shot-editor-title" @keydown.esc.stop="dismiss">
    <form @submit.prevent="save">
      <h2 ref="heading" id="shot-editor-title" tabindex="-1">{{ shot ? `Edit ${shot.ref}` : 'Add shot' }}</h2>
      <p v-if="shot?.status === 'approved'">Saving changes returns this shot to draft. Review and approve it again after editing.</p>
      <fieldset :disabled="busy">
        <legend>Camera and timing</legend>
        <div class="camera-fields">
          <label>Shot size
            <select v-model="form.shot_type" required>
              <option v-for="type in shotTypes" :key="type">{{ type }}</option>
            </select>
          </label>
          <label>Camera angle
            <select v-model="form.camera_angle" required>
              <option v-for="angle in cameraAngles" :key="angle">{{ angle }}</option>
            </select>
          </label>
          <label>Lens <input v-model="form.lens" required /></label>
          <label>Camera movement
            <select v-model="form.camera_movement" required>
              <option v-for="movement in cameraMovements" :key="movement">{{ movement }}</option>
            </select>
          </label>
          <label>Duration in seconds <input v-model.number="form.duration" type="number" min="1" max="120" required /></label>
          <label>Establishing shot
            <select v-model="form.is_establishing">
              <option v-if="source.is_establishing == null" :value="null">Unclassified</option>
              <option :value="true">Yes</option>
              <option :value="false">No</option>
            </select>
          </label>
        </div>
        <label>Visual description <textarea v-model="form.visual_description" rows="3" required></textarea></label>
        <label>Action <textarea v-model="form.action" rows="2" required></textarea></label>
        <details>
          <summary>Characters, dialogue and notes</summary>
          <label>Characters, one per line <textarea v-model="form.characters" rows="2"></textarea></label>
          <label>Dialogue <textarea v-model="form.dialogue" rows="2"></textarea></label>
          <label>Continuity notes <textarea v-model="form.continuity_notes" rows="2"></textarea></label>
          <label>Director notes <textarea v-model="form.director_notes" rows="2"></textarea></label>
        </details>
      </fieldset>
      <p v-if="error" role="alert">{{ error }}</p>
      <RecoveryDraftActions :recovery="recovery" :disabled="busy" />
      <div class="dialog-actions">
        <button type="button" class="quiet" :disabled="busy" @click="dismiss()">Cancel</button>
        <button type="submit" :disabled="busy || recovery.stale.value || !canSave">{{ busy ? 'Saving…' : shot ? 'Save changes' : 'Create draft' }}</button>
      </div>
    </form>
  </aside>
</template>

<style scoped>
.shot-editor {
  padding: var(--space-4);
  border: 1px solid var(--shell-line);
  border-radius: 12px;
  background: var(--shell-surface);
  font-size: .9rem;
}
h2 { margin: 0 0 var(--space-4); font: 700 1.125rem var(--font-heading); }
.shot-editor :deep(.quiet) { color: var(--text); background: transparent; border-color: var(--shell-line); }
.dialog-actions {
  position: sticky;
  bottom: 0;
  margin: var(--space-3) 0 0;
  padding-block: var(--space-2);
  border-top: 1px solid var(--shell-line);
  background: var(--shell-surface);
}
@media (max-width: 899px) {
  .dialog-actions { bottom: var(--workspace-dock-clearance); }
}
button { padding: 7px 10px; }
fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
legend { margin-block-end: 8px; font-weight: 700; }
.camera-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(8rem, 100%), 1fr)); gap: 0 8px; }
label { display: block; min-width: 0; margin-block: 0 12px; }
select, textarea, input { font: inherit; border: 1px solid var(--shell-line); border-radius: 8px; }
select, textarea, input { display: block; width: 100%; box-sizing: border-box; margin-block-start: 4px; padding: 8px; }
summary { margin-bottom: var(--space-3); }
</style>
