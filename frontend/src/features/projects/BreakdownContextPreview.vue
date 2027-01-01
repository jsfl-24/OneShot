<script setup lang="ts">
import { computed, onScopeDispose, shallowRef, watch } from 'vue'
import {
  bibleCategories, getChangeReview, type ApprovedSceneContext, type ContextFact,
  type ExcludedContextFact,
} from '../../services/bible'
import { listScenes, type Scene } from '../../services/screenplays'
import { refreshShotPlan } from '../../services/shots'

const props = defineProps<{
  projectId: number; sceneId: number; screenplayId: number | undefined; scenes: Scene[]; revision: number
  scripts: { id: number; label: string }[]
}>()
const emit = defineEmits<{
  openBible: [entryId: number]
  openWorkspace: [tool: 'shots' | 'storyboard', screenplayId: number, sceneId: number, planId?: number]
}>()
const expanded = shallowRef(false)
const compareScreenplayId = shallowRef<number | null>(null)
const compareSceneId = shallowRef<number | null>(null)
const otherScenes = shallowRef<Scene[]>([])
const sceneOptionsLoading = shallowRef(false)
const sceneOptionsError = shallowRef(false)
const refresh = shallowRef(0)
const result = shallowRef<Awaited<ReturnType<typeof getChangeReview>>>()
const loading = shallowRef(false)
const error = shallowRef('')
const refreshLifetime = new AbortController()
onScopeDispose(() => refreshLifetime.abort())
const refreshingScene = shallowRef<number>()
const refreshed = shallowRef<{ sceneId: number; name: string; planId: number }>()
const refreshError = shallowRef<{ sceneId: number; message: string }>()
const generationReload = shallowRef(0)
const generationScenes = computed(() => {
  const preview = result.value
  if (!preview) return []
  return [preview.scene, preview.comparison].flatMap((scene) => {
    const plans = preview.generation_review?.filter((plan) => plan.scene_id === scene?.scene_id) ?? []
    return scene && plans.length ? [{ scene, plans }] : []
  })
})
const generationStatus = { current: 'Up to date', stale: 'Inputs changed', unknown: 'Unknown' }
const options = computed(() => compareScreenplayId.value === null
  ? props.scenes.filter((scene) => scene.id !== props.sceneId) : otherScenes.value)
const selectedComparison = computed(() => options.value.find((scene) => scene.id === compareSceneId.value))
const selectedComparisonId = computed(() => selectedComparison.value?.id ?? null)
const currentSource = computed(() => props.scenes.find((scene) => scene.id === props.sceneId)?.raw_text)

watch([expanded, compareScreenplayId, refresh], async ([open, id], _, onCleanup) => {
  if (!open || id === null) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  sceneOptionsLoading.value = true
  sceneOptionsError.value = false
  try {
    const scenes = await listScenes(id, request.signal)
    if (!request.signal.aborted) otherScenes.value = scenes
  } catch {
    if (!request.signal.aborted) sceneOptionsError.value = true
  } finally {
    if (!request.signal.aborted) sceneOptionsLoading.value = false
  }
})

function resetComparison() {
  compareSceneId.value = null
  otherScenes.value = []
  sceneOptionsLoading.value = false
  sceneOptionsError.value = false
}

function openShotWorkspace(tool: 'shots' | 'storyboard', sceneId: number, ...plan: [planId?: number]) {
  const context = result.value
  const target = sceneId === props.sceneId ? context?.scene : context?.comparison
  if (target?.scene_id === sceneId) emit('openWorkspace', tool, target.screenplay_id, sceneId, ...plan)
}

async function refreshDraftPlan(sceneId: number) {
  if (refreshingScene.value !== undefined) return
  refreshingScene.value = sceneId
  refreshed.value = undefined
  refreshError.value = undefined
  const signal = refreshLifetime.signal
  try {
    const plan = await refreshShotPlan(sceneId, signal)
    if (!signal.aborted) {
      refreshed.value = { sceneId, name: plan.name, planId: plan.id }
      generationReload.value++
    }
  } catch (err) {
    if (!signal.aborted) {
      refreshError.value = { sceneId, message: err instanceof Error ? err.message : 'Couldn’t refresh this scene.' }
    }
  } finally {
    if (!signal.aborted) refreshingScene.value = undefined
  }
}

const exclusionReasons: Record<ExcludedContextFact['reason'], string> = {
  entry_draft: 'Approve this project entry in the Film Bible.',
  link_draft: 'Confirm this use in Breakdown.',
  needs_review: 'Review the current entry and scene evidence, then confirm the use again.',
  location_conflict: 'Review this use against the resolved scene location.',
  scene_override: 'The confirmed use in this scene takes precedence over project guidance.',
  context_limit: 'The included facts reached the preview limit.',
}
const comparisonIssues = computed(() => result.value?.comparison?.excluded.filter((fact) =>
  fact.reason === 'needs_review' || fact.reason === 'location_conflict') ?? [])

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

