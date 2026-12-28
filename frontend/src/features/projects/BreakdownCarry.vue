<script setup lang="ts">
import { computed, inject, onUnmounted, shallowRef, watch } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import {
  carryBreakdown,
  previewBreakdown,
  type BreakdownCarryPreview,
  type BreakdownCarryRequest,
} from '../../services/breakdownCarry'
import type { Scene } from '../../services/screenplays'

const props = defineProps<{
  projectId: number
  originalId: number
  revisionId: number
  pairs: { before: Scene; after: Scene }[]
  disabled: boolean
}>()
const emit = defineEmits<{ busy: [value: boolean] }>()
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const selectedScenes = shallowRef<number[]>([])
const selectedLinks = shallowRef<number[]>([])
const loading = shallowRef<'preview' | 'carry'>()
const result = shallowRef<{ request: BreakdownCarryRequest; preview: BreakdownCarryPreview }>()
const error = shallowRef('')
const status = shallowRef('')
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const scenes = computed(() => result.value?.preview.scenes.map((scene) => ({
  ...scene,
  number: props.pairs.find(({ after }) => after.id === scene.revision_scene_id)?.after.scene_number,
})) ?? [])

function clearPreview() {
  result.value = undefined
  selectedLinks.value = []
  error.value = ''
  status.value = ''
}

watch(selectedScenes, clearPreview)

async function previewSelected() {
  if (loading.value || props.disabled) return
  const pairs = props.pairs.filter(({ after }) => selectedScenes.value.includes(after.id))
  if (!pairs.length) return
  clearPreview()
  loading.value = 'preview'
  emit('busy', true)
  const request = {
    original_screenplay_id: props.originalId,
    revision_screenplay_id: props.revisionId,
    scenes: pairs.map(({ before, after }) => ({
      original_scene_id: before.id, revision_scene_id: after.id,
    })),
  }
  try {
    const preview = await previewBreakdown(props.projectId, request, lifetime.signal)
    if (!lifetime.signal.aborted) result.value = { request, preview }
  } catch (cause) {
    if (!lifetime.signal.aborted) error.value = cause instanceof Error ? cause.message : 'Couldn’t preview the copy.'
  } finally {
    loading.value = undefined
    emit('busy', false)
  }
}

async function copySelected() {
  if (loading.value || props.disabled || !result.value || !selectedLinks.value.length) return
  if (!await requestDraftLeave() || lifetime.signal.aborted
    || loading.value || props.disabled || !result.value || !selectedLinks.value.length) return
  const { request, preview } = result.value
  loading.value = 'carry'
  emit('busy', true)
  try {
    const { copied } = await carryBreakdown(props.projectId, {
      ...request, snapshot: preview.snapshot, link_ids: selectedLinks.value,
    }, lifetime.signal)
    if (lifetime.signal.aborted) return
    result.value = undefined
    selectedLinks.value = []
    status.value = copied === 1 ? 'Copied 1 link as a draft.' : `Copied ${copied} links as drafts.`
  } catch (cause) {
    if (lifetime.signal.aborted) return
    result.value = undefined
    error.value = cause instanceof Error ? cause.message : 'Couldn’t copy the selected links.'
  } finally {
    loading.value = undefined
    emit('busy', false)
  }
}
</script>

<template>
  <fieldset class="breakdown-carry" :disabled="loading !== undefined || disabled">
    <legend>Carry Breakdown links forward</legend>
    <p>Choose revision scenes to preview their Breakdown links.</p>
    <label v-for="{ before, after } in pairs" :key="after.id" class="carry-option">
      <input v-model="selectedScenes" type="checkbox" :value="after.id" />
      Scene {{ before.scene_number }} → {{ after.scene_number }} · {{ after.heading }}
    </label>
    <button type="button" :disabled="!selectedScenes.length" @click="previewSelected">
      {{ loading === 'preview' ? 'Loading preview…' : 'Preview Breakdown copy' }}
    </button>
    <template v-if="result">
      <section v-for="scene in scenes" :key="scene.revision_scene_id" class="carry-target">
        <h4>Revision scene {{ scene.number }}</h4>
        <p v-if="scene.changed">Scene text or heading changed. Review each link before copying.</p>
        <p v-if="scene.occupied">This revision scene already has Breakdown links.</p>
        <p v-else-if="!scene.links.length">The original scene has no Breakdown links.</p>
        <template v-else>
          <div v-for="link in scene.links" :key="link.id" class="carry-option">
            <label>
              <input v-model="selectedLinks" type="checkbox" :value="link.id" />
              {{ link.name }}
            </label>
            <span v-if="link.quantity !== null"> · Quantity {{ link.quantity }}</span>
            <p v-if="link.notes">{{ link.notes }}</p>
            <blockquote v-if="link.evidence">{{ link.evidence }}</blockquote>
            <p v-if="link.evidence_lost">The original quote is missing from the revision. This draft will have no evidence quote.</p>
          </div>
        </template>
      </section>
      <button type="button" :disabled="!selectedLinks.length" @click="copySelected">
        {{ loading === 'carry' ? 'Copying links…' : 'Copy selected links as drafts' }}
      </button>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="status" role="status">{{ status }}</p>
  </fieldset>
</template>

<style scoped>
.breakdown-carry { min-width: 0; border: 1px solid var(--shell-line); margin-top: var(--space-3); }
.carry-option { display: block; margin-block: 6px; overflow-wrap: anywhere; }
.carry-option p, .carry-option blockquote { margin-block: 4px; white-space: pre-wrap; }
.carry-target { border-top: 1px solid var(--shell-line); margin-top: var(--space-3); }
</style>
