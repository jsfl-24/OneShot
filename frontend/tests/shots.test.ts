// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneShots from '../src/features/projects/SceneShots.vue'

afterEach(() => vi.unstubAllGlobals())

const shot = {
  id: 1,
  is_establishing: false,
  characters: [],
  dialogue: null,
  continuity_notes: null,
  director_notes: null,
  ref: 'Scene 02 - Shot 01',
  status: 'draft',
  shot_type: 'Wide',
  camera_angle: 'Eye Level',
  lens: '35mm',
  camera_movement: 'Static',
  duration: 4,
  visual_description: 'The set comes into view.',
  action: 'Maya checks the lights.',
  constraint_warnings: [],
}

test('opens the blocking grid for the selected shot plan', async () => {
  const base = '/api/shots/scenes/2/plans'
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    if (url === '/api/scenes/2/shots') return Response.json([shot])
    if (url === base) return Response.json([{ id: 4, name: 'Window angle' }])
    if (url === `${base}/4`) return Response.json([{ ...shot, id: -1 }])
    throw new Error(`Unexpected request ${url}`)
  }))
  const wrapper = mount(SceneShots, {
    props: { sceneId: 2, projectId: 55, constraintsReady: true },
    global: { stubs: { SceneBlocking: {
      props: ['storageKey', 'planName'],
      template: '<output :data-setup="storageKey">{{ planName }}</output>',
    } } },
  })
  try {
    await flushPromises()
    wrapper.get<HTMLDetailsElement>('.shot-blocking').element.open = true
    await vi.waitFor(() => expect(wrapper.get('.shot-blocking output').text()).toBe('Main plan'))
    const key = () => wrapper.get('.shot-blocking output').attributes('data-setup')
    expect(key()).toBe('oneshot:blocking:v1:55:2:main')
    await wrapper.findAll('button').find((item) => item.text() === 'Alternate plans')!.trigger('click')
    await flushPromises()
    await wrapper.get('.shot-plans select').setValue('4')
    await flushPromises()
    expect(wrapper.get('.shot-blocking output').text()).toBe('Window angle')
    expect(key()).toBe('oneshot:blocking:v1:55:2:4')
    await wrapper.get('.shot-plans select').setValue('')
    expect(key()).toBe('oneshot:blocking:v1:55:2:main')
  } finally {
    wrapper.unmount()
  }
})

test('finds missing linked files and opens the approved shot References dialog', async () => {
  const shotDraft = { ...shot, ref: 'Hidden draft', lens: '50mm' }
  const approved = { ...shot, id: 2, ref: 'Approved opener', status: 'approved' }
  const base = '/api/projects/54/assets'
  const file = { project_id: 54, media_type: 'image/png', byte_size: 24, missing: true }
  const link = (id: number, target_id: number, target_kind = 'shot') => ({ id, target_id, target_kind, label: '' })
  const assets = [
    { ...file, id: 3, name: 'Renamed lamp', filename: 'lamp.png', links: [link(1, 2)] },
    { ...file, id: 4, name: 'Window', filename: 'window.png', links: [link(2, 1)] },
    { ...file, id: 5, name: 'Storyboard', filename: 'storyboard.png', links: [link(3, 2, 'storyboard')] },
    { ...file, id: 6, name: 'Existing', filename: 'exists.png', missing: false, links: [link(4, 1)] },
    { ...file, id: 7, name: 'Elsewhere', filename: 'elsewhere.png', links: [link(5, 99)] },
  ]
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    if (url === '/api/scenes/2/shots') return Response.json([approved, shotDraft])
    if (url === base) return Response.json(assets)
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const prototype = HTMLDialogElement.prototype
  const original = Object.getOwnPropertyDescriptor(prototype, 'showModal')
  Object.defineProperty(prototype, 'showModal', {
    configurable: true, value(this: HTMLDialogElement) { this.open = true },
  })
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 54, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.get('.shot-filter select').setValue('approved')
    expect(wrapper.findAll('.shot-list li')).toHaveLength(1)
    const dependencies = wrapper.get<HTMLDetailsElement>('.shot-dependencies')
    dependencies.element.open = true
    await vi.waitFor(() => expect(dependencies.findAll('li')).toHaveLength(2))
    expect(dependencies.findAll('li').map((row) => row.text())).toEqual([
      'Approved opener · lamp.png · File missing View references',
      'Hidden draft · window.png · File missing View references',
    ])
    await dependencies.get('[aria-label="View references for Approved opener: lamp.png"]').trigger('click')
    await flushPromises()
    const dialog = wrapper.get('.shot-references')
    expect(dialog.attributes('open')).toBeDefined()
    expect(dialog.text()).toContain('Renamed lamp')
    expect(dialog.text()).toContain('This local file is missing.')
    expect(dialog.find('form, [aria-label^="Unlink "]').exists()).toBe(false)
    expect(request.mock.calls.map(([url]) => url)).toEqual(['/api/scenes/2/shots', base, base])
  } finally {
    wrapper.unmount()
    if (original) Object.defineProperty(prototype, 'showModal', original)
    else Reflect.deleteProperty(prototype, 'showModal')
  }
})

