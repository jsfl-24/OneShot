<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import { useWorkspace } from '../../app/workspace'
import FilmBible from './FilmBible.vue'
import BreakdownContextPreview from './BreakdownContextPreview.vue'
import SceneBreakdownLinks from './SceneBreakdownLinks.vue'
import SceneShots from './SceneShots.vue'
import SceneAnimatic from './SceneAnimatic.vue'
import ProjectProduction from './ProjectProduction.vue'
import SceneStoryboard from './SceneStoryboard.vue'
import ScreenplayComparison from './ScreenplayComparison.vue'
import ScreenplayWriter from './ScreenplayWriter.vue'
import SceneLocationForm from './SceneLocationForm.vue'
import ScreenplayRegenerate from './ScreenplayRegenerate.vue'
import type { ScreenplayReplacementResult } from '../../services/shot-replacement'
import type { ShotList } from '../../services/shots'
import {
  analyzeScenes, getScreenplaySource, listScenes, listScreenplays, reorderScenes, uploadScreenplay, type Scene, type Screenplay,
} from '../../services/screenplays'

const props = defineProps<{
  projectId: number; constraintsReady: boolean; inspectorOpen?: boolean; editorTarget?: HTMLElement; assetRevision?: number
}>()
const emit = defineEmits<{ 'open-constraints': [event: MouseEvent] }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())
const workspace = useWorkspace()
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const { screenplayId: selectedId, sceneId, tool } = storeToRefs(workspace)

const screenplays = ref<Screenplay[]>([])
const loading = ref(true)
const listFailed = ref(false)
const breakdownView = ref<'scene' | 'bible'>('scene')
const bibleEntryId = ref<number>()
const bibleVisible = computed(() => tool.value === 'breakdown' && breakdownView.value === 'bible')
const breakdownHeading = ref<HTMLHeadingElement>()
const fileInput = ref<HTMLInputElement>()
const revisionOpen = ref(false)
const writer = ref<{ screenplayId?: number; filename?: string; source?: string; characters?: string[] }>()
const writerLoading = ref(false)
const writerError = ref('')
const file = ref<File>()
const uploading = ref(false)
const uploadError = ref('')
const scenes = ref<Scene[]>([])
const loadingScenes = ref(false)
const scenesFailed = ref(false)
const sceneRetry = ref(0)
const analyzing = ref(false)
const analysisError = ref('')
const analysisComplete = ref(false)
const batchRegenerating = ref(false)
const shotBusyIds = ref(new Set<number>())
const scriptBusy = computed(() => analyzing.value || uploading.value || batchRegenerating.value || !!shotBusyIds.value.size)
const shotRefresh = ref(0)
const batchPlans = ref(new Map<number, ShotList>())
const visitedShotScenes = ref(new Set<number>())
const requestedShotPlan = ref<{ sceneId: number; planId: number }>()
const screenplayQuery = ref('')
const sceneQuery = ref('')
const sceneFilter = ref<'all' | 'analyzed' | 'needs-analysis'>('all')
const orderMode = ref(false)
const canEditOrder = computed(() => tool.value !== 'breakdown' && tool.value !== 'animatic')
const editingOrder = computed(() => canEditOrder.value && orderMode.value)
const sceneList = ref<HTMLOListElement>()
const reorderingSceneId = ref<number>()
const reorderError = ref('')
const selectedScene = computed(() => scenes.value.find((scene) => scene.id === sceneId.value))
const contextRevision = ref(0)
defineExpose({ sceneNumber: computed(() => selectedScene.value?.scene_number) })
const scenePosition = (id: number) => orderedScenes.value.findIndex((scene) => scene.id === id)
const orderedScenes = computed(() => [...scenes.value].sort((a, b) =>
  (a.director_order ?? a.scene_number) - (b.director_order ?? b.scene_number) || a.id - b.id))
const scriptOptions = computed(() => screenplays.value.map(({ id, filename }) => ({
  id,
  label: screenplays.value.some((item) => item.id !== id && item.filename === filename)
    ? `${filename} (#${id})` : filename,
})))
const bibleCurrent = computed(() => selectedId.value !== undefined && selectedId.value === lastLoadedScreenplay
  && !loadingScenes.value && !scenesFailed.value ? { id: selectedId.value, scenes: scenes.value } : undefined)
