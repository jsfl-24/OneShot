export const cameraMovements = ['Static', 'Pan', 'Tilt', 'Dolly', 'Track', 'Crane', 'Handheld'] as const
type CameraMovement = typeof cameraMovements[number]

export interface ConstraintValues {
  available_lenses: string[] | null
  camera_movement_allowed: CameraMovement[] | null
  high_angle_possible: boolean | null
  low_angle_possible: boolean | null
  location_constraints: string | null
  equipment_constraints: string | null
  director_preferences: string | null
  additional_notes: string | null
}

export interface ProjectConstraints extends ConstraintValues {
  confirmed: boolean
}

export interface SceneConstraints extends ProjectConstraints {
  overrides: Partial<ConstraintValues>
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(`/api/projects/${path}/constraints`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail : detail?.message
    throw new Error(typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`)
  }
  return response.json()
}

export function getConstraints(projectId: number, signal: AbortSignal) {
  return request<ProjectConstraints>(String(projectId), { signal })
}

export function saveConstraints(
  projectId: number, values: Partial<ConstraintValues>, confirm: boolean, signal: AbortSignal,
) {
  return request<ProjectConstraints>(String(projectId), {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...values, confirm }),
    signal,
  })
}

export function getSceneConstraints(projectId: number, sceneId: number, signal: AbortSignal) {
  return request<SceneConstraints>(`${projectId}/scenes/${sceneId}`, { signal })
}

export function saveSceneConstraints(
  projectId: number, sceneId: number, values: Partial<ConstraintValues>, signal: AbortSignal,
) {
  return request<SceneConstraints>(`${projectId}/scenes/${sceneId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(values),
    signal,
  })
}
