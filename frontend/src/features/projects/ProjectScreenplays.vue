<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import { useWorkspace, type ProjectTool } from '../../app/workspace'
import SceneShots from './SceneShots.vue'
import SceneLocationForm from './SceneLocationForm.vue'
import ScreenplayRegenerate from './ScreenplayRegenerate.vue'
import type { ScreenplayReplacementResult } from '../../services/shot-replacement'
import type { ShotList } from '../../services/shots'
import {
  analyzeScenes, listScenes, listScreenplays, uploadScreenplay, type Scene, type Screenplay,
} from '../../services/screenplays'

const props = defineProps<{ projectId: number; constraintsReady: boolean; inspectorOpen?: boolean }>()
const emit = defineEmits<{ 'open-constraints': [event: MouseEvent] }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())
const workspace = useWorkspace()
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const { screenplayId: selectedId, sceneId, tool } = storeToRefs(workspace)

const screenplays = ref<Screenplay[]>([])
const loading = ref(true)
const listFailed = ref(false)
const fileInput = ref<HTMLInputElement>()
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
const shotRefresh = ref(0)
const batchPlans = ref(new Map<number, ShotList>())
const visitedShotScenes = ref(new Set<number>())
const selectedScene = computed(() => scenes.value.find((scene) => scene.id === sceneId.value))
const shotScenes = computed(() => scenes.value.filter((scene) => scene.analyzed && visitedShotScenes.value.has(scene.id)))
const readingPane = ref<HTMLElement>()
const shotsPane = ref<HTMLElement>()
let lastLoadedScreenplay: number | undefined
const paneScroll = { screenplay: 0, shots: 0 }
const paneFocus: Partial<Record<ProjectTool, HTMLElement>> = {}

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
  const oldPane = previous === 'screenplay' ? readingPane.value : shotsPane.value
  if (oldPane) paneScroll[previous] = oldPane.scrollTop
  await nextTick()
  if (tool.value !== next) return
  const pane = next === 'screenplay' ? readingPane.value : shotsPane.value
  if (pane) pane.scrollTop = paneScroll[next]
  const target = paneFocus[next]
  if (target?.isConnected && target.getClientRects().length) target.focus({ preventScroll: true })
})

function rememberPaneFocus(view: ProjectTool, event: FocusEvent) {
  if (event.target instanceof HTMLElement) paneFocus[view] = event.target
}

