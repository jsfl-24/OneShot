import type { Scene } from '../../services/screenplays'

export function compareScenes(original: Scene[], revision: Scene[]) {
  const heading = (scene: Scene) => scene.heading.trim().replace(/\s+/g, ' ').toUpperCase()
  const text = (scene: Scene) => (scene.raw_text ?? '').replace(/\s+/g, ' ').trim()
  const exact = (scene: Scene) => JSON.stringify([heading(scene), text(scene)])
  const matches = new Map<string, number>()
  const removed = new Set(original)
  for (const scene of original) {
    const key = exact(scene)
    matches.set(key, (matches.get(key) ?? 0) + 1)
  }
  const added = new Set<Scene>()
  for (const scene of revision) {
    const key = exact(scene)
    const count = matches.get(key) ?? 0
    if (count) matches.set(key, count - 1)
    else added.add(scene)
  }
  for (const scene of original) {
    const key = exact(scene)
    const count = matches.get(key) ?? 0
    if (count) matches.set(key, count - 1)
    else removed.delete(scene)
  }

  const group = (scenes: Set<Scene>) => {
    const groups = new Map<string, Scene[]>()
    for (const scene of scenes) {
      const key = heading(scene)
      const group = groups.get(key) ?? []
      group.push(scene)
      groups.set(key, group)
    }
    return groups
  }
  const beforeGroups = group(removed)
  const afterGroups = group(added)
  const changed: { before: Scene; after: Scene }[] = []
  for (const [key, after] of afterGroups) {
    const before = beforeGroups.get(key)
    if (before?.length !== 1 || after.length !== 1) continue
    changed.push({ before: before[0], after: after[0] })
    removed.delete(before[0])
    added.delete(after[0])
  }
  return { added: [...added], removed: [...removed], changed }
}
