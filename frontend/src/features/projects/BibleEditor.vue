<script setup lang="ts">
import { computed, inject, onMounted, reactive, shallowRef } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import {
  attachBibleEntry, bibleCategories, BibleRequestError, createBibleEntry, getBibleEntry, listSceneElements,
  updateBibleEntry, updateSceneElement, type BibleCategory, type BibleEntry, type BreakdownSuggestion, type EntryFields,
  type LinkFields, type SceneElement,
} from '../../services/bible'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{
  projectId: number
  sceneId?: number
  entry?: BibleEntry
  link?: SceneElement
  choices?: BibleEntry[]
  suggestion?: BreakdownSuggestion & { source_snapshot: string }
}>()
const emit = defineEmits<{ close: []; saved: [entryId?: number]; staleSuggestion: [message: string] }>()
const leave = inject(requestDraftLeaveKey, async () => true)
const entry = shallowRef(props.entry)
const link = shallowRef(props.link)
const picking = computed(() => props.choices !== undefined)
const editingEntry = computed(() => !link.value && !picking.value)
const sceneFields = computed(() => props.sceneId !== undefined && !entry.value)
const formElement = shallowRef<HTMLFormElement>()
const form = reactive({
  category: 'character' as BibleCategory, name: '', aliases: '', description: '',
  selected: '', quantity: undefined as number | string | undefined, notes: '', evidence: '',
  retryKey: '',
})
const busy = shallowRef(false)
const error = shallowRef('')
const staleSuggestion = shallowRef(false)
const conflict = shallowRef<BibleEntry | SceneElement>()
const currentVersion = computed(() => entry.value?.version ?? link.value?.version ?? null)
const draftKey = computed(() => {
  if (entry.value) return `bible-entry:${props.projectId}:${entry.value.id}`
  const mode = link.value?.id ?? (picking.value ? 'attach' : 'new')
  const suggestion = props.suggestion
  const origin = suggestion
    ? `:suggestion:${suggestion.category}:${suggestion.name}:${suggestion.source_snapshot}`
    : ''
  return `bible:${props.projectId}:${props.sceneId ?? 'project'}:${mode}${origin}`
})
const recovery = useRecoveryDraft(
  () => draftKey.value, () => currentVersion.value, () => ({ ...form }),
  (draft) => Object.assign(form, draft), () => busy.value,
)
const { stale, recovered } = recovery
const reviewedSaved = computed(() => conflict.value
  ?? (stale.value && recovered.value ? entry.value ?? link.value : undefined))
const title = computed(() => {
  if (entry.value) return 'Edit project entry'
  if (link.value) return 'Edit scene use'
  if (picking.value) return 'Link existing entry'
  return sceneFields.value ? 'Add entry and link to this scene' : 'Add project entry'
})

function resetFields() {
  Object.assign(form, {
    category: entry.value?.category ?? props.suggestion?.category ?? 'character',
    name: entry.value?.name ?? props.suggestion?.name ?? '',
    aliases: entry.value?.aliases.join('\n') ?? '',
    description: entry.value?.description ?? '',
    quantity: link.value?.quantity ?? props.suggestion?.quantity ?? undefined,
    notes: link.value?.notes ?? '',
    evidence: link.value?.evidence ?? props.suggestion?.evidence ?? '',
  })
}

onMounted(() => {
  resetFields()
  if (sceneFields.value && editingEntry.value) form.retryKey = crypto.randomUUID()
  recovery.load()
  formElement.value?.querySelector<HTMLElement>('input, select')?.focus()
})

async function cancel() {
  if (await leave()) emit('close')
}

async function fetchConflict() {
  if (entry.value) return getBibleEntry(props.projectId, entry.value.id)
  if (link.value) {
    const current = await listSceneElements(props.projectId, link.value.scene_id)
    return current.find(({ id }) => id === link.value?.id)
  }
}

function reapply() {
  const saved = reviewedSaved.value
  if (!saved) return
  const edits = { ...form }
  if ('entry_id' in saved) link.value = saved
  else entry.value = saved
  resetFields()
  recovery.load()
  const cleared = recovery.clear()
  Object.assign(form, edits)
  if (!cleared) return
  conflict.value = undefined
  error.value = ''
}

