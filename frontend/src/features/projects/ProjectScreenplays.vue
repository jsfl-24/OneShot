<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import SceneShots from './SceneShots.vue'
import {
  analyzeScenes, listScenes, listScreenplays, uploadScreenplay, type Scene, type Screenplay,
} from '../../services/screenplays'

const props = defineProps<{ projectId: number; constraintsReady: boolean; inspectorOpen?: boolean }>()
const emit = defineEmits<{ 'open-constraints': [event: MouseEvent] }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const screenplays = ref<Screenplay[]>([])
const selectedId = ref<number>()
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
const openedScenes = ref(new Set<number>())

function trackOpenedScene(sceneId: number, event: Event) {
  if (event.currentTarget instanceof HTMLDetailsElement && event.currentTarget.open) {
    openedScenes.value.add(sceneId)
  }
}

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

async function upload() {
  if (!file.value || uploading.value || analyzing.value) return
  if (!/\.(pdf|docx|txt)$/i.test(file.value.name)) {
    uploadError.value = 'Choose a PDF, DOCX or TXT file.'
    return
  }
  uploading.value = true
  uploadError.value = ''
  try {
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
  if (id === undefined || analyzing.value || uploading.value || loadingScenes.value) return

  analyzing.value = true
  analysisError.value = ''
  analysisComplete.value = false
  try {
    const results = await analyzeScenes(id, lifetime.signal)
    if (lifetime.signal.aborted || selectedId.value !== id) return
    scenes.value = results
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
  openedScenes.value.clear()
})

watch([selectedId, sceneRetry], async ([id], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  scenes.value = []
  scenesFailed.value = false
  loadingScenes.value = id !== undefined
  if (id === undefined) return
  try {
    const result = await listScenes(id, controller.signal)
    if (!controller.signal.aborted) scenes.value = result
  } catch {
    if (!controller.signal.aborted) scenesFailed.value = true
  } finally {
    if (!controller.signal.aborted) loadingScenes.value = false
  }
})

onMounted(loadScreenplays)
</script>

<template>
  <section class="screenplays" aria-labelledby="screenplays-heading">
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
            :disabled="uploading || analyzing"
            @change="selectFile"
          />
          <button :disabled="!file || uploading || analyzing">Upload screenplay</button>
        </div>
        <p v-if="uploading" role="status">Uploading screenplay…</p>
        <p v-if="uploadError" role="alert">{{ uploadError }}</p>
      </form>

      <p v-if="!screenplays.length">No screenplays in this project yet.</p>
      <div v-else class="screenplay-select">
        <label for="selected-screenplay">View scenes from</label>
        <select id="selected-screenplay" v-model="selectedId" :disabled="analyzing">
          <option v-for="screenplay in screenplays" :key="screenplay.id" :value="screenplay.id">
            {{ screenplay.filename }}
          </option>
        </select>
      </div>
    </template>
  </section>

  <section v-if="selectedId !== undefined" class="screenplays" aria-labelledby="scenes-heading">
    <h2 id="scenes-heading">Scenes</h2>
    <button
      type="button"
      :disabled="analyzing || uploading || loadingScenes || scenesFailed"
      @click="runAnalysis"
    >
      Analyze scenes
    </button>
    <p v-if="analyzing" role="status">Analyzing this screenplay with the local model. This can take a while.</p>
    <p v-else-if="analysisComplete" role="status">Scene analysis complete.</p>
    <p v-if="analysisError" role="alert">{{ analysisError }}</p>
    <p v-if="loadingScenes" role="status">Loading scenes…</p>
    <div v-else-if="scenesFailed">
      <p role="alert">Couldn’t load scenes.</p>
      <button type="button" @click="sceneRetry++">Retry</button>
    </div>
    <p v-else-if="!scenes.length">No scene headings found in this screenplay.</p>
    <ol v-else class="scene-list">
      <li v-for="scene in scenes" :key="scene.id" :value="scene.scene_number">
        <details v-if="scene.analyzed" @toggle="trackOpenedScene(scene.id, $event)">
          <summary>{{ scene.heading }}</summary>
          <dl class="scene-analysis">
            <dt>Characters</dt>
            <dd>{{ scene.characters.join(', ') || 'None identified' }}</dd>
            <dt>Actions</dt>
            <dd v-if="scene.actions.length">
              <ul>
                <li v-for="(action, index) in scene.actions" :key="index">{{ action }}</li>
              </ul>
            </dd>
            <dd v-else>None identified</dd>
            <dt>Dialogue</dt>
            <dd v-if="scene.dialogue.length">
              <ul>
                <li v-for="(line, index) in scene.dialogue" :key="index">{{ line }}</li>
              </ul>
            </dd>
            <dd v-else>None identified</dd>
            <template v-if="scene.narrative_context">
              <dt>Narrative context</dt>
              <dd>{{ scene.narrative_context }}</dd>
            </template>
          </dl>
          <SceneShots
            v-if="openedScenes.has(scene.id)"
            :scene-id="scene.id"
            :constraints-ready="constraintsReady"
            :inspector-open="inspectorOpen"
            @open-constraints="emit('open-constraints', $event)"
          />
        </details>
        <template v-else>{{ scene.heading }}</template>
      </li>
    </ol>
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
.scene-list { padding-inline-start: 2em; }
.scene-list > li {
  padding-block: 12px;
  border-bottom: 1px solid color-mix(in srgb, var(--text) 25%, transparent);
  overflow-wrap: anywhere;
}
.scene-list > li::marker {
  font-family: ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
}
summary { cursor: pointer; }
.scene-analysis dt { font-weight: 700; }
.scene-analysis dd { margin: 4px 0 12px; }
</style>
