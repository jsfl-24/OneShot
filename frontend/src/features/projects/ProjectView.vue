<script setup lang="ts">
import { inject, nextTick, onActivated, onDeactivated, provide, ref, watch } from 'vue'
import { onBeforeRouteLeave, RouterLink } from 'vue-router'
import ControlIcon from '../../components/ControlIcon.vue'
import { draftAutosaveKey, requestDraftLeaveKey } from '../../app/draftAutosave'
import { useWorkspace } from '../../app/workspace'
import { projectKey, readLibraryState, writeLibraryState } from '../../app/projectLibraryState'
import { downloadApprovedShots, getProject, type ApprovedShotExportFormat, type Project } from '../../services/projects'
import ProjectScreenplays from './ProjectScreenplays.vue'
import ProjectConstraints from './ProjectConstraints.vue'
import ProjectAssetsDialog from './ProjectAssetsDialog.vue'
import ProjectSettingsDialog from './ProjectSettingsDialog.vue'
import { recoveryProjectScope } from './useRecoveryDraft'

const props = defineProps<{ id: string; nameOverride?: string }>()
const emit = defineEmits<{ 'project-updated': [project: Project] }>()
const workspace = useWorkspace()
const draftAutosave = inject(draftAutosaveKey)
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const project = ref<Project>()
provide(recoveryProjectScope, () => `workspace:${project.value?.id}:${project.value?.created_at ?? ''}:`)
const archivedProject = ref<Project>()
const failed = ref(false)
const exporting = ref<ApprovedShotExportFormat>()
const exportError = ref('')
const constraintsReady = ref(false)
const screenplays = ref<InstanceType<typeof ProjectScreenplays>>()
const constraintScope = ref<'project' | 'scene'>('project')
const inspectorOpen = ref(false)
const inspectorPinned = ref(false)
const inspector = ref<HTMLElement>()
const shotInspector = ref<HTMLElement>()
const inspectorButton = ref<HTMLButtonElement>()
const settingsButton = ref<HTMLButtonElement>()
const assetsButton = ref<HTMLButtonElement>()
const assetsDialog = ref<InstanceType<typeof ProjectAssetsDialog>>()
const assetRevision = ref(0)
const settingsDialog = ref<InstanceType<typeof ProjectSettingsDialog>>()
let inspectorTrigger: HTMLElement | null = null
let sceneSummary: HTMLElement | null = null
let inspectorUsed = false
let projectScroll = 0
let projectFocus: HTMLElement | null = null
const main = ref<HTMLElement>()

async function navigateHistory(direction: 'back' | 'forward') {
  if (await requestDraftLeave()) workspace[direction]()
}

async function exportShots(format: ApprovedShotExportFormat) {
  const id = project.value?.id
  if (id === undefined || exporting.value || draftAutosave?.busy()) return
  exporting.value = format
  exportError.value = ''
  try {
    await downloadApprovedShots(id, format)
  } catch (error) {
    if (project.value?.id === id) {
      exportError.value = error instanceof Error ? error.message : 'Couldn’t export approved shots.'
    }
  } finally {
    exporting.value = undefined
  }
}

function rememberProjectPosition() {
  projectScroll = window.scrollY
  projectFocus = document.activeElement instanceof HTMLElement && main.value?.contains(document.activeElement)
    ? document.activeElement
    : null
}

onBeforeRouteLeave(rememberProjectPosition)

onDeactivated(() => {
  window.scrollTo(0, 0)
})

onActivated(async () => {
  await nextTick()
  if (projectFocus?.isConnected && projectFocus.getClientRects().length) {
    projectFocus.focus({ preventScroll: true })
  }
  window.scrollTo(0, projectScroll)
})

function setEditState(dirty: boolean, saving: boolean) {
  workspace.constraintsDirty = dirty
  workspace.constraintsSaving = saving
}

function showInspectorForReview() {
  if (!inspectorUsed) inspectorOpen.value = true
}

async function openInspector(event?: MouseEvent) {
  const trigger = event?.currentTarget ?? settingsButton.value
  if (trigger !== inspectorButton.value) constraintScope.value = 'project'
  inspectorTrigger = trigger instanceof HTMLElement ? trigger : null
  sceneSummary = main.value?.querySelector('[aria-current="true"]') ?? null
  inspectorUsed = true
  inspectorOpen.value = true
  await nextTick()
  inspector.value?.querySelector<HTMLElement>('#constraints-heading')?.focus()
}

