<script setup lang="ts">
import { ref, watch } from 'vue'
import { listShots, type Shot } from '../../services/shots'
import StoryboardFrames from './StoryboardFrames.vue'

const props = defineProps<{ sceneId: number; updating: boolean; projectId: number; assetRevision?: number }>()
const shots = ref<Shot[]>([])
const loading = ref(true)
const failed = ref(false)
const retry = ref(0)

watch([() => props.updating, retry], async ([updating], _previous, onCleanup) => {
  if (updating) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  loading.value = true
  failed.value = false
  try {
    const saved = await listShots(props.sceneId, controller.signal)
    if (!controller.signal.aborted) shots.value = saved.filter((shot) => shot.status === 'approved')
  } catch {
    if (!controller.signal.aborted) failed.value = true
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })
</script>

<template>
  <div>
    <p v-if="updating || loading" role="status">Checking for approved shots…</p>
    <div v-else-if="failed">
      <p role="alert">Couldn’t load approved shots for this scene.</p>
      <button type="button" @click="retry++">Retry</button>
    </div>
    <p v-else-if="!shots.length">No approved shots for this scene. Approve a shot in Shot Planning to see it here.</p>
    <StoryboardFrames v-else :shots="shots" :project-id="projectId" :asset-revision="assetRevision" />
  </div>
</template>