test('totals saved shot durations across edits, filters and plan switches', async () => {
  const approved = { ...shot, id: 2, ref: 'Approved shot', status: 'approved', duration: 9 }
  const draft = { ...shot, duration: 14 }
  const alternate = { ...draft, id: -1, duration: 56 }
  const base = '/api/shots/scenes/2'
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/scenes/2/shots') return Response.json([approved, draft])
    if (url === `${base}/plans`) return Response.json([{ id: 4, name: 'Coverage' }])
    if (url === `${base}/plans/4`) return Response.json([approved, alternate])
    if (url === `${base}/drafts` && options?.method === 'PATCH') {
      expect(JSON.parse(String(options.body))).toEqual({ shot_ids: [draft.id], changes: { duration: 16 } })
      return Response.json([approved, { ...draft, duration: 16 }])
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 51, constraintsReady: true } })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  const totals = () => wrapper.findAll('.scene-duration dd').map((value) => value.text())
  try {
    await flushPromises()
    expect(totals()).toEqual(['0:23', '0:09', '0:14'])
    await wrapper.get('.shot-filter select').setValue('approved')
    expect(wrapper.findAll('.shot-list > li')).toHaveLength(1)
    expect(totals()).toEqual(['0:23', '0:09', '0:14'])
    await button('Show table').trigger('click')
    expect(wrapper.find('[aria-label="Seconds for Approved shot"]').exists()).toBe(false)
    await wrapper.get(`[aria-label="Seconds for ${shot.ref}"]`).setValue('16')
    await flushPromises()
    expect(totals()).toEqual(['0:25', '0:09', '0:16'])
    expect(wrapper.findAll('tbody th').map((row) => row.text())).toEqual(['Approved shot approved', `${shot.ref} draft`])
    await button('Alternate plans').trigger('click')
    await flushPromises()
    await wrapper.get('.shot-plans select').setValue('4')
    await flushPromises()
    expect(totals()).toEqual(['1:05', '0:09', '0:56'])
    await wrapper.get('.shot-filter select').setValue('favourites')
    expect(wrapper.find('tbody').exists()).toBe(false)
    expect(totals()).toEqual(['1:05', '0:09', '0:56'])
    await wrapper.get('.shot-plans select').setValue('')
    expect(totals()).toEqual(['0:25', '0:09', '0:16'])
  } finally {
    wrapper.unmount()
  }
})

test('stars shots locally and filters each plan in playback order', async () => {
  const approved = { ...shot, id: 2, ref: 'Approved shot', status: 'approved', created_at: '2026-12-28T12:00:00Z' }
  const altDraft = { ...shot, id: -1, ref: 'Alternate draft' }
  const mainShots = [approved, shot]
  const base = '/api/shots/scenes/2/plans'
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    if (url === '/api/scenes/2/shots') return Response.json(mainShots)
    if (url === base) return Response.json([{ id: 4, name: 'Coverage' }, { id: 5, name: 'Tighter' }])
    if ([`${base}/4`, `${base}/5`].includes(url)) return Response.json([approved, altDraft])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const props = { sceneId: 2, projectId: 50, constraintsReady: true }
  const storageKey = 'oneshot:shot-favourites:v1:50:2'
  const previous = localStorage.getItem(storageKey)
  localStorage.removeItem(storageKey)
  let wrapper = mount(SceneShots, { props })
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  const star = (ref: string) => wrapper.get(`[aria-label="Favourite ${ref}"]`)
  const filter = () => wrapper.get('.shot-filter select')
  const names = () => wrapper.findAll('tbody th').map((row) => row.text())
  try {
    await flushPromises()
    await star(shot.ref).trigger('click')
    await star(approved.ref).trigger('click')
    await button('Show table').trigger('click')
    await filter().setValue('favourites')
    expect(names()).toEqual(['Approved shot approved', `${shot.ref} draft`])
    expect(wrapper.find('[draggable], [aria-label^="Move "]').exists()).toBe(false)
    await button('Alternate plans').trigger('click')
    await flushPromises()
    const plans = () => wrapper.get('.shot-plans select')
    await plans().setValue('4')
    await flushPromises()
    expect(names()).toEqual(['Approved shot approved'])
    await filter().setValue('all')
    await star(altDraft.ref).trigger('click')
    await filter().setValue('favourites')
    expect(names()).toEqual(['Approved shot approved', 'Alternate draft draft'])
    await plans().setValue('5')
    await flushPromises()
    expect(names()).toEqual(['Approved shot approved'])
    wrapper.unmount()
    wrapper = mount(SceneShots, { props })
    await flushPromises()
    expect(star(shot.ref).attributes('aria-pressed')).toBe('true')
    expect(star(approved.ref).attributes('aria-pressed')).toBe('true')
    await star(shot.ref).trigger('click')
    await filter().setValue('favourites')
    expect(wrapper.findAll('.shot-list h4').map((row) => row.text())).toEqual(['Approved shot approved'])
    await star(approved.ref).trigger('click')
    expect(wrapper.text()).toContain('No favourite shots in this plan.')
  } finally {
    wrapper.unmount()
    if (previous === null) localStorage.removeItem(storageKey)
    else localStorage.setItem(storageKey, previous)
  }
})

