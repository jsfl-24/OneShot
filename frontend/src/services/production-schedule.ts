import type { Scene } from './screenplays'

export type ProductionWindow = { start: string; end: string }
export type ProductionActor = { name: string; characters: string[]; availability: ProductionWindow[] | null }
export type ProductionEquipment = { name: string; availability: ProductionWindow[] | null }
export type ProductionLocation = {
  name: string
  group: string
  availability: ProductionWindow[] | null
  night_windows: ProductionWindow[] | null
}
export type ProductionScene = {
  scene_id: number
  minutes: number
  setup_minutes: number
  travel_minutes: number
  look_change_minutes: number
  looks: Record<string, string>
  equipment?: string[]
}
export const budgetCurrencies = ['USD', 'EUR', 'GBP', 'INR', 'CAD', 'AUD'] as const
export const budgetCategories = {
  cast_crew: 'Cast and crew', locations: 'Locations', equipment: 'Equipment', other: 'Other expenses',
} as const
export type BudgetCategory = keyof typeof budgetCategories
export type DayBudget = Record<BudgetCategory, number | null>
export type ProductionTake = {
  shot_ref: string; number: number; result: 'usable' | 'preferred' | 'retake'; note: string | null
}
export type ProductionSceneProgress = {
  scene_id: number; status: 'to_shoot' | 'in_progress' | 'complete'; takes: ProductionTake[]
}
export type ProductionDay = {
  id: string; name: string; call: string; scene_ids: number[]; confirmed: boolean; checklist?: string[]
  budget?: DayBudget | null
}
export type ProductionSchedule = {
  actors: ProductionActor[]
  locations: ProductionLocation[]
  scenes: ProductionScene[]
  days: ProductionDay[]
  equipment?: ProductionEquipment[]
  budget_currency?: typeof budgetCurrencies[number] | null
  scene_progress?: ProductionSceneProgress[]
}

export type ProductionIssue = { kind: 'conflict' | 'unconfirmed'; message: string }
export type ProductionSlot = {
  scene: Scene
  start: Date
  end: Date
  actors: string[]
  looks: Record<string, string>
  lookChanges: string[]
  equipment: string[]
  issues: ProductionIssue[]
}
export type DayReview = {
  call: Date
  wrap: Date
  slots: ProductionSlot[]
  actorCalls: { actor: string; time: Date }[]
  issues: ProductionIssue[]
  time: { shooting: number; setup: number; travel: number; lookChange: number; missing: number }
}
export type SceneSuggestion = {
  slot: ProductionSlot
  addedBookingDays: number
  proximity: number
  bookedActors: string[]
}

const minute = 60_000
const normalized = (value: string) => value.trim().replace(/\s+/g, ' ').toLowerCase()

export const sceneLocation = (scene: Scene) => (scene.main_location || scene.location || '').trim()
export const exteriorNight = (scene: Scene) =>
  scene.setting === 'EXT' && /\b(?:night|midnight)\b/i.test(scene.time_of_day ?? '')

function checkWindows(
  issues: ProductionIssue[], windows: ProductionWindow[] | null | undefined, label: string, start: number, end: number,
) {
  if (windows == null) {
    issues.push({ kind: 'unconfirmed', message: `${label} is unconfirmed.` })
    return
  }
  const ordered = windows.map((window) => [Date.parse(window.start), Date.parse(window.end)])
  if (ordered.some(([open, close]) => !Number.isFinite(open) || !Number.isFinite(close) || close <= open)) {
    issues.push({ kind: 'unconfirmed', message: `${label} has an incomplete window.` })
    return
  }
  ordered.sort((left, right) => left[0] - right[0])
  let covered = start
  for (const [open, close] of ordered) {
    if (open > covered) break
    covered = Math.max(covered, close)
    if (covered >= end) return
  }
  issues.push({ kind: 'conflict', message: `${label} does not cover this slot.` })
}