const visibleScreenplays = computed(() => {
  const query = screenplayQuery.value.trim().toLowerCase()
  return scriptOptions.value.filter((script) => script.label.toLowerCase().includes(query))
})
const visibleScenes = computed(() => {
  const query = sceneQuery.value.trim().toLowerCase()
  return orderedScenes.value.filter((scene) =>
    (sceneFilter.value === 'all' || (sceneFilter.value === 'analyzed' ? scene.analyzed : !scene.analyzed))
    && (!query || `${scene.heading} ${scene.raw_text ?? ''}`.toLowerCase().includes(query)))
})
const visibleIndex = computed(() => visibleScenes.value.findIndex((scene) => scene.id === sceneId.value))
const shotScenes = computed(() => scenes.value.filter((scene) => scene.analyzed && visitedShotScenes.value.has(scene.id)))
const readingPane = ref<HTMLElement>()
const shotsPane = ref<HTMLElement>()
let lastLoadedScreenplay: number | undefined
type EditorPane = 'screenplay' | 'shots'
const paneScroll = { screenplay: 0, shots: 0 }
const paneFocus: Partial<Record<EditorPane, HTMLElement>> = {}

function setShotBusy(id: number, busy: boolean) {
  if (busy) shotBusyIds.value.add(id)
  else shotBusyIds.value.delete(id)
}

function applyBatchPlans(result: ScreenplayReplacementResult) {
  if (result.screenplay_id !== selectedId.value) return
  batchPlans.value = new Map(result.plans.map((plan) => [plan.scene_id, plan]))
}

function refreshSavedShots() {
  batchPlans.value.clear()
  shotRefresh.value++
}

watch(tool, async (next, previous) => {
  if (previous === 'screenplay' || previous === 'shots') {
    const oldPane = previous === 'screenplay' ? readingPane.value : shotsPane.value
    if (oldPane) paneScroll[previous] = oldPane.scrollTop
  }
  if (next !== 'screenplay' && next !== 'shots') return
  await nextTick()
  if (tool.value !== next) return
  const pane = next === 'screenplay' ? readingPane.value : shotsPane.value
  if (pane) pane.scrollTop = paneScroll[next]
  const target = paneFocus[next]
  if (target?.isConnected && target.getClientRects().length) target.focus({ preventScroll: true })
})

function rememberPaneFocus(view: EditorPane, event: FocusEvent) {
  if (event.target instanceof HTMLElement) paneFocus[view] = event.target
}

function setScenes(result: Scene[]) {
  scenes.value = result
  if (!result.some((scene) => scene.id === sceneId.value)) sceneId.value = orderedScenes.value[0]?.id
  const currentIds = new Set(result.map((scene) => scene.id))
  for (const id of visitedShotScenes.value) {
    if (!currentIds.has(id)) visitedShotScenes.value.delete(id)
  }
}

async function navigateScene(direction: -1 | 1) {
  if (visibleIndex.value < 0) return
  const target = visibleScenes.value[visibleIndex.value + direction]
  if (target) await selectScene(target.id)
}

watch([visibleIndex, sceneList], () => {
  const list = sceneList.value
  const row = list?.children[visibleIndex.value]
  if (!list || !row) return
  const bounds = list.getBoundingClientRect()
  const item = row.getBoundingClientRect()
  if (item.top < bounds.top || item.bottom > bounds.bottom) {
    list.scrollTop += item.top - bounds.top - (bounds.height - item.height) / 2
  }
}, { flush: 'post' })

async function reorderScene(scene: Scene, direction: -1 | 1) {
  if (reorderingSceneId.value || scriptBusy.value) return
  const index = orderedScenes.value.findIndex((item) => item.id === scene.id)
  const target = orderedScenes.value[index + direction]
  if (!target || !await requestDraftLeave()) return
  reorderingSceneId.value = scene.id
  reorderError.value = ''
  try {
    const ordered = [...orderedScenes.value]
    ordered.splice(index, 1)
    ordered.splice(index + direction, 0, scene)
    const result = await reorderScenes(selectedId.value!, ordered.map((item) => item.id), lifetime.signal)
    if (!lifetime.signal.aborted) {
      const updated = new Map(result.map((item) => [item.id, item]))
      scenes.value = scenes.value.map((item) => updated.get(item.id) ?? item)
    }
  } catch (error) {
    reorderError.value = error instanceof Error ? error.message : 'Could not save scene order.'
  } finally {
    reorderingSceneId.value = undefined
  }
}

function onSceneNavigationKey(event: KeyboardEvent) {
  if (tool.value === 'export' || tool.value === 'production' || bibleVisible.value
    || (tool.value === 'screenplay' && writer.value)) return
  if (event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.isComposing
    && !event.repeat && !(event.target instanceof HTMLElement
      && (event.target.matches('input, textarea, select') || event.target.isContentEditable))) {
    if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
      event.preventDefault()
      void navigateScene(-1)
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
      event.preventDefault()
      void navigateScene(1)
    }
  }
}

function sceneLocationSaved(scene: Scene) {
  scenes.value = scenes.value.map((item) => item.id === scene.id ? scene : item)
  sceneRetry.value++
}

watch([tool, selectedScene], ([activeTool, scene]) => {
  if (activeTool === 'shots' && scene?.analyzed) visitedShotScenes.value.add(scene.id)
})

