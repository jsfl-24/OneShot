<script setup lang="ts">
import type { Shot } from '../../services/shots'
import StoryboardPrompt from './StoryboardPrompt.vue'

defineProps<{ shots: Shot[]; allowImage?: boolean }>()
</script>

<template>
  <ol class="storyboard-frames">
    <li v-for="shot in shots" :key="shot.id">
      <strong>{{ shot.ref }}</strong>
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
.frame-description { background: var(--shell-surface); padding: 10px; white-space: pre-wrap; }
.frame-camera { font-size: 0.875em; }
</style>