function setScenes(result: Scene[]) {
  scenes.value = result
  if (!result.some((scene) => scene.id === sceneId.value)) sceneId.value = result[0]?.id
  const currentIds = new Set(result.map((scene) => scene.id))
  for (const id of visitedShotScenes.value) {
    if (!currentIds.has(id)) visitedShotScenes.value.delete(id)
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
  if (id !== selectedId.value && await requestDraftLeave()) selectedId.value = id
}

async function selectScene(id: number) {
  if (id !== sceneId.value && await requestDraftLeave()) sceneId.value = id
}

async function upload() {
  if (!file.value || uploading.value || analyzing.value || batchRegenerating.value || shotBusyIds.value.size) return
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
    screenplays.value.push(screenplay)
    selectedId.value = screenplay.id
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

async function runAnalysis() {
  const id = selectedId.value
  if (id === undefined || analyzing.value || uploading.value || loadingScenes.value || batchRegenerating.value || shotBusyIds.value.size) return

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
  analysisError.value = ''
  analysisComplete.value = false
  sceneId.value = undefined
  visitedShotScenes.value.clear()
  batchPlans.value.clear()
})

watch([selectedId, sceneRetry], async ([id], _, onCleanup) => {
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
</script>

<template>
  <section v-show="tool === 'screenplay'" class="screenplays" aria-labelledby="screenplays-heading">
    <h2 id="screenplays-heading">Screenplays</h2>
    <p v-if="loading" role="status">Loading screenplays…</p>
    <div v-else-if="listFailed">
      <p role="alert">Couldn’t load screenplays.</p>
      <button type="button" @click="loadScreenplays">Retry</button>
    </div>
    <template v-else>
      <form @submit.prevent="upload">
        <label for="screenplay-file">Screenplay file</label>
        <p id="screenplay-format" class="file-hint">PDF, DOCX or TXT</p>
        <div class="form-row">
          <input
            id="screenplay-file"
            ref="fileInput"
            type="file"
            accept=".pdf,.docx,.txt"
            aria-describedby="screenplay-format"
            :disabled="uploading || analyzing || batchRegenerating || !!shotBusyIds.size"
            @change="selectFile"
          />
          <button :disabled="!file || uploading || analyzing || batchRegenerating || !!shotBusyIds.size">Upload screenplay</button>
        </div>
        <p v-if="uploading" role="status">Uploading screenplay…</p>
        <p v-if="uploadError" role="alert">{{ uploadError }}</p>
      </form>

      <p v-if="!screenplays.length">No screenplays in this project yet.</p>
      <div v-else class="screenplay-select">
        <label for="selected-screenplay">View scenes from</label>
        <select id="selected-screenplay" :value="selectedId" :disabled="analyzing || uploading || batchRegenerating || !!shotBusyIds.size" @change="selectScreenplay">
          <option v-for="screenplay in screenplays" :key="screenplay.id" :value="screenplay.id">
            {{ screenplay.filename }}
          </option>
        </select>
      </div>
    </template>
  </section>

  <section v-if="tool === 'shots' && selectedId === undefined" class="screenplays" aria-labelledby="no-shot-scenes">
    <h2 id="no-shot-scenes">Shot Planning</h2>
    <p v-if="loading" role="status">Loading screenplays…</p>
    <template v-else>
      <p v-if="listFailed" role="alert">Couldn’t load screenplays.</p>
      <p v-else>Upload a screenplay and analyze its scenes to start planning shots.</p>
      <button type="button" @click="workspace.openTool('screenplay')">Open Screenplay</button>
    </template>
  </section>

  <section v-if="selectedId !== undefined" class="screenplays" aria-labelledby="scenes-heading">
    <h2 id="scenes-heading">Scenes</h2>
    <button
      v-show="tool === 'screenplay'"
      type="button"
      :disabled="analyzing || uploading || loadingScenes || scenesFailed || batchRegenerating || !!shotBusyIds.size"
      @click="runAnalysis"
    >
      Analyze scenes
    </button>
    <ScreenplayRegenerate
      v-show="tool === 'shots'"
      :key="selectedId"
      :screenplay-id="selectedId"
      :disabled="!constraintsReady || analyzing || uploading || loadingScenes || scenesFailed || !scenes.some((scene) => scene.analyzed) || !!shotBusyIds.size"
      @busy="batchRegenerating = $event"
      @regenerated="applyBatchPlans"
      @refresh="refreshSavedShots"
    />
    <p v-if="analyzing" role="status">Analyzing this screenplay with the local model. This can take a while.</p>
    <p v-else-if="analysisComplete" role="status">Scene analysis complete.</p>
    <p v-if="analysisError" role="alert">{{ analysisError }}</p>
    <p v-if="loadingScenes" role="status">Loading scenes…</p>
    <div v-else-if="scenesFailed">
      <p role="alert">Couldn’t load scenes.</p>
      <button type="button" @click="sceneRetry++">Retry</button>
    </div>
    <p v-else-if="!scenes.length">No scene headings found in this screenplay.</p>
    <div v-else class="scene-workspace">
      <ol class="scene-list" aria-label="Scenes">
        <li v-for="scene in scenes" :key="scene.id" :value="scene.scene_number">
          <button
            type="button"
            :aria-current="scene.id === sceneId ? 'true' : undefined"
            @click="selectScene(scene.id)"
          >
            {{ scene.heading }}
          </button>
        </li>
      </ol>
      <div v-if="selectedScene" class="scene-body">
        <h3>Scene {{ selectedScene.scene_number }} · {{ selectedScene.heading }}</h3>
        <SceneLocationForm :key="selectedScene.id" :scene="selectedScene" :disabled="analyzing || batchRegenerating || !!shotBusyIds.size" @saved="sceneLocationSaved" />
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
            v-show="scene.id === sceneId"
            :key="scene.id"
            :scene-id="scene.id"
            :constraints-ready="constraintsReady"
            :inspector-open="inspectorOpen"
            :constraint-revision="workspace.constraintRevision + shotRefresh"
            :requires-establishing="scene.requires_establishing"
            :location-unresolved="scene.location_unresolved"
            :batch-busy="batchRegenerating || analyzing"
            :batch-result="batchPlans.get(scene.id)"
            @busy-state="setShotBusy(scene.id, $event)"
            @open-constraints="emit('open-constraints', $event)"
          />
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.screenplays { margin-block-start: 32px; }
.file-hint { margin-block: 4px 0; }
.screenplay-select {
  display: grid;
  gap: 8px;
  margin-block-start: 24px;
}
select {
  font: inherit;
  max-width: 100%;
  width: fit-content;
  padding: 8px;
  border-radius: 8px;
}
.scene-workspace { display: grid; gap: 16px; }
.scene-list { margin: 0; padding-inline-start: 2em; max-height: 16rem; overflow-y: auto; }
.scene-list > li {
  padding-block: 4px;
  border-bottom: 1px solid color-mix(in srgb, var(--text) 25%, transparent);
  overflow-wrap: anywhere;
}
.scene-list > li::marker {
  font-family: ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
}
.scene-list button {
  color: var(--text);
  background: transparent;
  text-align: start;
  width: 100%;
}
.scene-list button[aria-current] {
  border-color: var(--accent);
  color: var(--accent);
}
.scene-body { min-width: 0; overflow-wrap: anywhere; }
.tool-pane { max-height: 55vh; overflow-y: auto; }
.scene-text { white-space: pre-wrap; }
@media (min-width: 760px) {
  .scene-workspace { grid-template-columns: minmax(9rem, 1fr) minmax(0, 2fr); }
  .scene-list { max-height: 55vh; }
}
.scene-analysis dt { font-weight: 700; }
.scene-analysis dd { margin: 4px 0 12px; }
</style>
