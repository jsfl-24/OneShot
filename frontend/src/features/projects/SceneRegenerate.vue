<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref } from 'vue'
import {
  previewSceneReplacement,
  replaceSceneShots,
  ShotReplacementError,
  type ReplacementPreview,
  type ReplacementResult,
} from '../../services/shot-replacement'

const props = defineProps<{ sceneId: number; disabled?: boolean }>()
const emit = defineEmits<{
  busy: [value: boolean]
  regenerated: [result: ReplacementResult]
  refresh: []
}>()

const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())
const dialog = ref<HTMLDialogElement>()
const trigger = ref<HTMLButtonElement>()
const offer = ref<{ sceneId: number; preview: ReplacementPreview }>()
const phase = ref<'idle' | 'previewing' | 'confirming' | 'replacing'>('idle')
const error = ref('')
const protectedDrafts = computed(() => offer.value?.preview.scenes.find((scene) => scene.scene_id === props.sceneId))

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
  error.value = ''
  setPhase('previewing')
  try {
    const sceneId = props.sceneId
    const result = await previewSceneReplacement(sceneId, lifetime.signal)
    if (lifetime.signal.aborted) return
    if (sceneId !== props.sceneId) {
      setPhase('idle')
      return
    }
    offer.value = { sceneId, preview: result }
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
  const review = offer.value
  if (phase.value !== 'confirming' || !review || props.disabled || review.sceneId !== props.sceneId) return
  const sceneId = props.sceneId
  setPhase('replacing')
  dialog.value?.close()
  offer.value = undefined

  let refresh = false
  try {
    const result = await replaceSceneShots(sceneId, review.preview.snapshot_id, lifetime.signal)
    if (!lifetime.signal.aborted && props.sceneId === sceneId) emit('regenerated', result)
  } catch (cause) {
    if (lifetime.signal.aborted || props.sceneId !== sceneId) return
    if (cause instanceof TypeError) {
      refresh = true
      error.value = 'Lost the connection during regeneration. Check the saved shots before trying again.'
    } else {
      refresh = cause instanceof ShotReplacementError && cause.status === 409
      error.value = cause instanceof Error ? cause.message : 'Couldn’t regenerate shots.'
    }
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
  <div class="shot-replacement">
    <button
      ref="trigger"
      type="button"
      class="quiet"
      :disabled="disabled || phase !== 'idle'"
      @click="review"
    >
      Regenerate shots
    </button>
    <p v-if="phase === 'previewing'" role="status">Checking the current drafts…</p>
    <p v-else-if="phase === 'replacing'" role="status">Regenerating draft shots with the local model…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <dialog
      ref="dialog"
      class="project-dialog"
      :aria-labelledby="`replacement-title-${sceneId}`"
      @close="cancel"
    >
      <form @submit.prevent="regenerate">
        <h2 :id="`replacement-title-${sceneId}`">Regenerate shots</h2>
        <p>This replaces draft shots in the scene. Approved shots stay in the shot list.</p>
        <template v-if="protectedDrafts">
          <p>Drafts that need your review</p>
          <ul>
            <li v-if="protectedDrafts.edited_count">Edited or reordered drafts {{ protectedDrafts.edited_count }}</li>
            <li v-if="protectedDrafts.unknown_count">Drafts with unknown edit history {{ protectedDrafts.unknown_count }}</li>
          </ul>
        </template>
        <div class="dialog-actions">
          <button type="button" class="quiet" autofocus @click="dialog?.close()">Cancel</button>
          <button type="submit" :disabled="disabled || phase !== 'confirming'">Replace drafts</button>
        </div>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.shot-replacement > .quiet {
  background: var(--shell-surface);
  color: var(--text);
  border: 1px solid var(--shell-line);
}
.shot-replacement > .quiet:not(:disabled):hover { color: var(--accent); }
</style>
