<script setup lang="ts">
import { computed, inject, onMounted, onScopeDispose, ref, useTemplateRef } from 'vue'
import { draftAutosaveKey } from '../../app/draftAutosave'
import { linkAsset, listAssets, unlinkAsset, type Asset } from '../../services/assets'
import type { Shot } from '../../services/shots'
import AssetPreview from './AssetPreview.vue'

const props = defineProps<{ projectId: number; shot: Shot; initialAssetId?: number }>()
const emit = defineEmits<{ close: [] }>()
const dialog = useTemplateRef('dialog')
const assets = ref<Asset[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const loadFailed = ref(false)
const search = ref('')
const selectedId = ref<number>()
const previewId = ref(props.initialAssetId)
const request = new AbortController()
const unregister = inject(draftAutosaveKey, undefined)?.register({
  dirty: () => false, save: () => true, discard: () => {}, busy: () => busy.value,
})
onScopeDispose(() => {
  request.abort()
  unregister?.()
})

const editable = computed(() => props.shot.id > 0 && props.shot.status !== 'approved')
const linked = computed(() => assets.value.flatMap((asset) => asset.links
  .filter((link) => link.target_kind === 'shot' && link.target_id === props.shot.id)
  .map((link) => ({ asset, linkId: link.id }))))
const preview = computed(() => linked.value.find(({ asset }) => asset.id === previewId.value)?.asset)
const candidates = computed(() => {
  const query = search.value.trim().toLowerCase()
  const linkedIds = new Set(linked.value.map(({ asset }) => asset.id))
  return assets.value.filter((asset) => !asset.missing && !linkedIds.has(asset.id)
    && [asset.name, asset.filename].some((value) => value.toLowerCase().includes(query)))
    .sort((left, right) => left.name.localeCompare(right.name))
})

async function load() {
  loading.value = true
  loadFailed.value = false
  error.value = ''
  try {
    assets.value = await listAssets(props.projectId, request.signal)
  } catch (cause) {
    if (request.signal.aborted) return
    loadFailed.value = true
    error.value = cause instanceof Error ? cause.message : 'Couldn’t load references.'
  } finally {
    loading.value = false
  }
}

async function change(operation: () => Promise<void>) {
  if (busy.value || !editable.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Couldn’t update the reference.'
  } finally {
    busy.value = false
  }
}

function link() {
  const selected = candidates.value.find((asset) => asset.id === selectedId.value)
  if (!selected) return
  void change(async () => {
    const saved = await linkAsset(props.projectId, selected.id, 'shot', props.shot.id, true)
    assets.value = assets.value.map((asset) => asset.id === saved.id ? saved : asset)
    previewId.value = saved.id
    selectedId.value = undefined
  })
}

function unlink(asset: Asset, linkId: number) {
  void change(async () => {
    await unlinkAsset(props.projectId, asset.id, linkId, true)
    assets.value = assets.value.map((item) => item.id === asset.id
      ? { ...item, links: item.links.filter((link) => link.id !== linkId) } : item)
  })
}

onMounted(() => {
  dialog.value?.showModal()
  void load()
})
</script>

<template>
  <dialog ref="dialog" class="shot-references" :aria-labelledby="`references-${shot.id}`"
    @close="emit('close')" @cancel="busy && $event.preventDefault()">
    <header>
      <h3 :id="`references-${shot.id}`">References · {{ shot.ref }}</h3>
      <button type="button" class="quiet" :disabled="busy" @click="dialog?.close()">Close</button>
    </header>
    <p v-if="loading" role="status">Loading project assets…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="loadFailed" type="button" @click="load">Retry</button>
    <template v-if="!loading && !loadFailed">
      <p v-if="!linked.length">No references linked to this shot.</p>
      <ul v-else>
        <li v-for="{ asset, linkId } in linked" :key="linkId">
          <button type="button" class="quiet" :aria-pressed="previewId === asset.id"
            @click="previewId = asset.id">{{ asset.name }}</button>
          <button v-if="editable" type="button" class="quiet" :disabled="busy"
            :aria-label="`Unlink ${asset.name}`" @click="unlink(asset, linkId)">Unlink</button>
        </li>
      </ul>
      <AssetPreview v-if="preview" :key="preview.id" :asset="preview" />
      <p v-if="preview?.missing">Use Assets in the project header to relink this file.</p>
      <form v-if="editable" @submit.prevent="link">
        <label>Search project assets <input v-model="search" type="search" :disabled="busy" @input="selectedId = undefined"></label>
        <p v-if="!candidates.length">No available assets match. Import files from the project asset library.</p>
        <template v-else>
          <label>Existing asset <select v-model="selectedId" :disabled="busy">
            <option :value="undefined" disabled>Choose a file</option>
            <option v-for="asset in candidates" :key="asset.id" :value="asset.id">{{ asset.name }}</option>
          </select></label>
          <button type="submit" :disabled="busy || selectedId === undefined">Link reference</button>
        </template>
      </form>
    </template>
  </dialog>
</template>

<style scoped>
.shot-references { width: min(38rem, calc(100% - 32px)); overflow-wrap: anywhere; }
header, li, form { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); }
header, li { justify-content: space-between; }
h3 { margin: 0; }
ul { list-style: none; padding: 0; }
li { padding-block: var(--space-2); border-block-end: 1px solid var(--shell-line); }
form { margin-block-start: var(--space-4); }
form label { display: grid; gap: 4px; }
</style>
