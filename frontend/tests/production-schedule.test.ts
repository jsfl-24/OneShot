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
