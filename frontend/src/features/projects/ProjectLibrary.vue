<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { createProject, listProjects, type Project } from '../../services/projects'

const projects = ref<Project[]>([])
const loading = ref(true)
const loadFailed = ref(false)
const saving = ref(false)
const saveFailed = ref(false)
const name = ref('')

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    projects.value = await listProjects()
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

async function create() {
  const title = name.value.trim()
  if (!title || saving.value) return

  saving.value = true
  saveFailed.value = false
  try {
    projects.value.push(await createProject(title))
    name.value = ''
  } catch {
    saveFailed.value = true
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="page">
    <header class="page-header">
      <p class="brand">OneShot</p>
      <h1>Projects</h1>
    </header>

    <p v-if="loading" role="status">Loading projects…</p>
    <div v-else-if="loadFailed">
      <p role="alert">Couldn’t load projects. Check that the local server is running.</p>
      <button type="button" @click="load">Retry</button>
    </div>
    <template v-else>
      <form @submit.prevent="create">
        <label for="project-name">Project name</label>
        <div class="form-row">
          <input id="project-name" v-model="name" required :disabled="saving" />
          <button :disabled="saving || !name.trim()">
            {{ saving ? 'Creating…' : 'Create project' }}
          </button>
        </div>
        <p v-if="saveFailed" role="alert">Couldn’t confirm creation. Refresh the project list before trying again.</p>
      </form>

      <p v-if="!projects.length">Your projects will appear here.</p>
      <ul v-else class="project-list">
        <li v-for="project in projects" :key="project.id">
          <RouterLink :to="`/projects/${project.id}`">{{ project.name }}</RouterLink>
        </li>
      </ul>
    </template>
  </main>
</template>
