<script setup lang="ts">
import { computed, ref } from 'vue'

defineEmits<{ exit: [] }>()

const scenes = [
  {
    heading: 'INT. PROJECTION BOOTH – NIGHT',
    script: 'Mara threads the last reel. Through the booth window, a single seat is lit.',
    shots: ['Wide · Static · Projection booth and window', 'Close-up · Static · Mara threads the film'],
  },
  {
    heading: 'EXT. CINEMA – DAWN',
    script: 'Mara locks the cinema doors. The marquee goes dark as the first bus arrives.',
    shots: ['Wide · Static · The cinema entrance at dawn', 'Medium · Pan · Mara turns toward the bus'],
  },
]
const selected = ref(0)
const scene = computed(() => scenes[selected.value])
</script>

<template>
  <main class="page demo-workspace" aria-labelledby="demo-title">
    <header>
      <div>
        <h1 id="demo-title">Last Reel</h1>
        <p>Offline demo · Read-only sample project</p>
      </div>
      <button type="button" class="quiet" @click="$emit('exit')">Exit demo</button>
    </header>
    <label for="demo-scene">Scene</label>
    <select id="demo-scene" v-model="selected">
      <option v-for="(sample, index) in scenes" :key="sample.heading" :value="index">
        {{ index + 1 }}. {{ sample.heading }}
      </option>
    </select>
    <section aria-labelledby="demo-script">
      <h2 id="demo-script">Screenplay</h2>
      <p>{{ scene.script }}</p>
    </section>
    <section aria-labelledby="demo-shots">
      <h2 id="demo-shots">Shot list</h2>
      <ol>
        <li v-for="shot in scene.shots" :key="shot">{{ shot }}</li>
      </ol>
    </section>
  </main>
</template>

<style scoped>
.demo-workspace header { display: flex; align-items: start; justify-content: space-between; gap: 16px; }
.demo-workspace label { display: block; margin-block-end: 6px; }
.demo-workspace select { max-width: 100%; }
.demo-workspace section { margin-block-start: 24px; }
</style>
