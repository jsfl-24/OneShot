<script setup lang="ts">
import { computed, inject, onDeactivated, onScopeDispose, shallowRef, useTemplateRef } from 'vue'
import { draftAutosaveKey } from '../../app/draftAutosave'
import {
  assetContentUrl, assetTargetKinds, importAsset, linkAsset, listAssets, relinkAsset, removeAsset,
  renameAsset, unlinkAsset, type Asset, type AssetTargetKind,
} from '../../services/assets'
import AssetLinkPicker from './AssetLinkPicker.vue'

const props = defineProps<{ projectId: number; screenplayId?: number; sceneId?: number }>()
const dialog = useTemplateRef('dialog')
const importInput = useTemplateRef('importInput')
const relinkInput = useTemplateRef('relinkInput')
const opened = shallowRef(false)
const assets = shallowRef<Asset[]>([])
const selectedId = shallowRef<number>()
const search = shallowRef('')
const filter = shallowRef('')
const loading = shallowRef(false)
const listError = shallowRef('')
const actionError = shallowRef('')
const status = shallowRef('')
const busy = shallowRef(false)
const mode = shallowRef<'link' | 'rename' | 'remove'>()
const name = shallowRef('')
const contentError = shallowRef(false)
let reader: AbortController | undefined
let opener: HTMLElement | undefined

const selected = computed(() => assets.value.find(({ id }) => id === selectedId.value))
const visibleAssets = computed(() => {
  const query = search.value.trim().toLowerCase()
  return assets.value.filter((asset) => (!filter.value || kind(asset) === filter.value)
    && [asset.name, asset.filename].some((value) => value.toLowerCase().includes(query)))
    .sort((left, right) => left.name.localeCompare(right.name) || left.id - right.id)
})
const content = computed(() => selected.value && !selected.value.missing
  ? assetContentUrl(props.projectId, selected.value.id) : undefined)
const unregister = inject(draftAutosaveKey, undefined)?.register({
  dirty: () => false, save: () => true, discard: () => {}, busy: () => busy.value,
})
onScopeDispose(() => {
  reader?.abort()
  unregister?.()
})
onDeactivated(() => {
  if (dialog.value?.open) dialog.value.close()
})

function kind(asset: Asset) {
  if (asset.media_type.startsWith('image/')) return 'Image'
  if (asset.media_type.startsWith('audio/')) return 'Audio'
  return 'Document'
}

function select(id: number | undefined) {
  selectedId.value = id
  mode.value = undefined
  contentError.value = false
  actionError.value = ''
}

