export const shotTypes = ['Extreme Wide', 'Wide', 'Medium Wide', 'Medium', 'Medium Close-Up', 'Close-Up', 'Extreme Close-Up'] as const
export const cameraAngles = ['Eye Level', 'High Angle', 'Low Angle', "Bird's Eye", 'Dutch Angle', "Worm's Eye"] as const

export interface ShotFields {
  is_establishing: boolean | null
  shot_type: string
  camera_angle: string
  lens: string
  camera_movement: string
  duration: number
  characters: string[]
  dialogue: string | null
  action: string
  visual_description: string
  continuity_notes: string | null
  director_notes: string | null
}

export interface Shot extends ShotFields {
  id: number
  created_at?: string | null
  ref: string
  status: string
  constraint_warnings: string[]
  lighting_notes?: string | null
}

export type ShotTableField = 'shot_type' | 'camera_angle' | 'lens' | 'camera_movement' | 'duration' | 'action' | 'visual_description'
export type ShotNoteField = 'lighting_notes' | 'director_notes'

export type DraftEdit = {
  changes: Partial<Record<ShotTableField, string | number> & Record<ShotNoteField, string | null>>
} | { preset: string }

export interface CameraPreset {
  key: string
  label: string
}

export function listCameraPresets(signal: AbortSignal) {
  return json<CameraPreset[]>('/shots/presets', { signal })
}

export interface ShotList {
  shots: Shot[]
  warnings: string[]
}

export interface AlternateShotPlan {
  id: number
  name: string
}

async function request(path: string, options: RequestInit): Promise<Response> {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const message = typeof body?.detail === 'string' ? body.detail : body?.detail?.message
    throw new Error(typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`)
  }
  return response
}

async function json<T>(path: string, options: RequestInit): Promise<T> {
  return (await request(path, options)).json()
}

function mutation(method: string, body: object, signal: AbortSignal): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal }
}

export function listShots(sceneId: number, signal: AbortSignal) {
  return json<Shot[]>(`/scenes/${sceneId}/shots`, { signal })
}

export function listShotPlans(sceneId: number, signal: AbortSignal) {
  return json<AlternateShotPlan[]>(`/shots/scenes/${sceneId}/plans`, { signal })
}

export function refreshShotPlan(sceneId: number, signal: AbortSignal) {
  return json<AlternateShotPlan>(`/shots/scenes/${sceneId}/plans/refresh`, { method: 'POST', signal })
}

export function saveShotPlan(sceneId: number, planId: number | undefined, name: string, signal: AbortSignal) {
  const base = `/shots/scenes/${sceneId}/plans`
  return json<AlternateShotPlan>(planId === undefined ? base : `${base}/${planId}`,
    mutation(planId === undefined ? 'POST' : 'PATCH', { name }, signal))
}

export function listPlanShots(sceneId: number, planId: number, signal: AbortSignal) {
  return json<Shot[]>(`/shots/scenes/${sceneId}/plans/${planId}`, { signal })
}

export function updateDrafts(
  sceneId: number, planId: number | undefined, shotIds: number[], edit: DraftEdit, signal: AbortSignal,
) {
  const base = `/shots/scenes/${sceneId}`
  const path = planId === undefined ? base : `${base}/plans/${planId}`
  return json<Shot[]>(`${path}/drafts`, mutation('PATCH', { shot_ids: shotIds, ...edit }, signal))
}

export function reorderPlanDrafts(sceneId: number, planId: number, shotIds: number[], signal: AbortSignal) {
  return json<Shot[]>(`/shots/scenes/${sceneId}/plans/${planId}/reorder`, mutation('PUT', { shot_ids: shotIds }, signal))
}

export async function deleteShotPlan(sceneId: number, planId: number, signal: AbortSignal) {
  await request(`/shots/scenes/${sceneId}/plans/${planId}`, { method: 'DELETE', signal })
}

export function generateShots(sceneId: number, signal: AbortSignal) {
  return json<ShotList>('/shots/generate', mutation('POST', { scene_id: sceneId, replace_existing: false }, signal))
}

export function updateShot(shotId: number, changes: Partial<ShotFields>, signal: AbortSignal) {
  return json<Shot>(`/shots/${shotId}`, mutation('PATCH', changes, signal))
}

export function createShot(sceneId: number, fields: Partial<ShotFields>, signal: AbortSignal) {
  return json<Shot>(`/shots/scenes/${sceneId}`, mutation('POST', fields, signal))
}

export function reorderDrafts(anchorId: number, draftIds: number[], signal: AbortSignal) {
  return json<Shot[]>(`/shots/${anchorId}/reorder`, mutation('PUT', { shot_ids: draftIds }, signal))
}

export function approveShot(shotId: number, signal: AbortSignal) {
  return json<Shot>(`/shots/${shotId}/approve`, { method: 'POST', signal })
}

export interface StoryboardPrompt {
  shot_id: number
  prompt: string
  negative_prompt?: string | null
}

export function generateStoryboardPrompt(shotId: number, signal: AbortSignal) {
  return json<StoryboardPrompt>(`/shots/${shotId}/storyboard`, { method: 'POST', signal })
}

export async function generateStoryboardImage(prompt: StoryboardPrompt, signal: AbortSignal) {
  const response = await request(`/shots/${prompt.shot_id}/storyboard/image`, mutation('POST', {
    prompt: prompt.prompt, negative_prompt: prompt.negative_prompt,
  }, signal))
  return response.blob()
}

export function duplicateShot(shotId: number, signal: AbortSignal) {
  return json<Shot>(`/shots/${shotId}/duplicate`, { method: 'POST', signal })
}

export function splitDraft(shotId: number, signal: AbortSignal) {
  return json<Shot[]>(`/shots/${shotId}/split`, { method: 'POST', signal })
}

export function undoShotChange(sceneId: number, before: Shot[], expected: Shot[], signal: AbortSignal) {
  return json<Shot[]>(`/shots/scenes/${sceneId}/undo`, mutation('POST', { before, expected }, signal))
}

export async function deleteDraft(shotId: number, signal: AbortSignal) {
  await request(`/shots/${shotId}`, { method: 'DELETE', signal })
}