function buildDayReview(schedule: ProductionSchedule, scenes: Scene[], dayIndex: number): DayReview {
  const day = schedule.days[dayIndex]
  const call = new Date(day?.call ?? '')
  const wrap = new Date(call.getTime() + 12 * 60 * minute)
  const time = { shooting: 0, setup: 0, travel: 0, lookChange: 0, missing: 0 }
  const review: DayReview = { call, wrap, slots: [], actorCalls: [], issues: [], time }
  if (Number.isNaN(call.getTime())) {
    review.issues.push({ kind: 'unconfirmed', message: 'Set a valid call date and time.' })
    return review
  }
  const cast = new Map(schedule.actors.flatMap((actor) => actor.characters.map((name) => [normalized(name), actor] as const)))
  const locations = new Map(schedule.locations.map((location) => [normalized(location.name), location]))
  const equipmentCatalog = new Map(schedule.equipment?.map((unit) => [normalized(unit.name), unit]))
  const details = new Map(schedule.scenes.map((item) => [item.scene_id, item]))
  const source = new Map(scenes.map((scene) => [scene.id, scene]))
  const previousLooks = new Map<string, string>()
  const calls = new Map<string, Date>()
  let start = call.getTime()
  for (const id of day.scene_ids) {
    const scene = source.get(id)
    if (!scene) {
      review.issues.push({ kind: 'unconfirmed', message: `Scene #${id} is missing from this revision.` })
      time.missing++
      continue
    }
    const issues: ProductionIssue[] = []
    const estimate = details.get(id)
    const shooting = estimate?.minutes ?? 0
    if (shooting <= 0) {
      issues.push({ kind: 'unconfirmed', message: 'Scene time is unconfirmed.' })
    }
    if (!scene.analyzed) issues.push({ kind: 'unconfirmed', message: 'Scene characters are unconfirmed.' })
    const actors = new Set<ProductionActor>()
    for (const character of new Set(scene.characters)) {
      const actor = cast.get(normalized(character))
      if (actor) actors.add(actor)
      else issues.push({ kind: 'unconfirmed', message: `Map ${character} to an actor.` })
    }
    const looks: Record<string, string> = Object.create(null)
    const lookChanges: string[] = []
    for (const actor of actors) {
      const look = estimate && Object.hasOwn(estimate.looks, actor.name) ? estimate.looks[actor.name].trim() : ''
      if (!look) {
        issues.push({ kind: 'unconfirmed', message: `${actor.name}’s look is unconfirmed.` })
        continue
      }
      looks[actor.name] = look
      const previous = previousLooks.get(actor.name)
      if (previous && normalized(previous) !== normalized(look)) lookChanges.push(actor.name)
      previousLooks.set(actor.name, look)
    }
    if (lookChanges.length && !estimate?.look_change_minutes) {
      issues.push({ kind: 'unconfirmed', message: `Allow look-change time for ${lookChanges.join(', ')}.` })
    }
    const setup = estimate?.setup_minutes ?? 0
    const travel = estimate?.travel_minutes ?? 0
    const lookChange = lookChanges.length ? estimate?.look_change_minutes ?? 0 : 0
    time.shooting += shooting
    time.setup += setup
    time.travel += travel
    time.lookChange += lookChange
    if (shooting <= 0 || (lookChanges.length && !lookChange)) time.missing++
    const shootStart = start + (setup + travel + lookChange) * minute
    const end = shootStart + shooting * minute
    if (end > wrap.getTime()) issues.push({ kind: 'conflict', message: 'This scene runs past the 12-hour wrap.' })
    for (const actor of actors) {
      checkWindows(issues, actor.availability, `${actor.name}’s availability`, start, end)
      if (!calls.has(actor.name)) calls.set(actor.name, new Date(start))
    }
    const locationName = sceneLocation(scene)
    const location = locations.get(normalized(locationName))
    if (!locationName || scene.location_unresolved) {
      issues.push({ kind: 'unconfirmed', message: 'Scene location is unconfirmed.' })
    } else {
      checkWindows(issues, location?.availability, `${locationName} availability`, start, end)
    }
    if (!scene.setting || !scene.time_of_day?.trim()) {
      issues.push({ kind: 'unconfirmed', message: 'Scene setting or time of day is unconfirmed.' })
    } else if (exteriorNight(scene)) {
      checkWindows(issues, location?.night_windows, `${locationName || 'Location'} night hours`, shootStart, end)
    }
    const assignedEquipment = new Map(estimate?.equipment?.map((name) => [normalized(name), name]))
    const equipment = [...assignedEquipment].map(([name, assigned]) => {
      const unit = equipmentCatalog.get(name)
      const label = unit?.name ?? assigned
      checkWindows(issues, unit?.availability, `${label} equipment availability`, start, end)
      return label
    })
    review.slots.push({
      scene, start: new Date(start), end: new Date(end), actors: [...actors].map((actor) => actor.name),
      looks, lookChanges, equipment, issues,
    })
    review.issues.push(...issues.map((issue) => ({ ...issue, message: `Scene ${scene.scene_number}: ${issue.message}` })))
    start = end
  }
  review.actorCalls = [...calls].map(([actor, time]) => ({ actor, time }))
  return review
}

