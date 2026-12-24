import type { Shot } from './shots'

export interface OpeningState {
  version: string
  first_shot_id: number | null
  reason: string | null
  approved: boolean
}

export const openingShotTypes = ['Wide', 'Extreme Wide'] as const

export function shotCanEstablish(shot?: Shot) {
  return !!shot
    && openingShotTypes.some((type) => type === shot.shot_type)
    && !!shot.lens?.trim()
    && !!shot.action?.trim()
    && !!shot.visual_description?.trim()
    && shot.duration >= 1 && shot.duration <= 120
    && !shot.constraint_warnings?.length
}

export interface OpeningDraft {
  is_establishing: true
  shot_type: typeof openingShotTypes[number]
  camera_angle: string
  camera_movement: string
  lens: string
  duration: number
  action: string
  visual_description: string
  characters: string[]
  dialogue: string | null
  continuity_notes: string | null
  director_notes: string | null
}

async function request(sceneId: number, options: RequestInit): Promise<OpeningState> {
  const response = await fetch(`/api/scenes/${sceneId}/opening`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : body?.detail?.message
    throw new Error(typeof detail === 'string'
      ? detail
      : `Opening review failed (HTTP ${response.status}).`)
  }
  return response.json()
}

export function getOpening(sceneId: number, signal: AbortSignal) {
  return request(sceneId, { signal })
}

export function reviewOpening(
  sceneId: number, opening: OpeningState, newShot: OpeningDraft | null, signal: AbortSignal,
) {
  return request(sceneId, {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      version: opening.version,
      first_shot_id: opening.first_shot_id,
      new_shot: newShot,
    }),
  })
}