function updateDetails(updated: Project) {
  if (project.value?.id !== updated.id) return
  project.value = updated
  emit('project-updated', updated)
}

async function closeInspector() {
  inspectorUsed = true
  inspectorOpen.value = false
  inspectorPinned.value = false
  await nextTick()
  const target = [inspectorTrigger, sceneSummary, inspectorButton.value]
    .find((element) => element?.isConnected && !element.closest('[hidden], [style*="display: none"]'))
  target?.focus()
}

function restorePosition(result: Project) {
  const key = projectKey(result)
  const saved = readLibraryState(`position:${key}`) as Record<string, unknown> | null
  if (Number.isSafeInteger(saved?.screenplayId) && Number(saved?.screenplayId) > 0) {
    workspace.screenplayId = Number(saved?.screenplayId)
  }
  if (workspace.screenplayId && Number.isSafeInteger(saved?.sceneId) && Number(saved?.sceneId) > 0) {
    workspace.sceneId = Number(saved?.sceneId)
  }
  if (saved?.tool === 'breakdown' || saved?.tool === 'shots' || saved?.tool === 'storyboard'
    || saved?.tool === 'animatic' || saved?.tool === 'production' || saved?.tool === 'export') {
    workspace.openTool(saved.tool)
  }
  writeLibraryState('last-opened', key)
}

watch(() => workspace.tool, () => {
  if (!inspectorPinned.value) inspectorOpen.value = false
})

watch(() => [workspace.screenplayId, workspace.sceneId, workspace.tool], () => {
  if (!project.value || String(project.value.id) !== workspace.projectId) return
  writeLibraryState(`position:${projectKey(project.value)}`, {
    screenplayId: workspace.screenplayId, sceneId: workspace.sceneId, tool: workspace.tool,
  })
})