watch(sceneId, () => {
  paneScroll.screenplay = 0
  paneScroll.shots = 0
  delete paneFocus.screenplay
  delete paneFocus.shots
  if (readingPane.value) readingPane.value.scrollTop = 0
  if (shotsPane.value) shotsPane.value.scrollTop = 0
})

async function loadScreenplays() {
  if (uploading.value) return
  loading.value = true
  listFailed.value = false
  try {
    const result = await listScreenplays(props.projectId, lifetime.signal)
    if (lifetime.signal.aborted) return
    screenplays.value = result
    if (!result.some((item) => item.id === selectedId.value)) {
      selectedId.value = result[0]?.id
    }
  } catch {
    if (!lifetime.signal.aborted) listFailed.value = true
  } finally {
    loading.value = false
  }
}

function selectFile() {
  file.value = fileInput.value?.files?.[0]
  uploadError.value = ''
}

async function selectScreenplay(event: Event) {
  const select = event.target as HTMLSelectElement
  const id = Number(select.value)
  select.value = String(selectedId.value)
  if (id !== selectedId.value && await requestDraftLeave()) {
    sceneId.value = undefined
    selectedId.value = id
  }
}

async function selectScene(id: number) {
  if (id !== sceneId.value && await requestDraftLeave()) sceneId.value = id
}

async function openScreenplay() {
  if (await requestDraftLeave()) workspace.openTool('screenplay')
}

async function openReviewWorkspace(target: 'shots' | 'storyboard', screenplayId: number, id: number, planId?: number) {
  if (!await requestDraftLeave()) return
  selectedId.value = screenplayId
  sceneId.value = id
  sceneQuery.value = ''
  sceneFilter.value = 'all'
  requestedShotPlan.value = planId === undefined ? undefined : { sceneId: id, planId }
  workspace.openTool(target)
}

async function showBreakdown(view: 'scene' | 'bible') {
  if (view === breakdownView.value || !await requestDraftLeave()) return
  bibleEntryId.value = undefined
  breakdownView.value = view
}

async function openBibleEntry(id: number) {
  if (!await requestDraftLeave()) return
  bibleEntryId.value = id
  breakdownView.value = 'bible'
}

async function openBibleScene(screenplayId: number, id: number) {
  if (scriptBusy.value || !await requestDraftLeave()) return
  if (screenplayId === selectedId.value && !scenes.value.some((scene) => scene.id === id)) sceneRetry.value++
  selectedId.value = screenplayId
  sceneId.value = id
  sceneQuery.value = ''
  sceneFilter.value = 'all'
  breakdownView.value = 'scene'
  await nextTick()
  breakdownHeading.value?.focus()
}

async function upload() {
  if (!file.value || scriptBusy.value) return
  if (!/\.(pdf|docx|txt)$/i.test(file.value.name)) {
    uploadError.value = 'Choose a PDF, DOCX or TXT file.'
    return
  }
  uploading.value = true
  uploadError.value = ''
  try {
    if (!await requestDraftLeave()) return
    const screenplay = await uploadScreenplay(props.projectId, file.value, lifetime.signal)
    if (lifetime.signal.aborted) return
    selectNewRevision(screenplay)
    if (fileInput.value) fileInput.value.value = ''
    file.value = undefined
  } catch (error) {
    if (lifetime.signal.aborted) return
    uploadError.value = error instanceof TypeError
      ? 'Couldn’t confirm the upload. Refresh the page to check before uploading again.'
      : `Upload failed. ${error instanceof Error ? error.message : 'Try again.'}`
  } finally {
    uploading.value = false
  }
}

function selectNewRevision(screenplay: Screenplay) {
  screenplays.value.push(screenplay)
  screenplayQuery.value = ''
  revisionOpen.value = false
  sceneId.value = undefined
  selectedId.value = screenplay.id
}

async function openWriter(screenplay?: Screenplay) {
  if (writerLoading.value || scriptBusy.value || !await requestDraftLeave()) return
  const canOpen = () => tool.value === 'screenplay' && !lifetime.signal.aborted
    && (!screenplay || screenplay.id === selectedId.value)
  if (writerLoading.value || !canOpen()) return
  writerError.value = ''
  writerLoading.value = true
  try {
    const source = screenplay ? await getScreenplaySource(props.projectId, screenplay.id, lifetime.signal) : undefined
    if (canOpen()) {
      const characters = screenplay && screenplay.id === lastLoadedScreenplay && !scenesFailed.value
        ? scenes.value.flatMap((scene) => scene.characters) : undefined
      writer.value = { screenplayId: screenplay?.id, filename: screenplay?.filename, source, characters }
    }
  } catch (error) {
    if (canOpen()) writerError.value = error instanceof Error ? error.message : 'Couldn’t open the screenplay.'
  } finally {
    writerLoading.value = false
  }
}

