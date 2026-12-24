import type { Shot } from './shots'

interface ProtectedDrafts {
  scene_id: number
  scene_number: number
  edited_count: number
  unknown_count: number
}

export interface ReplacementPreview {
  snapshot_id: string
  scenes: ProtectedDrafts[]
}

export interface ReplacementResult {
  shots: Shot[]
  warnings: string[]
}

export interface ScreenplayReplacementResult {
  plans: (ReplacementResult & { scene_id: number; scene_number: number })[]
  total_scenes: number
  screenplay_id: number
}

export interface ReplacementProgress {
  percent: number
  detail: string
}

export class ShotReplacementError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message)
  }
}

async function post(path: string, payload: object, signal: AbortSignal): Promise<Response> {
  const response = await fetch(`/api${path}`, {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail : detail?.message
    throw new ShotReplacementError(
      response.status,
      typeof message === 'string' ? message : `The server returned HTTP ${response.status}.`,
    )
  }
  return response
}

async function readPreview(
  scope: { scene_id: number } | { screenplay_id: number },
  signal: AbortSignal,
): Promise<ReplacementPreview> {
  const response = await post('/shots/replacement-preview', scope, signal)
  const preview: ReplacementPreview = await response.json()
  if (typeof preview?.snapshot_id !== 'string' || !preview.snapshot_id.trim() ||
      !Array.isArray(preview.scenes) || preview.scenes.some((scene) =>
        !Number.isSafeInteger(scene?.scene_id) || !Number.isSafeInteger(scene.scene_number) ||
        !Number.isSafeInteger(scene.edited_count) || scene.edited_count < 0 ||
        !Number.isSafeInteger(scene.unknown_count) || scene.unknown_count < 0 ||
        ('scene_id' in scope && scene.scene_id !== scope.scene_id)
      )) {
    throw new Error('Couldn’t verify the draft preview. Try again.')
  }
  return preview
}

export function previewSceneReplacement(sceneId: number, signal: AbortSignal) {
  return readPreview({ scene_id: sceneId }, signal)
}

export function previewScreenplayReplacement(screenplayId: number, signal: AbortSignal) {
  return readPreview({ screenplay_id: screenplayId }, signal)
}

export async function replaceSceneShots(
  sceneId: number, snapshotId: string, signal: AbortSignal,
): Promise<ReplacementResult> {
  const response = await post('/shots/generate', {
    scene_id: sceneId,
    replace_existing: true,
    confirmed_snapshot_id: snapshotId,
  }, signal)
  return response.json()
}

function processFrame(
  frame: string,
  screenplayId: number,
  progress: (value: ReplacementProgress) => void,
): ScreenplayReplacementResult | undefined {
  const lines = frame.split('\n')
  const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim()
  if (event !== 'progress' && event !== 'error' && event !== 'complete') return
  const payload = JSON.parse(lines.filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).replace(/^ /, '')).join('\n'))
  if (event === 'error') {
    throw new Error(typeof payload?.message === 'string' ? payload.message : 'Shot generation failed.')
  }
  if (event === 'progress') {
    if (typeof payload?.detail === 'string' && Number.isFinite(payload.percent)) {
      progress({ percent: Math.min(100, Math.max(0, payload.percent)), detail: payload.detail })
    }
    return
  }
  if (payload?.screenplay_id !== screenplayId || !Array.isArray(payload.plans) ||
      payload.total_scenes !== payload.plans.length || payload.plans.some((plan: unknown) =>
        !isScenePlan(plan)
      )) {
    throw new Error('The server did not return a valid batch result.')
  }
  return payload
}

function isScenePlan(plan: unknown) {
  if (!plan || typeof plan !== 'object') return false
  const fields = plan as Record<string, unknown>
  return Number.isSafeInteger(fields.scene_id) && Number.isSafeInteger(fields.scene_number) &&
    Array.isArray(fields.shots) && Array.isArray(fields.warnings)
}

export async function replaceScreenplayShots(
  screenplayId: number,
  snapshotId: string,
  signal: AbortSignal,
  progress: (value: ReplacementProgress) => void,
): Promise<ScreenplayReplacementResult> {
  const response = await post(`/screenplays/${screenplayId}/generate-shots-stream`, {
    replace_existing: true,
    confirmed_snapshot_id: snapshotId,
  }, signal)
  if (!response.body) throw new Error('The server did not start the shot generation stream.')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      const frames = buffer.replaceAll('\r\n', '\n').split('\n\n')
      buffer = done ? '' : frames.pop() ?? ''
      for (const frame of frames) {
        const result = processFrame(frame, screenplayId, progress)
        if (result) return result
      }
      if (done) break
    }
    throw new Error('Shot generation ended before completion.')
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
