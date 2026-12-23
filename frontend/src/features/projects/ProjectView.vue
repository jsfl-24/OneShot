<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getProject, type Project } from '../../services/projects'
import ProjectScreenplays from './ProjectScreenplays.vue'
import ProjectConstraints from './ProjectConstraints.vue'

const props = defineProps<{ id: string }>()
const project = ref<Project>()
const failed = ref(false)
const constraintsReady = ref(false)
const inspectorOpen = ref(false)
const inspector = ref<HTMLElement>()
const inspectorButton = ref<HTMLButtonElement>()
let inspectorTrigger: HTMLElement | null = null
let sceneSummary: HTMLElement | null = null
let inspectorUsed = false

function showInspectorForReview() {
  if (!inspectorUsed) inspectorOpen.value = true
}

async function openInspector(event: MouseEvent) {
  const trigger = event.currentTarget
  inspectorTrigger = trigger instanceof HTMLElement ? trigger : null
  sceneSummary = inspectorTrigger?.closest('details')?.querySelector('summary') ?? null
  inspectorUsed = true
  inspectorOpen.value = true
  await nextTick()
  inspector.value?.querySelector<HTMLElement>('h2')?.focus()
}

async function closeInspector() {
  inspectorUsed = true
  inspectorOpen.value = false
  await nextTick()
  const target = [inspectorTrigger, sceneSummary, inspectorButton.value].find((element) => element?.isConnected)
  target?.focus()
}

watch(() => props.id, async (id, _previous, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  project.value = undefined
  failed.value = false
  constraintsReady.value = false
  inspectorOpen.value = false
  inspectorUsed = false
  inspectorTrigger = null
  sceneSummary = null
  try {
    const result = await getProject(id, controller.signal)
    if (!controller.signal.aborted) project.value = result
  } catch {
    if (!controller.signal.aborted) failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <main class="page project-page" :class="{ 'with-inspector': inspectorOpen }">
    <RouterLink to="/">Back to projects</RouterLink>
    <template v-if="project">
      <header class="project-header">
        <h1>{{ project.name }}</h1>
        <button
          ref="inspectorButton"
          type="button"
          aria-controls="production-constraints"
          :aria-expanded="inspectorOpen"
          @click="inspectorOpen ? closeInspector() : openInspector($event)"
        >
          Production constraints
        </button>
      </header>
      <p v-if="project.description">{{ project.description }}</p>
      <div class="project-workspace">
        <div v-show="inspectorOpen" ref="inspector" class="inspector" @keydown.esc.stop="closeInspector">
          <ProjectConstraints
            :key="`constraints-${project.id}`"
            :project-id="project.id"
            @readiness="constraintsReady = $event"
            @review-needed="showInspectorForReview"
            @close="closeInspector"
          />
        </div>
        <div class="project-content">
          <ProjectScreenplays
            :key="`screenplays-${project.id}`"
            :project-id="project.id"
            :constraints-ready="constraintsReady"
            :inspector-open="inspectorOpen"
            @open-constraints="openInspector"
          />
        </div>
      </div>
    </template>
    <p v-else-if="failed" role="alert">Couldn’t open this project.</p>
    <p v-else role="status">Opening project…</p>
  </main>
</template>

<style scoped>
.project-page.with-inspector { max-width: 76rem; }
.project-header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 24px;
  margin-block-start: 16px;
}
.project-header h1 { margin: 0; }
.project-workspace { display: grid; }
.project-content, .inspector { min-width: 0; }

@media (min-width: 900px) {
  .with-inspector .project-workspace {
    grid-template-columns: minmax(0, 1fr) minmax(19rem, 23rem);
    gap: 32px;
    align-items: start;
  }
  .with-inspector .project-content { grid-area: 1 / 1; }
  .with-inspector .inspector {
    grid-area: 1 / 2;
    position: sticky;
    top: 16px;
    max-height: calc(100dvh - 32px);
    overflow: auto;
    scrollbar-gutter: stable;
  }
}
</style>
