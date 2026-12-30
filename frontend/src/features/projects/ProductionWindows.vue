<script setup lang="ts">
import { localDateTime, savedDateTime } from '../../services/production'
import type { ProductionSchedule } from '../../services/production-schedule'

type Windows = ProductionSchedule['actors'][number]['availability']
const props = defineProps<{ label: string; modelValue: Windows }>()
const emit = defineEmits<{ 'update:modelValue': [value: Windows] }>()

function setState(event: Event) {
  const state = (event.target as HTMLSelectElement).value
  emit('update:modelValue', state === 'unknown' ? null : state === 'unavailable' ? [] : [{ start: '', end: '' }])
}

function update(index: number, field: 'start' | 'end', event: Event) {
  const value = savedDateTime((event.target as HTMLInputElement).value)
  emit('update:modelValue', (props.modelValue ?? []).map((window, item) => item === index ? { ...window, [field]: value } : window))
}
</script>

<template>
  <fieldset class="production-windows">
    <legend>{{ label }}</legend>
    <label>
      Status
      <select :value="modelValue === null ? 'unknown' : modelValue.length ? 'windows' : 'unavailable'" @change="setState">
        <option value="unknown">Unconfirmed</option>
        <option value="unavailable">Unavailable</option>
        <option value="windows">Dated windows</option>
      </select>
    </label>
    <div v-for="(window, index) in modelValue" :key="index" class="production-window">
      <label>Start <input type="datetime-local" required :value="localDateTime(window.start)" @change="update(index, 'start', $event)"></label>
      <label>End <input type="datetime-local" required :value="localDateTime(window.end)" @change="update(index, 'end', $event)"></label>
      <button type="button" class="quiet" @click="emit('update:modelValue', modelValue?.filter((_, item) => item !== index) ?? null)">Remove window</button>
    </div>
    <button v-if="modelValue?.length" type="button" class="quiet"
      @click="emit('update:modelValue', [...modelValue, { start: '', end: '' }])">Add window</button>
  </fieldset>
</template>

<style scoped>
.production-windows { border: 0; margin: 0; padding: 0; min-width: 0; }
.production-windows legend { font-weight: 600; padding: 0; }
.production-window { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; margin-block: 8px; }
label { display: grid; gap: 4px; max-width: fit-content; }
input, select { font: inherit; max-width: 100%; }
</style>
