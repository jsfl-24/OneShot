<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import {
  bibleCategories, getApprovedContext, type ApprovedSceneContext, type ContextFact,
  type ExcludedContextFact,
} from '../../services/bible'
import type { Scene } from '../../services/screenplays'

const props = defineProps<{ projectId: number; sceneId: number; scenes: Scene[]; revision: number }>()
const emit = defineEmits<{ openBible: [entryId: number] }>()
const expanded = shallowRef(false)
const compareSceneId = shallowRef<number | null>(null)
const refresh = shallowRef(0)
const result = shallowRef<Awaited<ReturnType<typeof getApprovedContext>>>()
const loading = shallowRef(false)
const error = shallowRef('')
const options = computed(() => props.scenes.filter((scene) => scene.id !== props.sceneId))
const selectedComparison = computed(() => options.value.find((scene) => scene.id === compareSceneId.value)?.id ?? null)

const exclusionReasons: Record<ExcludedContextFact['reason'], string> = {
  entry_draft: 'Approve this project entry in the Film Bible.',
  link_draft: 'Confirm this use in Breakdown.',
  needs_review: 'Review the current entry and scene evidence, then confirm the use again.',
  location_conflict: 'Review this use against the resolved scene location.',
  scene_override: 'The confirmed use in this scene takes precedence over project guidance.',
  context_limit: 'The included facts reached the preview limit.',
}

function describeUse(fact: ContextFact | undefined) {
  if (!fact) return 'No approved fact in preview'
  if (fact.link_id === null) return fact.description || 'Project guidance'
  const quantity = fact.quantity === null ? 'Quantity unknown' : `Quantity ${fact.quantity}`
  return fact.notes ? `${quantity} · ${fact.notes}` : quantity
}

function describeComparison(fact: ContextFact | undefined) {
  const use = describeUse(fact)
  return fact?.evidence ? `${use}\n“${fact.evidence}”` : use
}

function describeLocation({ name, setting, time_of_day }: ApprovedSceneContext['location']) {
  return [
    name || 'Location unknown',
    setting === 'INT' ? 'Interior' : setting === 'EXT' ? 'Exterior' : 'Setting unknown',
    time_of_day || 'Time of day unknown',
  ].join(' · ')
}

const differences = computed(() => {
  const scene = result.value?.scene
  const comparison = result.value?.comparison
  if (!scene || !comparison) return []
  const current = new Map(scene.facts.map((fact) => [fact.entry_id, fact]))
  const other = new Map(comparison.facts.map((fact) => [fact.entry_id, fact]))
  const rows: { key: number | string; name: string; current: string; comparison: string }[] = []
  const here = describeLocation(scene.location)
  const there = describeLocation(comparison.location)
  if (here !== there) rows.push({ key: 'location', name: 'Resolved location', current: here, comparison: there })
  for (const id of new Set([...current.keys(), ...other.keys()])) {
    const fact = current.get(id)
    const compared = other.get(id)
    const currentUse = describeComparison(fact)
    const comparedUse = describeComparison(compared)
    if (currentUse !== comparedUse) {
      rows.push({
        key: id, name: fact?.name ?? compared?.name ?? '', current: currentUse, comparison: comparedUse,
      })
    }
  }
  return rows
})

