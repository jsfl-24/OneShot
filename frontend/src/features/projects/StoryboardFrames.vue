<script setup lang="ts">
import { computed } from 'vue'
import type { Shot } from '../../services/shots'
import StoryboardPrompt from './StoryboardPrompt.vue'
import { useStoryboardImages } from './useStoryboardImages'

const props = defineProps<{ shots: Shot[]; allowImage?: boolean; projectId?: number; assetRevision?: number }>()
const { forShot, failed, retry, markBroken } = useStoryboardImages(
  () => props.projectId, () => props.assetRevision ?? 0,
)
const frames = computed(() => props.shots.map((shot) => ({ shot, image: forShot(shot.id) })))
</script>

<template>
  <p v-if="failed" role="status">
    Couldn’t check storyboard files.
    <button type="button" class="quiet" @click="retry++">Retry files</button>
  </p>
  <ol class="storyboard-frames">
    <li v-for="{ shot, image } in frames" :key="shot.id">
      <strong>{{ shot.ref }}</strong>
      <img v-if="image" :key="image.src" :src="image.src" :alt="image.name" @error="markBroken(image.id)" />
      <p v-else-if="projectId !== undefined && !failed">Link a frame image in Assets.</p>
      <p class="frame-description">{{ shot.visual_description }}</p>
      <p class="frame-camera">{{ shot.shot_type }} · {{ shot.camera_angle }} · {{ shot.duration }} s</p>
      <p>{{ shot.action }}</p>
      <StoryboardPrompt :shot="shot" :allow-image="allowImage" />
    </li>
  </ol>
</template>

<style scoped>
.storyboard-frames {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  gap: 10px;
  list-style: none;
  padding: 0;
}
.storyboard-frames li { border: 1px solid var(--shell-line); padding: 10px; overflow-wrap: anywhere; }
.storyboard-frames p { margin-block: 6px 0; }
.storyboard-frames img { display: block; max-width: 100%; max-height: 20rem; margin-block: 6px; }
.frame-description { background: var(--shell-surface); padding: 10px; white-space: pre-wrap; }
.frame-camera { font-size: 0.875em; }
</style>
