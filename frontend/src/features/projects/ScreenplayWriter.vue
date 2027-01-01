<script setup lang="ts">
import { computed, nextTick, onMounted, onScopeDispose, ref, useId } from 'vue'
import { uploadScreenplay, type Screenplay } from '../../services/screenplays'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ projectId: number; screenplayId?: number; filename?: string; source?: string; characters?: string[] }>()
const emit = defineEmits<{ saved: [screenplay: Screenplay] }>()
const types = {
  heading: 'Scene heading', action: 'Action', character: 'Character', dialogue: 'Dialogue',
  parenthetical: 'Parenthetical', transition: 'Transition',
} as const
type Kind = keyof typeof types
type Line = { id: number; kind: Kind; text: string }
const kinds = Object.keys(types) as Kind[]
const nextKind: Record<Kind, Kind> = {
  heading: 'action', action: 'action', character: 'dialogue', dialogue: 'action',
  parenthetical: 'dialogue', transition: 'heading',
}
const headingPattern = /^(?:INT\.?\/EXT\.?|INT\.?-EXT\.?|I\.?\/E\.?|INT\.?|EXT\.?)\s+\S+/i
let nextId = 0
const line = (kind: Kind, text = ''): Line => ({ id: ++nextId, kind, text })

function recognizeHeading(item: Line, text = item.text) {
  if (item.kind === 'action' && headingPattern.test(text.trim())) item.kind = 'heading'
}

function sourceLines(source: string) {
  let previous: Kind = 'action'
  return source.split(/\r?\n/).map((raw) => {
    const text = raw.trim()
    const kind: Kind = headingPattern.test(text) ? 'heading'
      : /^(?:.+ TO:|FADE (?:IN|OUT)[:.]?)$/i.test(text) ? 'transition'
      : /^\(.+\)$/.test(text) ? 'parenthetical'
      : /^ {22,}\S/.test(raw) ? 'character'
      : text && (previous === 'character' || previous === 'dialogue' || previous === 'parenthetical') ? 'dialogue'
      : /^[\p{Lu}\d .'’()-]{2,35}$/u.test(text) && /\p{Lu}/u.test(text) ? 'character'
      : 'action'
    previous = kind
    return line(kind, text)
  })
}

const lines = ref(props.source ? sourceLines(props.source) : [line('heading')])
const title = ref(props.filename ? props.filename.replace(/\.[^.]+$/, '') + ' revision' : '')
const saving = ref(false)
const error = ref('')
const activeId = ref(lines.value[0].id)
const form = ref<HTMLElement>()
const abort = new AbortController()
onScopeDispose(() => abort.abort())
const recovery = useRecoveryDraft(
  () => `screenplay-writing:${props.projectId}:${props.screenplayId ?? 'new'}`,
  () => props.source,
  () => ({ title: title.value, lines: lines.value }),
  (draft) => {
    title.value = draft.title
    draft.lines.forEach((item) => recognizeHeading(item))
    lines.value = draft.lines
    nextId = Math.max(nextId, ...lines.value.map(({ id }) => id))
    activeId.value = lines.value[0].id
  },
  () => saving.value,
)
onMounted(recovery.load)
const activeLine = computed(() => lines.value.find((item) => item.id === activeId.value) ?? lines.value[0])
const suggestionId = useId()
const focusedId = ref<number>()
const highlighted = ref(-1)
const dismissed = ref(false)
const composing = ref(false)
const normalizeName = (name: string) => name.trim().normalize('NFC').toLowerCase()
const suggestions = computed(() => {
  const { id, kind, text } = activeLine.value
  const query = normalizeName(text)
  if (focusedId.value !== id || kind !== 'character' || !query || dismissed.value || composing.value) return []
  const names = lines.value.filter((item) => item.kind === 'character' && item.id !== id).map((item) => item.text)
  const matches = new Map<string, string>()
  for (const name of [...names, ...(props.characters ?? [])]) {
    const key = normalizeName(name)
    if (key.startsWith(query) && name.trim() !== text.trim() && !matches.has(key)) matches.set(key, name.trim())
    if (matches.size === 6) break
  }
  return [...matches.values()]
})
const pageLines = 55
const elementWidth: Record<Kind, number> = {
  heading: 60, action: 60, character: 36, dialogue: 36, parenthetical: 30, transition: 24,
}
const runtime = (count: number) => `~${Math.max(0.1, count / pageLines).toFixed(1)} min`
const cards = computed(() => {
  const source = lines.value
  const starts = source.flatMap((item, index) =>
    item.kind === 'heading' && headingPattern.test(item.text.trim()) ? [index] : [])
  return starts.map((start, index) => {
    const end = starts[index + 1] ?? source.length
    const scene = source.slice(start, end)
    const action = scene.slice(1).find(({ kind, text }) => kind === 'action' && text.trim())
    // shortcut: estimate wrapping by character count, use real pagination if the writer adds printed pages.
    const formattedLines = scene.reduce((count, { kind, text }) => count + text.split(/\r?\n/)
      .reduce((rows, row) => rows + Math.ceil(row.trim().length / elementWidth[kind]), 0), 2)
    return { heading: source[start], start, end, preview: action?.text.trim(), formattedLines }
  })
})
const totalRuntime = computed(() => runtime(cards.value.reduce((sum, card) => sum + card.formattedLines, 0)))
const hasScene = computed(() => cards.value.length > 0)
const indent: Partial<Record<Kind, number>> = { character: 24, dialogue: 12, parenthetical: 16, transition: 36 }
let releaseTab = false

function focusLine(id: number) {
  activeId.value = focusedId.value = id
  releaseTab = false
  resetSuggestions()
}

function resetSuggestions() {
  highlighted.value = -1
  dismissed.value = false
}

function editLine(event: Event, item: Line) {
  if (!composing.value) recognizeHeading(item, (event.target as HTMLTextAreaElement).value)
  resetSuggestions()
}

async function chooseName(item: Line, name: string) {
  item.text = name
  highlighted.value = -1
  dismissed.value = true
  await nextTick()
  form.value?.querySelector<HTMLTextAreaElement>(`[data-line="${item.id}"]`)?.setSelectionRange(name.length, name.length)
}

async function focus(item: Line) {
  activeId.value = item.id
  await nextTick()
  form.value?.querySelector<HTMLTextAreaElement>(`[data-line="${item.id}"]`)?.focus()
}

function moveScene(index: number, direction: -1 | 1) {
  const left = cards.value[Math.min(index, index + direction)]
  const right = cards.value[Math.max(index, index + direction)]
  if (!left || !right || saving.value) return
  const source = lines.value
  lines.value = [
    ...source.slice(0, left.start), ...source.slice(right.start, right.end),
    ...source.slice(left.start, left.end), ...source.slice(right.end),
  ]
}

function keydown(event: KeyboardEvent, item: Line, index: number) {
  if (composing.value || event.isComposing || event.keyCode === 229 || event.ctrlKey || event.metaKey || event.altKey) return
  const options = suggestions.value
  if (event.key === 'Escape') {
    releaseTab = true
    dismissed.value = true
  } else if (options.length && !event.shiftKey && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
    event.preventDefault()
    const direction = event.key === 'ArrowDown' ? 1 : -1
    const index = highlighted.value < 0 && direction < 0 ? 0 : highlighted.value
    highlighted.value = (index + direction + options.length) % options.length
  } else if (event.key === 'Enter' && !event.shiftKey && options[highlighted.value]) {
    event.preventDefault()
    void chooseName(item, options[highlighted.value])
  } else if (event.key === 'Tab' && !event.shiftKey && !releaseTab) {
    event.preventDefault()
    item.kind = kinds[(kinds.indexOf(item.kind) + 1) % kinds.length]
    resetSuggestions()
  } else if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    const input = event.currentTarget as HTMLTextAreaElement
    const after = item.text.slice(input.selectionEnd)
    item.text = item.text.slice(0, input.selectionStart)
    const following = line(nextKind[item.kind], after)
    recognizeHeading(following)
    lines.value.splice(index + 1, 0, following)
    void focus(following)
  } else if (event.key === 'Backspace' && !item.text && index > 0) {
    event.preventDefault()
    lines.value.splice(index, 1)
    void focus(lines.value[index - 1])
  }
}

