// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import ProjectProduction from '../src/features/projects/ProjectProduction.vue'
import type { ProductionSchedule } from '../src/services/production-schedule'
import type { Scene } from '../src/services/screenplays'

test('adds a proposed scene, confirms the day, and saves its call sheet inputs', async () => {
  const scenes: Scene[] = [1, 2].map((id) => ({
    id, scene_number: id, heading: 'EXT. COURTYARD - NIGHT', main_location: 'Courtyard', setting: 'EXT',
    time_of_day: 'NIGHT', analyzed: true, characters: ['Jo'], actions: [], dialogue: [], narrative_context: null,
  }))
  const window = { start: '2027-04-06T22:00:00Z', end: '2027-04-07T06:00:00Z' }
  const schedule: ProductionSchedule = {
    actors: [{ name: 'Sam', characters: ['Jo'], availability: [window] }],
    locations: [{ name: 'Courtyard', group: 'Property', availability: [window], night_windows: [window] }],
    scenes: scenes.map(({ id }) => ({
      scene_id: id, minutes: 25, setup_minutes: 5, travel_minutes: 0, look_change_minutes: 0, looks: { Sam: 'Coat A' },
    })),
    days: [{ id: 'day-1', name: 'Day 1', call: window.start, scene_ids: [1], confirmed: false }],
  }
  const request = vi.fn(async (_path: string, options: RequestInit) => {
    if (options.method === 'PUT') {
      const body = JSON.parse(String(options.body))
      expect(body.version).toBe(2)
      expect(body.schedule.days[0]).toMatchObject({ scene_ids: [1, 2], confirmed: true })
      return Response.json({ version: 3, schedule: body.schedule })
    }
    return Response.json({ version: 2, schedule })
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes } })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  try {
    await flushPromises()
    expect(wrapper.text()).toContain('0 additional actor booking days')
    await button('Add Scene 2 to day').trigger('click')
    await button('Confirm shoot day').trigger('click')
    const callSheet = wrapper.get('[aria-label="Call sheet"]')
    expect(callSheet.text()).toContain('Actor calls')
    expect(callSheet.text()).toContain('Coat A')
    expect(callSheet.findAll('ol li')).toHaveLength(2)
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Schedule saved.')
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      '/api/screenplays/4/production', '/api/screenplays/4/production',
    ])
    await wrapper.get('input[maxlength="100"]').setValue('Moved day')
    expect(wrapper.find('[aria-label="Call sheet"]').exists()).toBe(false)
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})
