<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { generateStoryboardPrompt, type Shot } from '../../services/shots'

const props = defineProps<{ shot: Shot }>()
const result = ref<Awaited<ReturnType<typeof generateStoryboardPrompt>>>()
const loading = ref(false)
const error = ref('')
let pending: AbortController | undefined

watch(() => props.shot, () => {
  pending?.abort()
  loading.value = false
  result.value = undefined
  error.value = ''
})
onUnmounted(() => pending?.abort())

async function generate() {
  if (loading.value) return
  const controller = new AbortController()
  pending = controller
  loading.value = true
  error.value = ''
  try {
    const prompt = await generateStoryboardPrompt(props.shot.id, controller.signal)
    if (!controller.signal.aborted) result.value = prompt
  } catch (cause) {
    if (!controller.signal.aborted) {
      error.value = cause instanceof Error ? cause.message : 'Couldn’t generate the storyboard prompt.'
    }
  } finally {
    if (pending === controller) {
      pending = undefined
      loading.value = false
    }
  }
}
</script>

<template>
  <div class="storyboard-prompt">
    <button type="button" :disabled="loading" @click="generate">
      {{ loading ? 'Generating…' : result ? 'Regenerate prompt' : 'Generate prompt' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="result" role="status">
      <p><strong>Storyboard prompt</strong></p>
      <p>{{ result.prompt }}</p>
      <p v-if="result.negative_prompt"><strong>Avoid:</strong> {{ result.negative_prompt }}</p>
    </div>
  </div>
</template>

<style scoped>
.storyboard-prompt { margin-block-start: 10px; }
.storyboard-prompt p { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