async function load() {
  reader?.abort()
  const request = new AbortController()
  reader = request
  loading.value = true
  listError.value = ''
  try {
    const result = await listAssets(props.projectId, request.signal)
    if (request.signal.aborted) return
    assets.value = result
    if (!selected.value) select(result[0]?.id)
  } catch (cause) {
    if (!request.signal.aborted) listError.value = cause instanceof Error ? cause.message : 'Couldn’t load assets.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

function open(trigger: HTMLElement) {
  if (!dialog.value || dialog.value.open) return
  opener = trigger
  actionError.value = ''
  status.value = ''
  opened.value = true
  dialog.value.showModal()
  void load()
}

function close() {
  if (!busy.value) dialog.value?.close()
}

function onClose() {
  reader?.abort()
  opened.value = false
  mode.value = undefined
  if (opener?.isConnected && document.activeElement === document.body) opener.focus()
}

defineExpose({ open })

function storeAsset(asset: Asset) {
  assets.value = [...assets.value.filter(({ id }) => id !== asset.id), asset]
  select(asset.id)
}

async function perform(operation: () => Promise<void>, message: string) {
  if (busy.value) return
  busy.value = true
  actionError.value = ''
  status.value = ''
  try {
    await operation()
    status.value = message
  } catch (cause) {
    actionError.value = cause instanceof Error ? cause.message : 'Couldn’t update the asset.'
  } finally {
    busy.value = false
  }
}

function upload(event: Event, replacing?: Asset) {
  const input = event.currentTarget as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  void perform(async () => {
    const asset = replacing
      ? await relinkAsset(props.projectId, replacing.id, file)
      : await importAsset(props.projectId, file)
    if (!replacing) {
      search.value = ''
      filter.value = ''
    }
    storeAsset(asset)
  }, replacing ? 'File relinked.' : 'Asset imported.')
}

function editName(asset: Asset) {
  name.value = asset.name
  mode.value = 'rename'
}

function saveName(asset: Asset) {
  const updated = name.value.trim()
  if (!updated || updated === asset.name) return
  void perform(async () => storeAsset(await renameAsset(props.projectId, asset.id, updated)), 'Asset renamed.')
}

function remove(asset: Asset) {
  if (asset.links.length) return
  void perform(async () => {
    await removeAsset(props.projectId, asset.id)
    assets.value = assets.value.filter(({ id }) => id !== asset.id)
    select(visibleAssets.value[0]?.id)
  }, 'Asset removed.')
}

function link(asset: Asset, targetKind: AssetTargetKind, targetId: number) {
  void perform(async () => {
    storeAsset(await linkAsset(props.projectId, asset.id, targetKind, targetId))
  }, 'Asset linked.')
}

function unlink(asset: Asset, linkId: number) {
  void perform(async () => {
    await unlinkAsset(props.projectId, asset.id, linkId)
    storeAsset({ ...asset, links: asset.links.filter(({ id }) => id !== linkId) })
  }, 'Asset unlinked.')
}
</script>

<template>
  <dialog ref="dialog" class="project-dialog asset-dialog" aria-labelledby="project-assets-heading"
    @cancel.prevent="close" @close="onClose">
    <header class="asset-header">
      <h2 id="project-assets-heading">Project assets</h2>
      <button type="button" class="quiet" :disabled="busy" autofocus @click="close">Close</button>
    </header>
    <template v-if="opened">
      <div class="asset-toolbar">
        <button type="button" :disabled="busy || loading" @click="importInput?.click()">Import asset</button>
        <button type="button" class="quiet" :disabled="busy || loading" @click="load">Refresh</button>
        <input ref="importInput" type="file" accept=".png,.jpg,.jpeg,.webp,.gif,.mp3,.wav,.ogg,.flac,.pdf,.txt,.docx"
          aria-label="Import local asset" hidden @change="upload($event)" />
      </div>
      <p v-if="loading" role="status">Loading assets…</p>
      <div v-if="listError">
        <p role="alert">{{ listError }}</p>
        <button type="button" class="quiet" :disabled="loading || busy" @click="load">Retry</button>
      </div>
      <p v-if="actionError" role="alert">{{ actionError }}</p>
      <p v-if="status" role="status">{{ status }}</p>
      <p v-if="!loading && !listError && !assets.length">Import an image, audio file, or document to start this project’s asset library.</p>
      <div v-if="assets.length && !loading && !listError" class="asset-library">
        <section class="asset-browser" aria-label="Asset library">
          <label>
            Search assets
            <input v-model="search" type="search" :disabled="busy" />
          </label>
          <label class="filter">
            File type
            <select v-model="filter" :disabled="busy">
              <option value="">All files</option>
              <option>Image</option>
              <option>Audio</option>
              <option>Document</option>
            </select>
          </label>
          <p v-if="!visibleAssets.length">No assets match these filters.</p>
          <ul v-else class="asset-list">
            <li v-for="asset in visibleAssets" :key="asset.id">
              <button type="button" class="asset-row quiet" :aria-pressed="selectedId === asset.id" :disabled="busy"
                @click="select(asset.id)">
                <strong>{{ asset.name }}</strong>
                <small>{{ kind(asset) }} · {{ asset.missing ? 'File missing' : `${asset.links.length} linked` }}</small>
              </button>
            </li>
          </ul>
        </section>
        <section v-if="selected" class="asset-detail" aria-label="Selected asset">
          <header>
            <h3>{{ selected.name }}</h3>
            <p>{{ selected.filename }} · {{ new Intl.NumberFormat().format(selected.byte_size) }} bytes</p>
          </header>
          <div v-if="selected.missing" class="asset-actions">
            <p role="status">This local file is missing.</p>
            <button type="button" :disabled="busy" @click="relinkInput?.click()">Relink file</button>
            <input ref="relinkInput" type="file" aria-label="Relink local file" hidden @change="upload($event, selected)" />
          </div>
          <div v-else-if="content" class="asset-media">
            <p v-if="contentError" role="status">Couldn’t preview this file. Download the local copy to open it.</p>
            <img v-else-if="kind(selected) === 'Image'" :key="content" :src="content" :alt="selected.name" @error="contentError = true" />
            <audio v-else-if="kind(selected) === 'Audio'" :key="content" :src="content" :aria-label="selected.name"
              controls preload="metadata" @error="contentError = true" />
            <div class="asset-actions">
              <a v-if="kind(selected) === 'Document' && selected.media_type !== 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'"
                :href="content" target="_blank" rel="noopener noreferrer">Open local document</a>
              <a :href="content" :download="selected.filename">Download local copy</a>
            </div>
          </div>
          <div class="asset-actions">
            <button type="button" class="quiet" :disabled="busy" @click="editName(selected)">Rename</button>
            <button type="button" class="quiet" :disabled="busy || !!selected.links.length" @click="mode = 'remove'">Remove asset</button>
          </div>
          <form v-if="mode === 'rename'" class="asset-actions" @submit.prevent="saveName(selected)">
            <label class="asset-name">Asset name <input v-model="name" maxlength="200" required :disabled="busy" /></label>
            <button type="button" class="quiet" :disabled="busy" @click="mode = undefined">Cancel rename</button>
            <button type="submit" :disabled="busy || !name.trim() || name.trim() === selected.name">Save name</button>
          </form>
          <div v-if="mode === 'remove'" class="asset-actions">
            <p>Remove {{ selected.name }} from this project?</p>
            <button type="button" class="quiet" :disabled="busy" @click="mode = undefined">Cancel removal</button>
            <button type="button" :disabled="busy" @click="remove(selected)">Confirm removal</button>
          </div>
          <section class="asset-usage" aria-label="Asset usage">
            <h4>Used in</h4>
            <p v-if="!selected.links.length">This asset has no links.</p>
            <template v-else>
              <ul class="usage-list">
                <li v-for="use in selected.links" :key="use.id">
                  <span>{{ assetTargetKinds[use.target_kind] }} · {{ use.label }}</span>
                  <button type="button" class="quiet" :aria-label="`Unlink ${assetTargetKinds[use.target_kind]} ${use.label}`"
                    :disabled="busy" @click="unlink(selected, use.id)">Unlink</button>
                </li>
              </ul>
              <p>Unlink these uses before removing the asset.</p>
            </template>
            <AssetLinkPicker
              v-if="mode === 'link'" :key="selected.id" :project-id="projectId" :screenplay-id="screenplayId" :scene-id="sceneId"
              :links="selected.links" :busy="busy" @link="(targetKind, id) => selected && link(selected, targetKind, id)"
              @cancel="mode = undefined"
            />
            <button v-else type="button" :disabled="busy || selected.missing" @click="mode = 'link'">Link asset</button>
          </section>
        </section>
      </div>
    </template>
  </dialog>
</template>

<style scoped>
.asset-dialog { width: min(58rem, calc(100% - 32px)); overflow-wrap: anywhere; }
.asset-header, .asset-toolbar, .asset-actions, .usage-list li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.asset-header { justify-content: space-between; margin-block-end: var(--space-4); }
.asset-header h2, .asset-detail h3, .asset-usage h4 { margin: 0; }
.asset-toolbar { margin-block-end: var(--space-4); }
.asset-library { display: grid; grid-template-columns: minmax(12rem, 0.75fr) minmax(0, 1.25fr); gap: var(--space-6); }
.asset-browser label { margin-block-end: var(--space-3); }
.asset-browser :is(input, select) { display: block; width: 100%; box-sizing: border-box; margin-block-start: 4px; }
.asset-browser select { font: inherit; padding: 6px; }
.asset-list, .usage-list { list-style: none; margin: 0; padding: 0; }
.asset-row { width: 100%; text-align: start; border-radius: 0; border: 0; border-block-start: 1px solid var(--shell-line); }
.asset-row small { display: block; }
.asset-row[aria-pressed="true"] { color: var(--accent); background: var(--bg); }
.asset-detail { min-width: 0; }
.asset-detail > header { border-block-end: 1px solid var(--shell-line); margin-block-end: var(--space-3); }
.asset-detail > header p { margin-block: 4px var(--space-3); }
.asset-actions { margin-block: var(--space-3); }
.asset-actions p { flex-basis: 100%; margin-block: 0; }
.asset-media :is(img, audio) { display: block; max-width: 100%; }
.asset-media img { max-height: 36vh; object-fit: contain; }
.asset-name { flex: 1 0 100%; }
.asset-usage { margin-block-start: var(--space-4); }
.usage-list li { justify-content: space-between; padding-block: var(--space-2); border-block-start: 1px solid var(--shell-line); }
.quiet { color: var(--text); background: transparent; border-color: var(--shell-line); }
@media (max-width: 600px) {
  .asset-dialog { padding: var(--space-4); }
  .asset-library { grid-template-columns: 1fr; }
}
</style>