watch([expanded, selectedComparisonId, refresh, generationReload, () => props.revision], async ([open, comparison], _, onCleanup) => {
  if (!open) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  result.value = undefined
  loading.value = true
  error.value = ''
  try {
    const preview = await getChangeReview(props.projectId, props.sceneId, comparison, request.signal)
    if (!request.signal.aborted) result.value = preview
  } catch {
    if (!request.signal.aborted) error.value = 'Couldn’t load approved context and change review for this scene.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
})
</script>

<template>
  <details class="breakdown-context" @toggle="expanded = ($event.currentTarget as HTMLDetailsElement).open">
    <summary>What this scene will use · Continuity and change review</summary>
    <div class="context-body">
      <div class="context-toolbar">
        <label v-if="scripts.length > 1" class="comparison-choice">
          Compare with screenplay
          <select v-model="compareScreenplayId" @change="resetComparison">
            <option :value="null">Current screenplay</option>
            <template v-for="script in scripts" :key="script.id">
              <option v-if="script.id !== screenplayId" :value="script.id">{{ script.label }}</option>
            </template>
          </select>
        </label>
        <label v-if="options.length" class="comparison-choice">
          Compare with scene
          <select v-model="compareSceneId">
            <option :value="null">Choose a scene</option>
            <option v-for="scene in options" :key="scene.id" :value="scene.id">
              {{ scene.scene_number }} · {{ scene.heading }}
            </option>
          </select>
        </label>
        <button type="button" class="quiet" :disabled="loading || sceneOptionsLoading" @click="refresh++">
          {{ error || sceneOptionsError ? 'Retry preview' : 'Refresh preview' }}
        </button>
      </div>
      <p v-if="sceneOptionsLoading" role="status">Loading comparison scenes…</p>
      <p v-else-if="sceneOptionsError" role="alert">Couldn’t load scenes from this screenplay.</p>
      <p v-else-if="compareScreenplayId !== null && !options.length">This screenplay has no scenes to compare.</p>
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
          <p v-if="result.cross_revision">Comparing scenes across screenplay revisions.</p>
          <details v-if="result.script_changed">
            <summary>Screenplay source differs</summary>
            <h5>Current scene</h5>
            <p class="fact-copy">{{ currentSource || 'No source text for this scene.' }}</p>
            <h5>Comparison scene</h5>
            <p class="fact-copy">{{ selectedComparison?.raw_text || 'No source text for this scene.' }}</p>
          </details>
          <p v-if="result.scene.truncated || result.comparison.truncated">The comparison uses the facts available within each preview limit.</p>
          <p v-if="!differences.length">The included facts match across these previews.</p>
          <table v-else class="scene-differences">
            <thead>
              <tr>
                <th scope="col">Fact</th>
                <th scope="col">Current · Scene {{ result.scene.scene_number }}</th>
                <th scope="col">Comparison · Scene {{ result.comparison.scene_number }}</th>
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
          <template v-if="comparisonIssues.length">
            <h4>Comparison scene confirmations to review</h4>
            <ul class="context-list">
              <li v-for="fact in comparisonIssues" :key="`${fact.entry_id}:${fact.link_id}:${fact.reason}`">
                <strong>{{ fact.name }}</strong>
                <p>{{ exclusionReasons[fact.reason] }}</p>
                <button type="button" class="quiet source-button" :aria-label="`Review ${fact.name} in Film Bible`"
                  @click="emit('openBible', fact.entry_id)">Open in Film Bible</button>
              </li>
            </ul>
          </template>
        </template>
        <template v-if="result.affected_shots.length">
          <h4>Shots to review</h4>
          <ul class="context-list">
            <li v-for="shot in result.affected_shots" :key="shot.id">
              <strong>{{ shot.ref }}</strong> · {{ shot.scene_id === sceneId ? 'Current scene' : 'Comparison scene' }}
              · {{ shot.status === 'approved' ? 'Approved' : 'Draft' }}
              <button type="button" class="quiet source-button"
                @click="openShotWorkspace('shots', shot.scene_id)">Open Shot Planning</button>
              <button v-if="shot.storyboard" type="button" class="quiet source-button"
                @click="openShotWorkspace('storyboard', shot.scene_id)">Open Storyboard</button>
            </li>
          </ul>
        </template>
        <p v-else-if="result.comparison">No saved shots were flagged by this comparison.</p>
        <template v-if="generationScenes.length">
          <h4>Shot generation history</h4>
          <section v-for="{ scene, plans } in generationScenes" :key="scene.scene_id">
            <h5>Scene {{ scene.scene_number }} · {{ scene.heading }}</h5>
            <ul class="context-list">
              <li v-for="plan in plans" :key="plan.plan_id ?? 'main'">
                <strong>{{ plan.plan_name }}</strong> · {{ generationStatus[plan.status] }}
                <p v-for="reason in plan.reasons" :key="reason">{{ reason }}</p>
              </li>
            </ul>
            <button v-if="plans.some((plan) => plan.status === 'stale')" type="button" class="quiet source-button"
              :disabled="refreshingScene !== undefined" @click="refreshDraftPlan(scene.scene_id)">
              {{ refreshingScene === scene.scene_id ? 'Refreshing draft…' : 'Refresh as new draft plan' }}
            </button>
            <p v-if="refreshError?.sceneId === scene.scene_id" role="alert">{{ refreshError.message }}</p>
            <div v-if="refreshed?.sceneId === scene.scene_id">
              <p role="status">Saved “{{ refreshed.name }}” as a separate draft plan.</p>
              <button type="button" class="quiet source-button"
                @click="openShotWorkspace('shots', scene.scene_id, refreshed.planId)">Open refreshed plan</button>
            </div>
          </section>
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
