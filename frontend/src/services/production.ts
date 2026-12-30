import type { ProductionSchedule } from './production-schedule'

export interface SavedProduction {
  version: number
  schedule: ProductionSchedule
}

async function request(screenplayId: number, options: RequestInit): Promise<SavedProduction> {
  const response = await fetch(`/api/screenplays/${screenplayId}/production`, options)
  if (response.ok) return response.json()
  const body = await response.json().catch(() => ({}))
  const detail = body.detail
  throw new Error(typeof detail === 'string' ? detail : detail?.message ?? detail?.[0]?.msg ?? 'Could not load or save the schedule.')
}

export function getProduction(screenplayId: number, signal: AbortSignal) {
  return request(screenplayId, { signal })
}

export function saveProduction(screenplayId: number, snapshot: SavedProduction, signal: AbortSignal) {
  return request(screenplayId, {
    method: 'PUT', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot),
  })
}

function twoDigits(value: number) {
  return String(value).padStart(2, '0')
}

export function localDateTime(value: string | Date) {
  const date = typeof value === 'string' ? new Date(value) : value
  if (!Number.isFinite(date.getTime())) return ''
  return `${date.getFullYear()}-${twoDigits(date.getMonth() + 1)}-${twoDigits(date.getDate())}T${twoDigits(date.getHours())}:${twoDigits(date.getMinutes())}`
}

export function savedDateTime(value: string) {
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? date.toISOString() : ''
}