test.each([
  ['main', 'lighting_notes', 'Lighting notes'],
  ['alternate', 'lighting_notes', 'Lighting notes'],
  ['main', 'director_notes', 'Shot annotations'],
  ['alternate', 'director_notes', 'Shot annotations'],
] as const)('saves, edits and clears notes in the %s plan (%s)', async (plan, field, label) => {
  const approved = { ...shot, id: 2, ref: 'Locked', status: 'approved', [field]: 'Keep the warm practical.' }
  const draft = { ...shot, id: plan === 'main' ? 1 : -1, [field]: 'Existing draft note.' }
  const base = '/api/shots/scenes/2'
  const patch = plan === 'main' ? `${base}/drafts` : `${base}/plans/4/drafts`
  const request = vi.fn(async (url: string, options: RequestInit) => {
    if (url === '/api/scenes/2/shots') return Response.json([approved, { ...draft, id: 1 }])
    if (url === `${base}/plans`) return Response.json([{ id: 4, name: 'Coverage' }])
    if (url === `${base}/plans/4`) return Response.json([approved, draft])
    if (url === patch && options.method === 'PATCH') {
      const { changes } = JSON.parse(String(options.body))
      return Response.json([approved, { ...draft, ...changes }])
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    const button = wrapper.findAll('button').find((item) => item.text() === (plan === 'main' ? 'Show table' : 'Alternate plans'))
    await button!.trigger('click')
    if (plan === 'alternate') {
      await flushPromises()
      await wrapper.get('.shot-plans select').setValue('4')
    }
    await flushPromises()
    const note = wrapper.get<HTMLTextAreaElement>(`[aria-label="${label} for ${shot.ref}"]`)
    expect(note.element.value).toBe('Existing draft note.')
    for (const value of ['Warm lamp as key.\nCool fill from window.', 'Lift the shadows with bounce.', '']) {
      await note.setValue(value)
      await flushPromises()
      expect(note.element.value).toBe(value)
    }
    expect(wrapper.findAll(`[data-field="${field}"]`)[0].text()).toBe('Keep the warm practical.')
    expect(wrapper.find(`[aria-label="${label} for Locked"]`).exists()).toBe(false)
    expect(request.mock.calls.filter(([, options]) => options.method === 'PATCH')).toEqual(
      ['Warm lamp as key.\nCool fill from window.', 'Lift the shadows with bounce.', null]
        .map((value) => [patch, expect.objectContaining({
          body: JSON.stringify({ shot_ids: [draft.id], changes: { [field]: value } }),
        })]),
    )
  } finally {
    wrapper.unmount()
  }
})

test('links, previews, and unlinks shot references from the local project library', async () => {
  const approved = { ...shot, id: 2, ref: 'Locked', status: 'approved' }
  const base = '/api/projects/5/assets'
  const asset = {
    id: 7, project_id: 5, name: 'Kitchen lamp', filename: 'lamp.png',
    media_type: 'image/png', byte_size: 24, missing: false,
    links: [{ id: 8, target_kind: 'shot', target_id: 2, label: 'Locked' }],
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/scenes/2/shots') return Response.json([shot, approved])
    if (url === base) return Response.json([asset])
    if (url === `${base}/7/links?draft_only=true` && options?.method === 'POST') {
      expect(JSON.parse(String(options.body))).toEqual({ target_kind: 'shot', target_id: 1 })
      return Response.json({ ...asset, links: [...asset.links, { id: 9, target_kind: 'shot', target_id: 1 }] })
    }
    if (url === `${base}/7/links/9?draft_only=true` && options?.method === 'DELETE') {
      return new Response(null, { status: 204 })
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const prototype = HTMLDialogElement.prototype
  const original = Object.getOwnPropertyDescriptors(prototype)
  Object.defineProperties(prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) {
      this.open = false
      this.dispatchEvent(new Event('close'))
    } },
  })
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 5, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.findAll('button').find((item) => item.text() === 'Show table')!.trigger('click')
    await wrapper.get(`[aria-label="References for ${shot.ref}"]`).trigger('click')
    await flushPromises()
    await wrapper.get('.shot-references input[type="search"]').setValue('lamp.png')
    await wrapper.get('.shot-references select').setValue('7')
    await wrapper.get('.shot-references form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.shot-references img').attributes('src')).toBe(`${base}/7/content`)
    await wrapper.get('[aria-label="Unlink Kitchen lamp"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('.shot-references').text()).toContain('No references linked')
    expect(wrapper.get('.shot-references select').text()).toContain('Kitchen lamp')
    await wrapper.get('.shot-references header button').trigger('click')
    await wrapper.get('[aria-label="References for Locked"]').trigger('click')
    await flushPromises()
    await wrapper.get('.shot-references li button').trigger('click')
    expect(wrapper.get('.shot-references img').attributes('src')).toBe(`${base}/7/content`)
    expect(wrapper.find('.shot-references form, [aria-label="Unlink Kitchen lamp"]').exists()).toBe(false)
    expect(request.mock.calls.filter(([, options]) => options?.method).map(([url]) => url)).toEqual([
      `${base}/7/links?draft_only=true`, `${base}/7/links/9?draft_only=true`,
    ])
  } finally {
    wrapper.unmount()
    for (const method of ['showModal', 'close']) {
      if (original[method]) Object.defineProperty(prototype, method, original[method])
      else Reflect.deleteProperty(prototype, method)
    }
  }
})

