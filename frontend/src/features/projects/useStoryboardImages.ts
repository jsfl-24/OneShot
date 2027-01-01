import { ref, watch } from 'vue'
import { assetContentUrl, listAssets, type Asset } from '../../services/assets'

export function useStoryboardImages(projectId: () => number | undefined, revision: () => number) {
  const assets = ref<Asset[]>([])
  const failed = ref(false)
  const retry = ref(0)
  const broken = ref(new Set<number>())

  watch([projectId, revision, retry], async ([id], previous, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    if (id !== previous[0]) assets.value = []
    failed.value = false
    if (id === undefined) return
    try {
      const result = await listAssets(id, controller.signal)
      if (controller.signal.aborted) return
      assets.value = result.filter((asset) => !asset.missing && asset.media_type.startsWith('image/'))
      broken.value.clear()
    } catch {
      if (!controller.signal.aborted) {
        failed.value = true
        assets.value = []
      }
    }
  }, { immediate: true })

  function forShot(shotId: number | undefined) {
    const id = projectId()
    if (id === undefined || shotId === undefined) return
    const asset = assets.value.find((asset) => !broken.value.has(asset.id)
      && asset.links.some((link) => link.target_kind === 'storyboard' && link.target_id === shotId))
    if (!asset) return
    const url = assetContentUrl(id, asset.id)
    const version = revision() + retry.value
    return { id: asset.id, name: asset.name, src: version ? `${url}?v=${version}` : url }
  }

  return { forShot, failed, retry, markBroken: (id: number) => broken.value.add(id) }
}
