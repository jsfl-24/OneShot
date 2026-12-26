<script setup lang="ts">
import { computed, onActivated, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { projectKey, readLibraryState, writeLibraryState } from '../../app/projectLibraryState'
import ProjectActionDialog from './ProjectActionDialog.vue'
import {
  downloadProjectBackup, listProjects, restoreProjectBackup, type CatalogProject, type Project,
} from '../../services/projects'

const props = defineProps<{
  createdProjects?: Project[]
  activeProjectId?: string
  constraintsSaving?: boolean
}>()
const emit = defineEmits<{
  'new-project': [event: MouseEvent]
  updated: [project: Project, archiveChanged: boolean]
  deleted: [id: number]
  duplicated: [project: Project]
}>()
const projects = ref<CatalogProject[]>([])
const loading = ref(true)
const loadFailed = ref(false)
const search = ref('')
const filter = ref<'all' | 'recent' | 'archived'>('all')
const actionMessage = ref('')
const backupError = ref('')
const backupBusy = ref(false)
const backupFile = ref<HTMLInputElement>()
const savedPins = readLibraryState('pinned')
const pinned = ref(new Set<string>(Array.isArray(savedPins)
  ? savedPins.filter((key): key is string => typeof key === 'string') : []))
const lastOpened = ref(readLibraryState('last-opened'))
const sort = ref<'updated' | 'name'>('updated')
const view = ref<'grid' | 'list'>('grid')
const actions = ref<InstanceType<typeof ProjectActionDialog>>()
let firstActivation = true
let loadAttempt = 0

const catalog = computed(() => [
  ...projects.value,
  ...(props.createdProjects ?? []).filter((project) => !projects.value.some((item) => item.id === project.id)),
])
const resumeProject = computed(() => catalog.value.find((project) =>
  !project.archived_at && projectKey(project) === lastOpened.value))

function togglePin(project: Project) {
  const key = projectKey(project)
  if (!pinned.value.delete(key)) pinned.value.add(key)
  writeLibraryState('pinned', [...pinned.value])
}

const number = new Intl.NumberFormat()
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

function timestamp(value?: string) {
  if (!value) return 0
  const utc = /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`
  return Date.parse(utc) || 0
}

const displayProjects = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  const cutoff = Date.now() - 7 * 24 * 60 * 60 * 1000
  return catalog.value
    .filter((item) => filter.value === 'archived' ? !!item.archived_at : !item.archived_at)
    .filter((item) => filter.value !== 'recent' || timestamp(item.updated_at) >= cutoff)
    .filter((item) => !query || item.name.toLocaleLowerCase().includes(query))
    .sort((a, b) => {
      const pinOrder = Number(pinned.value.has(projectKey(b))) - Number(pinned.value.has(projectKey(a)))
      if (filter.value !== 'archived' && pinOrder) return pinOrder
      return sort.value === 'name'
        ? a.name.localeCompare(b.name) || a.id - b.id
        : timestamp(b.updated_at) - timestamp(a.updated_at) || b.id - a.id
    })
})

function stage(project: CatalogProject) {
  if (project.shot_count) return 'Shot Planning'
  if (!project.screenplay_count) return 'Script'
  if (!project.scene_count || project.analyzed_scene_count < project.scene_count) return 'Scenes'
  return 'Constraints'
}

function hasSummary(project: Project): project is CatalogProject {
  return 'scene_count' in project && typeof project.scene_count === 'number'
}

async function load() {
  const attempt = ++loadAttempt
  loading.value = true
  loadFailed.value = false
  try {
    const result = await listProjects()
    if (attempt === loadAttempt) projects.value = result
  } catch {
    if (attempt === loadAttempt) loadFailed.value = true
  } finally {
    if (attempt === loadAttempt) loading.value = false
  }
}

function isCurrentProject(project: Project) {
  return props.activeProjectId === String(project.id)
}

function openAction(
  project: Project,
  action: Parameters<InstanceType<typeof ProjectActionDialog>['open']>[1],
  event: MouseEvent,
) {
  if ((action === 'archive' || action === 'delete') && isCurrentProject(project) && props.constraintsSaving) return
  const menu = (event.currentTarget as HTMLElement).closest('details')
  if (menu) menu.open = false
  actions.value?.open(
    project, action, menu?.querySelector('summary') ?? null,
    action === 'archive' && isCurrentProject(project),
  )
}

function closeActions(event: Event) {
  const menu = (event.currentTarget as HTMLElement).closest('details')
  if (menu?.open) {
    if (event instanceof FocusEvent && menu.contains(event.relatedTarget as Node | null)) return
    menu.open = false
    if (!(event instanceof FocusEvent)) menu.querySelector('summary')?.focus()
  }
}

function positionActions(event: Event) {
  const menu = event.currentTarget as HTMLDetailsElement
  if (menu.open) menu.classList.toggle('above', menu.getBoundingClientRect().top > window.innerHeight / 2)
}

function updated(project: Project) {
  const wasArchived = catalog.value.find((item) => item.id === project.id)?.archived_at
  loadAttempt++
  loading.value = false
  projects.value = projects.value.map((item) => item.id === project.id ? { ...item, ...project } : item)
  emit('updated', project, !!wasArchived !== !!project.archived_at)
  if (!wasArchived && project.archived_at) actionMessage.value = `Archived ${project.name}.`
  else if (wasArchived && !project.archived_at) actionMessage.value = `Restored ${project.name}.`
  else actionMessage.value = `Renamed project to ${project.name}.`
}

function duplicated(project: Project) {
  emit('duplicated', project)
  filter.value = 'all'
  search.value = ''
  actionMessage.value = `Created ${project.name}.`
  void load()
}

async function runBackupAction(action: () => Promise<void>) {
  if (backupBusy.value) return
  backupBusy.value = true
  backupError.value = ''
  actionMessage.value = ''
  try {
    await action()
  } catch (error) {
    backupError.value = error instanceof Error ? error.message : 'The backup action failed.'
  } finally {
    backupBusy.value = false
  }
}

function backUp(project: Project) {
  return runBackupAction(async () => {
    await downloadProjectBackup(project.id)
    actionMessage.value = `Downloaded backup for ${project.name}.`
  })
}

function restoreBackup(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  return runBackupAction(async () => {
    const copy = await restoreProjectBackup(file)
    duplicated(copy)
    actionMessage.value = `Restored ${copy.name} as a separate project.`
  })
}

function deleted(id: number) {
  loadAttempt++
  loading.value = false
  projects.value = projects.value.filter((project) => project.id !== id)
  emit('deleted', id)
}

onMounted(load)
onActivated(() => {
  lastOpened.value = readLibraryState('last-opened')
  if (!firstActivation) void load()
  firstActivation = false
})
</script>

<template>
  <main class="project-manager">
    <aside class="catalog-sidebar" aria-label="Project library">
      <nav aria-label="Project collections">
        <button type="button" :aria-pressed="filter === 'all'" @click="filter = 'all'">All projects</button>
        <button type="button" :aria-pressed="filter === 'recent'" @click="filter = 'recent'">Recent</button>
        <button type="button" :aria-pressed="filter === 'archived'" @click="filter = 'archived'">Archived</button>
      </nav>
      <p class="local-workspace">Local workspace</p>
    </aside>

    <section class="catalog" aria-labelledby="catalog-heading">
      <header class="page-header library-header">
        <div>
          <h1 id="catalog-heading">{{ filter === 'recent' ? 'Recent projects' : filter === 'archived' ? 'Archived projects' : 'Projects' }}</h1>
          <p v-if="filter === 'recent'" class="subtle">Updated in the last 7 days.</p>
          <RouterLink v-if="resumeProject" :to="`/projects/${resumeProject.id}`">Resume {{ resumeProject.name }}</RouterLink>
        </div>
        <div class="library-actions">
          <button class="restore" type="button" :disabled="backupBusy" @click="backupFile?.click()">Restore backup…</button>
          <input ref="backupFile" type="file" accept=".json,application/json" hidden @change="restoreBackup" />
          <button type="button" @click="emit('new-project', $event)">+ New project</button>
        </div>
      </header>

      <div class="catalog-controls">
        <input id="project-search" v-model="search" type="search" aria-label="Search projects" placeholder="Search projects" />
        <select v-model="sort" aria-label="Sort projects">
          <option value="updated">Last updated</option>
          <option value="name">Name A–Z</option>
        </select>
        <div class="view-controls" role="group" aria-label="Project view">
          <button type="button" title="Show projects as a grid" :aria-pressed="view === 'grid'" @click="view = 'grid'">
            <span aria-hidden="true">▦</span> Grid
          </button>
          <button type="button" title="Show projects as a list" :aria-pressed="view === 'list'" @click="view = 'list'">
            <span aria-hidden="true">≡</span> List
          </button>
        </div>
      </div>

      <p v-if="loading && !catalog.length" role="status">Loading projects…</p>
      <p v-if="backupBusy" role="status">Working with project backup…</p>
      <p v-if="backupError" role="alert">{{ backupError }}</p>
      <p v-if="actionMessage" role="status">{{ actionMessage }}</p>
      <div v-if="loadFailed">
        <p role="alert">Couldn’t refresh projects. Try again or check Service diagnostics.</p>
        <button type="button" @click="load">Retry</button>
      </div>
      <p v-if="!loading && !loadFailed && !displayProjects.length" class="subtle">
        {{ search.trim() ? 'No projects match your search.' : filter === 'recent' ? 'No projects updated this week.' : filter === 'archived' ? 'No archived projects.' : 'No projects yet.' }}
      </p>

      <ul class="project-catalog" :class="`as-${view}`">
        <li v-for="project in displayProjects" :key="project.id" class="project-card">
          <component
            :is="project.archived_at ? 'div' : RouterLink"
            v-bind="project.archived_at ? {} : { to: `/projects/${project.id}` }"
            class="project-link"
          >
            <div class="project-frame" :class="`frame-${project.id % 3}`" aria-hidden="true">
              <span class="frame-light"></span>
              <span class="frame-ridge"></span>
              <span class="frame-foreground"></span>
            </div>
            <div class="project-info">
              <h2>{{ project.name }}</h2>
              <span v-if="!project.archived_at && pinned.has(projectKey(project))" class="subtle">Pinned</span>
              <template v-if="hasSummary(project)">
                <p class="subtle">{{ number.format(project.scene_count) }} scenes · {{ number.format(project.shot_count) }} shots</p>
                <p class="project-meta"><span>{{ stage(project) }}</span><time v-if="timestamp(project.updated_at)" :datetime="project.updated_at">{{ date.format(timestamp(project.updated_at)) }}</time></p>
                <progress
                  v-if="project.scene_count"
                  :value="project.scenes_with_shots"
                  :max="project.scene_count"
                  :aria-label="`${project.scenes_with_shots} of ${project.scene_count} scenes have shots`"
                ></progress>
              </template>
            </div>
          </component>
          <details class="project-actions" name="project-actions" @keydown.esc.stop="closeActions" @focusout="closeActions" @toggle="positionActions">
            <summary :aria-label="`Actions for ${project.name}`">···</summary>
            <div class="action-panel">
              <template v-if="!project.archived_at">
                <RouterLink :to="`/projects/${project.id}`" @click="($event.currentTarget as HTMLElement).closest('details')?.removeAttribute('open')">Open project</RouterLink>
                <button type="button" :aria-pressed="pinned.has(projectKey(project))" @click="closeActions($event); togglePin(project)">{{ pinned.has(projectKey(project)) ? 'Unpin project' : 'Pin project' }}</button>
                <button type="button" @click="openAction(project, 'rename', $event)">Rename…</button>
                <button
                  type="button"
                  :disabled="isCurrentProject(project) && constraintsSaving"
                  @click="openAction(project, 'archive', $event)"
                >Archive…</button>
              </template>
              <button v-else type="button" @click="openAction(project, 'restore', $event)">Restore…</button>
              <button type="button" @click="openAction(project, 'duplicate', $event)">Duplicate…</button>
              <button type="button" :disabled="backupBusy" @click="closeActions($event); backUp(project)">Download backup</button>
              <button
                type="button"
                :disabled="isCurrentProject(project) && constraintsSaving"
                @click="openAction(project, 'delete', $event)"
              >Delete…</button>
            </div>
          </details>
        </li>
      </ul>
    </section>
    <ProjectActionDialog ref="actions" @updated="updated" @deleted="deleted" @duplicated="duplicated" />
  </main>
</template>

<style scoped>
.project-manager {
  display: grid;
  grid-template-columns: 13rem minmax(0, 1fr);
  min-height: calc(100dvh - var(--app-bar-height) - var(--workspace-dock-clearance));
}
.catalog-sidebar { padding: var(--space-6) var(--space-4); background: var(--shell-surface); border-inline-end: 1px solid var(--shell-line); }
.catalog-sidebar nav { display: grid; gap: 4px; }
.catalog-sidebar button, .view-controls button {
  background: transparent;
  color: var(--text);
  text-align: start;
}
button[aria-pressed="true"] { background: var(--bg); color: var(--accent); border-color: var(--shell-line); }
.local-workspace {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-block-start: 28px;
  padding: 16px 8px 0;
  border-top: 1px solid var(--shell-line);
  font-size: 0.85rem;
}
.local-workspace::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }
.catalog { max-width: 100rem; padding: var(--space-6) var(--page-gutter); min-width: 0; }
.library-header, .library-actions, .catalog-controls, .project-meta, .view-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-3);
}
.library-header, .project-meta { justify-content: space-between; }
.library-header { margin-bottom: var(--space-6); overflow-wrap: anywhere; }
.library-header h1 { margin: 0; font-size: clamp(1.75rem, 3vw, 2.25rem); }
.library-header p { margin: 0; }
.library-header a { display: inline-block; margin-top: 4px; font-size: .9rem; }
.library-actions .restore { background: transparent; color: var(--text); border-color: var(--shell-line); }
.library-actions .restore:hover, .catalog-sidebar button:hover, .view-controls button:hover { background: var(--bg); color: var(--accent); }
.catalog-controls { margin-block: 0 var(--space-6); }
.catalog-controls :is(input, select), .view-controls {
  box-sizing: border-box;
  min-height: 40px;
  font: inherit;
  font-size: .9rem;
  background: var(--shell-surface);
  color: var(--text);
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  padding: 6px 10px;
}
.catalog-controls input { flex: 1 1 10rem; max-width: 24rem; margin-inline-end: auto; }
.catalog-controls .view-controls { gap: 2px; padding: 3px; flex-wrap: nowrap; }
.view-controls button { padding: 4px 8px; border-radius: 5px; }
.view-controls button[aria-pressed="true"] { color: white; background: var(--accent); }
.project-catalog { display: grid; gap: var(--space-6); list-style: none; padding: 0; margin: 0; }
.project-catalog.as-grid { grid-template-columns: repeat(auto-fill, minmax(min(13rem, 100%), 1fr)); }
.project-card { position: relative; min-width: 0; border-bottom: 1px solid var(--shell-line); }
.project-link { display: block; color: var(--text); text-decoration: none; }
a.project-link:hover h2 { color: var(--accent); text-decoration: underline; }
.project-frame {
  position: relative;
  overflow: hidden;
  aspect-ratio: 16 / 9;
  border-radius: 6px;
  background: var(--sky, #494b44);
  color: #f3efe8;
  isolation: isolate;
}
.frame-1 { --sky: #485656; --ridge: #283d3e; --foreground: #222c30; --light: #b5b6a2; }
.frame-2 { --sky: #846a51; --ridge: #49392d; --foreground: #29241f; --light: #f4c258; }
.frame-light { position: absolute; width: 13%; aspect-ratio: 1; border-radius: 50%; background: var(--light, #ccc0a6); top: 20%; right: 22%; }
.frame-ridge, .frame-foreground { position: absolute; inset: 0; }
.frame-ridge { background: var(--ridge, #333732); clip-path: polygon(0 73%, 21% 47%, 38% 66%, 100% 36%, 100% 100%, 0 100%); }
.frame-foreground { background: var(--foreground, #262926); clip-path: polygon(0 79%, 26% 71%, 58% 84%, 100% 62%, 100% 100%, 0 100%); }
.project-info { padding-block: var(--space-3) var(--space-4); }
.project-info h2 { font: 700 1.0625rem/1.25 var(--font-heading); letter-spacing: -0.015em; margin: 0 0 4px; overflow-wrap: anywhere; }
.project-info p { margin: 4px 0; font-size: 0.83rem; }
.subtle, .project-meta { color: #60594f; }
progress { display: block; width: 100%; height: 4px; margin-block-start: 10px; accent-color: var(--accent); }
.project-actions { position: absolute; right: 6px; top: 6px; z-index: 1; }
.project-actions[open] { z-index: 2; }
.project-actions summary { display: block; cursor: pointer; border: 1px solid var(--shell-line); background: var(--shell-surface); padding: 1px 8px; border-radius: 4px; }
.project-actions summary::-webkit-details-marker { display: none; }
.project-actions.above .action-panel { bottom: 100%; }
.action-panel {
  position: absolute;
  right: 0;
  min-width: 11rem;
  max-height: calc(50dvh - var(--workspace-dock-clearance) - 3rem);
  overflow-y: auto;
  padding: 4px;
  background: var(--shell-surface);
  border: 1px solid var(--shell-line);
  border-radius: 6px;
}
.action-panel :is(a, button) { display: block; box-sizing: border-box; width: 100%; background: transparent; color: var(--text); text-align: start; padding: 6px 8px; text-decoration: none; }
.action-panel :is(a, button):hover { background: var(--bg); }
.action-panel :is(a, button):focus-visible { outline-offset: -2px; }
.action-panel button:last-child { border-top: 1px solid var(--shell-line); border-radius: 0; color: var(--accent); }
.as-list { gap: 0; }
.as-list .project-link { display: grid; grid-template-columns: 6rem minmax(0, 1fr); align-items: center; gap: 16px; padding: 8px 3.5rem 8px 0; }
.as-list .project-actions { top: 16px; }
.as-list .project-info { padding-block: 4px; }
@media (max-width: 720px) {
  .project-manager { grid-template-columns: minmax(0, 1fr); }
  .catalog-sidebar { padding-block: 8px; border-inline-end: 0; border-bottom: 1px solid var(--shell-line); }
  .catalog-sidebar nav { display: flex; flex-wrap: wrap; }
  .local-workspace { display: none; }
}
</style>
