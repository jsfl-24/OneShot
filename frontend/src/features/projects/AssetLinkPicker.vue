<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { assetTargetKinds, type AssetLink, type AssetTargetKind } from '../../services/assets'
import { listBibleEntries, type BibleEntry } from '../../services/bible'
import { listScenes, listScreenplays, type Scene, type Screenplay } from '../../services/screenplays'
import { listShots, type Shot } from '../../services/shots'

const props = defineProps<{
  projectId: number
  screenplayId?: number
  sceneId?: number
  links: AssetLink[]
  busy: boolean
  allowStoryboard?: boolean
}>()
const emit = defineEmits<{ link: [kind: AssetTargetKind, targetId: number]; cancel: [] }>()
const kind = shallowRef<AssetTargetKind>('bible_entry')
const screenplay = shallowRef<number>()
const scene = shallowRef<number>()
const target = shallowRef<number>()
const entries = shallowRef<BibleEntry[]>([])
const screenplays = shallowRef<Screenplay[]>([])
const scenes = shallowRef<Scene[]>([])
const shots = shallowRef<Shot[]>([])
const loadingTargets = shallowRef(false)
const loadingScenes = shallowRef(false)
const loadingShots = shallowRef(false)
const targetError = shallowRef('')
const sceneError = shallowRef('')
const shotError = shallowRef('')
const retry = shallowRef(0)

const options = computed(() => {
  const linked = new Set(props.links.filter((link) => link.target_kind === kind.value).map((link) => link.target_id))
  if (kind.value === 'bible_entry') {
    return entries.value.filter((entry) => !linked.has(entry.id)).map((entry) => ({
      id: entry.id, label: `${entry.name} · #${entry.id}`,
    }))
  }
  return shots.value.filter((shot) => !linked.has(shot.id) && (kind.value !== 'storyboard' || shot.status === 'approved'))
    .map((shot) => ({ id: shot.id, label: shot.ref }))
})
const loading = computed(() => loadingTargets.value || loadingScenes.value || loadingShots.value)
const error = computed(() => targetError.value || sceneError.value || shotError.value)
const targetKinds = computed(() => Object.entries(assetTargetKinds).filter(([key]) => key !== 'storyboard' || props.allowStoryboard))

watch([() => kind.value === 'bible_entry', retry], async ([useBible], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  targetError.value = ''
  loadingTargets.value = true
  try {
    if (useBible) {
      const result = await listBibleEntries(props.projectId, controller.signal)
      if (!controller.signal.aborted) entries.value = result
    } else {
      const result = await listScreenplays(props.projectId, controller.signal)
      if (controller.signal.aborted) return
      screenplays.value = result
      if (!result.some(({ id }) => id === screenplay.value)) {
        screenplay.value = result.find(({ id }) => id === props.screenplayId)?.id ?? result[0]?.id
      }
    }
  } catch (cause) {
    if (!controller.signal.aborted) targetError.value = cause instanceof Error ? cause.message : 'Couldn’t load link targets.'
  } finally {
    if (!controller.signal.aborted) loadingTargets.value = false
  }
}, { immediate: true })

watch([() => kind.value === 'bible_entry' ? undefined : screenplay.value, retry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  scene.value = undefined
  scenes.value = []
  sceneError.value = ''
  loadingScenes.value = id !== undefined
  if (id === undefined) return
  try {
    const result = await listScenes(id, controller.signal)
    if (controller.signal.aborted) return
    scenes.value = result
    scene.value = result.find((item) => item.id === props.sceneId)?.id ?? result[0]?.id
  } catch (cause) {
    if (!controller.signal.aborted) sceneError.value = cause instanceof Error ? cause.message : 'Couldn’t load scenes.'
  } finally {
    if (!controller.signal.aborted) loadingScenes.value = false
  }
})

watch([() => kind.value === 'bible_entry' ? undefined : scene.value, retry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  shots.value = []
  shotError.value = ''
  loadingShots.value = id !== undefined
  if (id === undefined) return
  try {
    const result = await listShots(id, controller.signal)
    if (!controller.signal.aborted) shots.value = result
  } catch (cause) {
    if (!controller.signal.aborted) shotError.value = cause instanceof Error ? cause.message : 'Couldn’t load shots.'
  } finally {
    if (!controller.signal.aborted) loadingShots.value = false
  }
})

watch([kind, scene], () => { target.value = undefined })
</script>

<template>
  <form class="asset-link-form" @submit.prevent="target && emit('link', kind, target)">
    <fieldset :disabled="busy">
      <legend>Link asset</legend>
      <label>
        Link to
        <select v-model="kind">
          <option v-for="[targetKind, label] in targetKinds" :key="targetKind" :value="targetKind">{{ label }}</option>
        </select>
      </label>
      <template v-if="kind !== 'bible_entry'">
        <label v-if="screenplays.length">
          Screenplay
          <select v-model="screenplay">
            <option v-for="item in screenplays" :key="item.id" :value="item.id">{{ item.filename }}</option>
          </select>
        </label>
        <label v-if="scenes.length">
          Scene
          <select v-model="scene">
            <option v-for="item in scenes" :key="item.id" :value="item.id">{{ item.scene_number }} · {{ item.heading }}</option>
          </select>
        </label>
      </template>
      <label v-if="options.length">
        {{ assetTargetKinds[kind] }}
        <select v-model="target" required>
          <option :value="undefined" disabled>Choose an item</option>
          <option v-for="option in options" :key="option.id" :value="option.id">{{ option.label }}</option>
        </select>
      </label>
      <p v-if="loading" role="status">Loading link targets…</p>
      <template v-if="error">
        <p role="alert">{{ error }}</p>
        <button type="button" class="quiet" @click="retry++">Retry targets</button>
      </template>
      <p v-else-if="!loading && !options.length">No available targets of this type.</p>
      <div class="link-actions">
        <button type="button" class="quiet" @click="emit('cancel')">Cancel link</button>
        <button type="submit" :disabled="loading || !!error || !options.some((option) => option.id === target)">Link asset</button>
      </div>
    </fieldset>
  </form>
</template>

<style scoped>
.asset-link-form fieldset { margin: 0; min-width: 0; border: 1px solid var(--shell-line); border-radius: 8px; }
.asset-link-form legend { font-weight: 600; }
.asset-link-form select { display: block; box-sizing: border-box; width: 100%; margin-block: 4px 8px; padding: 6px; font: inherit; }
.link-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.quiet { color: var(--text); background: transparent; border-color: var(--shell-line); }
</style>
