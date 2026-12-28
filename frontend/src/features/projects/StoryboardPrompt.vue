<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { generateStoryboardImage, generateStoryboardPrompt, type Shot } from '../../services/shots'

const props = defineProps<{ shot: Shot; allowImage?: boolean }>()
const result = ref<Awaited<ReturnType<typeof generateStoryboardPrompt>>>()
const loading = ref<'prompt' | 'image'>()
const imageUrl = ref<string>()
const error = ref('')
let pending: AbortController | undefined

function clearImage() {
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
  imageUrl.value = undefined
}

function reset() {
  pending?.abort()
  pending = undefined
  loading.value = undefined
  result.value = undefined
  error.value = ''
  clearImage()
}

watch(() => props.shot, reset)
onUnmounted(reset)

async function generate(kind: 'prompt' | 'image') {
  if (loading.value) return
  const controller = new AbortController()
  pending = controller
  loading.value = kind
  error.value = ''
  try {
    if (kind === 'prompt') {
      const prompt = await generateStoryboardPrompt(props.shot.id, controller.signal)
      if (controller.signal.aborted) return
      clearImage()
      result.value = prompt
    } else if (result.value) {
      const image = await generateStoryboardImage(result.value, controller.signal)
      if (controller.signal.aborted) return
      const url = URL.createObjectURL(image)
      clearImage()
      imageUrl.value = url
    }
  } catch (cause) {
    if (!controller.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : `Couldn’t generate the storyboard ${kind}.`
    }
  } finally {
    if (pending === controller) {
      pending = undefined
      loading.value = undefined
    }
  }
}
</script>

<template>
  <div class="storyboard-prompt">
    <button type="button" :disabled="!!loading" @click="generate('prompt')">
      {{ loading === 'prompt' ? 'Generating…' : result ? 'Regenerate prompt' : 'Generate prompt' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="result" role="status">
      <p><strong>Storyboard prompt</strong></p>
      <p>{{ result.prompt }}</p>
      <p v-if="result.negative_prompt"><strong>Avoid:</strong> {{ result.negative_prompt }}</p>
    </div>
    <button v-if="result && allowImage" type="button" :disabled="!!loading" @click="generate('image')">
      {{ loading === 'image' ? 'Generating image…' : imageUrl ? 'Regenerate image' : 'Generate image' }}
    </button>
    <img v-if="imageUrl" :src="imageUrl" :alt="`Storyboard frame for ${shot.ref}`" />
  </div>
</template>

<style scoped>
.storyboard-prompt { margin-block-start: 10px; }
.storyboard-prompt p { white-space: pre-wrap; overflow-wrap: anywhere; }
.storyboard-prompt img { display: block; width: 100%; height: auto; margin-block-start: 8px; }
</style>
