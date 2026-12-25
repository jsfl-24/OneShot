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
      <label :for="`scene-location-${scene.id}`">Main location</label>
      <input :id="`scene-location-${scene.id}`" v-model="location" :disabled="disabled || saving" required />
      <label :for="`scene-setting-${scene.id}`">Setting</label>
      <select :id="`scene-setting-${scene.id}`" v-model="setting" :disabled="disabled || saving">
        <option :value="null">Choose a setting</option>
        <option value="INT">Interior</option>
        <option value="EXT">Exterior</option>
      </select>
      <div class="form-row">
        <RecoveryDraftActions :recovery="recovery" :disabled="disabled || saving" />
        <button type="submit" :disabled="disabled || saving || stale || !location.trim() || !setting">Save location</button>
        <button type="button" class="secondary" :disabled="disabled || saving || stale" @click="save(true)">Use scene heading</button>
      </div>
      <p v-if="saving" role="status">Saving scene location…</p>
      <p v-if="error" role="alert">{{ error }}</p>
    </form>
  </details>
  <p v-if="message" role="status">{{ message }}</p>
</template>

<style scoped>
.scene-location { margin-block-end: 16px; }
summary { cursor: pointer; color: var(--accent); }
form { margin-block-start: 8px; }
label { display: block; margin-block: 8px 4px; }
input, select { max-width: 100%; }
select { font: inherit; padding: 8px; border-radius: 8px; }
.secondary { color: var(--accent); background: transparent; border-color: currentColor; }
</style>
