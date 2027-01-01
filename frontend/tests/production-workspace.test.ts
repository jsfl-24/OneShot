// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import ProjectProduction from '../src/features/projects/ProjectProduction.vue'
import { localDateTime } from '../src/services/production'
import type { ProductionSchedule } from '../src/services/production-schedule'
import type { Scene } from '../src/services/screenplays'

test('v1 saves local edits as a recovery draft before reloading a conflicted schedule', async () => {
  const schedule: ProductionSchedule = {
    actors: [], locations: [], scenes: [],
    days: [{ id: 'day-1', name: 'Original', call: '2027-04-06T06:00:00Z', scene_ids: [], confirmed: false }],
  }
  let version = 1
  const request = vi.fn(async (_path: string, options: RequestInit) => {
    if (options.method === 'PUT') {
      const payload = JSON.parse(String(options.body))
      if (payload.version !== version) {
        return Response.json({ detail: 'This schedule changed elsewhere. Reload it before editing again.' }, { status: 409 })
      }
      return Response.json({ version: ++version, schedule: payload.schedule })
    }
    return Response.json({ version, schedule })
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 40, scenes: [] } })
  const name = () => wrapper.get<HTMLInputElement>('.day-time input[maxlength="100"]')
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  try {
    await flushPromises()
    await name().setValue('Local edit')
    version = 2
    schedule.days[0].name = 'Saved elsewhere'
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('changed elsewhere')
    expect(name().element.value).toBe('Local edit')

    await button('Save draft and reload').trigger('click')
    await flushPromises()
    expect(name().element.value).toBe('Saved elsewhere')
    expect(button('Save schedule').element.matches(':disabled')).toBe(true)
    await button('Review draft').trigger('click')
    expect(name().element.value).toBe('Local edit')
    await button('Discard draft').trigger('click')
    expect(name().element.value).toBe('Saved elsewhere')

    await name().setValue('Edited after reload')
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Schedule saved.')
    const body = JSON.parse(String(request.mock.lastCall?.[1].body))
    expect(body.version).toBe(2)
    expect(body.schedule.days[0].name).toBe('Edited after reload')
  } finally {
    wrapper.unmount()
    localStorage.clear()
    vi.unstubAllGlobals()
  }
})

