<script setup lang="ts">
import { computed, inject, nextTick, onScopeDispose, shallowRef } from 'vue'
import { draftAutosaveKey, requestDraftLeaveKey } from '../../app/draftAutosave'
import {
  bibleCategories, confirmSceneElement, listBibleEntries, listSceneElements, suggestSceneElements,
  unlinkSceneElement, type BibleEntry, type BreakdownSuggestion, type SceneElement, type SceneSuggestions,
} from '../../services/bible'
import type { Scene } from '../../services/screenplays'
import BibleEditor from './BibleEditor.vue'

const props = defineProps<{ projectId: number; scene: Scene }>()
const emit = defineEmits<{ openBible: [entryId: number]; changed: [] }>()
const leave = inject(requestDraftLeaveKey, async () => true)
const lifetime = new AbortController()
const entries = shallowRef<BibleEntry[]>([])
const links = shallowRef<SceneElement[]>([])
const loading = shallowRef(true)
const loadError = shallowRef('')
const actionError = shallowRef('')
const busy = shallowRef(false)
const query = shallowRef('')
const editor = shallowRef<'add' | 'attach' | 'edit'>()
const selected = shallowRef<SceneElement>()
const removing = shallowRef<number>()
const suggestionRequest = shallowRef<AbortController>()
const suggestions = shallowRef<SceneSuggestions>()
const suggestionError = shallowRef('')
const reviewedSuggestion = shallowRef<{ candidate: BreakdownSuggestion; snapshot: string }>()
const suggestion = computed(() => reviewedSuggestion.value && {
  ...reviewedSuggestion.value.candidate, source_snapshot: reviewedSuggestion.value.snapshot,
})
const suggestButton = shallowRef<HTMLButtonElement>()
const suggestionsHeading = shallowRef<HTMLHeadingElement>()
const heading = shallowRef<HTMLHeadingElement>()
const unregister = inject(draftAutosaveKey, undefined)?.register({
  dirty: () => false, save: () => true, discard: () => {}, busy: () => busy.value,
})
onScopeDispose(() => {
  lifetime.abort()
  suggestionRequest.value?.abort()
  unregister?.()
})

const byId = computed(() => new Map(entries.value.map((entry) => [entry.id, entry])))
const unlinkedEntries = computed(() => {
  const used = new Set(links.value.map(({ entry_id }) => entry_id))
  return entries.value.filter((entry) => !used.has(entry.id))
})
const choices = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return unlinkedEntries.value.filter((entry) => [entry.name, ...entry.aliases]
    .some((label) => label.toLowerCase().includes(needle)))
})
const aliasMatches = computed(() => {
  if (query.value.trim()) return []
  const mentions = new Set([
    ...(props.scene.characters ?? []), props.scene.location_unresolved ? '' : props.scene.main_location ?? '',
  ].map((mention) => mention.trim().toLowerCase()).filter(Boolean))
  return choices.value.filter((entry) => [entry.name, ...entry.aliases]
    .some((label) => mentions.has(label.toLowerCase())))
})

function normalizeName(name: string) {
  return name.trim().replace(/\s+/g, ' ').toLowerCase()
}

function matchesSuggestion(entry: BibleEntry, candidate: BreakdownSuggestion) {
  const name = normalizeName(candidate.name)
  return [entry.name, ...entry.aliases].some((label) => normalizeName(label) === name)
}

const reviewRows = computed(() => (suggestions.value?.candidates ?? []).map((candidate) => {
  const options = unlinkedEntries.value.filter((entry) => entry.category === candidate.category)
  return { candidate, canLink: options.length > 0, matches: options.filter(
    (entry) => matchesSuggestion(entry, candidate)
  ) }
}))
const editorChoices = computed(() => {
  if (editor.value !== 'attach') return undefined
  const candidate = suggestion.value
  if (!candidate) return choices.value
  return unlinkedEntries.value.filter((entry) => entry.category === candidate.category).sort(
    (left, right) => Number(matchesSuggestion(right, candidate)) - Number(matchesSuggestion(left, candidate))
  )
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    [entries.value, links.value] = await Promise.all([
      listBibleEntries(props.projectId, lifetime.signal),
      listSceneElements(props.projectId, props.scene.id, lifetime.signal),
    ])
  } catch {
    if (!lifetime.signal.aborted) loadError.value = 'Couldn’t load this scene’s Film Bible links.'
  } finally {
    loading.value = false
  }
}

void load()

