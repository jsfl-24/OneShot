import { expect, test } from 'vitest'
import {
  reviewDay, reviewSceneCandidates, type ProductionSchedule, type ProductionWindow,
} from '../src/services/production-schedule'
import type { Scene } from '../src/services/screenplays'

const evening = '2027-01-05T22:00:00Z'
const window: ProductionWindow = { start: evening, end: '2027-01-06T10:00:00Z' }
const night: ProductionWindow = { start: evening, end: '2027-01-06T06:00:00Z' }
const suggestions = (schedule: ProductionSchedule, scenes: Scene[]) =>
  reviewSceneCandidates(schedule, scenes, 0).filter(({ slot }) => !slot.issues.length)

function scene(id: number, location: string, characters: string[]): Scene {
  return {
    id, scene_number: id, heading: location, setting: location === 'Kitchen' ? 'INT' : 'EXT',
    time_of_day: 'NIGHT', main_location: location, analyzed: true, characters, actions: [], dialogue: [],
    narrative_context: null,
  }
}

function fixture() {
  const scenes = [
    scene(1, 'Kitchen', ['Maya', 'Jo']),
    scene(2, 'Courtyard', ['Sam']),
    scene(3, 'Garden', ['Maya', 'Jo', 'Sam']),
    scene(4, 'Courtyard', ['Other']),
    scene(5, 'Courtyard', ['Maya', 'Jo', 'Sam']),
  ]
  const schedule: ProductionSchedule = {
    days: [{ id: 'day-1', name: 'Day 1', call: evening, scene_ids: [1, 2], confirmed: false }],
    actors: ['Maya', 'Jo', 'Sam', 'Other'].map((name) => ({ name, characters: [name], availability: [window] })),
    locations: ['Kitchen', 'Courtyard', 'Garden'].map((name) => ({
      name, group: 'Property', availability: [window], night_windows: [night],
    })),
    scenes: scenes.map((item) => ({
      scene_id: item.id, minutes: 30, setup_minutes: 5, travel_minutes: 5, look_change_minutes: 0,
      looks: Object.fromEntries(item.characters.map((name) => [name, 'Original'])),
    })),
  }
  return { schedule, scenes }
}

test('ranks confirmed overnight scenes by booking reuse, then proximity, without assigning them', () => {
  const { schedule, scenes } = fixture()
  const before = structuredClone(schedule)
  const day = reviewDay(schedule, scenes, 0)
  expect(day.wrap.toISOString()).toBe('2027-01-06T10:00:00.000Z')
  expect(day.slots.map(({ start, end }) => [start.toISOString(), end.toISOString()])).toEqual([
    ['2027-01-05T22:00:00.000Z', '2027-01-05T22:40:00.000Z'],
    ['2027-01-05T22:40:00.000Z', '2027-01-05T23:20:00.000Z'],
  ])
  expect(day.actorCalls.map(({ actor, time }) => [actor, time.toISOString()])).toEqual([
    ['Maya', '2027-01-05T22:00:00.000Z'], ['Jo', '2027-01-05T22:00:00.000Z'], ['Sam', '2027-01-05T22:40:00.000Z'],
  ])
  expect(suggestions(schedule, scenes).map(({ slot, addedBookingDays, bookedActors }) =>
    [slot.scene.id, addedBookingDays, bookedActors],
  )).toEqual([[5, 0, ['Maya', 'Jo', 'Sam']], [3, 0, ['Maya', 'Jo', 'Sam']], [4, 1, []]])
  expect(schedule).toEqual(before)
})