test('v1 keeps an unaffected shoot day confirmed and its saved call sheet available', async () => {
  const window = { start: '2027-04-06T06:00:00Z', end: '2027-04-06T18:00:00Z' }
  const scene: Scene = {
    id: 1, scene_number: 1, heading: 'INT. STUDIO', main_location: 'Studio', setting: 'INT', time_of_day: 'DAY',
    analyzed: true, characters: [], actions: [], dialogue: [], narrative_context: null,
  }
  const schedule: ProductionSchedule = {
    actors: [], locations: [{ name: 'Studio', group: '', availability: [window], night_windows: null }],
    scenes: [{ scene_id: 1, minutes: 30, setup_minutes: 0, travel_minutes: 0, look_change_minutes: 0, looks: {} }],
    days: [{ id: 'day-1', name: 'Confirmed day', call: window.start, scene_ids: [1], confirmed: true }],
  }
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ version: 1, schedule })))
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 41, scenes: [scene] } })
  const name = () => wrapper.get<HTMLInputElement>('.day-time input[maxlength="100"]')
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  try {
    await flushPromises()
    expect(button('Download call sheet PDF').attributes('disabled')).toBeUndefined()
    await button('Add shoot day').trigger('click')
    await name().setValue('New shoot day')
    await wrapper.get('.day-time input[type="datetime-local"]').setValue(localDateTime('2027-04-07T06:00:00Z'))
    await wrapper.get('[aria-label="Shoot day"]').setValue('day-1')
    expect(button('Save schedule').attributes('disabled')).toBeUndefined()
    expect(button('Download call sheet PDF').attributes('disabled')).toBeUndefined()

    await name().setValue('Changed confirmed day')
    expect(button('Download call sheet PDF')).toBeUndefined()
    expect(button('Confirm shoot day').attributes('disabled')).toBeUndefined()
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

test('saves takes and completion when a scene moves between shoot days', async () => {
  const scene: Scene = {
    id: 1, scene_number: 1, heading: 'INT. STUDIO', main_location: 'Studio', setting: 'INT', time_of_day: 'DAY',
    analyzed: true, characters: [], actions: [], dialogue: [], narrative_context: null,
  }
  const call = '2027-04-06T06:00:00Z'
  const schedule: ProductionSchedule = {
    actors: [], locations: [], scenes: [],
    days: [
      { id: 'day-1', name: 'Day 1', call, scene_ids: [1], confirmed: true },
      { id: 'day-2', name: 'Day 2', call, scene_ids: [], confirmed: false },
    ],
  }
  let saved = { version: 1, schedule }
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options: RequestInit) => {
    if (options.method === 'PUT') saved = { version: saved.version + 1, schedule: JSON.parse(String(options.body)).schedule }
    return Response.json(saved)
  }))
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes: [scene] } })
  const log = () => wrapper.get('.take-log')
  const control = (label: string, element: string) =>
    log().findAll('label').find((item) => item.text().startsWith(label))!.get(element)
  const openLog = () => wrapper.get('[aria-label="Take log for scene 1"]').trigger('click')
  const save = async () => {
    await wrapper.get('.save-schedule').trigger('click')
    await flushPromises()
  }
  try {
    await flushPromises()
    await openLog()
    await control('Shot or slate', 'input').setValue('01A')
    await control('Result', 'select').setValue('preferred')
    await control('Note', 'input').setValue('Clean action.')
    await log().get('form').trigger('submit')
    await control('Scene status', 'select').setValue('complete')
    expect(wrapper.text()).toContain('1 of 1 scenes complete')
    await save()
    const progress = [{ scene_id: 1, status: 'complete', takes: [
      { shot_ref: '01A', number: 1, result: 'preferred', note: 'Clean action.' },
    ] }]
    expect(saved.schedule.scene_progress).toEqual(progress)
    expect(saved.schedule.days[0].confirmed).toBe(true)
    await wrapper.get('[aria-label="Shoot day"]').setValue('day-2')
    const assignment = wrapper.findAll('label').find((item) => item.text().startsWith('Scene assignment'))!
    await assignment.get('select').setValue('1')
    await wrapper.findAll('button').find((item) => item.text() === 'Assign to day')!.trigger('click')
    await save()
    expect(saved.schedule.days.map(({ scene_ids }) => scene_ids)).toEqual([[], [1]])
    expect(saved.schedule.scene_progress).toEqual(progress)
    await openLog()
    expect(log().text()).toContain('01A · Take 1 · Preferred')
    expect((control('Scene status', 'select').element as HTMLSelectElement).value).toBe('complete')
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

test('totals shoot-day estimates and saves partial budgets without changing confirmation', async () => {
  const availability = [{ start: '2027-04-06T06:00:00Z', end: '2027-04-07T18:00:00Z' }]
  const scenes: Scene[] = [1, 2, 3].map((id) => ({
    id, scene_number: id, heading: 'INT. STUDIO', main_location: 'Studio', setting: 'INT', time_of_day: 'DAY',
    analyzed: true, characters: ['Jo'], actions: [], dialogue: [], narrative_context: null,
  }))
  const initial: ProductionSchedule = {
    actors: [{ name: 'Sam', characters: ['Jo'], availability }],
    locations: [{ name: 'Studio', group: '', availability, night_windows: null }],
    scenes: [1, 2].map((id) => ({
      scene_id: id, minutes: 30, setup_minutes: 10, travel_minutes: 5, look_change_minutes: 15,
      looks: { Sam: `Coat ${id}` },
    })),
    days: [
      { id: 'day-1', name: 'Day 1', call: availability[0].start, scene_ids: [1, 2], confirmed: true },
      { id: 'day-2', name: 'Day 2', call: '2027-04-07T06:00:00Z', scene_ids: [3], confirmed: false },
    ],
  }
  let saved = { version: 1, schedule: initial }
  vi.stubGlobal('fetch', vi.fn(async (_path: string, options: RequestInit) => {
    if (options.method === 'PUT') {
      saved = { version: saved.version + 1, schedule: JSON.parse(String(options.body)).schedule }
    }
    return Response.json(saved)
  }))
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes } })
  const time = () => wrapper.get('.time-estimate').text()
  const budget = () => wrapper.get('.budget-estimate')
  const currency = () => budget().get<HTMLSelectElement>('select')
  const cost = (label: string) => budget().findAll('label').find((item) => item.text() === label)!.get('input')
  const day = () => wrapper.get('select[aria-label="Shoot day"]')
  const money = (amount: number) => new Intl.NumberFormat(undefined, {
    style: 'currency', currency: 'USD', currencyDisplay: 'code',
  }).format(amount)
  try {
    await flushPromises()
    expect(time()).toContain('Shooting 1h 0m · Setup 20 min · Travel 10 min · Look changes 15 min')
    expect(time()).toContain('Total estimated time · 1h 45m')
    expect(time()).toContain('10h 15m remaining until wrap')
    expect(budget().text()).toContain('Day estimate · Unestimated')

    await currency().setValue('USD')
    await cost('Cast and crew').setValue('25.23')
    await cost('Equipment').setValue('0')
    expect(currency().element.disabled).toBe(true)
    expect(budget().text()).toContain(`Day estimate · ${money(25.23)} (partial)`)
    await day().setValue('day-2')
    expect(time()).toContain('Missing time estimates for 1 scene.')
    expect(time()).not.toContain('remaining until wrap')
    expect(budget().text()).toContain('Day estimate · Unestimated')
    await cost('Locations').setValue('12.50')
    expect(budget().text()).toContain(`Revision estimate · ${money(37.73)} (partial)`)

    await wrapper.get('button.save-schedule').trigger('click')
    await flushPromises()
    expect(saved.schedule.budget_currency).toBe('USD')
    expect(saved.schedule.days[0].budget).toEqual({ cast_crew: 2523, equipment: 0, locations: null, other: null })
    expect(saved.schedule.days[0].confirmed).toBe(true)
    expect(saved.schedule.days[1].budget?.locations).toBe(1250)
    await day().setValue('day-1')
    expect((cost('Cast and crew').element as HTMLInputElement).value).toBe('25.23')

    await wrapper.findAll('button').find((item) => item.text() === 'Scene 1 · INT. STUDIO')!.trigger('click')
    await wrapper.findAll('label').find((item) => item.text() === 'Scene minutes')!.get('input').setValue(750)
    expect(time()).toContain('1h 45m past wrap')
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

test('saves and prints checklist ticks, retaining only unchanged items after schedule edits', async () => {
  const scene: Scene = {
    id: 1, scene_number: 1, heading: 'INT. STUDIO', main_location: 'Studio', setting: 'INT', time_of_day: 'DAY',
    analyzed: true, characters: ['Jo'], actions: [], dialogue: [], narrative_context: null,
  }
  const availability = [{ start: '2027-04-06T06:00:00Z', end: '2027-04-06T18:00:00Z' }]
  const initial: ProductionSchedule = {
    actors: [{ name: 'Sam', characters: ['Jo'], availability }],
    locations: [{ name: 'Studio', group: '', availability, night_windows: null }],
    equipment: [{ name: 'Camera A', availability }],
    scenes: [{ scene_id: 1, minutes: 30, setup_minutes: 0, travel_minutes: 0, look_change_minutes: 0,
      looks: { Sam: 'Coat A' }, equipment: ['Camera A'] }],
    days: [{ id: 'day-1', name: 'Day 1', call: availability[0].start, scene_ids: [1], confirmed: true }],
  }
  let saved = { version: 1, schedule: initial }
  vi.stubGlobal('fetch', vi.fn(async (_path: string, options: RequestInit) => {
    if (options.method === 'PUT') {
      saved = { version: saved.version + 1, schedule: JSON.parse(String(options.body)).schedule }
    }
    return Response.json(saved)
  }))
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes: [scene] } })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  const checkbox = (label: string) => wrapper.get('.day-checklist').findAll('label')
    .find((item) => item.text().includes(label))!.get<HTMLInputElement>('input')
  const append = document.body.append.bind(document.body)
  let printed = ''
  const print = vi.fn()
  const appendMock = vi.spyOn(document.body, 'append').mockImplementation((...nodes) => {
    append(...nodes)
    const frame = nodes[0]
    if (!(frame instanceof HTMLIFrameElement)) return
    frame.contentWindow!.print = () => {
      print()
      printed = frame.contentDocument!.body.textContent!
      frame.contentWindow!.dispatchEvent(new Event('afterprint'))
    }
  })
  try {
    await flushPromises()
    const sceneTick = checkbox('Scene 1')
    expect(sceneTick.element.checked).toBe(false)
    await sceneTick.setValue(true)
    await checkbox('Check equipment').setValue(true)
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(saved.schedule.days[0].checklist).toHaveLength(2)
    expect(saved.schedule.days[0].confirmed).toBe(true)
    expect(checkbox('Scene 1').element.checked).toBe(true)

    await button('Scene 1 · INT. STUDIO').trigger('click')
    const estimate = wrapper.findAll('label').find((item) => item.text() === 'Scene minutes')!
    await estimate.get('input').setValue(45)
    expect(checkbox('Scene 1').element.checked).toBe(true)
    await button('Save schedule').trigger('click')
    await flushPromises()
    expect(saved.schedule.days[0].checklist).toHaveLength(1)
    expect(checkbox('Scene 1').element.checked).toBe(false)
    expect(checkbox('Check equipment').element.checked).toBe(true)
    await button('Print checklist').trigger('click')
    expect(print).toHaveBeenCalledOnce()
    expect(printed).toContain('Checklist · Day 1')
    expect(printed).toContain('Wrap')
    expect(printed).toContain('☐ Scene 1')
    expect(printed).toContain('☑ Check equipment · Camera A')
  } finally {
    wrapper.unmount()
    appendMock.mockRestore()
    vi.unstubAllGlobals()
  }
})

