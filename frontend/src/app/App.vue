<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import NewProjectDialog from '../features/projects/NewProjectDialog.vue'
import type { Project } from '../services/projects'
import { useWorkspace, type ProjectTool } from './workspace'

const router = useRouter()
const route = useRoute()
const workspace = useWorkspace()
const fileMenu = ref<HTMLDetailsElement>()
const viewMenu = ref<HTMLDetailsElement>()
const newProjectDialog = ref<InstanceType<typeof NewProjectDialog>>()
const createdProjects = ref<Project[]>([])
const lastCreated = ref<Project>()
const renamedProjects = ref<Record<number, string>>({})
const projectViewKey = ref(0)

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

function openNewProject(event: MouseEvent) {
  const trigger = fileMenu.value?.open
    ? fileMenu.value.querySelector('summary')
    : event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  closeMenu(fileMenu.value)
  newProjectDialog.value?.open(trigger ?? null)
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
  if (!route.params.id) {
    const failure = await router.push(`/projects/${workspace.projectId}`)
    if (failure) return
  }
  workspace.openTool(tool)
}

const removeGuard = router.beforeEach((to) => {
  const nextProject = to.params.id
  workspace.navigationNotice = ''
  if (!nextProject || nextProject === workspace.projectId) return
  if (workspace.constraintsSaving) {
    workspace.navigationNotice = 'Wait for the constraint save to finish before opening another project.'
    return false
  }
  if (workspace.constraintsDirty && !window.confirm('Discard unsaved production constraint edits and open another project?')) {
    return false
  }
})
onUnmounted(removeGuard)
</script>

<template>
  <header class="app-titlebar">
    <span class="app-name">OneShot</span>
    <nav class="app-menu" aria-label="Application menu">
      <details ref="fileMenu" name="desktop-menu" @focusout="closeMenuOnBlur" @keydown.esc.stop="closeMenu(fileMenu, true)">
        <summary>File</summary>
        <div class="menu-panel">
          <button type="button" @click="openNewProject">New project…</button>
          <RouterLink to="/" @click="closeMenu(fileMenu, true)">Project library</RouterLink>
        </div>
      </details>
      <details ref="viewMenu" name="desktop-menu" @focusout="closeMenuOnBlur" @keydown.esc.stop="closeMenu(viewMenu, true)">
        <summary>View</summary>
        <div class="menu-panel">
          <button type="button" :disabled="!workspace.projectId" @click="openTool('screenplay')">Screenplay</button>
          <button type="button" :disabled="!workspace.projectId" @click="openTool('shots')">Shot Planning</button>
        </div>
      </details>
    </nav>
  </header>
  <p v-if="workspace.navigationNotice" class="page" role="status">{{ workspace.navigationNotice }}</p>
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
          :constraints-dirty="workspace.constraintsDirty"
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
        />
      </KeepAlive>
    </RouterView>
  </div>
  <footer class="workspace-dock">
    <nav class="workspace-nav" aria-label="Workspaces">
      <RouterLink to="/" :aria-current="!route.params.id ? 'page' : undefined">Projects</RouterLink>
      <button type="button" :disabled="!workspace.projectId" :aria-current="route.params.id && workspace.tool === 'screenplay' ? 'page' : undefined" @click="openTool('screenplay')">Screenplay</button>
      <button type="button" :disabled="!workspace.projectId" :aria-current="route.params.id && workspace.tool === 'shots' ? 'page' : undefined" @click="openTool('shots')">Shot Planning</button>
    </nav>
  </footer>
  <NewProjectDialog ref="newProjectDialog" @created="projectCreated" />
</template>

<style scoped>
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
.app-name { font: 700 1rem var(--font-heading); }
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
.menu-panel button, .menu-panel a {
  box-sizing: border-box;
  display: block;
  width: 100%;
  background: transparent;
  color: var(--text);
  padding: 8px 10px;
  text-align: start;
  text-decoration: none;
}
.menu-panel button:not(:disabled):hover, .menu-panel a:hover { background: var(--bg); }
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
  inset: auto 0 12px;
  display: flex;
  justify-content: center;
  padding-inline: 8px;
  pointer-events: none;
}
.workspace-nav {
  pointer-events: auto;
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
  background: transparent;
  color: var(--text);
  padding: 8px clamp(7px, 2.5vw, 18px);
  border-radius: 99px;
  border: 1px solid transparent;
  font-size: clamp(13px, 3vw, 15px);
  text-decoration: none;
  white-space: nowrap;
}
.workspace-nav :is(button:not(:disabled), a):hover { border-color: var(--shell-line); }
.workspace-nav [aria-current="page"] { background: var(--accent); color: white; }
</style>
