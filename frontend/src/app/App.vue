<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, provide, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import ControlIcon from '../components/ControlIcon.vue'
import NewProjectDialog from '../features/projects/NewProjectDialog.vue'
import DemoWorkspace from '../features/demo/DemoWorkspace.vue'
import ServiceDiagnostics from '../features/diagnostics/ServiceDiagnostics.vue'
import type { Project } from '../services/projects'
import { useWorkspace, type ProjectTool } from './workspace'
import { createDraftAutosave, draftAutosaveKey, requestDraftLeaveKey } from './draftAutosave'
import { version } from '../../package.json'

const router = useRouter()
const route = useRoute()
const workspace = useWorkspace()
const fileMenu = ref<HTMLDetailsElement>()
const viewMenu = ref<HTMLDetailsElement>()
const editMenu = ref<HTMLDetailsElement>()
const helpMenu = ref<HTMLDetailsElement>()
const commandDialog = ref<HTMLDialogElement>()
const helpDialog = ref<HTMLDialogElement>()
const about = ref(false)
const demoMode = ref(false)
const diagnostics = ref<InstanceType<typeof ServiceDiagnostics>>()
const commandQuery = ref('')
const commandNotice = ref('')
const newProjectDialog = ref<InstanceType<typeof NewProjectDialog>>()
const createdProjects = ref<Project[]>([])
const lastCreated = ref<Project>()
const renamedProjects = ref<Record<number, string>>({})
const projectViewKey = ref(0)
const autosave = createDraftAutosave()
const { enabled: autosaveEnabled, settingsError } = autosave
const settingsDialog = ref<HTMLDialogElement>()
const unsavedDialog = ref<HTMLDialogElement>()
const draftSaveError = ref(false)
let pendingLeave: ((leave: boolean) => void) | undefined
provide(draftAutosaveKey, autosave)
provide(requestDraftLeaveKey, requestDraftLeave)

function openSettings() {
  closeMenu(fileMenu.value, true)
  settingsDialog.value?.showModal()
}

function updateAutosave(event: Event) {
  const checkbox = event.target as HTMLInputElement
  autosave.setEnabled(checkbox.checked)
  checkbox.checked = autosaveEnabled.value
}

function requestDraftLeave(): Promise<boolean> {
  if (autosave.busy()) return Promise.resolve(false)
  if (!autosave.dirty()) return Promise.resolve(true)
  if (pendingLeave || !unsavedDialog.value) return Promise.resolve(false)
  if (autosaveEnabled.value && autosave.save()) return Promise.resolve(true)
  draftSaveError.value = autosaveEnabled.value
  const dialog = unsavedDialog.value
  return new Promise<boolean>((resolve) => {
    pendingLeave = resolve
    dialog.showModal()
  })
}

function finishLeave(choice: 'save' | 'discard' | 'cancel') {
  if (choice === 'save' && !autosave.save()) {
    draftSaveError.value = true
    return
  }
  if (choice === 'discard') autosave.discard()
  const resolve = pendingLeave
  pendingLeave = undefined
  unsavedDialog.value?.close()
  resolve?.(choice !== 'cancel')
}

function beforeUnload(event: BeforeUnloadEvent) {
  if (!autosave.busy() && (!autosave.dirty() || (autosaveEnabled.value && autosave.save()))) return
  event.preventDefault()
  event.returnValue = true
}

function closeMenu(menu: HTMLDetailsElement | undefined, restoreFocus = false) {
  if (!menu?.open) return
  menu.open = false
  if (restoreFocus) menu.querySelector('summary')?.focus()
}

function closeMenuOnBlur(event: FocusEvent) {
  const menu = event.currentTarget
  if (menu instanceof HTMLDetailsElement && !(event.relatedTarget instanceof Node && menu.contains(event.relatedTarget))) {
    closeMenu(menu)
  }
}

function openNewProject(event?: MouseEvent) {
  const trigger = fileMenu.value?.open
    ? fileMenu.value.querySelector('summary')
    : event?.currentTarget instanceof HTMLElement ? event.currentTarget : document.activeElement
  closeMenu(fileMenu.value)
  newProjectDialog.value?.open(trigger instanceof HTMLElement ? trigger : null)
}

