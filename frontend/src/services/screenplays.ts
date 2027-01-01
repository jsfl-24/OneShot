export interface Screenplay {
  id: number
  filename: string
}

export interface Scene {
  id: number
  scene_number: number
  director_order?: number
  heading: string
  raw_text?: string
  main_location?: string
  location?: string
  setting?: 'INT' | 'EXT' | null
  time_of_day?: string | null
  location_unresolved?: boolean
  requires_establishing?: boolean
  analyzed: boolean
  characters: string[]
  actions: string[]
  dialogue: string[]
  narrative_context: string | null
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(`/api/screenplays${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string'
      ? body.detail
      : `The server returned HTTP ${response.status}.`)
  }
  return response.json()
}

export function listScreenplays(projectId: number, signal: AbortSignal) {
  return request<Screenplay[]>(`/projects/${projectId}`, { signal })
}

export async function getScreenplaySource(projectId: number, screenplayId: number, signal: AbortSignal) {
  const result = await request<{ text: string }>(`/projects/${projectId}/${screenplayId}/source`, { signal })
  return result.text
}

export function uploadScreenplay(projectId: number, file: File, signal: AbortSignal) {
  const body = new FormData()
  body.append('file', file)
  return request<Screenplay>(`/projects/${projectId}/upload`, { method: 'POST', body, signal })
}

export async function listScenes(screenplayId: number, signal: AbortSignal) {
  const result = await request<{ scenes: Scene[] }>(`/${screenplayId}/scenes`, { signal })
  return result.scenes
}

export function carryRevisionScenes(original: number, revision: number, pairs: { before: Scene; after: Scene }[]) {
  return request<{ copied: number }>(`/${revision}/carry-forward`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      original_screenplay_id: original,
      scenes: pairs.map(({ before, after }) => ({
        original_scene_id: before.id, revision_scene_id: after.id,
      })),
    }),
  })
}

export function reorderScenes(screenplayId: number, sceneIds: number[], signal: AbortSignal) {
  return request<{ scenes: Scene[] }>(`/${screenplayId}/scene-order`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scene_ids: sceneIds }),
    signal,
  }).then((result) => result.scenes)
}

export async function analyzeScenes(screenplayId: number, signal: AbortSignal) {
  const result = await request<{ scenes: Scene[] }>(
    `/${screenplayId}/full-pipeline?generate_shots=false`,
    { method: 'POST', signal },
  )
  return result.scenes
}

export async function updateSceneLocation(
  sceneId: number, location: { main_location: string | null; setting: 'INT' | 'EXT' | null },
  signal: AbortSignal,
): Promise<Scene> {
  const response = await fetch(`/api/scenes/${sceneId}/location`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(location),
    signal,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail : detail?.[0]?.msg
    throw new Error(typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`)
  }
  return response.json()
}