async function saveRevision() {
  const name = title.value.trim().replace(/\.txt$/i, '')
  if (!name || !hasScene.value || saving.value || recovery.stale.value) return
  saving.value = true
  error.value = ''
  try {
    const source = lines.value.map(({ kind, text }, index) => {
      const value = text.trim()
      const gap = value && index > 0 && lines.value[index - 1].text.trim()
        && (kind === 'heading' || kind === 'character' || kind === 'transition'
          || (kind === 'action' && lines.value[index - 1].kind !== 'heading')) ? '\n' : ''
      return value ? gap + ' '.repeat(indent[kind] ?? 0) + value : ''
    }).join('\n')
    const saved = await uploadScreenplay(props.projectId, new File([source], `${name}.txt`, { type: 'text/plain' }), abort.signal)
    if (!abort.signal.aborted) {
      recovery.clear()
      emit('saved', saved)
    }
  } catch (cause) {
    if (!abort.signal.aborted) error.value = cause instanceof Error ? cause.message : 'Could not save the screenplay revision.'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="writer" aria-label="Screenplay writer">
    <fieldset :disabled="saving">
      <div class="writer-controls">
        <label>Revision name <input v-model="title" maxlength="160" /></label>
        <label>Element
          <select v-model="activeLine.kind">
            <option v-for="(label, kind) in types" :key="kind" :value="kind">{{ label }}</option>
          </select>
        </label>
        <button type="button" :disabled="!title.trim() || !hasScene || recovery.stale.value" @click="saveRevision">
          {{ saving ? 'Saving revision…' : 'Save as new revision' }}
        </button>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <p class="writer-help">Start a scene with INT. or EXT. Enter adds the next element. Use ↑ or ↓ and Enter to choose a character. Tab changes type. Press Escape, then Tab, to leave the editor.</p>
      <div class="writer-layout">
        <nav aria-label="Scene cards" class="writer-scenes">
          <h3>Scene cards</h3>
          <p v-if="cards.length">Estimated runtime: {{ totalRuntime }}</p>
          <p v-if="!cards.length">Add a scene heading to create a card.</p>
          <ol v-else>
            <li v-for="(card, index) in cards" :key="card.heading.id" class="scene-card">
              <button type="button" class="quiet" @click="focus(card.heading)">{{ index + 1 }}. {{ card.heading.text }}</button>
              <span>{{ runtime(card.formattedLines) }}</span>
              <p v-if="card.preview">{{ card.preview }}</p>
              <div v-if="cards.length > 1" class="scene-card-controls">
                <button type="button" class="quiet" :disabled="index === 0"
                  :aria-label="`Move scene ${index + 1} earlier`" @click="moveScene(index, -1)">↑</button>
                <button type="button" class="quiet" :disabled="index === cards.length - 1"
                  :aria-label="`Move scene ${index + 1} later`" @click="moveScene(index, 1)">↓</button>
              </div>
            </li>
          </ol>
        </nav>
        <div ref="form" class="writer-page">
          <template v-for="(item, index) in lines" :key="item.id">
            <textarea
              v-model="item.text" rows="1"
              :data-line="item.id" :data-kind="item.kind" :aria-label="`${types[item.kind]} ${index + 1}`"
              :aria-autocomplete="item.kind === 'character' ? 'list' : undefined"
              :aria-controls="focusedId === item.id && suggestions.length ? suggestionId : undefined"
              :aria-activedescendant="focusedId === item.id && suggestions[highlighted] ? `${suggestionId}-${highlighted}` : undefined"
              :placeholder="types[item.kind]" @focus="focusLine(item.id)" @blur="focusedId = undefined; composing = false"
              @input="editLine($event, item)" @compositionstart="composing = true" @compositionend="composing = false; editLine($event, item)"
              @keydown="keydown($event, item, index)"
            />
            <ul v-if="focusedId === item.id && suggestions.length" :id="suggestionId" class="cue-suggestions"
              role="listbox" aria-label="Character suggestions">
              <li v-for="(name, option) in suggestions" :id="`${suggestionId}-${option}`" :key="name" role="option"
                :aria-selected="highlighted === option" @mousedown.prevent @click="chooseName(item, name)">{{ name }}</li>
            </ul>
          </template>
        </div>
      </div>
    </fieldset>
    <RecoveryDraftActions :recovery="recovery" :disabled="saving" />
  </section>
</template>

<style scoped>
.writer fieldset { margin: 0; padding: 0; border: none; min-width: 0; }
.writer-controls { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-3); }
.writer-controls label { display: grid; gap: var(--space-1); }
.writer-help { font-size: .875rem; }
.writer-layout { display: grid; grid-template-columns: minmax(9rem, 1fr) minmax(0, 4fr); gap: var(--space-3); margin-block: var(--space-3); }
.writer-scenes h3 { margin-block-start: 0; }
.writer-scenes ol { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--space-2); }
.writer-scenes button { text-align: start; overflow-wrap: anywhere; }
.scene-card { border: 1px solid var(--shell-line); background: var(--shell-surface); padding: var(--space-2); border-radius: 8px; }
.scene-card p {
  margin: var(--space-1) 0; font-size: .875rem; overflow-wrap: anywhere;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden;
}
.scene-card-controls { display: flex; gap: var(--space-1); }
.writer-page { background: var(--shell-surface); border: 1px solid var(--shell-line); padding: clamp(.75rem, 3vw, 2rem); min-height: 16rem; }
.writer-page textarea {
  display: block; box-sizing: border-box; width: 100%; field-sizing: content;
  padding: .25rem; resize: vertical; background: transparent; color: inherit;
  border: 1px solid transparent; font: 1rem/1.5 'Courier Prime', monospace;
}
.writer-page textarea:focus-visible { outline: 1px solid var(--accent); }
.writer-page [data-kind='heading'] { font-weight: 700; margin-block-start: .5rem; }
.writer-page [data-kind='character'] { width: 56%; margin-inline-start: 34%; }
.writer-page [data-kind='dialogue'] { width: 66%; margin-inline-start: 17%; }
.writer-page [data-kind='parenthetical'] { width: 58%; margin-inline-start: 23%; }
.writer-page [data-kind='transition'] { text-align: end; }
.cue-suggestions {
  width: 56%; box-sizing: border-box; margin: 0 0 var(--space-1) 34%; padding: 0;
  list-style: none; border: 1px solid var(--shell-line);
}
.cue-suggestions li { padding: var(--space-1) var(--space-2); cursor: pointer; overflow-wrap: anywhere; }
.cue-suggestions li:is(:hover, [aria-selected='true']) { color: var(--accent); }
@media (max-width: 620px) { .writer-layout { grid-template-columns: minmax(0, 1fr); } }
</style>