async function projectCreated(project: Project) {
  createdProjects.value.unshift(project)
  const failure = await router.push(`/projects/${project.id}`)
  lastCreated.value = failure ? project : undefined
}

function projectUpdated(project: Project, archiveChanged: boolean) {
  renamedProjects.value[project.id] = project.name
  createdProjects.value = createdProjects.value.map((item) => item.id === project.id ? project : item)
  if (lastCreated.value?.id === project.id) lastCreated.value = project
  if (archiveChanged && project.archived_at && workspace.projectId === String(project.id)) {
    workspace.$reset()
    projectViewKey.value++
  } else if (archiveChanged && !workspace.projectId) {
    projectViewKey.value++
  }
  if (project.archived_at && lastCreated.value?.id === project.id) lastCreated.value = undefined
}

function projectDeleted(id: number) {
  createdProjects.value = createdProjects.value.filter((project) => project.id !== id)
  delete renamedProjects.value[id]
  if (lastCreated.value?.id === id) lastCreated.value = undefined
  if (workspace.projectId === String(id)) {
    workspace.$reset()
    projectViewKey.value++
  }
}

async function openTool(tool: ProjectTool) {
  closeMenu(viewMenu.value, true)
  if (!workspace.projectId) return
  if (tool !== workspace.tool && !await requestDraftLeave()) return
  if (!route.params.id) {
    const failure = await router.push(`/projects/${workspace.projectId}`)
    if (failure) return
  }
  workspace.openTool(tool)
}

function saveDrafts() {
  commandNotice.value = !autosave.dirty() ? 'No unsaved drafts.'
    : autosave.save() ? 'Drafts saved.' : 'Could not save every draft. Your unsaved edits are still open.'
}

function showHelp(showAbout = false) {
  about.value = showAbout
  helpDialog.value?.showModal()
}

async function openDemo() {
  if (workspace.constraintsSaving) {
    workspace.navigationNotice = 'Wait for the constraint save to finish before opening the demo.'
    return
  }
  if (!await requestDraftLeave()) return
  workspace.navigationNotice = ''
  demoMode.value = true
}

async function exitDemo() {
  demoMode.value = false
  await nextTick()
  helpMenu.value?.querySelector('summary')?.focus()
}

type Command = { label: string; icon: string; key?: string; run: () => unknown; disabled?: () => boolean }
const projectTools = [
  { tool: 'screenplay', label: 'Screenplay', icon: 'script', menuIcon: '▤' },
  { tool: 'breakdown', label: 'Breakdown', icon: 'breakdown', menuIcon: '☷' },
  { tool: 'shots', label: 'Shot Planning', icon: 'shots', menuIcon: '▣' },
  { tool: 'storyboard', label: 'Storyboard', icon: 'storyboard', menuIcon: '▥' },
  { tool: 'animatic', label: 'Animatic', icon: 'animatic', menuIcon: '▷' },
  { tool: 'production', label: 'Production', icon: 'production', menuIcon: '▦' },
  { tool: 'export', label: 'Export', icon: 'export', menuIcon: '↓' },
] as const
const commands: Record<'File' | 'Edit' | 'View' | 'Help', Command[]> = {
  File: [
    { label: 'New project…', icon: '+', key: 'n', run: () => openNewProject() },
    { label: 'Project library', icon: '▦', key: 'o', run: () => router.push('/') },
    { label: 'App settings…', icon: '⚙', key: ',', run: openSettings },
  ],
  Edit: [{ label: 'Save drafts', icon: '↓', key: 's', run: saveDrafts }],
  View: projectTools.map(({ tool, label, menuIcon }) => ({
    label, icon: menuIcon, run: () => openTool(tool), disabled: () => !workspace.projectId,
  })),
  Help: [
    { label: 'Service diagnostics', icon: 'ⓘ', run: () => diagnostics.value?.open() },
    { label: 'Open offline demo', icon: '▷', run: openDemo },
    { label: 'Keyboard shortcuts', icon: '⌨', run: () => showHelp() },
    { label: 'About OneShot', icon: 'ⓘ', run: () => showHelp(true) },
  ],
}