test.each(['main', 'alternate'] as const)('applies camera presets through the %s plan', async (plan) => {
  const approved = { ...shot, id: 2, ref: 'Locked', status: 'approved' }
  const draft = { ...shot, id: plan === 'main' ? 1 : -1 }
  const base = '/api/shots/scenes/2'
  const patch = plan === 'main' ? `${base}/drafts` : `${base}/plans/4/drafts`
  const request = vi.fn(async (url: string, options: RequestInit) => {
    if (url === '/api/scenes/2/shots') return Response.json([approved, shot])
    if (url === `${base}/plans`) return Response.json([{ id: 4, name: 'Coverage' }])
    if (url === `${base}/plans/4`) return Response.json([approved, draft])
    if (url === '/api/shots/presets') return Response.json([{ key: 'wide-24-static', label: 'Wide · 24 mm · Static' }])
    if (url === patch && options.method === 'PATCH') {
      expect(JSON.parse(String(options.body))).toEqual({ shot_ids: [draft.id], preset: 'wide-24-static' })
      return plan === 'main'
        ? Response.json([approved, { ...draft, lens: '24mm' }])
        : Response.json({ detail: 'Lens is unavailable for this scene.' }, { status: 409 })
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    const button = wrapper.findAll('button').find((item) => item.text() === (plan === 'main' ? 'Show table' : 'Alternate plans'))
    await button!.trigger('click')
    if (plan === 'alternate') {
      await flushPromises()
      await wrapper.get('.shot-plans select').setValue('4')
    }
    await flushPromises()
    expect(wrapper.find('[aria-label="Select Locked"]').exists()).toBe(false)
    await wrapper.get(`[aria-label="Select ${shot.ref}"]`).setValue(true)
    await wrapper.get('.bulk-edit select').setValue('preset')
    await flushPromises()
    await wrapper.findAll('.bulk-edit select')[1].setValue('wide-24-static')
    await wrapper.get('.bulk-edit').trigger('submit')
    await flushPromises()
    expect(wrapper.get<HTMLInputElement>(`[aria-label="Lens for ${shot.ref}"]`).element.value)
      .toBe(plan === 'main' ? '24mm' : '35mm')
    if (plan === 'alternate') expect(wrapper.get('[role="alert"]').text()).toContain('Lens is unavailable')
  } finally {
    wrapper.unmount()
  }
})

test('switches to a saved alternate and keeps its edited drafts separate from the main plan', async () => {
  const approved = { ...shot, id: 2, ref: 'Approved opener', status: 'approved' }
  const second = { ...shot, id: 3, ref: 'Second draft' }
  const alternate = [{ ...shot, id: -1 }, { ...second, id: -3 }]
  const plans = '/api/shots/scenes/2/plans'
  const request = vi.fn(async (url: string, options: RequestInit) => {
    if (url === '/api/scenes/2/shots') return Response.json([approved, shot, second])
    if (url === plans) return Response.json([{ id: 4, name: 'Handheld' }])
    if (url === `${plans}/4`) return Response.json([approved, ...alternate])
    if (url === `${plans}/4/drafts` && options.method === 'PATCH') {
      expect(JSON.parse(options.body as string)).toEqual({ shot_ids: [-1, -3], changes: { lens: '85mm' } })
      for (const draft of alternate) draft.lens = '85mm'
      return Response.json([approved, ...alternate])
    }
    if (url === `${plans}/4/reorder` && options.method === 'PUT') {
      expect(JSON.parse(options.body as string)).toEqual({ shot_ids: [-3, -1] })
      alternate.reverse()
      return Response.json([approved, ...alternate])
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    const button = (name: string) => wrapper.findAll('button').find((item) => item.text() === name)
    await flushPromises()
    await button('Alternate plans')!.trigger('click')
    await flushPromises()
    const select = wrapper.get('.shot-plans select')
    await select.setValue('4')
    await flushPromises()
    expect(button('Add shot')).toBeUndefined()
    expect(wrapper.findAll('tbody tr')[0].find('input, select, button, [draggable]').exists()).toBe(false)
    await wrapper.get(`[aria-label="Select ${shot.ref}"]`).setValue(true)
    await wrapper.get('[aria-label="Select Second draft"]').setValue(true)
    await wrapper.get('.bulk-edit input').setValue('85mm')
    await wrapper.get('.bulk-edit').trigger('submit')
    await flushPromises()
    await wrapper.get('[aria-label="Move Second draft earlier"]').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('tbody th').map((item) => item.text())).toEqual([
      'Approved opener approved', 'Second draft draft', `${shot.ref} draft`,
    ])
    await select.setValue('')
    await flushPromises()
    expect(wrapper.get('.shot-list').text()).not.toContain('85mm')
    expect(button('Add shot')).toBeDefined()
    await select.setValue('4')
    await flushPromises()
    expect(wrapper.get<HTMLInputElement>('[aria-label="Lens for Second draft"]').element.value).toBe('85mm')
    expect(request.mock.calls.filter(([, options]) => !!options.method).map(([url]) => url)).toEqual([
      `${plans}/4/drafts`, `${plans}/4/reorder`,
    ])
  } finally {
    wrapper.unmount()
  }
})

test('edits and bulk edits table drafts and reorders them around an approved row', async () => {
  const approved = { ...shot, id: 2, status: 'approved', ref: 'Locked' }
  const other = { ...shot, id: 3, ref: 'Other draft' }
  const edited = { ...shot, lens: '50mm' }
  const bulk = [{ ...edited, lens: '85mm' }, approved, { ...other, lens: '85mm' }]
  const reordered = [bulk[2], approved, bulk[0]]
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([shot, approved, other]))
    .mockResolvedValueOnce(Response.json([edited, approved, other]))
    .mockResolvedValueOnce(Response.json(bulk))
    .mockResolvedValueOnce(Response.json(reordered))
    .mockResolvedValueOnce(Response.json(bulk))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.findAll('button').find((button) => button.text() === 'Show table')!.trigger('click')
    expect(wrapper.findAll('tbody tr')[1].find('input, select, button, [draggable]').exists()).toBe(false)
    await wrapper.get(`[aria-label="Lens for ${shot.ref}"]`).setValue('50mm')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/shots/scenes/2/drafts')
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ shot_ids: [1], changes: { lens: '50mm' } })
    await wrapper.get(`[aria-label="Select ${shot.ref}"]`).setValue(true)
    await wrapper.get('[aria-label="Select Other draft"]').setValue(true)
    await wrapper.get('.bulk-edit input').setValue('85mm')
    await wrapper.get('.bulk-edit').trigger('submit')
    await flushPromises()
    expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({ shot_ids: [1, 3], changes: { lens: '85mm' } })
    await wrapper.findAll('tbody tr')[2].get('[draggable="true"]').trigger('dragstart', {
      dataTransfer: { setData: vi.fn() },
    })
    await wrapper.findAll('tbody tr')[0].trigger('drop')
    await flushPromises()
    expect(JSON.parse(request.mock.calls[3][1].body)).toEqual({ shot_ids: [3, 1] })
    expect(wrapper.findAll('tbody th').map((row) => row.text())).toEqual(['Other draft draft', 'Locked approved', `${shot.ref} draft`])
    await wrapper.get('[aria-label="Move Other draft later"]').trigger('click')
    await flushPromises()
    expect(JSON.parse(request.mock.calls[4][1].body)).toEqual({ shot_ids: [1, 3] })
  } finally {
    wrapper.unmount()
  }
})