async function generateSuggestions() {
  if (suggestionRequest.value || editor.value || busy.value) return
  const controller = new AbortController()
  suggestionRequest.value = controller
  suggestionError.value = ''
  suggestions.value = undefined
  try {
    const result = await suggestSceneElements(props.projectId, props.scene.id, controller.signal)
    if (!controller.signal.aborted) suggestions.value = result
  } catch (error) {
    if (!controller.signal.aborted) {
      suggestionError.value = error instanceof Error ? error.message : 'Couldn’t get local suggestions.'
    }
  } finally {
    if (suggestionRequest.value === controller) suggestionRequest.value = undefined
  }
}

async function cancelSuggestions() {
  suggestionRequest.value?.abort()
  suggestionRequest.value = undefined
  await nextTick()
  suggestButton.value?.focus()
}

function dismissSuggestion(candidate: BreakdownSuggestion) {
  const result = suggestions.value
  if (result) suggestions.value = { ...result, candidates: result.candidates.filter((item) => item !== candidate) }
}

async function dismissReview(candidate: BreakdownSuggestion) {
  dismissSuggestion(candidate)
  await nextTick()
  suggestionsHeading.value?.focus()
}

function open(mode: 'add' | 'attach' | 'edit', link?: SceneElement) {
  editor.value = mode
  selected.value = link
  removing.value = undefined
  actionError.value = ''
}

function reviewSuggestion(candidate: BreakdownSuggestion, mode: 'add' | 'attach') {
  if (!suggestions.value || editor.value || busy.value) return
  open(mode)
  reviewedSuggestion.value = { candidate, snapshot: suggestions.value.source_snapshot }
}

function discardStaleSuggestions(message: string) {
  suggestions.value = undefined
  suggestionError.value = message
}

async function closeEditor() {
  editor.value = undefined
  reviewedSuggestion.value = undefined
  await nextTick()
  heading.value?.focus()
}

function saved() {
  if (reviewedSuggestion.value) dismissSuggestion(reviewedSuggestion.value.candidate)
  void closeEditor()
  query.value = ''
  emit('changed')
  void load()
}

async function act(kind: 'unlink' | 'confirm', link: SceneElement) {
  const entry = byId.value.get(link.entry_id)
  if (busy.value || !entry || !await leave()) return
  busy.value = true
  actionError.value = ''
  try {
    if (kind === 'confirm') await confirmSceneElement(props.projectId, link, entry)
    else await unlinkSceneElement(props.projectId, link)
    emit('changed')
  } catch (failure) {
    actionError.value = failure instanceof Error ? failure.message : 'Couldn’t update this scene link.'
  } finally {
    removing.value = undefined
    busy.value = false
    void load()
  }
}
</script>