test('assigns equipment and shows availability and double-booking in the day review', async () => {
  const window = { start: '2027-04-06T22:00:00Z', end: '2027-04-07T06:00:00Z' }
  const scenes: Scene[] = [1, 2].map((id) => ({
    id, scene_number: id, heading: 'INT. STUDIO - NIGHT', main_location: 'Studio', setting: 'INT',
    time_of_day: 'NIGHT', analyzed: true, characters: [], actions: [], dialogue: [], narrative_context: null,
  }))
  const schedule: ProductionSchedule = {
    actors: [], locations: [{ name: 'Studio', group: '', availability: [window], night_windows: null }],
    scenes: scenes.map(({ id }) => ({
      scene_id: id, minutes: 30, setup_minutes: 0, travel_minutes: 0, look_change_minutes: 0, looks: {},
    })),
    days: scenes.map(({ id }) => ({
      id: `day-${id}`, name: `Day ${id}`, call: window.start, scene_ids: [id], confirmed: false,
    })),
  }
  const request = vi.fn(async (_path: string, options: RequestInit) =>
    Response.json(options.method === 'PUT'
      ? { version: 2, schedule: JSON.parse(String(options.body)).schedule }
      : { version: 1, schedule }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectProduction, { props: { screenplayId: 4, scenes } })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  const equipment = () => wrapper.get('.scene-equipment input[type="checkbox"]')
  try {
    await flushPromises()
    const name = wrapper.findAll('label').find((label) => label.text() === 'Equipment name')!
    await name.get('input').setValue('Camera A')
    await button('Add equipment').trigger('click')
    await equipment().setValue(true)
    expect(wrapper.text()).toContain('Day equipment · Camera A')
    expect(wrapper.text()).toContain('Camera A equipment availability is unconfirmed.')
    expect(button('Confirm shoot day').attributes('disabled')).toBeDefined()

    const availability = wrapper.findAll('.production-windows')
      .find((field) => field.get('legend').text() === 'Camera A availability')!
    await availability.get('select').setValue('unavailable')
    expect(wrapper.text()).toContain('Camera A equipment availability does not cover this slot.')
    await availability.get('select').setValue('windows')
    const times = availability.findAll('input[type="datetime-local"]')
    await times[0].setValue(localDateTime(window.start))
    await times[1].setValue(localDateTime(window.end))
    expect(button('Confirm shoot day').attributes('disabled')).toBeUndefined()

    await wrapper.get('select[aria-label="Shoot day"]').setValue('day-2')
    await button('Scene 2 · INT. STUDIO - NIGHT').trigger('click')
    await equipment().setValue(true)
    expect(wrapper.text()).toContain('Camera A is double-booked on Day 1, scene 1.')
    expect(button('Confirm shoot day').attributes('disabled')).toBeDefined()
    await button('Save schedule').trigger('click')
    await flushPromises()
    const saved = JSON.parse(String(request.mock.calls[1][1].body)).schedule
    expect(saved.equipment).toEqual([{ name: 'Camera A', availability: [expect.objectContaining({
      start: new Date(window.start).toISOString(), end: new Date(window.end).toISOString(),
    })] }])
    expect(saved.scenes.map(({ equipment }: { equipment: string[] }) => equipment))
      .toEqual([['Camera A'], ['Camera A']])
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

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
