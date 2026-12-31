// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import ProjectProduction from '../src/features/projects/ProjectProduction.vue'
import type { ProductionSchedule } from '../src/services/production-schedule'
import type { Scene } from '../src/services/screenplays'

test('downloads a PDF only after saving a confirmed call sheet and allows retry', async () => {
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
  let exportAttempts = 0
  const request = vi.fn(async (path: string, options: RequestInit) => {
    if (options.method === 'PUT') {
      const body = JSON.parse(String(options.body))
      expect(body.version).toBe(2)
      expect(body.schedule.days[0]).toMatchObject({ scene_ids: [1, 2], confirmed: true })
      return Response.json({ version: 3, schedule: body.schedule })
    }
    if (path.endsWith('/call-sheet.pdf')) {
      expect(options.method).toBe('POST')
      const body = JSON.parse(String(options.body))
      expect(body).toMatchObject({
        version: 3, day_id: 'day-1', time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        scenes: [1, 2].map((scene_id) => ({
          scene_id, location: 'Courtyard', exterior_night: true, cast: [{ name: 'Sam', look: 'Coat A' }],
        })),
      })
      expect(new Date(body.call).toISOString()).toBe('2027-04-06T22:00:00.000Z')
      expect(new Date(body.wrap).toISOString()).toBe('2027-04-07T10:00:00.000Z')
      expect(body.actor_calls).toEqual([{ name: 'Sam', time: body.call }])
      expect(new Date(body.scenes[1].start).toISOString()).toBe('2027-04-06T22:30:00.000Z')
      if (++exportAttempts === 1) return Response.json({ detail: 'Export failed. Try again.' }, { status: 503 })
      return new Response('%PDF', {
        headers: { 'Content-Type': 'application/pdf', 'Content-Disposition': 'attachment; filename="courtyard-day-1.pdf"' },
      })
    }
    return Response.json({ version: 2, schedule })
  })
  vi.stubGlobal('fetch', request)
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL() { return 'blob:call-sheet' }
    static revokeObjectURL() {}
  })
  const filenames: string[] = []
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    filenames.push(this.download)
  })
  vi.useFakeTimers({ toFake: ['setTimeout'] })
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes } })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  try {
    await flushPromises()
    expect(wrapper.text()).toContain('0 additional actor booking days')
    expect(button('Download call sheet PDF')).toBeUndefined()
    await button('Add Scene 2 to day').trigger('click')
    await button('Confirm shoot day').trigger('click')
    const callSheet = wrapper.get('[aria-label="Call sheet"]')
    expect(callSheet.text()).toContain('Actor calls')
    expect(callSheet.text()).toContain('Coat A')
    expect(callSheet.findAll('ol li')).toHaveLength(2)
    expect(button('Download call sheet PDF').attributes('disabled')).toBeDefined()
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Schedule saved.')
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      '/api/screenplays/4/production', '/api/screenplays/4/production',
    ])
    const download = button('Download call sheet PDF')
    expect(download.attributes('disabled')).toBeUndefined()
    await download.trigger('click')
    await flushPromises()
    expect(callSheet.get('[role="alert"]').text()).toBe('Export failed. Try again.')
    await download.trigger('click')
    await flushPromises()
    expect(callSheet.find('[role="alert"]').exists()).toBe(false)
    expect(filenames).toEqual(['courtyard-day-1.pdf'])
    await wrapper.get('input[maxlength="100"]').setValue('Moved day')
    expect(wrapper.find('[aria-label="Call sheet"]').exists()).toBe(false)
  } finally {
    wrapper.unmount()
    vi.runAllTimers()
    vi.useRealTimers()
    click.mockRestore()
    vi.unstubAllGlobals()
  }
})
