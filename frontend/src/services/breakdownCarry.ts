export interface BreakdownCarryRequest {
  original_screenplay_id: number
  revision_screenplay_id: number
  scenes: { original_scene_id: number; revision_scene_id: number }[]
}

export interface BreakdownCarryPreview {
  snapshot: string
  scenes: {
    revision_scene_id: number
    changed: boolean
    occupied: boolean
    links: {
      id: number
      name: string
      notes: string | null
      quantity: number | null
      evidence: string | null
      evidence_lost: boolean
    }[]
  }[]
}

async function request<T>(projectId: number, action: string, body: object, signal: AbortSignal) {
  const response = await fetch(`/api/projects/${projectId}/breakdown/${action}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string'
      ? data.detail
      : `The server returned HTTP ${response.status}.`)
  }
  return response.json() as Promise<T>
}

export function previewBreakdown(projectId: number, body: BreakdownCarryRequest, signal: AbortSignal) {
  return request<BreakdownCarryPreview>(projectId, 'carry-preview', body, signal)
}

export function carryBreakdown(
  projectId: number,
  body: BreakdownCarryRequest & { snapshot: string; link_ids: number[] },
  signal: AbortSignal,
) {
  return request<{ copied: number }>(projectId, 'carry', body, signal)
}