async function save() {
  if (busy.value || stale.value || conflict.value || staleSuggestion.value) return
  busy.value = true
  error.value = ''
  const entryFields: EntryFields = {
    category: form.category, name: form.name.trim(),
    aliases: form.aliases.split('\n').map((alias) => alias.trim()).filter(Boolean),
    description: form.description.trim() || null,
  }
  const evidence = form.evidence.trim() || null
  const previousSource = link.value ?? props.suggestion
  const linkFields: LinkFields = {
    quantity: form.quantity === undefined || form.quantity === '' ? null : Number(form.quantity),
    notes: form.notes.trim() || null,
    evidence,
    source_kind: previousSource && evidence === previousSource.evidence
      ? previousSource.source_kind
      : evidence ? 'screenplay' : 'manual',
  }
  const linkDraft = { ...linkFields, expected_source_snapshot: props.suggestion?.source_snapshot }
  let entryId = entry.value?.id
  try {
    if (entry.value) {
      await updateBibleEntry(props.projectId, entry.value.id, entry.value.version, entryFields)
    } else if (link.value) {
      await updateSceneElement(props.projectId, link.value, linkFields)
    } else if (props.sceneId !== undefined && picking.value) {
      await attachBibleEntry(props.projectId, props.sceneId, Number(form.selected), linkDraft)
    } else {
      const firstLink = props.sceneId === undefined ? undefined : { ...linkDraft, scene_id: props.sceneId }
      const created = await createBibleEntry(props.projectId, {
        ...entryFields, first_link: firstLink, retry_key: firstLink ? form.retryKey : undefined,
      })
      entryId = created.id
    }
    recovery.clear()
    emit('saved', entryId)
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'Couldn’t save this draft.'
    if (failure instanceof BibleRequestError && failure.code === 'stale_breakdown_suggestion') {
      staleSuggestion.value = true
      emit('staleSuggestion', error.value)
    } else if (failure instanceof BibleRequestError && failure.status === 409) {
      conflict.value = await fetchConflict().catch(() => undefined)
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form ref="formElement" class="bible-editor" @submit.prevent="save">
    <h4>{{ title }}</h4>
    <fieldset :disabled="busy">
      <template v-if="editingEntry">
        <label>Name <input v-model="form.name" required maxlength="200" /></label>
        <label>
          Category
          <select v-model="form.category">
            <option v-for="(label, key) in bibleCategories" :key="key" :value="key">{{ label }}</option>
          </select>
        </label>
        <label>Aliases (one per line) <textarea v-model="form.aliases" rows="2" /></label>
        <label>Project description <textarea v-model="form.description" maxlength="4000" rows="2" /></label>
      </template>
      <label v-if="picking">
        Project entry
        <select v-model="form.selected" required>
          <option value="" disabled>Choose an entry</option>
          <option v-for="choice in choices" :key="choice.id" :value="String(choice.id)">
            {{ choice.name }} · {{ bibleCategories[choice.category] }} · #{{ choice.id }}
          </option>
        </select>
      </label>
      <template v-if="sceneFields">
        <label>Quantity <input v-model="form.quantity" type="number" min="1" step="1" /></label>
        <label>Scene notes <textarea v-model="form.notes" maxlength="4000" rows="2" /></label>
        <label>Excerpt from this scene <textarea v-model="form.evidence" maxlength="4000" rows="2" /></label>
      </template>
    </fieldset>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="reviewedSaved" class="conflict" role="status">
      <p>Saved version {{ reviewedSaved.version }}</p>
      <dl v-if="'entry_id' in reviewedSaved">
        <dt>Quantity</dt><dd>{{ reviewedSaved.quantity ?? 'Unknown' }}</dd>
        <dt>Notes</dt><dd>{{ reviewedSaved.notes || 'None' }}</dd>
        <dt>Evidence</dt><dd>{{ reviewedSaved.evidence || 'None' }}</dd>
      </dl>
      <dl v-else>
        <dt>Name and category</dt><dd>{{ reviewedSaved.name }} · {{ bibleCategories[reviewedSaved.category] }}</dd>
        <dt>Aliases</dt><dd>{{ reviewedSaved.aliases.join(', ') || 'None' }}</dd>
        <dt>Description</dt><dd>{{ reviewedSaved.description || 'None' }}</dd>
      </dl>
      <button type="button" class="quiet" @click="reapply">Reapply my edits</button>
    </div>
    <div class="editor-actions">
      <button type="button" class="quiet" :disabled="busy" @click="cancel">Cancel</button>
      <button type="submit" :disabled="busy || stale || !!conflict || staleSuggestion">
        {{ busy ? 'Saving…' : suggestion ? 'Save as draft' : 'Save changes' }}
      </button>
    </div>
    <RecoveryDraftActions :recovery="recovery" :disabled="busy" />
  </form>
</template>

<style scoped>
.bible-editor {
  padding: var(--space-3);
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  background: var(--shell-surface);
}
.bible-editor h4 { margin: 0 0 var(--space-3); }
fieldset { display: grid; gap: var(--space-3); border: 0; padding: 0; min-width: 0; }
label { display: grid; gap: 4px; }
input, textarea, select { width: 100%; box-sizing: border-box; }
textarea { resize: vertical; }
.editor-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); margin: var(--space-3) 0; }
.conflict { padding: var(--space-2); border: 1px solid var(--shell-line); overflow-wrap: anywhere; }
.conflict dt { font-weight: 600; }
.conflict dd { margin: 0 0 var(--space-2); white-space: pre-wrap; }
</style>