const allCommands = Object.values(commands).flat()
const shortcutCommands = allCommands.filter((command) => command.key)
const matchingCommands = computed(() => {
  const query = commandQuery.value.trim().toLowerCase()
  return allCommands.filter((command) => command.label.toLowerCase().includes(query))
})
const menus = { File: fileMenu, Edit: editMenu, View: viewMenu, Help: helpMenu }

function shortcut(key?: string) {
  return key ? `Ctrl / ⌘ + ${key.toUpperCase()}` : ''
}

function runCommand(command: Command, menu?: HTMLDetailsElement) {
  if (command.disabled?.()) return
  if (commandDialog.value?.open) commandDialog.value.close()
  closeMenu(menu, true)
  command.run()
}

function openCommandSearch() {
  commandQuery.value = ''
  commandDialog.value?.showModal()
}

function runFirstMatch() {
  const command = matchingCommands.value.find((item) => !item.disabled?.())
  if (command) runCommand(command)
}

function onShortcut(event: KeyboardEvent) {
  if (demoMode.value || event.defaultPrevented || event.repeat || event.isComposing || event.altKey || event.shiftKey
    || !(event.ctrlKey || event.metaKey)) return
  const key = event.key.toLowerCase()
  const command = shortcutCommands.find((item) => item.key === key)
  if (key !== 'k' && !command) return
  const openDialog = document.querySelector('dialog[open]')
  if (unsavedDialog.value?.open || (openDialog && (key !== 's'
    || openDialog === settingsDialog.value || openDialog === commandDialog.value || openDialog === helpDialog.value))) return
  event.preventDefault()
  const menu = Object.values(menus).find((item) => item.value?.open)?.value
  if (key === 'k') {
    closeMenu(menu, true)
    openCommandSearch()
  } else if (command) {
    runCommand(command, menu)
  }
}

const removeGuard = router.beforeEach((to) => {
  const nextProject = to.params.id
  workspace.navigationNotice = ''
  if (!nextProject || nextProject === workspace.projectId) return
  if (workspace.constraintsSaving) {
    workspace.navigationNotice = 'Wait for the constraint save to finish before opening another project.'
    return false
  }
  return requestDraftLeave()
})
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  window.addEventListener('keydown', onShortcut)
})
onUnmounted(() => {
  removeGuard()
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', onShortcut)
  pendingLeave?.(false)
})
</script>

