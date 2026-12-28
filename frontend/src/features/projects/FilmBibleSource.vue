<script setup lang="ts">
import { computed, onUnmounted, shallowReactive, shallowRef, watch } from 'vue'
import { listScenes, type Scene } from '../../services/screenplays'

type Script = { id: number; label: string }
type Category = 'Characters' | 'Locations'
type Entry = {
  key: string
  name: string
  category: Category
  uses: Map<number, { script: Script; scenes: Scene[] }>
  sceneCount: number
}

const props = defineProps<{ scripts: Script[]; current?: { id: number; scenes: Scene[] }; navigationDisabled: boolean }>()
const emit = defineEmits<{ openScene: [screenplayId: number, sceneId: number] }>()
const results = shallowReactive(new Map<number, Scene[] | 'loading' | 'failed'>())
const query = shallowRef('')
const category = shallowRef<Category | ''>('')
const lifetime = new AbortController()
onUnmounted(() => lifetime.abort())

const categories: Category[] = ['Characters', 'Locations']
const loading = computed(() => props.scripts.some(({ id }) => results.get(id) === 'loading'))
const failed = computed(() => props.scripts.filter(({ id }) => results.get(id) === 'failed'))

function cleanLabel(label: string) {
  return label.trim().replace(/\s+/g, ' ')
}

function normalize(label: string) {
  return cleanLabel(label).normalize('NFC').toLowerCase()
}

const entries = computed(() => {
  const groups = new Map<string, Entry>()
  for (const script of props.scripts) {
    const scenes = results.get(script.id)
    if (!Array.isArray(scenes)) continue
    for (const scene of scenes) {
      const inventory: [Category, string[]][] = [
        ['Characters', scene.analyzed ? scene.characters : []],
        ['Locations', scene.main_location && !scene.location_unresolved ? [scene.main_location] : []],
      ]
      const seen = new Set<string>()
      for (const [kind, labels] of inventory) {
        for (const label of labels) {
          const name = cleanLabel(label)
          const key = `${kind}:${normalize(name)}`
          if (!name || seen.has(key)) continue
          seen.add(key)
          let entry = groups.get(key)
          if (!entry) {
            entry = { key, category: kind, name, uses: new Map(), sceneCount: 0 }
            groups.set(key, entry)
          }
          let use = entry.uses.get(script.id)
          if (!use) {
            use = { script, scenes: [] }
            entry.uses.set(script.id, use)
          }
          use.scenes.push(scene)
          entry.sceneCount++
        }
      }
    }
  }
  return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name))
})

const sections = computed(() => {
  const search = normalize(query.value)
  return categories
    .filter((kind) => !category.value || category.value === kind)
    .map((kind) => ({
      name: kind,
      entries: entries.value.filter((entry) => entry.category === kind && normalize(entry.name).includes(search)),
    }))
    .filter((section) => section.entries.length)
})

async function loadScenes(id: number) {
  results.set(id, 'loading')
  try {
    const scenes = await listScenes(id, lifetime.signal)
    if (!lifetime.signal.aborted && results.get(id) === 'loading') results.set(id, scenes)
  } catch {
    if (!lifetime.signal.aborted && results.get(id) === 'loading') results.set(id, 'failed')
  }
}

watch([() => props.scripts, () => props.current], ([scripts, current]) => {
  if (current) results.set(current.id, current.scenes)
  for (const { id } of scripts) {
    if (!results.has(id)) void loadScenes(id)
  }
}, { immediate: true })

function retry() {
  for (const { id } of failed.value) void loadScenes(id)
}
</script>

<template>
  <section class="film-bible" aria-labelledby="film-bible-source-heading">
    <h4 id="film-bible-source-heading">Film Bible index</h4>
    <p>Browse characters and resolved locations from saved scenes. Character mentions are unreviewed.</p>
    <p v-if="!scripts.length">Upload a screenplay to see its characters and locations here.</p>
    <template v-else>
      <div class="bible-filters">
        <label>
          Search entries
          <input v-model="query" type="search" />
        </label>
        <label>
          Category
          <select v-model="category">
            <option value="">All categories</option>
            <option v-for="kind in categories" :key="kind" :value="kind">{{ kind }}</option>
          </select>
        </label>
      </div>
      <p v-if="loading" role="status">Loading screenplay scenes…</p>
      <div v-if="failed.length">
        <p role="alert">Couldn’t load scenes from {{ failed.map(({ label }) => label).join(', ') }}.</p>
        <button type="button" @click="retry">Retry failed screenplays</button>
      </div>
      <p v-if="!sections.length && !loading && !failed.length">
        {{ entries.length ? 'No entries match your search and category.' : 'No character mentions or resolved locations are available yet.' }}
      </p>
      <section v-for="section in sections" :key="section.name">
        <h5>{{ section.name }}</h5>
        <details v-for="entry in section.entries" :key="entry.key" class="bible-entry">
          <summary>
            <strong>{{ entry.name }}</strong>
            <small>{{ entry.sceneCount }} {{ entry.sceneCount === 1 ? 'scene' : 'scenes' }}</small>
          </summary>
          <p v-if="entry.category === 'Characters' && entry.uses.size > 1">
            This name appears in multiple screenplays. The character identity needs review.
          </p>
          <section v-for="{ script, scenes } in entry.uses.values()" :key="script.id" class="bible-source">
            <h6>{{ script.label }}</h6>
            <ul>
              <li v-for="scene in scenes" :key="scene.id">
                <button type="button" class="quiet" :disabled="navigationDisabled" @click="emit('openScene', script.id, scene.id)">
                  Scene {{ scene.scene_number }} · {{ scene.heading }}
                </button>
              </li>
            </ul>
          </section>
        </details>
      </section>
    </template>
  </section>
</template>

<style scoped>
.film-bible { display: grid; gap: var(--space-3); }
.film-bible > :is(h4, p) { margin: 0; }
.bible-filters { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: var(--space-3); }
.bible-filters :is(input, select) {
  box-sizing: border-box;
  display: block;
  width: 100%;
  margin-top: 4px;
  padding: 8px;
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  background: var(--shell-surface);
  color: var(--text);
  font: inherit;
}
.bible-entry { border-block-start: 1px solid var(--shell-line); padding: var(--space-2) 0; }
.bible-entry summary { cursor: pointer; overflow-wrap: anywhere; padding-block: 4px; }
.bible-entry summary small { margin-inline-start: var(--space-2); }
.bible-source h6 { margin: var(--space-3) 0 var(--space-2); font-size: .9rem; }
.bible-source ul { list-style: none; margin: 0; padding: 0; }
.bible-source button { text-align: start; overflow-wrap: anywhere; }
@media (max-width: 480px) {
  .bible-filters { grid-template-columns: minmax(0, 1fr); }
}
</style>