async function closeWriter() {
  if (await requestDraftLeave()) writer.value = undefined
}

function revisionWritten(screenplay: Screenplay) {
  writer.value = undefined
  selectNewRevision(screenplay)
}

async function runAnalysis() {
  const id = selectedId.value
  if (id === undefined || scriptBusy.value || loadingScenes.value || scenesFailed.value) return

  analyzing.value = true
  analysisError.value = ''
  analysisComplete.value = false
  try {
    const results = await analyzeScenes(id, lifetime.signal)
    if (lifetime.signal.aborted || selectedId.value !== id) return
    setScenes(results)
    analysisComplete.value = true
  } catch (error) {
    if (lifetime.signal.aborted || selectedId.value !== id) return
    analysisError.value = error instanceof TypeError
      ? 'Lost the connection during analysis. Refresh the page to check for saved results.'
      : `Couldn’t finish scene analysis. ${error instanceof Error ? error.message : 'Try again.'}`
    sceneRetry.value++
  } finally {
    analyzing.value = false
  }
}

watch(selectedId, () => {
  orderMode.value = false
  sceneQuery.value = ''
  sceneFilter.value = 'all'
  reorderError.value = ''
  analysisError.value = ''
  analysisComplete.value = false
  visitedShotScenes.value.clear()
  batchPlans.value.clear()
})

const listedScreenplayId = computed(() => screenplays.value.some((item) => item.id === selectedId.value)
  ? selectedId.value : undefined)
watch([listedScreenplayId, sceneRetry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  scenesFailed.value = false
  loadingScenes.value = id !== undefined
  if (id === undefined || id !== lastLoadedScreenplay) scenes.value = []
  if (id === undefined) return
  try {
    const result = await listScenes(id, controller.signal)
    if (!controller.signal.aborted) {
      lastLoadedScreenplay = id
      setScenes(result)
    }
  } catch {
    if (!controller.signal.aborted) scenesFailed.value = true
  } finally {
    if (!controller.signal.aborted) loadingScenes.value = false
  }
}, { immediate: true })

onMounted(loadScreenplays)
onMounted(() => window.addEventListener('keydown', onSceneNavigationKey))
onUnmounted(() => window.removeEventListener('keydown', onSceneNavigationKey))
</script>