<template>
  <section class="scene-links" aria-label="Scene elements">
    <h4 ref="heading" tabindex="-1">Scene elements</h4>
    <p v-if="loading" role="status">Loading scene elements…</p>
    <div v-if="loadError">
      <p role="alert">{{ loadError }}</p>
      <button type="button" @click="load">Retry</button>
    </div>
    <p v-if="actionError" role="alert">{{ actionError }}</p>
    <div v-if="suggestionRequest" class="link-actions">
      <span role="status">Finding suggestions for this scene locally…</span>
      <button type="button" class="quiet" @click="cancelSuggestions">Cancel suggestions</button>
    </div>
    <template v-if="!loading && !loadError">
      <p v-if="!links.length">No Film Bible entries linked to this scene.</p>
      <ul v-else class="link-list">
        <li v-for="link in links" :key="link.id">
          <template v-if="byId.has(link.entry_id)">
            <div class="link-heading">
              <strong>{{ byId.get(link.entry_id)?.name }}</strong>
              <span>{{ bibleCategories[byId.get(link.entry_id)!.category] }} · {{ link.needs_review ? 'Needs review' : link.status === 'approved' ? 'Confirmed' : 'Draft' }}</span>
            </div>
            <p v-if="link.quantity !== null">Quantity · {{ link.quantity }}</p>
            <p v-if="link.notes" class="scene-note">{{ link.notes }}</p>
            <blockquote v-if="link.evidence">{{ link.evidence }}</blockquote>
            <p v-if="!link.evidence_valid">This excerpt has changed. Update the evidence against the screenplay source.</p>
            <template v-if="link.needs_review">
              <p v-if="link.approved_entry_version !== byId.get(link.entry_id)?.version">
                The project entry has changed. Review its current details before confirming this scene use.
              </p>
              <p v-else>Review this scene use against the current screenplay source before confirming again.</p>
              <p v-if="byId.get(link.entry_id)?.description" class="scene-note">{{ byId.get(link.entry_id)?.description }}</p>
            </template>
            <div v-if="!editor" class="link-actions">
              <button type="button" class="quiet" :disabled="busy" @click="open('edit', link)">Edit scene use</button>
              <button
                v-if="(link.status === 'draft' || link.needs_review) && byId.get(link.entry_id)?.status === 'approved'"
                type="button" :disabled="busy || !link.evidence_valid" @click="act('confirm', link)"
              >{{ link.needs_review ? 'Confirm again' : 'Confirm scene use' }}</button>
              <button v-if="link.needs_review || byId.get(link.entry_id)?.status !== 'approved'" type="button" class="quiet" :disabled="busy"
                @click="emit('openBible', link.entry_id)">Review entry in Film Bible</button>
              <button type="button" class="quiet" :disabled="busy" @click="removing = link.id">Unlink</button>
            </div>
            <div v-if="removing === link.id" class="link-actions">
              <span>Unlink this use from the scene?</span>
              <button type="button" class="quiet" :disabled="busy" @click="removing = undefined">Cancel</button>
              <button type="button" :disabled="busy" @click="act('unlink', link)">Confirm unlink</button>
            </div>
          </template>
        </li>
      </ul>
      <BibleEditor
        v-if="editor" :key="editor + (selected?.id ?? '')" :project-id="projectId" :scene-id="scene.id"
        :link="selected" :choices="editorChoices" :suggestion="suggestion"
        @close="closeEditor" @saved="saved" @stale-suggestion="discardStaleSuggestions"
      />
      <template v-else>
        <div class="link-actions">
          <button type="button" :disabled="busy" @click="open('add')">Add entry to scene</button>
          <button type="button" class="quiet" :disabled="busy || !choices.length" @click="open('attach')">Link existing entry</button>
          <button
            ref="suggestButton" type="button" class="quiet" :disabled="busy || !!suggestionRequest"
            @click="generateSuggestions"
          >{{ suggestions || suggestionError ? 'Rerun suggestions' : 'Suggest elements' }}</button>
        </div>
        <p v-if="suggestionError" role="alert">{{ suggestionError }}</p>
        <section v-if="suggestions" class="suggestion-review" aria-label="Local suggestions">
          <h4 ref="suggestionsHeading" tabindex="-1">Local suggestions</h4>
          <p v-if="!reviewRows.length" role="status">No suggestions to review.</p>
          <ul v-else class="link-list">
            <li v-for="row in reviewRows" :key="`${row.candidate.category}:${row.candidate.name}`">
              <div class="link-heading">
                <strong>{{ row.candidate.name }}</strong>
                <span>{{ bibleCategories[row.candidate.category] }}<template v-if="row.candidate.inferred"> · Inferred</template></span>
              </div>
              <p v-if="row.candidate.quantity !== null">Quantity · {{ row.candidate.quantity }}</p>
              <blockquote v-if="row.candidate.evidence">{{ row.candidate.evidence }}</blockquote>
              <p v-else>Review this suggestion against the screenplay source.</p>
              <p v-if="row.matches.length">Possible matches · {{ row.matches.map((entry) => entry.name).join(', ') }}</p>
              <div class="link-actions">
                <button type="button" class="quiet" :disabled="busy" @click="reviewSuggestion(row.candidate, 'add')">Create draft entry</button>
                <button v-if="row.canLink" type="button" class="quiet" :disabled="busy" @click="reviewSuggestion(row.candidate, 'attach')">Link to existing entry</button>
                <button type="button" class="quiet" @click="dismissReview(row.candidate)">Dismiss</button>
              </div>
            </li>
          </ul>
        </section>
        <label v-if="entries.length" class="link-search">
          Find an entry by name or alias <input v-model="query" type="search" :disabled="busy" />
        </label>
        <p v-if="aliasMatches.length">Matches for source mentions · {{ aliasMatches.map(({ name }) => name).join(', ') }}</p>
        <p v-if="query.trim() && !choices.length">No unlinked entries match.</p>
      </template>
    </template>
  </section>
</template>

<style scoped>
.scene-links { margin-block: var(--space-4); }
.scene-links h4 { margin: 0 0 var(--space-3); }
.link-list { list-style: none; padding: 0; }
.link-list li { border-block-start: 1px solid var(--shell-line); padding-block: var(--space-3); }
.link-heading, .link-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
.link-heading { justify-content: space-between; }
.link-actions { margin-block: var(--space-2); }
.link-search { display: grid; gap: 4px; margin-block: var(--space-2); }
.link-list p, blockquote { margin: var(--space-2) 0; }
blockquote { border-inline-start: 3px solid var(--shell-line); padding-inline-start: var(--space-2); }
.scene-note, blockquote { white-space: pre-wrap; overflow-wrap: anywhere; }
.suggestion-review { margin-block: var(--space-4); padding: var(--space-3); border: 1px solid var(--shell-line); border-radius: 8px; }
</style>
