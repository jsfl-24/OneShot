<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from 'vue'
import { assetContentUrl, listAssets, type Asset } from '../../services/assets'
import type { Scene } from '../../services/screenplays'
import { listShots, type Shot } from '../../services/shots'

const props = defineProps<{ projectId: number; scenes: Scene[]; sceneId: number }>()
const sceneShots = ref<Shot[][]>([])
const assets = ref<Asset[]>([])
const loading = ref(true)
const failed = ref(false)
const assetsFailed = ref(false)
const retry = ref(0)
const elapsed = ref(0)
const playing = ref(false)
const noShotsFromScene = ref(false)
const brokenImages = ref(new Set<number>())
let clock: ReturnType<typeof setInterval> | undefined
let startedAt = 0

const transitionLine = /^(?:(?:(?:MATCH|SMASH|JUMP|HARD)\s+)?CUT\s+TO|DISSOLVE\s+TO|WIPE\s+TO|FADE\s+(?:IN|OUT|TO\s+BLACK))\s*[:.]?$/i

const timeline = computed(() => {
  let start = 0
  return props.scenes.flatMap((scene, index) => {
    const shots = sceneShots.value[index] ?? []
    const sceneDuration = shots.reduce((total, shot) => total + shot.duration, 0)
    const lines = (scene.raw_text ?? '').split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
    const firstLine = lines[0]
    const lastLine = lines.at(-1)
    return shots.map((shot, shotIndex) => {
      const firstCue = shotIndex === 0 && firstLine && transitionLine.test(firstLine)
        && (lines.length > 1 || /^FADE\s+IN\b/i.test(firstLine)) ? firstLine : ''
      const lastCue = shotIndex === shots.length - 1 && lastLine && transitionLine.test(lastLine)
        && (lines.length > 1 || !firstCue) ? lastLine : ''
      const entry = { scene, sceneDuration, shot, start, end: start + shot.duration, firstCue, lastCue }
      start = entry.end
      return entry
    })
  })
})
const total = computed(() => timeline.value.at(-1)?.end ?? 0)
const current = computed(() => timeline.value.find((entry) => entry.end > elapsed.value) ?? timeline.value.at(-1))
const transitionCue = computed(() => {
  const entry = current.value
  if (!entry) return ''
  if (entry.lastCue && elapsed.value >= entry.end - 1) return entry.lastCue
  return elapsed.value < entry.start + 1 ? entry.firstCue : ''
})
const image = computed(() => assets.value.find((asset) => !asset.missing && !brokenImages.value.has(asset.id)
  && asset.media_type.startsWith('image/')
  && asset.links.some((link) => link.target_kind === 'storyboard' && link.target_id === current.value?.shot.id)))

const normalize = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
function subtitle(text: string | null, sources: string[], dialogue = false) {
  const words = normalize(text ?? '')
  if (!words) return ''
  const line = sources.find((source) => normalize(source) === words
    || (dialogue && normalize(source.replace(/^[^:\n]+:/, '')) === words))
  return (line ?? text ?? '').trim()
}

const action = computed(() => current.value ? subtitle(current.value.shot.action, current.value.scene.actions ?? []) : '')
const dialogue = computed(() => current.value ? subtitle(current.value.shot.dialogue, current.value.scene.dialogue ?? [], true) : '')