<template>
  <section v-show="tool === 'screenplay'" class="screenplays" aria-labelledby="screenplays-heading">
    <h2 id="screenplays-heading">Screenplay</h2>
    <template v-if="writer && tool === 'screenplay'">
      <button type="button" class="quiet" @click="closeWriter">Back to screenplays</button>
      <ScreenplayWriter :project-id="projectId" v-bind="writer" @saved="revisionWritten" />
    </template>
    <p v-else-if="loading" role="status">Loading screenplays…</p>
    <div v-else-if="listFailed">
      <p role="alert">Couldn’t load screenplays.</p>
      <button type="button" @click="loadScreenplays">Retry</button>
    </div>
    <template v-else>
      <div class="script-toolbar">
        <button type="button" class="quiet" :disabled="scriptBusy || writerLoading" @click="openWriter()">New screenplay draft</button>
        <button v-if="selectedId !== undefined" type="button" class="quiet" :disabled="scriptBusy || writerLoading || loadingScenes"
          @click="openWriter(screenplays.find((script) => script.id === selectedId))">Write from selected revision</button>
      </div>
      <p v-if="writerLoading" role="status">Opening the screenplay…</p>
      <p v-if="writerError" role="alert">{{ writerError }}</p>
      <div v-if="screenplays.length" class="script-toolbar">
        <strong v-if="screenplays.length === 1">{{ screenplays[0].filename }}</strong>
        <template v-else>
          <input v-model="screenplayQuery" type="search" aria-label="Search screenplays" placeholder="Search screenplays" />
          <select id="selected-screenplay" aria-label="Current screenplay" :value="selectedId" :disabled="scriptBusy" @change="selectScreenplay">
            <option v-for="script in scriptOptions" :key="script.id" :value="script.id"
              :hidden="script.id !== selectedId && !visibleScreenplays.includes(script)">
              {{ script.label }}
            </option>
          </select>
        </template>
        <button type="button" class="analyze-scenes" :disabled="scriptBusy || loadingScenes || scenesFailed" @click="runAnalysis">
          {{ analyzing ? 'Analyzing…' : 'Analyze scenes' }}
        </button>
        <button type="button" class="revision-toggle" aria-controls="screenplay-upload" :aria-expanded="revisionOpen"
          :disabled="scriptBusy" @click="revisionOpen = !revisionOpen">Upload revision</button>
      </div>
      <p v-if="screenplayQuery && !visibleScreenplays.length" role="status">No matches. The current screenplay is still selected.</p>
      <form v-show="!screenplays.length || revisionOpen" id="screenplay-upload" @submit.prevent="upload">
        <label for="screenplay-file">{{ screenplays.length ? 'Revised screenplay' : 'Choose a screenplay' }}</label>
        <p id="screenplay-format" class="file-hint">PDF, DOCX or TXT.<span v-if="screenplays.length"> Your original stays unchanged.</span></p>
        <div class="form-row">
          <input
            id="screenplay-file"
            ref="fileInput"
            type="file"
            accept=".pdf,.docx,.txt"
            aria-describedby="screenplay-format"
            :disabled="scriptBusy"
            @change="selectFile"
          />
          <button :disabled="!file || scriptBusy">{{ screenplays.length ? 'Add revision' : 'Upload screenplay' }}</button>
        </div>
        <p v-if="uploading" role="status">Uploading screenplay…</p>
        <p v-if="uploadError" role="alert">{{ uploadError }}</p>
      </form>

      <ScreenplayComparison v-if="screenplays.length > 1" :project-id="projectId" :screenplays="scriptOptions" @copied="sceneRetry++; shotRefresh++" />
    </template>
  </section>

  <template v-if="tool !== 'export' && tool !== 'production'">
    <p v-if="analyzing" role="status">Analyzing scenes…</p>
    <p v-else-if="analysisComplete" role="status">Scene analysis complete.</p>
    <p v-if="analysisError" role="alert">{{ analysisError }}</p>
  </template>
  <section v-if="tool === 'production'" class="screenplays" aria-labelledby="production-heading">
    <h2 id="production-heading">Production</h2>
    <p v-if="loading" role="status">Loading screenplays…</p>
    <div v-else-if="listFailed">
      <p role="alert">Couldn’t load screenplays.</p>
      <button type="button" @click="loadScreenplays">Retry</button>
    </div>
    <template v-else-if="selectedId === undefined">
      <p>Upload a screenplay to start a shoot schedule.</p>
      <button type="button" @click="openScreenplay">Open Screenplay</button>
    </template>
    <template v-else>
      <label v-if="scriptOptions.length > 1" class="breakdown-script">
        Current screenplay
        <select :value="selectedId" :disabled="scriptBusy" @change="selectScreenplay">
          <option v-for="script in scriptOptions" :key="script.id" :value="script.id">{{ script.label }}</option>
        </select>
      </label>
      <p v-if="loadingScenes" role="status">Loading scenes…</p>
      <div v-else-if="scenesFailed">
        <p role="alert">Couldn’t load scenes.</p>
        <button type="button" @click="sceneRetry++">Retry</button>
      </div>
      <ProjectProduction v-else :key="selectedId" :screenplay-id="selectedId" :scenes="orderedScenes" />
    </template>
  </section>

  <h2 v-if="tool === 'storyboard'">Storyboard</h2>
  <template v-if="tool === 'animatic'">
    <h2>Animatic</h2>
    <label v-if="scriptOptions.length > 1" class="breakdown-script">
      Current screenplay
      <select :value="selectedId" :disabled="scriptBusy" @change="selectScreenplay">
        <option v-for="script in scriptOptions" :key="script.id" :value="script.id">{{ script.label }}</option>
      </select>
    </label>
  </template>
  <section v-if="tool === 'breakdown'" class="breakdown" aria-labelledby="breakdown-heading">
    <h2 id="breakdown-heading" ref="breakdownHeading" tabindex="-1">Breakdown</h2>
    <div class="breakdown-views" role="group" aria-label="Breakdown views">
      <button type="button" class="quiet" :aria-pressed="!bibleVisible" @click="showBreakdown('scene')">Scene breakdown</button>
      <button type="button" class="quiet" :aria-pressed="bibleVisible" @click="showBreakdown('bible')">Film Bible</button>
    </div>
    <p v-if="loading" role="status">Loading screenplays…</p>
    <div v-else-if="listFailed">
      <p role="alert">Couldn’t load screenplays.</p>
      <button type="button" @click="loadScreenplays">Retry</button>
    </div>
    <div v-else-if="!screenplays.length">
      <p>{{ bibleVisible ? 'Add entries now or open Screenplay to add a script.' : 'Add a screenplay to see its scene breakdown.' }}</p>
      <button type="button" @click="openScreenplay">Open Screenplay</button>
    </div>
    <label v-else-if="!bibleVisible && scriptOptions.length > 1" class="breakdown-script">
      Current screenplay
      <select :value="selectedId" :disabled="scriptBusy" @change="selectScreenplay">
        <option v-for="script in scriptOptions" :key="script.id" :value="script.id">{{ script.label }}</option>
      </select>
    </label>
    <FilmBible
      v-if="bibleVisible"
      :project-id="projectId"
      :initial-entry-id="bibleEntryId"
      :scripts="scriptOptions"
      :current="bibleCurrent"
      :navigation-disabled="scriptBusy"
      @open-scene="openBibleScene"
    />
  </section>
  <section v-if="(tool === 'shots' || tool === 'storyboard' || tool === 'animatic') && selectedId === undefined" class="screenplays">
    <h2 v-if="tool === 'shots'">Shot Planning</h2>
    <p v-if="loading" role="status">Loading screenplays…</p>
    <template v-else>
      <p v-if="listFailed" role="alert">Couldn’t load screenplays.</p>
      <p v-else-if="tool === 'storyboard'">Upload a screenplay and approve shots to start a storyboard.</p>
      <p v-else-if="tool === 'animatic'">Upload a screenplay and approve shots to start an animatic.</p>
      <p v-else>Upload a screenplay and analyze its scenes to start planning shots.</p>
      <button type="button" @click="openScreenplay">Open Screenplay</button>
    </template>
  </section>

  <section v-if="selectedId !== undefined"
    v-show="tool !== 'export' && tool !== 'production' && (tool !== 'screenplay' || !writer) && !bibleVisible"
    class="screenplays" aria-labelledby="scenes-heading">
    <h2 id="scenes-heading">Scenes</h2>
    <ScreenplayRegenerate
      v-show="tool === 'shots'"
      :key="selectedId"
      :screenplay-id="selectedId"
      :disabled="!constraintsReady || analyzing || uploading || loadingScenes || scenesFailed || !scenes.some((scene) => scene.analyzed) || !!shotBusyIds.size"
      @busy="batchRegenerating = $event"
      @regenerated="applyBatchPlans"
      @refresh="refreshSavedShots"
    />
    <p v-if="loadingScenes" role="status">Loading scenes…</p>
    <div v-else-if="scenesFailed">
      <p role="alert">Couldn’t load scenes.</p>
      <button type="button" @click="sceneRetry++">Retry</button>
    </div>
    <p v-else-if="!scenes.length">No scene headings found in this screenplay.</p>
    <div v-else class="scene-workspace">
      <div class="scene-browser">
        <div v-if="scenes.length > 1" class="scene-tools">
          <input id="scene-search" v-model="sceneQuery" type="search" aria-label="Search scenes" placeholder="Search headings or text" :disabled="editingOrder" />
          <select id="scene-filter" v-model="sceneFilter" aria-label="Filter scenes" :disabled="editingOrder">
            <option value="all">All scenes</option>
            <option value="analyzed">Analyzed</option>
            <option value="needs-analysis">Needs analysis</option>
          </select>
          <button v-if="sceneQuery || sceneFilter !== 'all'" type="button" @click="sceneQuery = ''; sceneFilter = 'all'">Clear filters</button>
          <button v-else-if="canEditOrder" type="button" :aria-pressed="editingOrder" @click="orderMode = !orderMode">{{ editingOrder ? 'Done' : 'Reorder' }}</button>
          <p v-if="editingOrder">Moves save immediately. Script numbers stay the same.</p>
          <p v-else-if="!visibleScenes.length" role="status">No matching scenes.</p>
          <p v-else-if="visibleIndex < 0" role="status">The selected scene is outside these results.</p>
          <p v-if="reorderError" role="alert">{{ reorderError }}</p>
        </div>
        <ol ref="sceneList" class="scene-list" aria-label="Scenes in director order">
          <li v-for="scene in visibleScenes" :key="scene.id">
            <button
              type="button"
              :aria-current="scene.id === sceneId ? 'true' : undefined"
              :aria-label="`Director order ${scenePosition(scene.id) + 1}, original scene ${scene.scene_number}: ${scene.heading}`"
              @click="selectScene(scene.id)"
            >
              <span><small>{{ scene.scene_number }}</small> {{ scene.heading }}</span>
            </button>
            <span v-if="editingOrder" class="scene-order-controls" role="group" :aria-label="`Reorder ${scene.heading}`">
              <button type="button" class="quiet" :title="`Move ${scene.heading} earlier in director order`" :aria-label="`Move scene ${scenePosition(scene.id) + 1} earlier`" :disabled="scriptBusy || scenePosition(scene.id) <= 0 || reorderingSceneId !== undefined" @click="reorderScene(scene, -1)">↑</button>
              <button type="button" class="quiet" :title="`Move ${scene.heading} later in director order`" :aria-label="`Move scene ${scenePosition(scene.id) + 1} later`" :disabled="scriptBusy || scenePosition(scene.id) === orderedScenes.length - 1 || reorderingSceneId !== undefined" @click="reorderScene(scene, 1)">↓</button>
            </span>
          </li>
        </ol>
      </div>
      <div v-if="selectedScene" class="scene-body">
        <header class="scene-heading">
          <h3 v-if="tool !== 'animatic'">Scene {{ selectedScene.scene_number }} · {{ selectedScene.heading }}</h3>
          <div v-if="scenes.length > 1" class="scene-navigation" role="group" aria-label="Quick scene navigation">
            <button type="button" aria-label="Previous scene" title="Previous scene (Alt + ←)" :disabled="visibleIndex <= 0" @click="navigateScene(-1)">←</button>
            <button type="button" aria-label="Next scene" title="Next scene (Alt + →)" :disabled="visibleIndex < 0 || visibleIndex === visibleScenes.length - 1" @click="navigateScene(1)">→</button>
          </div>
        </header>
        <div v-show="tool !== 'storyboard' && tool !== 'breakdown' && tool !== 'animatic'">
          <SceneLocationForm :key="selectedScene.id" :scene="selectedScene" :disabled="analyzing || batchRegenerating || !!shotBusyIds.size" @saved="sceneLocationSaved" />
        </div>
        <div v-if="tool === 'breakdown'" class="scene-breakdown">
          <dl class="scene-analysis">
            <dt>Location</dt>
            <dd>{{ !selectedScene.location_unresolved && selectedScene.main_location || 'Needs location review' }}</dd>
            <dt>Setting</dt>
            <dd>{{ selectedScene.setting === 'INT' ? 'Interior' : selectedScene.setting === 'EXT' ? 'Exterior' : 'Unknown' }}</dd>
            <dt>Time of day</dt>
            <dd>{{ selectedScene.time_of_day || 'Unknown' }}</dd>
            <dt>Characters</dt>
            <dd v-if="selectedScene.analyzed">
              {{ selectedScene.characters.join(', ') || 'None identified' }}
              <small v-if="selectedScene.characters.length">Unreviewed mentions</small>
            </dd>
            <dd v-else>
              <p>Analyze this screenplay to see character mentions.</p>
              <button type="button" @click="openScreenplay">Open Screenplay</button>
            </dd>
          </dl>
          <h4>Screenplay source</h4>
          <p class="scene-text">{{ selectedScene.raw_text || 'No source text for this scene.' }}</p>
          <BreakdownContextPreview
            v-if="!bibleVisible" :key="`context:${selectedScene.id}`" :project-id="projectId" :scene-id="selectedScene.id"
            :screenplay-id="selectedId" :scripts="scriptOptions" :scenes="orderedScenes" :revision="contextRevision"
            @open-bible="openBibleEntry" @open-workspace="openReviewWorkspace"
          />
          <SceneBreakdownLinks
            v-if="!bibleVisible" :key="selectedScene.id" :project-id="projectId" :scene="selectedScene"
            @open-bible="openBibleEntry" @changed="contextRevision++"
          />
        </div>
        <SceneStoryboard
          v-if="tool === 'storyboard'"
          :key="selectedScene.id"
          :project-id="projectId"
          :asset-revision="assetRevision"
          :scene-id="selectedScene.id"
          :updating="batchRegenerating || shotBusyIds.has(selectedScene.id)"
        />
        <SceneAnimatic
          v-if="tool === 'animatic'"
          :project-id="projectId"
          :asset-revision="assetRevision"
          :scene-id="selectedScene.id"
          :scenes="orderedScenes"
        />
        <div v-show="tool === 'screenplay'" ref="readingPane" class="tool-pane" @focusin="rememberPaneFocus('screenplay', $event)">
          <p v-if="selectedScene.raw_text" class="scene-text">{{ selectedScene.raw_text }}</p>
          <dl v-if="selectedScene.analyzed" class="scene-analysis">
            <dt>Characters</dt>
            <dd>{{ selectedScene.characters.join(', ') || 'None identified' }}</dd>
            <dt>Actions</dt>
            <dd v-if="selectedScene.actions.length">
              <ul>
                <li v-for="(action, index) in selectedScene.actions" :key="index">{{ action }}</li>
              </ul>
            </dd>
            <dd v-else>None identified</dd>
            <dt>Dialogue</dt>
            <dd v-if="selectedScene.dialogue.length">
              <ul>
                <li v-for="(line, index) in selectedScene.dialogue" :key="index">{{ line }}</li>
              </ul>
            </dd>
            <dd v-else>None identified</dd>
            <template v-if="selectedScene.narrative_context">
              <dt>Narrative context</dt>
              <dd>{{ selectedScene.narrative_context }}</dd>
            </template>
          </dl>
        </div>
        <div v-show="tool === 'shots'" ref="shotsPane" class="tool-pane" @focusin="rememberPaneFocus('shots', $event)">
          <p v-if="!selectedScene.analyzed">Analyze this screenplay in Screenplay before planning shots.</p>
          <SceneShots
            v-for="scene in shotScenes"
            :active="tool === 'shots' && scene.id === sceneId"
            :project-id="projectId"
            :editor-target="editorTarget"
            v-show="scene.id === sceneId"
            :key="scene.id"
            :scene-id="scene.id"
            :requested-plan-id="requestedShotPlan?.sceneId === scene.id ? requestedShotPlan.planId : undefined"
            :scene-characters="scene.characters"
            :scene-dialogue="scene.dialogue"
            :constraints-ready="constraintsReady"
            :inspector-open="inspectorOpen"
            :constraint-revision="workspace.constraintRevision + shotRefresh"
            :requires-establishing="scene.requires_establishing"
            :location-unresolved="scene.location_unresolved"
            :batch-busy="batchRegenerating || analyzing"
            :batch-result="batchPlans.get(scene.id)"
            @busy-state="setShotBusy(scene.id, $event)"
            @plan-request-handled="requestedShotPlan = undefined"
            @open-constraints="emit('open-constraints', $event)"
          />
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.screenplays:first-child { margin-block-end: var(--space-6); }
.screenplays > h2 { margin-block: 0 var(--space-4); }
.breakdown { margin-block-end: var(--space-4); }
.breakdown h2 { margin-block: 0 var(--space-3); }
.breakdown-views { display: flex; flex-wrap: wrap; gap: var(--space-2); margin-block-end: var(--space-4); }
.breakdown-views button[aria-pressed="true"] { background: var(--accent); color: white; border-color: var(--accent); }
.breakdown-script { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.breakdown-script select { max-width: 100%; padding: 6px; font: inherit; }
.scene-breakdown h4 { margin-block: var(--space-4) var(--space-2); }
.scene-breakdown small { display: block; }
.scene-breakdown dd p { margin-block: 0 var(--space-2); }
.file-hint { margin-block: 4px 0; font-size: .9rem; }
.script-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); }
.script-toolbar strong, .script-toolbar select { flex: 1 1 13rem; min-width: 0; }
.script-toolbar input { flex: 1 1 11rem; max-width: 16rem; }
.script-toolbar select { height: 46px; }
.revision-toggle { background: transparent; color: var(--text); border-color: var(--shell-line); }
.revision-toggle[aria-expanded="true"] { color: var(--accent); border-color: currentColor; }
#screenplay-upload { max-width: 44rem; margin-top: var(--space-4); }
select {
  font: inherit;
  max-width: 100%;
  width: fit-content;
  padding: 8px;
  border-radius: 8px;
}
.scene-workspace { display: grid; gap: var(--space-4); margin-top: var(--space-4); }
.scene-list { margin: 0; padding: 0; max-height: 16rem; overflow-y: auto; }
.scene-list > li {
  display: flex;
  align-items: center;
  gap: 4px;
  padding-block: 4px;
  border-bottom: 1px solid color-mix(in srgb, var(--text) 25%, transparent);
  overflow-wrap: anywhere;
}
.scene-browser { min-width: 0; }
.scene-heading, .scene-navigation { display: flex; align-items: center; gap: var(--space-2); }
.scene-heading { justify-content: space-between; margin-bottom: var(--space-3); }
.scene-heading h3 { margin: 0; }
.scene-tools { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: var(--space-2); margin-bottom: var(--space-2); }
.scene-tools input, .scene-tools p { grid-column: 1 / -1; margin: 0; }
.scene-tools select { width: 100%; }
.scene-tools :is(input, select, button), .scene-navigation button {
  background: var(--shell-surface);
  color: var(--text);
  border: 1px solid var(--shell-line);
  font-size: .9rem;
  padding: 7px 10px;
}
.scene-tools p { font-size: .875rem; }
.scene-navigation button { font-size: 1.1rem; padding-block: 4px; }
.scene-tools button[aria-pressed="true"], :is(.scene-browser, .scene-navigation) button:enabled:hover {
  color: var(--accent);
  border-color: currentColor;
}
.scene-list button {
  color: var(--text);
  background: transparent;
  text-align: start;
  padding: 8px;
}
.scene-list > li > button:first-child { display: flex; flex: 1; min-width: 0; }
.scene-order-controls { display: flex; gap: 2px; }
.scene-list small { display: inline-block; min-width: 2em; font-variant-numeric: tabular-nums; }
.scene-list button[aria-current] {
  background: var(--shell-surface);
  border-color: var(--accent);
  color: var(--accent);
}
.scene-body { min-width: 0; overflow-wrap: anywhere; }
.tool-pane { max-height: 55vh; overflow-y: auto; }
.scene-text { max-inline-size: 72ch; line-height: 1.6; white-space: pre-wrap; }
@container (min-width: 44rem) {
  .scene-workspace { grid-template-columns: minmax(15rem, 28%) minmax(0, 1fr); gap: var(--space-6); }
  .scene-list { max-height: clamp(13rem, 100dvh - 30rem, 55vh); }
}
.scene-analysis dt { font-weight: 700; }
.scene-analysis dd { margin: 4px 0 12px; }
</style>
