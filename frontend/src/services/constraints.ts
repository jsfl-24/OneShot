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

async function request(projectId: number, options: RequestInit): Promise<ProjectConstraints> {
  const response = await fetch(`/api/projects/${projectId}/constraints`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail : detail?.message
    throw new Error(typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`)
  }
  return response.json()
}

export function getConstraints(projectId: number, signal: AbortSignal) {
  return request(projectId, { signal })
}

export function saveConstraints(
  projectId: number, values: Partial<ConstraintValues>, confirm: boolean, signal: AbortSignal,
) {
  return request(projectId, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...values, confirm }),
    signal,
  })
}