test('previews approved storyboard frames in playback order without changing the shot plan', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json([
    { ...shot, id: 7, ref: 'Shot 07', status: 'approved', visual_description: 'First frame' },
    { ...shot, id: 4, ref: 'Shot 04', visual_description: 'Draft frame' },
    { ...shot, id: 2, ref: 'Shot 02', status: 'approved', visual_description: 'Second frame' },
  ]))
    .mockResolvedValueOnce(Response.json({ detail: 'Local model unavailable.' }, { status: 502 }))
    .mockResolvedValueOnce(Response.json({ shot_id: 7, prompt: 'A wide studio frame', negative_prompt: 'Blur' }))
    .mockResolvedValueOnce(Response.json({ detail: 'Image service unavailable.' }, { status: 503 }))
    .mockResolvedValueOnce(new Response('image', { headers: { 'Content-Type': 'image/png' } }))
  const revokeObjectURL = vi.fn()
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL() { return 'blob:storyboard-frame' }
    static revokeObjectURL = revokeObjectURL
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.get('.shot-filter select').setValue('draft')
    const preview = wrapper.get<HTMLDetailsElement>('details.storyboard')
    preview.element.open = true
    expect(preview.get('summary').text()).toBe('Storyboard · 2 approved')
    expect(wrapper.get('h3').element.nextElementSibling).toBe(preview.element)
    expect(preview.findAll('li strong').map((frame) => frame.text())).toEqual(['Shot 07', 'Shot 02'])
    expect(preview.text()).toContain('First frame')
    expect(preview.text()).not.toContain('Draft frame')
    expect(request).toHaveBeenCalledTimes(1)
    const generate = preview.get('li:first-child button')
    await generate.trigger('click')
    await flushPromises()
    expect(preview.get('[role=alert]').text()).toBe('Local model unavailable.')
    expect(preview.findAll('li strong').map((frame) => frame.text())).toEqual(['Shot 07', 'Shot 02'])
    await generate.trigger('click')
    await flushPromises()
    expect(preview.get('[role=status]').text()).toContain('A wide studio frame')
    expect(request).toHaveBeenLastCalledWith('/api/shots/7/storyboard', expect.objectContaining({ method: 'POST' }))
    const image = preview.findAll('button').find((button) => button.text() === 'Generate image')!
    await image.trigger('click')
    await flushPromises()
    expect(preview.get('[role=alert]').text()).toBe('Image service unavailable.')
    expect(preview.get('[role=status]').text()).toContain('A wide studio frame')
    await image.trigger('click')
    await flushPromises()
    expect(preview.get('img').attributes('src')).toBe('blob:storyboard-frame')
    expect(request).toHaveBeenLastCalledWith('/api/shots/7/storyboard/image', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ prompt: 'A wide studio frame', negative_prompt: 'Blur' }),
    }))
  } finally {
    wrapper.unmount()
  }
  expect(revokeObjectURL).toHaveBeenCalledWith('blob:storyboard-frame')
})

