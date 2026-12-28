<script setup lang="ts">
import { computed, inject, nextTick, onScopeDispose, shallowRef, watch } from 'vue'
import { draftAutosaveKey, requestDraftLeaveKey } from '../../app/draftAutosave'
import {
  approveBibleEntry, bibleCategories, deleteBibleEntry, getBibleEntry, listBibleEntries,
  type BibleCategory, type BibleEntry, type BibleEntryDetail, type SceneElement,
} from '../../services/bible'
import type { Scene } from '../../services/screenplays'
import BibleEditor from './BibleEditor.vue'
import FilmBibleSource from './FilmBibleSource.vue'

const props = defineProps<{
  projectId: number
  initialEntryId?: number
  scripts: { id: number; label: string }[]
  current?: { id: number; scenes: Scene[] }
  navigationDisabled: boolean
}>()
const emit = defineEmits<{ openScene: [screenplayId: number, sceneId: number] }>()
const leave = inject(requestDraftLeaveKey, async () => true)
const lifetime = new AbortController()
const catalogue = shallowRef<BibleEntry[]>([])
const selected = shallowRef(props.initialEntryId)
const detail = shallowRef<BibleEntryDetail>()
const editor = shallowRef<'add' | 'edit'>()
const query = shallowRef('')
const category = shallowRef<BibleCategory | ''>('')
const loading = shallowRef(true)
const detailLoading = shallowRef(false)
const catalogueError = shallowRef('')
const detailError = shallowRef('')
const actionError = shallowRef('')
const busy = shallowRef(false)
const removing = shallowRef(false)
const sourceOpen = shallowRef(false)
const detailRevision = shallowRef(0)
const heading = shallowRef<HTMLHeadingElement>()

const unregister = inject(draftAutosaveKey, undefined)?.register({
  dirty: () => false, save: () => true, discard: () => {}, busy: () => busy.value,
})
onScopeDispose(() => {
  lifetime.abort()
  unregister?.()
})

const visible = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return catalogue.value.filter((entry) => (!category.value || entry.category === category.value)
    && [entry.name, ...entry.aliases].some((label) => label.toLowerCase().includes(needle)))
})
const usageGroups = computed(() => {
  const groups = new Map<number, SceneElement[]>()
  for (const link of detail.value?.usage ?? []) {
    const group = groups.get(link.screenplay_id) ?? []
    group.push(link)
    groups.set(link.screenplay_id, group)
  }
  return Array.from(groups, ([id, links]) => ({
    id, links, label: props.scripts.find((script) => script.id === id)?.label ?? `Screenplay #${id}`,
  }))
})

async function loadCatalogue() {
  loading.value = true
  catalogueError.value = ''
  try {
    catalogue.value = await listBibleEntries(props.projectId, lifetime.signal)
  } catch {
    if (!lifetime.signal.aborted) catalogueError.value = 'Couldn’t load the Film Bible.'
  } finally {
    loading.value = false
  }
}

watch([selected, detailRevision], async ([id], _, onCleanup) => {
  detail.value = undefined
  detailError.value = ''
  detailLoading.value = id !== undefined
  if (id === undefined) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    detail.value = await getBibleEntry(props.projectId, id, controller.signal)
  } catch {
    if (!controller.signal.aborted) detailError.value = 'Couldn’t load this entry.'
  } finally {
    if (!controller.signal.aborted) detailLoading.value = false
  }
}, { immediate: true })

void loadCatalogue()

async function select(id: number) {
  if (busy.value || selected.value === id || !await leave()) return
  editor.value = undefined
  actionError.value = ''
  removing.value = false
  selected.value = id
}

async function closeEditor() {
  editor.value = undefined
  await nextTick()
  heading.value?.focus()
}

function saved(id?: number) {
  void closeEditor()
  selected.value = id
  detailRevision.value++
  void loadCatalogue()
}

async function act(operation: 'approve' | 'delete') {
  const entry = detail.value
  if (!entry || busy.value || !await leave()) return
  busy.value = true
  actionError.value = ''
  try {
    if (operation === 'approve') {
      detail.value = await approveBibleEntry(props.projectId, entry)
    } else {
      await deleteBibleEntry(props.projectId, entry)
      selected.value = undefined
    }
  } catch (failure) {
    actionError.value = failure instanceof Error ? failure.message : 'Couldn’t update the entry.'
    detailRevision.value++
  } finally {
    removing.value = false
    busy.value = false
    void loadCatalogue()
  }
}
</script>