function time(seconds: number) {
  const whole = Math.floor(seconds)
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`
}

function pause() {
  clearInterval(clock)
  clock = undefined
  playing.value = false
}

function tick() {
  elapsed.value = Math.min(total.value, (performance.now() - startedAt) / 1000)
  if (elapsed.value >= total.value) pause()
}

function togglePlayback() {
  if (playing.value) {
    tick()
    pause()
    return
  }
  if (elapsed.value >= total.value) elapsed.value = 0
  noShotsFromScene.value = false
  startedAt = performance.now() - elapsed.value * 1000
  playing.value = true
  clock = setInterval(tick, 50)
}

function seek(seconds: number) {
  elapsed.value = seconds
  if (playing.value) {
    if (seconds >= total.value) pause()
    else startedAt = performance.now() - seconds * 1000
  }
}

function seekScene() {
  pause()
  const index = props.scenes.findIndex((scene) => scene.id === props.sceneId)
  const sceneIds = new Set(props.scenes.slice(Math.max(0, index)).map((scene) => scene.id))
  const first = timeline.value.find((entry) => sceneIds.has(entry.scene.id))
  noShotsFromScene.value = !first
  seek(first?.start ?? total.value)
}

watch([() => props.projectId, () => props.scenes, retry], async ([projectId, scenes], _old, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  pause()
  elapsed.value = 0
  loading.value = true
  failed.value = false
  assetsFailed.value = false
  brokenImages.value.clear()
  sceneShots.value = []
  try {
    const [shots, imageAssets] = await Promise.all([
      Promise.all(scenes.map((scene) => listShots(scene.id, controller.signal))),
      listAssets(projectId, controller.signal).catch(() => {
        if (!controller.signal.aborted) assetsFailed.value = true
        return []
      }),
    ])
    if (controller.signal.aborted) return
    sceneShots.value = shots.map((list) => list.filter((shot) => shot.status === 'approved'))
    assets.value = imageAssets
    seekScene()
  } catch {
    if (!controller.signal.aborted) failed.value = true
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })

watch(() => props.sceneId, seekScene)
onScopeDispose(pause)
</script>

<template>
  <section class="animatic" aria-label="Storyboard playback">
    <p v-if="loading" role="status">Loading approved shots…</p>
    <div v-else-if="failed">
      <p role="alert">Couldn’t load approved shots.</p>
      <button type="button" @click="retry++">Retry</button>
    </div>
    <p v-else-if="!current">No approved shots for this screenplay. Approve shots in Shot Planning to play them here.</p>
    <div v-else-if="noShotsFromScene">
      <p>No approved shots from the selected scene onward.</p>
      <button type="button" @click="togglePlayback">Play from beginning</button>
    </div>
    <template v-else>
      <div class="reel-header">
        <strong>Scene {{ current.scene.scene_number }} · {{ current.shot.ref }}</strong>
        <span>Scene runtime {{ time(current.sceneDuration) }}</span>
        <span>Screenplay runtime {{ time(total) }}</span>
      </div>
      <p v-if="assetsFailed" role="status">
        Storyboard files couldn’t be checked. Playing with placeholders.
        <button type="button" class="quiet" @click="retry++">Retry files</button>
      </p>
      <figure class="frame">
        <div class="frame-image">
          <img v-if="image" :key="image.id" :src="assetContentUrl(projectId, image.id)" :alt="image.name"
            @error="brokenImages.add(image.id)" />
          <p v-else>Storyboard frame missing</p>
        </div>
        <figcaption v-if="action || dialogue || transitionCue" class="captions">
          <p v-if="action">{{ action }}</p>
          <p v-if="dialogue">{{ dialogue }}</p>
          <p v-if="transitionCue" class="transition">{{ transitionCue }}</p>
        </figcaption>
      </figure>
      <div class="reel-controls">
        <button type="button" @click="togglePlayback">{{ playing ? 'Pause' : 'Play' }}</button>
        <span class="elapsed">{{ time(elapsed) }} / {{ time(total) }}</span>
        <input type="range" min="0" :max="total" step="any" :value="elapsed" aria-label="Playback position"
          :aria-valuetext="`${time(elapsed)} of ${time(total)}`" @input="seek(Number(($event.target as HTMLInputElement).value))" />
      </div>
      <ol class="reel-shots" aria-label="Approved shots in playback order">
        <li v-for="entry in timeline" :key="entry.shot.id">
          <span v-if="entry.firstCue" class="boundary">{{ entry.firstCue }}</span>
          <button type="button" class="quiet" :aria-current="entry === current ? 'step' : undefined" @click="seek(entry.start)">
            {{ entry.shot.ref }} · {{ entry.shot.duration }} s
          </button>
          <span v-if="entry.lastCue" class="boundary">{{ entry.lastCue }}</span>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.animatic { min-width: 0; }
.reel-header, .reel-controls { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); }
.reel-header { margin-block-end: var(--space-2); }
.reel-header span { font-size: .875rem; }
.frame { margin: 0; background: #222220; color: #f3efe8; border-radius: 8px; overflow: hidden; }
.frame-image { display: grid; place-items: center; aspect-ratio: 16 / 9; max-height: 58vh; }
.frame-image img { width: 100%; height: 100%; min-height: 0; object-fit: contain; }
.captions { padding: var(--space-2) var(--space-3); border-block-start: 1px solid #ffffff26; text-align: center; }
.captions p { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.transition { color: #f4c258; }
.reel-controls { margin-block: var(--space-2); }
.reel-controls input { flex: 1; min-width: 6rem; accent-color: var(--accent); }
.elapsed { font-variant-numeric: tabular-nums; }
.reel-shots { display: flex; gap: var(--space-2); overflow-x: auto; margin: 0; padding: 4px; list-style: none; }
.reel-shots li { display: flex; align-items: center; gap: var(--space-1); white-space: nowrap; }
.reel-shots button[aria-current='step'] { color: var(--accent); border-color: var(--accent); }
.boundary { padding-inline: var(--space-1); font-size: .875rem; }
</style>