<template>
  <DemoWorkspace v-if="demoMode" @exit="exitDemo" />
  <template v-else>
  <header class="app-titlebar">
    <span class="app-name">OneShot</span>
    <nav class="app-menu" aria-label="Application menu">
      <details
        v-for="(items, group) in commands"
        :key="group"
        :ref="(element) => { menus[group].value = (element as HTMLDetailsElement | null) ?? undefined }"
        name="desktop-menu"
        @focusout="closeMenuOnBlur"
        @keydown.esc.stop="closeMenu(menus[group].value, true)"
      >
        <summary>{{ group }}</summary>
        <div class="menu-panel">
          <button
            v-for="command in items"
            :key="command.label"
            type="button"
            :disabled="command.disabled?.()"
            :aria-keyshortcuts="command.key && `Control+${command.key.toUpperCase()} Meta+${command.key.toUpperCase()}`"
            :title="command.disabled?.() ? 'Open a project first' : shortcut(command.key) || command.label"
            @click="runCommand(command, menus[group].value)"
          >
            <span aria-hidden="true">{{ command.icon }}</span> {{ command.label }}
            <kbd v-if="command.key" aria-hidden="true">{{ shortcut(command.key) }}</kbd>
          </button>
          <button v-if="group === 'Help'" type="button" title="Ctrl / ⌘ + K" aria-keyshortcuts="Control+K Meta+K"
            @click="closeMenu(helpMenu, true); openCommandSearch()">Find a command…</button>
        </div>
      </details>
    </nav>
  </header>
  <ServiceDiagnostics ref="diagnostics" @demo="openDemo" />
  <p v-if="workspace.navigationNotice" class="page" role="status">{{ workspace.navigationNotice }}</p>
  <p v-if="commandNotice" class="page" role="status">{{ commandNotice }}</p>
  <div class="app-content">
    <div v-if="lastCreated" class="creation-notice">
      <span role="status">Created {{ lastCreated.name }}.</span>
      <RouterLink :to="`/projects/${lastCreated.id}`">Open project</RouterLink>
      <button type="button" aria-label="Dismiss project creation notice" @click="lastCreated = undefined">Dismiss</button>
    </div>
    <RouterView v-slot="{ Component, route: displayedRoute }">
      <KeepAlive include="ProjectView,ProjectLibrary" :max="2">
        <component
          v-if="displayedRoute.path === '/'"
          :is="Component"
          key="library"
          :created-projects="createdProjects"
          :active-project-id="workspace.projectId"
          :constraints-saving="workspace.constraintsSaving"
          @new-project="openNewProject"
          @updated="projectUpdated"
          @deleted="projectDeleted"
          @duplicated="createdProjects.unshift($event)"
        />
        <component
          v-else
          :is="Component"
          :key="`workspace-${projectViewKey}`"
          :name-override="renamedProjects[Number(displayedRoute.params.id)]"
          @project-updated="projectUpdated($event, false)"
        />
      </KeepAlive>
    </RouterView>
  </div>
  <footer class="workspace-dock">
    <nav class="workspace-nav" aria-label="Workspaces">
      <RouterLink class="icon-control" to="/" aria-label="Projects" :aria-current="!route.params.id ? 'page' : undefined">
        <ControlIcon name="projects" /><span class="icon-label" aria-hidden="true"><span>Projects</span></span>
      </RouterLink>
      <button v-for="{ tool, label, icon } in projectTools" :key="tool" class="icon-control" type="button"
        :aria-label="label" :disabled="!workspace.projectId"
        :aria-current="route.params.id && workspace.tool === tool ? 'page' : undefined" @click="openTool(tool)">
        <ControlIcon :name="icon" /><span class="icon-label" aria-hidden="true"><span>{{ label }}</span></span>
      </button>
    </nav>
  </footer>
  <NewProjectDialog ref="newProjectDialog" @created="projectCreated" />
  <dialog ref="settingsDialog" class="project-dialog" aria-labelledby="settings-title">
    <h2 id="settings-title">App settings</h2>
    <label class="autosave-option">
      <input type="checkbox" :checked="autosaveEnabled" @change="updateAutosave" />
      Autosave drafts
    </label>
    <p v-if="settingsError" role="alert">{{ settingsError }}</p>
    <div class="dialog-actions">
      <button type="button" @click="settingsDialog?.close()">Done</button>
    </div>
  </dialog>
  <dialog ref="unsavedDialog" class="project-dialog" aria-labelledby="unsaved-title" @cancel.prevent="finishLeave('cancel')">
    <h2 id="unsaved-title">Unsaved edits</h2>
    <p>Save a recovery draft before leaving?</p>
    <p v-if="draftSaveError" role="alert">Could not save the draft. Your edits are still open.</p>
    <div class="dialog-actions">
      <button type="button" class="quiet" autofocus @click="finishLeave('cancel')">Cancel</button>
      <button type="button" class="quiet" @click="finishLeave('discard')">Discard</button>
      <button type="button" @click="finishLeave('save')">Save</button>
    </div>
  </dialog>
  <dialog ref="commandDialog" class="project-dialog" aria-labelledby="command-title">
    <h2 id="command-title">Find a command</h2>
    <label for="command-query">Search commands</label>
    <input id="command-query" v-model="commandQuery" type="search" autofocus
      @keydown.enter.prevent="runFirstMatch" />
    <ul>
      <li v-for="command in matchingCommands" :key="command.label">
        <button type="button" class="quiet" :disabled="command.disabled?.()" @click="runCommand(command)">{{ command.label }}</button>
      </li>
    </ul>
    <p v-if="!matchingCommands.length">No matching commands.</p>
    <button type="button" class="quiet" @click="commandDialog?.close()">Close</button>
  </dialog>
  <dialog ref="helpDialog" class="project-dialog" aria-labelledby="help-title">
    <h2 id="help-title">{{ about ? 'About OneShot' : 'Keyboard shortcuts' }}</h2>
    <p v-if="about">OneShot {{ version }}</p>
    <dl v-else class="shortcuts">
      <template v-for="command in shortcutCommands" :key="command.label">
        <dt>{{ command.label }}</dt><dd><kbd>{{ shortcut(command.key) }}</kbd></dd>
      </template>
      <dt>Find a command</dt><dd><kbd>{{ shortcut('k') }}</kbd></dd>
      <dt>Close a menu or dialog</dt><dd><kbd>Esc</kbd></dd>
    </dl>
    <button type="button" class="quiet" @click="helpDialog?.close()">Close</button>
  </dialog>
  </template>
