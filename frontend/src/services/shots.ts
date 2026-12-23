export interface Shot {
  id: number
  ref: string
  status: string
  shot_type: string
  camera_angle: string
  lens: string
  camera_movement: string
  duration: number
  action: string
  visual_description: string
  constraint_warnings: string[]
}

interface ShotList {
  shots: Shot[]
  warnings: string[]
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const message = typeof body?.detail === 'string' ? body.detail : body?.detail?.message
    throw new Error(typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`)
  }
  return response.json()
}

export function listShots(sceneId: number, signal: AbortSignal) {
  return request<Shot[]>(`/scenes/${sceneId}/shots`, { signal })
}

export async function constraintsConfirmed(projectId: number, signal: AbortSignal) {
  const result = await request<{ confirmed: boolean }>(`/projects/${projectId}/constraints`, { signal })
  return result.confirmed
}

export function generateShots(sceneId: number, signal: AbortSignal) {
  return request<ShotList>('/shots/generate', {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scene_id: sceneId, replace_existing: false }),
  })
}
