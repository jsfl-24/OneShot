export interface Screenplay {
  id: number
  filename: string
}

export interface Scene {
  id: number
  scene_number: number
  heading: string
  raw_text?: string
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

export function uploadScreenplay(projectId: number, file: File, signal: AbortSignal) {
  const body = new FormData()
  body.append('file', file)
  return request<Screenplay>(`/projects/${projectId}/upload`, { method: 'POST', body, signal })
}

export async function listScenes(screenplayId: number, signal: AbortSignal) {
  const result = await request<{ scenes: Scene[] }>(`/${screenplayId}/scenes`, { signal })
  return result.scenes
}

export async function analyzeScenes(screenplayId: number, signal: AbortSignal) {
  const result = await request<{ scenes: Scene[] }>(
    `/${screenplayId}/full-pipeline?generate_shots=false`,
    { method: 'POST', signal },
  )
  return result.scenes
}