watch(() => props.id, async (id, _previous, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  workspace.openProject(id)
  projectScroll = 0
  projectFocus = null
  project.value = undefined
  archivedProject.value = undefined
  failed.value = false
  exportError.value = ''
  constraintsReady.value = false
  constraintScope.value = 'project'
  inspectorOpen.value = false
  inspectorPinned.value = false
  inspectorUsed = false
  inspectorTrigger = null
  sceneSummary = null
  try {
    const result = await getProject(id, controller.signal)
    if (controller.signal.aborted) return
    if (result.archived_at) {
      archivedProject.value = result
      workspace.$reset()
    } else {
      restorePosition(result)
      project.value = result
    }
  } catch {
    if (!controller.signal.aborted) failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <main ref="main" class="page project-page" :class="{ 'with-inspector': inspectorOpen }">
    <template v-if="project">
      <header class="project-header">
        <div class="history-controls" role="group" aria-label="Workspace history">
          <button class="icon-control" type="button" aria-label="Back" :disabled="!workspace.canGoBack" @click="navigateHistory('back')">
            <ControlIcon name="back" /><span class="icon-label" aria-hidden="true"><span>Back</span></span>
          </button>
          <button class="icon-control" type="button" aria-label="Forward" :disabled="!workspace.canGoForward" @click="navigateHistory('forward')">
            <ControlIcon name="forward" /><span class="icon-label" aria-hidden="true"><span>Forward</span></span>
          </button>
        </div>
        <h1>{{ nameOverride ?? project.name }}</h1>
        <div class="project-header-actions">
          <button ref="assetsButton" type="button" aria-haspopup="dialog"
            @click="assetsButton && assetsDialog?.open(assetsButton)">Assets</button>
          <button
            ref="inspectorButton"
            type="button"
            title="Review project defaults and scene overrides"
            aria-controls="production-constraints"
            :aria-expanded="inspectorOpen"
            @click="inspectorOpen ? closeInspector() : openInspector($event)"
          >
            <span aria-hidden="true">≡</span> Production constraints
          </button>
          <button ref="settingsButton" type="button" title="Edit project details and open defaults" @click="settingsButton && settingsDialog?.open(settingsButton)">
            <span aria-hidden="true">⚙︎</span> Project settings
          </button>
        </div>
      </header>
      <ProjectAssetsDialog
        :key="project.id" ref="assetsDialog" :project-id="project.id"
        :screenplay-id="workspace.screenplayId" :scene-id="workspace.sceneId"
        @changed="assetRevision++"
      />
      <ProjectSettingsDialog
        :key="project.id"
        ref="settingsDialog"
        :project="{ ...project, name: nameOverride ?? project.name }"
        @updated="updateDetails"
        @defaults="openInspector()"
      />
      <p v-if="project.description">{{ project.description }}</p>
      <div class="project-workspace">
        <div ref="inspector" class="inspector">
          <div ref="shotInspector" class="shot-inspector"></div>
          <ProjectConstraints
            v-show="inspectorOpen"
            @keydown.esc.stop="closeInspector"
            :key="`constraints-${project.id}`"
            v-model:pinned="inspectorPinned"
            v-model:scope="constraintScope"
            :scene-number="screenplays?.sceneNumber"
            :project-id="project.id"
            :scene-id="workspace.sceneId"
            @readiness="constraintsReady = $event"
            @edit-state="setEditState"
            @review-needed="showInspectorForReview"
            @saved="workspace.constraintRevision++"
            @close="closeInspector"
          />
        </div>
        <div class="project-content">
          <section v-if="workspace.tool === 'export'" class="project-export" aria-labelledby="export-heading">
            <h2 id="export-heading">Export</h2>
            <p>Download approved shots from all project scenes in playback order.</p>
            <div class="export-actions">
              <button type="button" :disabled="!!exporting || draftAutosave?.busy()" @click="exportShots('csv')">Download CSV</button>
              <button type="button" :disabled="!!exporting || draftAutosave?.busy()" @click="exportShots('pdf')">Download PDF</button>
              <button type="button" :disabled="!!exporting || draftAutosave?.busy()" @click="exportShots('xlsx')">Download XLSX</button>
            </div>
            <p v-if="exporting" role="status">Preparing {{ exporting.toUpperCase() }}…</p>
            <p v-if="exportError" role="alert">{{ exportError }}</p>
          </section>
          <ProjectScreenplays
            :editor-target="shotInspector"
            ref="screenplays"
            :key="`screenplays-${project.id}`"
            :project-id="project.id"
            :constraints-ready="constraintsReady"
            :asset-revision="assetRevision"
            :inspector-open="inspectorOpen"
            @open-constraints="openInspector"
          />
        </div>
      </div>
    </template>
    <template v-else-if="archivedProject">
      <h1>{{ archivedProject.name }}</h1>
      <p>This project is archived. Restore it from the Projects library to open it.</p>
      <RouterLink to="/">Back to Projects</RouterLink>
    </template>
    <p v-else-if="failed" role="alert">Couldn’t open this project.</p>
    <p v-else role="status">Opening project…</p>
  </main>
</template>

<style scoped>
.project-page {
  box-sizing: border-box;
  max-width: 90rem;
  padding-block: var(--space-6);
  overflow-wrap: anywhere;
}
.project-header {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-3) var(--space-4);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--shell-line);
}
.project-header h1 { flex: 1 1 14rem; margin: 0; font-size: clamp(1.5rem, 2vw, 2rem); }
.project-header-actions, .history-controls { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.project-header button {
  color: var(--text);
  background: transparent;
  border-color: var(--shell-line);
  font-size: .875rem;
  padding: 7px 10px;
}
.project-header button:enabled:hover { background: var(--shell-surface); }
.project-header button[aria-expanded="true"] { color: var(--accent); border-color: currentColor; }
.project-export h2 { margin-block: 0 var(--space-4); }
.export-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.project-workspace { display: grid; gap: var(--space-6); margin-top: var(--space-6); }
.project-content, .inspector { min-width: 0; }
.project-page:not(.with-inspector) .inspector:has(.shot-inspector:empty) { display: none; }
.with-inspector .shot-inspector:not(:empty) { margin-bottom: var(--space-4); }
.project-content { container-type: inline-size; }
@media (min-width: 900px) {
  .project-page:is(.with-inspector, :has(.shot-inspector:not(:empty))) .project-workspace {
    grid-template-columns: minmax(0, 1fr) clamp(20rem, 30vw, 23rem);
    align-items: start;
  }
  .project-content { grid-area: 1 / 1; }
  .inspector:has(.shot-inspector:not(:empty)) {
    max-height: min(65dvh, 100dvh - var(--app-bar-height) - var(--workspace-dock-clearance) - 10rem);
    scroll-padding-bottom: 4rem;
  }
  .inspector {
    grid-area: 1 / 2;
    position: sticky;
    top: calc(var(--app-bar-height) + 16px);
    max-height: calc(100dvh - var(--app-bar-height) - var(--workspace-dock-clearance) - 16px);
    overflow: auto;
    scrollbar-gutter: stable;
  }
}
</style>
