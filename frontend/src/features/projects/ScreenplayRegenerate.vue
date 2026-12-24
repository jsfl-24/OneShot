<script setup lang="ts">
import { nextTick, onUnmounted, ref } from 'vue'
import {
  previewScreenplayReplacement,
  replaceScreenplayShots,
  type ReplacementPreview,
  type ReplacementProgress,
  type ScreenplayReplacementResult,
} from '../../services/shot-replacement'

const props = defineProps<{ screenplayId: number; disabled?: boolean }>()
const emit = defineEmits<{
  busy: [value: boolean]
  regenerated: [result: ScreenplayReplacementResult]
  refresh: []
}>()

const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())
const dialog = ref<HTMLDialogElement>()
const trigger = ref<HTMLButtonElement>()
const offer = ref<{ screenplayId: number; preview: ReplacementPreview }>()
const phase = ref<'idle' | 'previewing' | 'confirming' | 'replacing'>('idle')
const progress = ref<ReplacementProgress>()
const error = ref('')
const completed = ref<number>()

function setPhase(next: typeof phase.value) {
  const wasBusy = phase.value !== 'idle'
  phase.value = next
  if (wasBusy !== (next !== 'idle')) emit('busy', next !== 'idle')
}

async function restoreFocus() {
  await nextTick()
  trigger.value?.focus()
}

async function review() {
  if (props.disabled || phase.value !== 'idle') return
  const screenplayId = props.screenplayId
  error.value = ''
  completed.value = undefined
  setPhase('previewing')
  try {
    const preview = await previewScreenplayReplacement(screenplayId, lifetime.signal)
    if (lifetime.signal.aborted) return
    if (screenplayId !== props.screenplayId) {
      setPhase('idle')
      return
    }
    offer.value = { screenplayId, preview }
    setPhase('confirming')
    await nextTick()
    dialog.value?.showModal()
  } catch (cause) {
    if (lifetime.signal.aborted) return
    offer.value = undefined
    error.value = cause instanceof Error ? cause.message : 'Couldn’t check the draft shots.'
    setPhase('idle')
    await restoreFocus()
  }
}

function cancel() {
  if (phase.value !== 'confirming') return
  offer.value = undefined
  setPhase('idle')
  void restoreFocus()
}

async function regenerate() {
  const reviewed = offer.value
  if (phase.value !== 'confirming' || !reviewed || props.disabled ||
      reviewed.screenplayId !== props.screenplayId) return
  setPhase('replacing')
  dialog.value?.close()
  offer.value = undefined
  progress.value = undefined

  let refresh = false
  try {
    const result = await replaceScreenplayShots(
      reviewed.screenplayId, reviewed.preview.snapshot_id, lifetime.signal,
      (event) => { progress.value = event },
    )
    if (lifetime.signal.aborted || props.screenplayId !== reviewed.screenplayId) return
    completed.value = result.total_scenes
    emit('regenerated', result)
  } catch (cause) {
    if (lifetime.signal.aborted || props.screenplayId !== reviewed.screenplayId) return
    const reason = cause instanceof Error ? cause.message : 'Shot generation failed.'
    error.value = `${reason} Review saved shots before trying again. Earlier scenes may already have new drafts.`
    refresh = true
  } finally {
    if (!lifetime.signal.aborted) {
      setPhase('idle')
      if (refresh) emit('refresh')
      await restoreFocus()
    }
  }
}
</script>

<template>
  <div class="batch-replacement">
    <button
      ref="trigger"
      type="button"
      class="quiet"
      :disabled="disabled || phase !== 'idle'"
      @click="review"
    >
      Regenerate screenplay shots
    </button>
    <p v-if="phase === 'previewing'" role="status">Checking drafts across the screenplay…</p>
    <div v-else-if="phase === 'replacing'" role="status">
      <p>{{ progress?.detail || 'Starting shot regeneration…' }}</p>
      <progress :value="progress?.percent" max="100" aria-label="Shot regeneration progress"></progress>
    </div>
    <p v-else-if="completed !== undefined" role="status">
      Updated shot plans for {{ completed }} {{ completed === 1 ? 'scene' : 'scenes' }}.
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
    <dialog
      ref="dialog"
      class="project-dialog"
      :aria-labelledby="`batch-replacement-title-${screenplayId}`"
      @close="cancel"
    >
      <form @submit.prevent="regenerate">
        <h2 :id="`batch-replacement-title-${screenplayId}`">Regenerate screenplay shots</h2>
        <p>Replace drafts across this screenplay and generate plans for scenes without shots. Approved shots stay in their shot lists.</p>
        <template v-if="offer?.preview.scenes.length">
          <p>Drafts that need your review</p>
          <ul class="batch-drafts">
            <li v-for="scene in offer.preview.scenes" :key="scene.scene_id">
              <strong>Scene {{ scene.scene_number }}</strong>
              <span>{{ scene.edited_count }} edited or reordered</span>
              <span>{{ scene.unknown_count }} with unknown edit history</span>
            </li>
          </ul>
        </template>
        <div class="dialog-actions">
          <button type="button" class="quiet" autofocus @click="dialog?.close()">Cancel</button>
          <button type="submit" :disabled="disabled || phase !== 'confirming'">Replace all drafts</button>
        </div>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.batch-replacement > .quiet {
  background: var(--shell-surface);
  color: var(--text);
  border: 1px solid var(--shell-line);
}
.batch-replacement > .quiet:not(:disabled):hover { color: var(--accent); }
.batch-replacement progress { width: 100%; accent-color: var(--accent); }
.batch-drafts { max-block-size: 12rem; overflow: auto; }
.batch-drafts span { display: block; }
</style>
