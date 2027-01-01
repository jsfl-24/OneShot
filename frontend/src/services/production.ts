import { downloadBlob } from './download'
import { exteriorNight, sceneLocation, type DayReview, type ProductionSchedule } from './production-schedule'

export interface SavedProduction {
  version: number
  schedule: ProductionSchedule
}

export class ProductionConflictError extends Error {}

async function checkedResponse(screenplayId: number, options: RequestInit, suffix = '') {
  const response = await fetch(`/api/screenplays/${screenplayId}/production${suffix}`, options)
  if (response.ok) return response
  const body = await response.json().catch(() => ({}))
  const detail = body.detail
  const message = typeof detail === 'string' ? detail : detail?.message ?? detail?.[0]?.msg
    ?? (suffix ? 'Could not download the call sheet.' : 'Could not load or save the schedule.')
  if (response.status === 409) throw new ProductionConflictError(message)
  throw new Error(message)
}

export async function getProduction(screenplayId: number, signal: AbortSignal): Promise<SavedProduction> {
  return (await checkedResponse(screenplayId, { signal })).json()
}

export async function saveProduction(screenplayId: number, snapshot: SavedProduction, signal: AbortSignal): Promise<SavedProduction> {
  return (await checkedResponse(screenplayId, {
    method: 'PUT', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot),
  })).json()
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

function localTimestamp(time: Date) {
  const offset = -time.getTimezoneOffset()
  const hours = twoDigits(Math.floor(Math.abs(offset) / 60))
  const minutes = twoDigits(Math.abs(offset) % 60)
  const seconds = `${twoDigits(time.getSeconds())}.${String(time.getMilliseconds()).padStart(3, '0')}`
  return `${localDateTime(time)}:${seconds}${offset < 0 ? '-' : '+'}${hours}:${minutes}`
}

export async function downloadCallSheet(
  screenplayId: number, version: number, dayId: string, review: DayReview, timeZone: string, signal: AbortSignal,
) {
  const response = await checkedResponse(screenplayId, {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      version, day_id: dayId, time_zone: timeZone, call: localTimestamp(review.call), wrap: localTimestamp(review.wrap),
      actor_calls: review.actorCalls.map(({ actor, time }) => ({ name: actor, time: localTimestamp(time) })),
      scenes: review.slots.map((slot) => ({
        scene_id: slot.scene.id, start: localTimestamp(slot.start), end: localTimestamp(slot.end),
        location: sceneLocation(slot.scene), exterior_night: exteriorNight(slot.scene),
        cast: slot.actors.map((actor) => ({ name: actor, look: slot.looks[actor] })),
      })),
    }),
  }, '/call-sheet.pdf')
  const filename = /filename="([^"]+)"/i.exec(response.headers.get('Content-Disposition') ?? '')?.[1]
  const blob = await response.blob()
  signal.throwIfAborted()
  downloadBlob(blob, filename ?? `oneshot-screenplay-${screenplayId}-call-sheet.pdf`)
}