</template>

<style scoped>
.autosave-option input { width: auto; }
.app-titlebar {
  position: sticky;
  top: 0;
  z-index: 3;
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: var(--app-bar-height);
  padding-inline: clamp(12px, 3vw, 28px);
  box-sizing: border-box;
  background: var(--bg);
  border-bottom: 1px solid var(--shell-line);
}
.app-name { font: 720 1.05rem var(--font-heading); letter-spacing: -0.025em; }
.app-menu { display: flex; gap: 4px; }
.app-menu details { position: relative; }
.app-menu summary { display: block; cursor: pointer; padding: 6px 10px; border-radius: 8px; }
.app-menu summary::-webkit-details-marker { display: none; }
.app-menu summary:hover, .app-menu details[open] summary { background: var(--shell-surface); }
.menu-panel {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  min-width: 10rem;
  padding: 4px;
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  background: var(--shell-surface);
}
.menu-panel button {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  background: transparent;
  color: var(--text);
  padding: 8px 10px;
  text-align: start;
  white-space: nowrap;
}
.menu-panel button:not(:disabled):hover { background: var(--bg); }
.menu-panel kbd { margin-inline-start: auto; padding-inline-start: 12px; }
.app-menu details:last-child .menu-panel { inset-inline: auto 0; }
.shortcuts { display: grid; grid-template-columns: auto auto; gap: 8px 20px; }
.shortcuts dd { margin: 0; }
.app-content { padding-block-end: var(--workspace-dock-clearance); }
.creation-notice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: 8px clamp(12px, 3vw, 28px);
  border-bottom: 1px solid var(--shell-line);
}
.creation-notice button { background: transparent; color: var(--text); }
.workspace-dock {
  position: fixed;
  z-index: 2;
  inset: auto 0 0;
  height: var(--workspace-dock-clearance);
  align-items: center;
  background: var(--bg);
  display: flex;
  justify-content: center;
  padding-inline: 8px;
}
.workspace-nav {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 4px;
  padding: 5px;
  border: 1px solid var(--shell-line);
  border-radius: 24px;
  background: var(--shell-surface);
}
.workspace-nav :is(button, a) {
  box-sizing: border-box;
  background: transparent;
  color: var(--text);
  padding: 8px 11px;
  border-radius: 99px;
  border: 1px solid transparent;
  font-size: 0.875rem;
  text-decoration: none;
  white-space: nowrap;
}
.workspace-nav :is(button:not(:disabled), a):hover { border-color: var(--shell-line); }
.workspace-nav [aria-current="page"] { background: var(--accent); color: white; }
@media (max-width: 440px) {
  .workspace-nav { gap: 1px; padding: 4px; }
  .workspace-nav :is(button, a) { min-width: 32px; padding-inline: 3px; font-size: .75rem; }
  .workspace-nav:has(.icon-control:focus-visible:not([aria-current="page"]))
    .icon-control:not(:focus-visible, [aria-current="page"]) .icon-label {
    grid-template-columns: minmax(0, 0fr);
    margin-inline-start: 0;
    opacity: 0;
  }
}
@media (max-width: 375px) {
  :global(:root) { --workspace-dock-clearance: 100px; }
}
</style>
