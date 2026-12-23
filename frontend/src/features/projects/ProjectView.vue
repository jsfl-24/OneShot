<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getProject, type Project } from '../../services/projects'
import ProjectScreenplays from './ProjectScreenplays.vue'
import ProjectConstraints from './ProjectConstraints.vue'

const props = defineProps<{ id: string }>()
const project = ref<Project>()
const failed = ref(false)
const constraintsReady = ref(false)

watch(() => props.id, async (id, _previous, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  project.value = undefined
  failed.value = false
  constraintsReady.value = false
  try {
    const result = await getProject(id, controller.signal)
    if (!controller.signal.aborted) project.value = result
  } catch {
    if (!controller.signal.aborted) failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <main class="page">
    <RouterLink to="/">Back to projects</RouterLink>
    <template v-if="project">
      <h1>{{ project.name }}</h1>
      <p v-if="project.description">{{ project.description }}</p>
      <ProjectConstraints :key="`constraints-${project.id}`" :project-id="project.id" @readiness="constraintsReady = $event" />
      <ProjectScreenplays :key="`screenplays-${project.id}`" :project-id="project.id" :constraints-ready="constraintsReady" />
    </template>
    <p v-else-if="failed" role="alert">Couldn’t open this project.</p>
    <p v-else role="status">Opening project…</p>
  </main>
</template>