test('keeps Storyboard visible while shots load, fail, and retry with no approvals', async () => {
  let finishLoad: ((response: Response) => void) | undefined
  const request = vi.fn()
    .mockImplementationOnce(() => new Promise<Response>((resolve) => { finishLoad = resolve }))
    .mockResolvedValueOnce(Response.json([shot]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    const preview = wrapper.get<HTMLDetailsElement>('details.storyboard')
    const summary = preview.get('summary')
    preview.element.open = true
    expect(summary.isVisible()).toBe(true)
    expect(summary.text()).toBe('Storyboard')
    expect(preview.text()).toContain('Checking for approved shots')

    finishLoad!(Response.json({ detail: 'Shots unavailable' }, { status: 503 }))
    await flushPromises()
    expect(summary.isVisible()).toBe(true)
    expect(preview.text()).toContain('Retry loading the saved shots')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(summary.text()).toBe('Storyboard · 0 approved')
    expect(preview.text()).toContain('Approve a shot to see it here.')
    expect(request.mock.calls.map(([path]) => path)).toEqual(['/api/scenes/2/shots', '/api/scenes/2/shots'])
  } finally {
    wrapper.unmount()
  }
})

test('generates a first shot list for a scene with confirmed constraints', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({ shots: [shot], warnings: ['Review the opening shot.'] }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  await flushPromises()

  expect(request.mock.calls.map(([path]) => path)).toEqual(['/api/scenes/2/shots'])
  await wrapper.get('button').trigger('click')
  await flushPromises()

  expect(request.mock.calls[1][0]).toBe('/api/shots/generate')
  expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ scene_id: 2, replace_existing: false })
  expect(wrapper.text()).toContain(shot.ref)
  expect(wrapper.text()).toContain('Review the opening shot.')
  expect(wrapper.findAll('button').map((button) => button.text())).not.toContain('Generate shots')
  wrapper.unmount()
})

test('flags dialogue gaps, repeated setups and constraints across the selected plan', async () => {
  const approved = { ...shot, id: 2, ref: 'Approved opener', status: 'approved', characters: ['Maya'], dialogue: 'Leave it there!' }
  const draft = { ...shot, ref: 'Main draft', shot_type: 'Medium', dialogue: 'Go.' }
  const alternate = [
    approved,
    { ...shot, id: -1, ref: 'Alternate 1', dialogue: 'Gone.' },
    { ...shot, id: -2, ref: 'Alternate 2', shot_type: 'Close-Up', lens: '85mm', constraint_warnings: ['Lens unavailable.'] },
  ]
  const base = '/api/shots/scenes/2/plans'
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    if (url === '/api/scenes/2/shots') return Response.json([approved, draft])
    if (url === base) return Response.json([{ id: 4, name: 'Coverage' }])
    if (url === `${base}/4`) return Response.json(alternate)
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: {
    sceneId: 2, projectId: 52, constraintsReady: true,
    sceneCharacters: ['Maya'], sceneDialogue: ['MAYA: Leave it there.', 'MAYA (V.O.): Go.'],
  } })
  try {
    await flushPromises()
    expect(wrapper.get('.shot-coverage').text()).toContain('No coverage flags in this plan.')
    await wrapper.findAll('button').find((item) => item.text() === 'Alternate plans')!.trigger('click')
    await flushPromises()
    await wrapper.get('.shot-plans select').setValue('4')
    await flushPromises()
    expect(wrapper.findAll('tbody th').map((row) => row.text()))
      .toEqual(['Approved opener approved', 'Alternate 1 draft', 'Alternate 2 draft'])
    await wrapper.get('.shot-filter select').setValue('favourites')
    expect(wrapper.find('tbody').exists()).toBe(false)
    expect(wrapper.findAll('.shot-coverage li').map((gap) => gap.text())).toEqual([
      'Dialogue to review: MAYA (V.O.): Go.',
      'Repeated setup: Approved opener and Alternate 1.',
      'Production constraint · Alternate 2: Lens unavailable.',
    ])
    await wrapper.get('.shot-plans select').setValue('')
    expect(wrapper.get('.shot-coverage').text()).toContain('No coverage flags in this plan.')
    expect(request).toHaveBeenCalledTimes(3)
  } finally {
    wrapper.unmount()
  }
})

