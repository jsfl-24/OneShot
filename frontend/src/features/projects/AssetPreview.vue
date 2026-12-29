<script setup lang="ts">
import { computed, ref } from 'vue'
import { assetContentUrl, type Asset } from '../../services/assets'

const props = defineProps<{ asset: Asset }>()
const content = computed(() => assetContentUrl(props.asset.project_id, props.asset.id))
const previewError = ref(false)
</script>

<template>
  <p v-if="asset.missing" role="status">This local file is missing.</p>
  <div v-else class="asset-media">
    <p v-if="previewError" role="status">Couldn’t preview this file. Download the local copy to open it.</p>
    <img v-else-if="asset.media_type.startsWith('image/')" :src="content" :alt="asset.name" @error="previewError = true" />
    <audio v-else-if="asset.media_type.startsWith('audio/')" :src="content" :aria-label="asset.name"
      controls preload="metadata" @error="previewError = true" />
    <div class="asset-actions">
      <a v-if="['application/pdf', 'text/plain'].includes(asset.media_type)"
        :href="content" target="_blank" rel="noopener noreferrer">Open local document</a>
      <a :href="content" :download="asset.filename">Download local copy</a>
    </div>
  </div>
</template>

<style scoped>
.asset-media :is(img, audio) { display: block; max-width: 100%; }
.asset-media img { max-height: 36vh; object-fit: contain; }
.asset-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); }
</style>
