<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

type Service = { id: string; label: string; status: 'ready' | 'unavailable' | 'unknown'; detail: string }
const emit = defineEmits<{ demo: [] }>()
const dialog = ref<HTMLDialogElement>()
const checking = ref(true)
const services = ref<Service[]>([])
const available = computed(() => services.value.length > 0 && services.value.every((service) => service.status === 'ready'))
const dependencies = [
  { id: 'llm', label: 'LiteRT LLM' },
  { id: 'embedding', label: 'EmbeddingGemma' },
  { id: 'knowledge', label: 'Knowledge store' },
]
let active: AbortController | undefined

async function check() {
  active?.abort()
  const probe = new AbortController()
  active = probe
  checking.value = true
  const timeout = window.setTimeout(() => probe.abort(), 13000)
  let api: Service = { id: 'api', label: 'OneShot API', status: 'unavailable', detail: 'The local API did not respond.' }
  let results: Service[] = []
  try {
    const options = { signal: probe.signal, cache: 'no-store' as const }
    const health = await fetch('/api/health', options)
    if (!health.ok) throw new Error(`Health check returned HTTP ${health.status}.`)
    if ((await health.json()).status !== 'ok') throw new Error('The local API reported an unexpected health status.')
    api = { ...api, status: 'ready', detail: 'The local API passed its health check.' }
    const response = await fetch('/api/diagnostics', options)
    if (!response.ok) throw new Error(`Diagnostics returned HTTP ${response.status}.`)
    const body = await response.json()
    if (!Array.isArray(body.services)) throw new Error('The local API returned an unexpected diagnostics response.')
    results = dependencies.map((dependency) => {
      const result = body.services.find((item: Service) => item?.id === dependency.id)
      if ((result?.status === 'ready' || result?.status === 'unavailable') && typeof result.detail === 'string') {
        return { ...dependency, status: result.status, detail: result.detail }
      }
      return { ...dependency, status: 'unknown', detail: 'No status was returned.' }
    })
  } catch (error) {
    const detail = probe.signal.aborted ? 'The check timed out.' : error instanceof Error ? error.message : 'The check failed.'
    if (api.status === 'unavailable') api.detail = detail
    results = dependencies.map((dependency) => ({
      ...dependency, status: 'unknown', detail: api.status === 'ready' ? detail : 'Waiting for the local API.',
    }))
  } finally {
    window.clearTimeout(timeout)
    if (active === probe) {
      services.value = [api, ...results]
      checking.value = false
      active = undefined
    }
  }
}

function open() {
  if (dialog.value && !dialog.value.open) dialog.value.showModal()
}

onMounted(check)
onBeforeUnmount(() => {
  active?.abort()
  active = undefined
})
defineExpose({ open })
</script>

<template>
  <section v-if="checking || !available" class="startup-status" aria-label="Local services">
    <span role="status">{{ checking ? 'Checking local services…' : 'Some local services need attention.' }}</span>
    <button type="button" class="quiet" @click="open">Service diagnostics</button>
    <button type="button" class="quiet" @click="emit('demo')">Open offline demo</button>
  </section>
  <dialog ref="dialog" class="project-dialog" aria-labelledby="diagnostics-title">
    <h2 id="diagnostics-title">Service diagnostics</h2>
    <p v-if="checking" role="status">Checking local services…</p>
    <ul v-else>
      <li v-for="service in services" :key="service.id">
        <strong>{{ service.label }}</strong>
        <span> · {{ service.status === 'ready' ? 'Ready' : service.status === 'unavailable' ? 'Unavailable' : 'Not checked' }}</span>
        <p>{{ service.detail }}</p>
      </li>
    </ul>
    <div class="dialog-actions">
      <button type="button" class="quiet" @click="emit('demo')">Open offline demo</button>
      <button type="button" class="quiet" @click="dialog?.close()">Close</button>
      <button type="button" :disabled="checking" @click="check">Retry checks</button>
    </div>
  </dialog>
</template>

<style scoped>
.startup-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 8px clamp(12px, 3vw, 28px);
  border-bottom: 1px solid var(--shell-line);
}
li p { margin: 4px 0 12px; }
</style>