<template>
  <section class="film-bible" aria-labelledby="film-bible-heading">
    <header class="bible-toolbar">
      <h3 id="film-bible-heading" ref="heading" tabindex="-1">Project catalogue</h3>
      <button v-if="!editor" type="button" :disabled="busy" @click="editor = 'add'; removing = false">Add entry</button>
    </header>
    <p v-if="loading" role="status">Loading entries…</p>
    <div v-if="catalogueError">
      <p role="alert">{{ catalogueError }}</p>
      <button type="button" @click="loadCatalogue">Retry</button>
    </div>
    <div class="bible-filters">
      <label>Search entries <input v-model="query" type="search" /></label>
      <label>
        Category
        <select v-model="category">
          <option value="">All categories</option>
          <option v-for="(label, key) in bibleCategories" :key="key" :value="key">{{ label }}</option>
        </select>
      </label>
    </div>
    <p v-if="!visible.length && !loading && !catalogueError">{{ catalogue.length ? 'No matching entries.' : 'No saved entries yet.' }}</p>
    <ul v-else class="entry-list">
      <li v-for="entry in visible" :key="entry.id">
        <button type="button" class="quiet entry-row" :aria-pressed="entry.id === selected" :disabled="busy" @click="select(entry.id)">
          <strong>{{ entry.name }}</strong>
          <span>{{ bibleCategories[entry.category] }} · {{ entry.status === 'approved' ? 'Approved' : 'Draft' }}</span>
        </button>
      </li>
    </ul>
    <BibleEditor
      v-if="editor" :project-id="projectId" :entry="editor === 'edit' ? detail : undefined"
      @close="closeEditor" @saved="saved"
    />
    <template v-else>
      <p v-if="actionError" role="alert">{{ actionError }}</p>
      <p v-if="detailLoading" role="status">Loading entry…</p>
      <div v-if="detailError">
        <p role="alert">{{ detailError }}</p>
        <button type="button" @click="detailRevision++">Retry</button>
      </div>
      <section v-if="detail" class="entry-detail" aria-label="Selected Film Bible entry">
        <h4>{{ detail.name }} <small>#{{ detail.id }}</small></h4>
        <p v-if="detail.aliases.length">Aliases · {{ detail.aliases.join(', ') }}</p>
        <p v-if="detail.description" class="prose">{{ detail.description }}</p>
        <div class="bible-toolbar">
          <button type="button" class="quiet" :disabled="busy" @click="editor = 'edit'; removing = false">Edit entry</button>
          <button v-if="detail.status === 'draft'" type="button" :disabled="busy" @click="act('approve')">Approve entry</button>
          <button v-if="!detail.usage.length" type="button" class="quiet" :disabled="busy" @click="removing = true">Delete entry</button>
        </div>
        <div v-if="removing">
          <p>Delete {{ detail.name }} from this project?</p>
          <button type="button" class="quiet" :disabled="busy" @click="removing = false">Cancel</button>
          <button type="button" :disabled="busy" @click="act('delete')">Confirm delete</button>
        </div>
        <h5>Linked scenes</h5>
        <p v-if="!detail.usage.length">This entry has no scene links.</p>
        <div v-for="group in usageGroups" :key="group.id">
          <h6>{{ group.label }}</h6>
          <ul class="entry-list">
            <li v-for="link in group.links" :key="link.id">
              <button type="button" class="quiet" :disabled="busy || navigationDisabled" @click="emit('openScene', group.id, link.scene_id)">
                Scene {{ link.scene_number }} · {{ link.scene_heading }}
              </button>
              <small v-if="link.needs_review">Needs review</small>
              <p v-if="link.notes" class="prose">{{ link.notes }}</p>
            </li>
          </ul>
        </div>
      </section>
    </template>
    <details v-if="scripts.length" class="source-mentions" @toggle="sourceOpen = ($event.target as HTMLDetailsElement).open">
      <summary>Unreviewed source mentions</summary>
      <FilmBibleSource v-if="sourceOpen" :scripts="scripts" :current="current" :navigation-disabled="navigationDisabled || busy"
        @open-scene="(script, scene) => emit('openScene', script, scene)" />
    </details>
  </section>
</template>

<style scoped>
.film-bible { display: grid; gap: var(--space-3); }
.film-bible > p, h3, h4 { margin: 0; }
.bible-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
header.bible-toolbar { justify-content: space-between; }
.bible-filters { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: var(--space-3); }
.bible-filters :is(input, select) { display: block; box-sizing: border-box; width: 100%; }
.entry-list { list-style: none; padding: 0; margin: 0; }
.entry-row { width: 100%; display: flex; flex-wrap: wrap; justify-content: space-between; gap: var(--space-2); text-align: start; }
.entry-row[aria-pressed="true"] { border-color: var(--accent); color: var(--accent); }
.entry-detail { padding: var(--space-3); border: 1px solid var(--shell-line); border-radius: 8px; }
.entry-detail h5, .entry-detail h6 { font-size: .95rem; margin: var(--space-3) 0 var(--space-2); }
.entry-detail small { margin-inline: var(--space-2); }
.prose { white-space: pre-wrap; overflow-wrap: anywhere; margin: var(--space-2) 0; }
.source-mentions { border-block-start: 1px solid var(--shell-line); padding-block: var(--space-3); }
.source-mentions summary { cursor: pointer; margin-block-end: var(--space-2); }
@media (max-width: 480px) { .bible-filters { grid-template-columns: minmax(0, 1fr); } }
</style>
