<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { updateSceneLocation, type Scene } from '../../services/screenplays'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ scene: Scene; disabled?: boolean }>()
const emit = defineEmits<{ saved: [scene: Scene] }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const location = ref('')
const setting = ref<'INT' | 'EXT' | null>(null)
const saving = ref(false)
const error = ref('')
const message = ref('')
const locationBaseline = (scene: Scene) => ({
  heading: scene.heading,
  location: scene.main_location || scene.location || '',
  setting: scene.setting ?? null,
})
const recovery = useRecoveryDraft(
  () => `scene:${props.scene.id}:location`,
  () => locationBaseline(props.scene),
  () => ({ location: location.value, setting: setting.value }),
  (draft) => {
    location.value = draft.location
    setting.value = draft.setting
  },
)
const { saved, stale } = recovery

function populate(scene: Scene) {
  location.value = scene.main_location || scene.location || ''
  setting.value = scene.setting ?? null
}

watch(() => JSON.stringify([props.scene.id, locationBaseline(props.scene)]), () => {
  populate(props.scene)
  recovery.load()
}, { immediate: true })

async function save(reset = false) {
  if (saving.value || stale.value || props.disabled || (!reset && (!location.value.trim() || !setting.value))) return
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const result = await updateSceneLocation(props.scene.id, {
      main_location: reset ? null : location.value.trim(),
      setting: reset ? null : setting.value,
    }, lifetime.signal)
    if (lifetime.signal.aborted) return
    populate(result)
    if (recovery.clear()) recovery.load()
    emit('saved', result)
    message.value = reset ? 'Location reset to the scene heading.' : 'Scene location saved.'
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t save the scene location.'
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <details class="scene-location" :open="scene.location_unresolved || saved || undefined">
    <summary>{{ scene.location_unresolved ? 'Resolve scene location' : 'Scene location' }}</summary>
    <form @submit.prevent="save()">
      <p v-if="scene.location_unresolved">Choose the main location and setting before generating or approving shots.</p>
      <div class="form-row">
        <label>Main location
          <input :id="`scene-location-${scene.id}`" v-model="location" :disabled="disabled || saving" required />
        </label>
        <label>Setting
          <select :id="`scene-setting-${scene.id}`" v-model="setting" :disabled="disabled || saving">
            <option :value="null">Choose a setting</option>
            <option value="INT">Interior</option>
            <option value="EXT">Exterior</option>
          </select>
        </label>
      </div>
      <div class="form-row">
        <button type="submit" :disabled="disabled || saving || stale || !location.trim() || !setting">Save location</button>
        <RecoveryDraftActions class="draft-actions" :recovery="recovery" :disabled="disabled || saving" />
        <button type="button" class="secondary" :disabled="disabled || saving || stale" @click="save(true)">Use scene heading</button>
      </div>
      <p v-if="saving" role="status">Saving scene location…</p>
      <p v-if="error" role="alert">{{ error }}</p>
    </form>
  </details>
  <p v-if="message" role="status">{{ message }}</p>
</template>

<style scoped>
.scene-location { margin-block-end: var(--space-4); }
summary { cursor: pointer; color: var(--accent); }
.form-row, .draft-actions { align-items: center; gap: var(--space-2); }
label { flex: 1 1 12rem; min-width: 0; }
label:first-child { flex-grow: 2; }
input, select { display: block; box-sizing: border-box; width: 100%; height: 42px; margin-top: 4px; }
select { font: inherit; padding: 8px; border-radius: 8px; }
.draft-actions { display: flex; flex-wrap: wrap; }
.draft-actions :deep(p) { margin: 0; }
form :deep(button) { padding: 7px 10px; font-size: .9rem; }
.secondary, .draft-actions :deep(button) { color: var(--text); background: transparent; border-color: var(--shell-line); }
</style>
