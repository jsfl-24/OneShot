<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { carryRevisionScenes, listScenes } from '../../services/screenplays'
import BreakdownCarry from './BreakdownCarry.vue'
import { compareScenes } from './screenplayComparison'

const props = defineProps<{ projectId: number; screenplays: { id: number; label: string }[] }>()
const emit = defineEmits<{ copied: [] }>()
const original = ref<number>()
const revision = ref<number>()
const attempt = ref(0)
const result = ref<ReturnType<typeof compareScenes>>()
const loading = ref(false)
const failed = ref(false)
const selected = ref<number[]>([])
const copied = ref(new Set<number>())
const copying = ref(false)
const copyingBreakdown = ref(false)
const copyError = ref('')
const copyStatus = ref('')
const candidates = computed(() => result.value
  ? [
      ...result.value.changed.map((pair) => ({ ...pair, changed: true })),
      ...result.value.unchanged.map((pair) => ({ ...pair, changed: false })),
    ].sort((a, b) => a.after.scene_number - b.after.scene_number)
  : [])

async function carrySelected() {
  if (copying.value || original.value === undefined || revision.value === undefined) return
  const pairs = candidates.value.filter(({ after }) => selected.value.includes(after.id) && !copied.value.has(after.id))
  if (!pairs.length) return
  copying.value = true
  copyError.value = ''
  copyStatus.value = ''
  try {
    const response = await carryRevisionScenes(original.value, revision.value, pairs)
    for (const { after } of pairs) copied.value.add(after.id)
    selected.value = []
    copyStatus.value = `Carried work forward for ${response.copied} selected scene(s).`
    emit('copied')
  } catch (error) {
    copyError.value = error instanceof Error ? error.message : 'Couldn’t carry scenes forward.'
  } finally {
    copying.value = false
  }
}

watch([original, revision, attempt], async ([before, after], _, onCleanup) => {
  result.value = undefined
  selected.value = []
  copyError.value = ''
  copyStatus.value = ''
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
        <select v-model.number="original" :disabled="copying || copyingBreakdown">
          <option :value="undefined" disabled>Choose screenplay</option>
          <option v-for="script in props.screenplays" :key="script.id" :value="script.id">
            {{ script.label }}
          </option>
        </select>
      </label>
      <label>Revision
        <select v-model.number="revision" :disabled="copying || copyingBreakdown">
          <option :value="undefined" disabled>Choose screenplay</option>
          <option v-for="script in props.screenplays" :key="script.id" :value="script.id" :disabled="script.id === original">
            {{ script.label }}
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
      <form v-if="candidates.length" @submit.prevent="carrySelected">
        <fieldset :disabled="copying || copyingBreakdown">
          <legend>Carry shot plans and overrides forward</legend>
          <p>Copies go to empty revision scenes. Copied shots are drafts. Analyze the revision to review them in Shot Planning.</p>
          <label v-for="{ before, after, changed } in candidates" :key="after.id" class="carry-scene">
            <input v-model="selected" type="checkbox" :value="after.id" :disabled="copied.has(after.id)" />
            Scene {{ before.scene_number }} → {{ after.scene_number }} · {{ after.heading }}
            ({{ copied.has(after.id) ? 'copied' : changed ? 'changed' : 'unchanged' }})
          </label>
          <button type="submit" :disabled="!selected.length">{{ copying ? 'Copying…' : 'Carry selected scenes forward' }}</button>
        </fieldset>
      </form>
      <p v-if="copyError" role="alert">{{ copyError }}</p>
      <p v-if="copyStatus" role="status">{{ copyStatus }}</p>
      <BreakdownCarry
        v-if="candidates.length && original !== undefined && revision !== undefined"
        :key="`${original}:${revision}`"
        :project-id="projectId"
        :original-id="original"
        :revision-id="revision"
        :pairs="candidates"
        :disabled="copying"
        @busy="copyingBreakdown = $event"
      />
    </template>
  </details>
</template>

<style scoped>
.screenplay-comparison { margin-top: var(--space-4); }
summary { cursor: pointer; font-weight: 600; }
.form-row label { flex: 1 1 14rem; min-width: 0; }
select { display: block; width: 100%; margin-top: 4px; font: inherit; padding: 8px; border-radius: 8px; }
fieldset { min-width: 0; border: 1px solid var(--shell-line); }
.revision-text { white-space: pre-wrap; overflow-wrap: anywhere; }
.carry-scene { display: block; margin-block: 6px; }
</style>