watch([expanded, selectedComparison, refresh, () => props.revision], async ([open, comparison], _, onCleanup) => {
  if (!open) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  result.value = undefined
  loading.value = true
  error.value = ''
  try {
    const preview = await getApprovedContext(props.projectId, props.sceneId, comparison, request.signal)
    if (!request.signal.aborted) result.value = preview
  } catch {
    if (!request.signal.aborted) error.value = 'Couldn’t load approved context for this scene.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
})
</script>

<template>
  <details class="breakdown-context" @toggle="expanded = ($event.currentTarget as HTMLDetailsElement).open">
    <summary>What this scene will use</summary>
    <div class="context-body">
      <div class="context-toolbar">
        <label v-if="options.length" class="comparison-choice">
          Compare with scene
          <select v-model="compareSceneId">
            <option :value="null">Choose a scene</option>
            <option v-for="scene in options" :key="scene.id" :value="scene.id">
              {{ scene.scene_number }} · {{ scene.heading }}
            </option>
          </select>
        </label>
        <button type="button" class="quiet" :disabled="loading" @click="refresh++">
          {{ error ? 'Retry preview' : 'Refresh preview' }}
        </button>
      </div>
      <p v-if="loading" role="status">Loading approved context…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="result">
        <p class="context-location">{{ describeLocation(result.scene.location) }}</p>
        <p v-if="result.scene.truncated" role="status">This preview reached its limit.</p>
        <h4>Included facts</h4>
        <p v-if="!result.scene.facts.length">This scene has no approved Film Bible facts to include.</p>
        <ul v-else class="context-list">
          <li v-for="fact in result.scene.facts" :key="fact.entry_id">
            <div class="fact-heading">
              <strong>{{ fact.name }}</strong>
              <small>{{ bibleCategories[fact.category] }} · {{ fact.link_id === null ? 'Project guidance' : 'Scene use' }}</small>
            </div>
            <p v-if="fact.description" class="fact-copy">{{ fact.description }}</p>
            <p v-if="fact.link_id !== null" class="fact-copy">{{ describeUse(fact) }}</p>
            <blockquote v-if="fact.evidence">{{ fact.evidence }}</blockquote>
            <button type="button" class="quiet source-button" :aria-label="`Open ${fact.name} in Film Bible`"
              @click="emit('openBible', fact.entry_id)">Open in Film Bible</button>
          </li>
        </ul>
        <template v-if="result.scene.excluded.length">
          <h4>Excluded facts</h4>
          <ul class="context-list">
            <li v-for="fact in result.scene.excluded" :key="`${fact.entry_id}:${fact.link_id}:${fact.reason}`">
              <strong>{{ fact.name }}</strong>
              <p>{{ exclusionReasons[fact.reason] }}</p>
              <button type="button" class="quiet source-button" :aria-label="`Review ${fact.name} in Film Bible`"
                @click="emit('openBible', fact.entry_id)">Open in Film Bible</button>
            </li>
          </ul>
        </template>
        <template v-if="result.comparison">
          <h4>Scene differences</h4>
          <p v-if="result.scene.truncated || result.comparison.truncated">The comparison uses the facts available within each preview limit.</p>
          <p v-if="!differences.length">The included facts match across these previews.</p>
          <table v-else class="scene-differences">
            <thead>
              <tr>
                <th scope="col">Fact</th>
                <th scope="col">Scene {{ result.scene.scene_number }}</th>
                <th scope="col">Scene {{ result.comparison.scene_number }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="difference in differences" :key="difference.key">
                <th scope="row">{{ difference.name }}</th>
                <td>{{ difference.current }}</td>
                <td>{{ difference.comparison }}</td>
              </tr>
            </tbody>
          </table>
        </template>
      </template>
    </div>
  </details>
</template>

<style scoped>
.breakdown-context {
  margin-block: var(--space-4);
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  background: var(--shell-surface);
}
.breakdown-context summary { cursor: pointer; padding: var(--space-3); font-weight: 600; }
.context-body { padding: 0 var(--space-3) var(--space-3); }
.context-toolbar, .fact-heading { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
.context-toolbar { align-items: end; }
.comparison-choice { display: grid; gap: 4px; min-width: 0; flex: 1 1 220px; }
.comparison-choice select {
  width: 100%; min-width: 0; font: inherit; border: 1px solid var(--shell-line);
  padding: 6px 8px; border-radius: 8px; background: var(--bg); color: var(--text);
}
.context-list { list-style: none; padding: 0; margin: 0; }
.context-list li { border-block-start: 1px solid var(--shell-line); padding-block: var(--space-2); overflow-wrap: anywhere; }
.context-list p, .context-list blockquote { margin: 4px 0; }
.fact-copy, blockquote, .scene-differences td { white-space: pre-wrap; }
.context-list blockquote { border-inline-start: 2px solid var(--shell-line); padding-inline-start: var(--space-2); }
.source-button { padding: 4px 7px; margin-block-start: 4px; }
.scene-differences { width: 100%; border-collapse: collapse; table-layout: fixed; }
.scene-differences :is(th, td) {
  padding: var(--space-2) 4px; text-align: start; vertical-align: top;
  border-block-start: 1px solid var(--shell-line); overflow-wrap: anywhere;
}
</style>
