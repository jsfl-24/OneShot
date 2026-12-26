<script setup lang="ts">
import { ref, watch } from 'vue'
import { listScenes, type Screenplay } from '../../services/screenplays'
import { compareScenes } from './screenplayComparison'

const props = defineProps<{ screenplays: Screenplay[] }>()
const original = ref<number>()
const revision = ref<number>()
const attempt = ref(0)
const result = ref<ReturnType<typeof compareScenes>>()
const loading = ref(false)
const failed = ref(false)

watch([original, revision, attempt], async ([before, after], _, onCleanup) => {
  result.value = undefined
  failed.value = false
  loading.value = false
  if (before === undefined || after === undefined || before === after) return
  if (![before, after].every((id) => props.screenplays.some((script) => script.id === id))) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  try {
    const [oldScenes, newScenes] = await Promise.all([
      listScenes(before, controller.signal), listScenes(after, controller.signal),
    ])
    if (!controller.signal.aborted) result.value = compareScenes(oldScenes, newScenes)
  } catch {
    if (!controller.signal.aborted) failed.value = true
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
})
</script>

<template>
  <details class="screenplay-comparison">
    <summary>Compare screenplay revisions</summary>
    <div class="form-row">
      <label>Original
        <select v-model.number="original">
          <option :value="undefined" disabled>Choose screenplay</option>
          <option v-for="script in props.screenplays" :key="script.id" :value="script.id">
            {{ script.filename }} (#{{ script.id }})
          </option>
        </select>
      </label>
      <label>Revision
        <select v-model.number="revision">
          <option :value="undefined" disabled>Choose screenplay</option>
          <option v-for="script in props.screenplays" :key="script.id" :value="script.id" :disabled="script.id === original">
            {{ script.filename }} (#{{ script.id }})
          </option>
        </select>
      </label>
    </div>
    <p v-if="original !== undefined && original === revision">Choose a different revision.</p>
    <p v-if="loading" role="status">Comparing scenes…</p>
    <p v-if="failed" role="alert">Couldn’t compare scenes. <button type="button" @click="attempt++">Retry</button></p>
    <template v-if="result">
      <p role="status">{{ result.added.length }} added · {{ result.removed.length }} removed · {{ result.changed.length }} changed</p>
      <ul v-if="result.added.length || result.removed.length || result.changed.length">
        <li v-for="scene in result.added" :key="`added:${scene.id}`">Added · Scene {{ scene.scene_number }} · {{ scene.heading }}</li>
        <li v-for="scene in result.removed" :key="`removed:${scene.id}`">Removed · Scene {{ scene.scene_number }} · {{ scene.heading }}</li>
        <li v-for="{ before, after } in result.changed" :key="`changed:${after.id}`">
          <details>
            <summary>Changed · Scene {{ after.scene_number }} · {{ after.heading }}</summary>
            <p><strong>Original · Scene {{ before.scene_number }}</strong></p>
            <p class="revision-text">{{ before.raw_text }}</p>
            <p><strong>Revision · Scene {{ after.scene_number }}</strong></p>
            <p class="revision-text">{{ after.raw_text }}</p>
          </details>
        </li>
      </ul>
      <p>Renamed headings and ambiguous repeated headings may appear as additions and removals.</p>
    </template>
  </details>
</template>

<style scoped>
.screenplay-comparison { margin-block-start: 16px; }
summary { cursor: pointer; }
select { font: inherit; max-width: 100%; }
.revision-text { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