test('distinguishes unconfirmed windows from conflicts and budgets time for changed looks', () => {
  const { schedule, scenes } = fixture()
  schedule.actors.find(({ name }) => name === 'Sam')!.availability = [{ start: evening, end: '2027-01-05T23:30:00Z' }]
  schedule.locations.find(({ name }) => name === 'Garden')!.availability = [{ start: evening, end: '2027-01-05T23:40:00Z' }]
  schedule.locations.find(({ name }) => name === 'Garden')!.night_windows = [{ start: evening, end: '2027-01-05T23:50:00Z' }]
  schedule.actors.find(({ name }) => name === 'Other')!.availability = null
  schedule.scenes[2].looks.Sam = 'Wet uniform'
  const garden = () => reviewSceneCandidates(schedule, scenes, 0).find(({ slot }) => slot.scene.id === 3)!.slot
  expect(garden().lookChanges).toEqual(['Sam'])
  expect(garden().issues).toEqual(expect.arrayContaining([
    { kind: 'unconfirmed', message: 'Allow look-change time for Sam.' },
    { kind: 'conflict', message: 'Sam’s availability does not cover this slot.' },
    { kind: 'conflict', message: 'Garden availability does not cover this slot.' },
    { kind: 'conflict', message: 'Garden night hours does not cover this slot.' },
  ]))
  schedule.scenes[2].look_change_minutes = 15
  expect(garden().end.toISOString()).toBe('2027-01-06T00:15:00.000Z')
  expect(reviewSceneCandidates(schedule, scenes, 0).find(({ slot }) => slot.scene.id === 4)?.slot.issues)
    .toContainEqual({ kind: 'unconfirmed', message: 'Other’s availability is unconfirmed.' })
  expect(suggestions(schedule, scenes)).toEqual([])
  schedule.scenes[2].minutes = 700
  expect(garden().issues).toContainEqual({ kind: 'conflict', message: 'This scene runs past the 12-hour wrap.' })
})

test('reviews assigned equipment availability across the full scene slot', () => {
  const { schedule, scenes } = fixture()
  const camera = { name: 'Camera A', availability: [window] as ProductionWindow[] | null }
  schedule.equipment = [camera]
  schedule.scenes[0].equipment = ['camera a']
  const firstSlot = () => reviewDay(schedule, scenes, 0).slots[0]
  expect(firstSlot().equipment).toEqual(['Camera A'])
  expect(firstSlot().issues).toEqual([])

  camera.availability = null
  expect(firstSlot().issues).toContainEqual({
    kind: 'unconfirmed', message: 'Camera A equipment availability is unconfirmed.',
  })
  camera.availability = [{ ...window, start: '2027-01-05T22:10:00Z' }]
  expect(firstSlot().issues).toContainEqual({
    kind: 'conflict', message: 'Camera A equipment availability does not cover this slot.',
  })
  expect(firstSlot().start.toISOString()).toBe('2027-01-05T22:00:00.000Z')
})

test('flags overnight double bookings in reviews and suggestions, allowing adjacent slots', () => {
  const { schedule, scenes } = fixture()
  schedule.equipment = [{ name: 'Camera A', availability: [window] }]
  schedule.scenes[1].minutes = 95
  schedule.scenes[1].equipment = ['Camera A']
  schedule.scenes[2].equipment = ['Camera A']
  schedule.scenes[3].equipment = ['Camera A']
  schedule.days.push({
    id: 'day-2', name: 'Day 2', call: '2027-01-06T00:00:00Z', scene_ids: [4], confirmed: false,
  })
  const overlap = { kind: 'conflict', message: 'Camera A is double-booked on Day 2, scene 4.' }
  expect(reviewDay(schedule, scenes, 0).slots[1].issues).toContainEqual(overlap)
  expect(reviewDay(schedule, scenes, 1).slots[0].issues).toContainEqual({
    kind: 'conflict', message: 'Camera A is double-booked on Day 1, scene 2.',
  })

  schedule.scenes[1].equipment = []
  const candidate = () => reviewSceneCandidates(schedule, scenes, 0).find(({ slot }) => slot.scene.id === 3)!.slot
  expect(candidate().issues).toContainEqual(overlap)
  schedule.days[1].call = candidate().end.toISOString()
  expect(candidate().issues).toEqual([])
})