function equipmentBookings(schedule: ProductionSchedule, scenes: Scene[], dayIndex: number) {
  if (!schedule.scenes.some((scene) => scene.equipment?.length)) return []
  return schedule.days.flatMap((day, index) => index === dayIndex ? [] :
    buildDayReview(schedule, scenes, index).slots
      .filter((slot) => slot.equipment.length && slot.start < slot.end)
      .map((slot) => ({ day, slot })))
}

function equipmentOverlap(slot: ProductionSlot, bookings: ReturnType<typeof equipmentBookings>) {
  if (slot.start >= slot.end) return []
  return slot.equipment.flatMap((name) => bookings
    .filter(({ slot: other }) => slot.start < other.end && other.start < slot.end
      && other.equipment.some((item) => normalized(item) === normalized(name)))
    .map(({ day, slot: other }): ProductionIssue => ({
      kind: 'conflict', message: `${name} is double-booked on ${day.name}, scene ${other.scene.scene_number}.`,
    })))
}

export function reviewDay(schedule: ProductionSchedule, scenes: Scene[], dayIndex: number): DayReview {
  const review = buildDayReview(schedule, scenes, dayIndex)
  const bookings = equipmentBookings(schedule, scenes, dayIndex)
  for (const slot of review.slots) {
    const issues = equipmentOverlap(slot, bookings)
    slot.issues.push(...issues)
    review.issues.push(...issues.map((issue) => ({ ...issue, message: `Scene ${slot.scene.scene_number}: ${issue.message}` })))
  }
  return review
}

export function reviewSceneCandidates(schedule: ProductionSchedule, scenes: Scene[], dayIndex: number): SceneSuggestion[] {
  const day = schedule.days[dayIndex]
  const review = reviewDay(schedule, scenes, dayIndex)
  if (!day || Number.isNaN(review.call.getTime())) return []
  const assigned = new Set(schedule.days.flatMap((item) => item.scene_ids))
  const booked = new Set(review.actorCalls.map(({ actor }) => actor))
  const last = review.slots.at(-1)?.scene
  const lastLocation = last ? normalized(sceneLocation(last)) : ''
  const groups = new Map(schedule.locations.map(({ name, group }) => [normalized(name), normalized(group)]))
  const lastGroup = groups.get(lastLocation)
  const bookings = equipmentBookings(schedule, scenes, dayIndex)
  return scenes.filter((scene) => !assigned.has(scene.id)).flatMap((scene) => {
    // shortcut: check an appended slot; add gap search when the day supports explicit start times.
    const days = schedule.days.map((item, index) => index === dayIndex
      ? { ...item, scene_ids: [...item.scene_ids, scene.id] } : item)
    const slot = buildDayReview({ ...schedule, days }, scenes, dayIndex).slots.at(-1)
    if (!slot) return []
    slot.issues.push(...equipmentOverlap(slot, bookings))
    if (review.issues.length) {
      slot.issues.push({ kind: 'unconfirmed', message: 'Resolve the existing shoot day’s issues before adding suggestions.' })
    }
    const bookedActors = slot.actors.filter((actor) => booked.has(actor))
    const location = normalized(sceneLocation(scene))
    const proximity = location && location === lastLocation ? 0 : lastGroup && lastGroup === groups.get(location) ? 1 : 2
    return [{ slot, bookedActors, addedBookingDays: slot.actors.length - bookedActors.length, proximity }]
  }).sort((left, right) => left.addedBookingDays - right.addedBookingDays
    || left.proximity - right.proximity || left.slot.lookChanges.length - right.slot.lookChanges.length)
}
