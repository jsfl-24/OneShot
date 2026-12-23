<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { constraintsConfirmed, generateShots, listShots, type Shot } from '../../services/shots'

const props = defineProps<{ sceneId: number; projectId: number }>()
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const shots = ref<Shot[]>([])
const warnings = ref<string[]>([])
const loading = ref(true)
const loadFailed = ref(false)
const confirmed = ref(false)
const generating = ref(false)
const error = ref('')

async function load() {
  if (generating.value) return
  loading.value = true
  loadFailed.value = false
  try {
    const saved = await listShots(props.sceneId, lifetime.signal)
    if (lifetime.signal.aborted) return
    shots.value = saved
    if (!saved.length) {
      confirmed.value = await constraintsConfirmed(props.projectId, lifetime.signal)
    }
  } catch {
    if (!lifetime.signal.aborted) loadFailed.value = true
  } finally {
    loading.value = false
  }
}

async function generate() {
  if (loading.value || loadFailed.value || generating.value || shots.value.length || !confirmed.value) return
  generating.value = true
  error.value = ''
  warnings.value = []
  try {
    const result = await generateShots(props.sceneId, lifetime.signal)
    if (lifetime.signal.aborted) return
    shots.value = result.shots
    warnings.value = result.warnings
    if (!result.shots.length) error.value = 'No shots were saved. Review the generation warnings before trying again.'
  } catch (cause) {
    if (lifetime.signal.aborted) return
    error.value = cause instanceof TypeError
      ? 'Lost the connection during generation. Check for saved shots before trying again.'
      : `Couldn’t generate shots. ${cause instanceof Error ? cause.message : 'Try again.'}`
    generating.value = false
    await load()
  } finally {
    generating.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="shots" :aria-labelledby="`shots-heading-${sceneId}`">
    <h3 :id="`shots-heading-${sceneId}`">Shots</h3>
    <p v-if="loading" role="status">Checking saved shots…</p>
    <div v-else-if="loadFailed">
      <p role="alert">Couldn’t check the saved shots or production constraints.</p>
      <button type="button" @click="load">Retry</button>
    </div>
    <div v-else-if="!shots.length">
      <p v-if="generating" role="status">Generating shots with the local model…</p>
      <template v-else-if="!confirmed">
        <p>Confirm production constraints for this project before generating shots.</p>
        <div class="form-row">
          <a href="http://127.0.0.1:8000/ui/" target="_blank" rel="noopener">Open backup UI to confirm constraints</a>
          <button type="button" @click="load">Check again</button>
        </div>
      </template>
      <button v-else type="button" @click="generate">Generate shots</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="warnings.length" role="status">
      <p>Generation warnings</p>
      <ul><li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li></ul>
    </div>
    <ul v-if="shots.length" class="shot-list">
      <li v-for="shot in shots" :key="shot.id">
        <h4>{{ shot.ref }} <span>{{ shot.status }}</span></h4>
        <p>{{ shot.shot_type }} · {{ shot.camera_angle }} · {{ shot.lens }} · {{ shot.camera_movement }} · {{ shot.duration }} s</p>
        <p>{{ shot.visual_description }}</p>
        <p><strong>Action</strong> {{ shot.action }}</p>
        <ul v-if="shot.constraint_warnings.length" aria-label="Constraint warnings">
          <li v-for="(warning, index) in shot.constraint_warnings" :key="index">{{ warning }}</li>
        </ul>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.shots { margin-block: 24px 8px; }
.form-row { align-items: center; }
.shot-list { list-style: none; padding: 0; }
.shot-list > li {
  border-top: 1px solid color-mix(in srgb, var(--text) 25%, transparent);
  padding-block: 12px;
}
.shot-list h4, .shot-list p { margin-block: 0 8px; }
.shot-list h4 span { font-weight: 400; margin-inline-start: 8px; }
</style>
