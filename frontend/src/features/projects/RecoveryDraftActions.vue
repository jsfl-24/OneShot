<script setup lang="ts">
import type { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{
  recovery: ReturnType<typeof useRecoveryDraft>
  disabled?: boolean
}>()
const { saved, recovered, stale, error, save, restoreStale, discard } = props.recovery
</script>

<template>
  <div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="stale" role="status">The saved record changed. Review or copy your draft before discarding it.</p>
    <p v-else-if="saved" role="status">{{ recovered ? 'Recovered draft' : 'Draft saved' }}</p>
    <button v-if="stale && !recovered" type="button" class="quiet" :disabled="disabled" @click="restoreStale">Review draft</button>
    <button v-if="!stale" type="button" class="quiet" :disabled="disabled" @click="save">Save draft</button>
    <button v-if="saved" type="button" class="quiet" :disabled="disabled" @click="discard">Discard draft</button>
  </div>
</template>