test('reports missing opening and character coverage across the whole shot list', async () => {
  const approved = { ...shot, status: 'approved', characters: [' maya '], is_establishing: false }
  const draft = { ...shot, id: 2, characters: ['JO'], lens: '50mm' }
  const request = vi.fn().mockResolvedValueOnce(Response.json([approved, draft]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, {
    props: {
      sceneId: 2, constraintsReady: true, requiresEstablishing: true,
      sceneCharacters: ['Maya', 'Jo', 'Lee', ' LEE '],
    },
  })
  try {
    await flushPromises()
    await wrapper.get('.shot-filter select').setValue('approved')
    const coverage = () => wrapper.get('.shot-coverage').findAll('li').map((gap) => gap.text())
    expect(coverage()).toEqual([
      'A Wide or Extreme Wide establishing shot is needed at the start.',
      'Not listed on any shot: Lee.',
    ])
    await wrapper.setProps({ batchResult: {
      shots: [{ ...approved, is_establishing: true }, { ...draft, characters: ['Jo', 'Lee'] }],
      warnings: [],
    } })
    expect(coverage()).toEqual([])
    expect(wrapper.get('.shot-list h4').text()).toContain('approved')
    expect(request).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

test('approves the checked establishing shot before unlocking later drafts', async () => {
  const opener = { ...shot, is_establishing: true }
  const later = { ...shot, id: 2, ref: 'Scene 02 - Shot 02', shot_type: 'Medium' }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([opener, later]))
    .mockResolvedValueOnce(Response.json({
      first_shot_id: opener.id, version: 'checked', approved: false,
      reason: 'Approve the establishing shot before later shots.',
    }))
    .mockResolvedValueOnce(Response.json([opener, later]))
    .mockResolvedValueOnce(Response.json({ ...opener, status: 'approved' }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, requiresEstablishing: true, constraintsReady: true } })
  try {
    await flushPromises()
    const next = wrapper.get<HTMLButtonElement>(`button[aria-label="Approve ${later.ref}"]`)
    expect(next.element.disabled).toBe(true)
    expect(wrapper.get(`button[aria-label="Approve opener ${opener.ref}"]`).text()).toBe('Approve opener')
    await wrapper.get('.opening-review button').trigger('click')
    await flushPromises()
    expect(wrapper.get('.opening-review button').text()).toBe('Approve establishing shot')
    await wrapper.get('.opening-review button').trigger('click')
    await flushPromises()
    expect(request.mock.calls[3]).toEqual(['/api/shots/1/approve', expect.objectContaining({ method: 'POST' })])
    expect(wrapper.get('.opening-review').text()).toContain('Opening shot approved.')
    expect(wrapper.find('.opening-review [role="alert"]').exists()).toBe(false)
    expect(next.element.disabled).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

test('protects approved shots from draft moves and deletion', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json([{ ...shot, status: 'approved' }]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: false } })
  await flushPromises()

  expect(wrapper.text()).toContain('approved')
  expect(wrapper.findAll('button').map((button) => button.text())).not.toContain('Delete draft')
  expect(wrapper.findAll('button').map((button) => button.text())).not.toContain('Move up')
  expect(wrapper.get<HTMLButtonElement>('.shot-replacement button').element.disabled).toBe(true)
  expect(request).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

test('splits a draft and undoes the latest change', async () => {
  const approved = { ...shot, id: 2, status: 'approved', ref: 'Approved shot' }
  const secondPart = { ...shot, id: 3, ref: 'Second part', duration: 2 }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([shot, approved]))
    .mockResolvedValueOnce(Response.json([{ ...shot, duration: 2 }, secondPart, approved]))
    .mockResolvedValueOnce(Response.json([shot, approved]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    expect(wrapper.find('button[aria-label="Split Approved shot"]').exists()).toBe(false)
    await wrapper.get(`button[aria-label="Split ${shot.ref}"]`).trigger('click')
    await flushPromises()
    expect(request).toHaveBeenLastCalledWith('/api/shots/1/split', expect.objectContaining({ method: 'POST' }))
    expect(wrapper.findAll('.shot-list h4').map((heading) => heading.text())).toEqual([
      `${shot.ref} draft`, 'Second part draft', 'Approved shot approved',
    ])
    const undo = () => wrapper.findAll('button').find((button) => button.text() === 'Undo last change')
    await undo()!.trigger('click')
    await flushPromises()
    expect(request).toHaveBeenLastCalledWith('/api/shots/scenes/2/undo', expect.objectContaining({ method: 'POST' }))
    expect(wrapper.findAll('.shot-list h4').map((heading) => heading.text())).toEqual([
      `${shot.ref} draft`, 'Approved shot approved',
    ])
    expect(undo()).toBeUndefined()
  } finally {
    wrapper.unmount()
  }
})

test('duplicates an approved shot and displays the new draft', async () => {
  const approved = { ...shot, status: 'approved' }
  const copy = { ...shot, id: 2, ref: 'Scene 02 - Shot 02' }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([approved]))
    .mockResolvedValueOnce(Response.json(copy, { status: 201 }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    const menu = wrapper.get<HTMLDetailsElement>('.shot-menu')
    expect(menu.findAll('button').map((item) => item.text())).toEqual(['Duplicate'])
    menu.element.open = true
    await wrapper.get(`button[aria-label="Duplicate ${shot.ref}"]`).trigger('click')
    expect(menu.element.open).toBe(false)
    await flushPromises()
    expect(request).toHaveBeenLastCalledWith('/api/shots/1/duplicate', expect.objectContaining({ method: 'POST' }))
    expect(wrapper.findAll('.shot-list h4').map((heading) => heading.text())).toEqual([
      `${approved.ref} approved`, `${copy.ref} draft`,
    ])
  } finally {
    wrapper.unmount()
  }
})

test('filters approved shots and drafts without changing saved approval states', async () => {
  const approved = { ...shot, id: 2, status: 'approved', ref: 'Scene 02 - Shot 02' }
  const secondDraft = { ...shot, id: 3, ref: 'Scene 02 - Shot 03' }
  const request = vi.fn().mockResolvedValueOnce(Response.json([shot, approved, secondDraft]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    expect(wrapper.findAll('.shot-list > li')).toHaveLength(3)

    await wrapper.get('.shot-filter select').setValue('approved')
    expect(wrapper.findAll('.shot-list > li').map((item) => item.text())).toEqual([
      expect.stringContaining('Scene 02 - Shot 02'),
    ])
    expect(wrapper.text()).toContain('1 of 3')
    expect(wrapper.findAll('.shot-action').map((button) => button.attributes('aria-label')))
      .not.toContain('Delete Scene 02 - Shot 02')

    await wrapper.get('.shot-filter select').setValue('draft')
    expect(wrapper.findAll('.shot-list > li')).toHaveLength(2)
    expect(wrapper.text()).toContain('2 of 3')
    expect(request).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

test('reorders draft IDs around an approved shot and approves through the dedicated endpoint', async () => {
  const approved = { ...shot, id: 2, status: 'approved', ref: 'Approved middle' }
  const draft = { ...shot, id: 3, ref: 'Later draft' }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([shot, approved, draft]))
    .mockResolvedValueOnce(Response.json([draft, approved, shot]))
    .mockResolvedValueOnce(Response.json({ ...draft, status: 'approved' }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.get('button[aria-label="Move Later draft earlier"]').trigger('click')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/shots/3/reorder')
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ shot_ids: [3, 1] })
    expect(wrapper.findAll('.shot-list h4').map((heading) => heading.text())).toEqual([
      'Later draft draft', 'Approved middle approved', `${shot.ref} draft`,
    ])
    await wrapper.get('button[aria-label="Approve Later draft"]').trigger('click')
    await flushPromises()
    expect(request.mock.calls[2][0]).toBe('/api/shots/3/approve')
    expect(wrapper.get('.shot-list h4').text()).toBe('Later draft approved')
  } finally {
    wrapper.unmount()
  }
})

test('saves only the changed fields and displays backend demotion to draft', async () => {
  const approved = { ...shot, status: 'approved', characters: [], is_establishing: false }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([approved]))
    .mockResolvedValueOnce(Response.json({ ...approved, lens: '50 mm', status: 'draft' }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, {
    props: { sceneId: 2, constraintsReady: true },
  })
  try {
    await flushPromises()
    await wrapper.get(`button[aria-label="Edit ${shot.ref}"]`).trigger('click')
    const editor = wrapper.get('aside[aria-labelledby=shot-editor-title]')
    await editor.get('input').setValue('50 mm')
    await editor.get('form').trigger('submit')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/shots/1')
    expect(request.mock.calls[1][1].method).toBe('PATCH')
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ lens: '50 mm' })
    expect(wrapper.text()).toContain('Saved as draft.')
    expect(wrapper.get('.shot-list h4').text()).toBe(`${shot.ref} draft`)
  } finally {
    wrapper.unmount()
  }
})

test('creates a manual draft from the empty shot list', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json(shot, { status: 201 }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: true } })
  try {
    await flushPromises()
    await wrapper.get('button.shot-action').trigger('click')
    const editor = wrapper.get('.shot-editor')
    await editor.get('input').setValue('35mm')
    const [description, action] = editor.findAll('textarea')
    await description.setValue(shot.visual_description)
    await action.setValue(shot.action)
    await editor.get('form').trigger('submit')
    await flushPromises()
    const [url, options] = request.mock.calls[1]
    expect(url).toBe('/api/shots/scenes/2')
    expect(JSON.parse(options.body)).toMatchObject({ lens: '35mm', is_establishing: false, action: shot.action })
    expect(wrapper.get('.shot-list h4').text()).toBe(`${shot.ref} draft`)
  } finally {
    wrapper.unmount()
  }
})

test('offers project confirmation before regeneration without changing approved shots', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json([{ ...shot, status: 'approved' }]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: false } })
  await flushPromises()
  await wrapper.get('[aria-controls="production-constraints"]').trigger('click')
  expect(wrapper.emitted('open-constraints')).toHaveLength(1)
  expect(wrapper.get('.shot-list').text()).toContain(shot.ref)
  expect(request).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

test('enables generation when project constraints are confirmed', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: false } })
  await flushPromises()

  const setupButton = wrapper.get('button')
  expect(setupButton.text()).toBe('Set constraints')
  expect(setupButton.attributes('aria-controls')).toBe('production-constraints')
  await setupButton.trigger('click')
  expect(wrapper.emitted('open-constraints')).toHaveLength(1)
  await wrapper.setProps({ constraintsReady: true })
  expect(wrapper.get('button').text()).toBe('Generate shots')
  expect(request).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})
