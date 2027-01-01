// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { useWorkspace } from '../src/app/workspace'
import ProjectScreenplays from '../src/features/projects/ProjectScreenplays.vue'

afterEach(() => vi.unstubAllGlobals())

test('v1 ignores a revision source that resolves after switching the selected screenplay', async () => {
  let resolveOriginal!: (response: Response) => void
  const originalSource = new Promise<Response>((resolve) => { resolveOriginal = resolve })
  const request = vi.fn(async (url: string) => {
    switch (url) {
      case '/api/screenplays/projects/3':
        return Response.json([{ id: 4, filename: 'Original.txt' }, { id: 5, filename: 'Revised.txt' }])
      case '/api/screenplays/4/scenes':
      case '/api/screenplays/5/scenes':
        return Response.json({ scenes: [] })
      case '/api/screenplays/projects/3/4/source':
        return originalSource
      case '/api/screenplays/projects/3/5/source':
        return Response.json({ text: 'EXT. GARDEN - DAY' })
      default:
        throw new Error(`Unexpected fetch ${url}`)
    }
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [createPinia()] },
  })
  const openWriter = () => wrapper.findAll('button').find((button) => button.text() === 'Write from selected revision')!
  try {
    await flushPromises()
    await openWriter().trigger('click')
    expect(request.mock.calls.map(([url]) => url)).toContain('/api/screenplays/projects/3/4/source')
    await wrapper.get('#selected-screenplay').setValue('5')
    await flushPromises()
    resolveOriginal(Response.json({ text: 'INT. ORIGINAL ROOM - DAY' }))
    await flushPromises()
    expect(wrapper.find('[aria-label="Screenplay writer"]').exists()).toBe(false)

    await openWriter().trigger('click')
    await flushPromises()
    const writer = wrapper.get('[aria-label="Screenplay writer"]')
    expect(writer.get<HTMLTextAreaElement>('textarea').element.value).toBe('EXT. GARDEN - DAY')
    expect(writer.get<HTMLInputElement>('input').element.value).toBe('Revised revision')
  } finally {
    wrapper.unmount()
  }
})

test('loads scenes when the workspace already holds the selected screenplay', async () => {
  const pinia = createPinia()
  useWorkspace(pinia).screenplayId = 4
  const request = vi.fn(async (url: string) => {
    if (url === '/api/screenplays/projects/3') return Response.json([{ id: 4, filename: 'script.txt' }])
    if (url === '/api/screenplays/4/scenes') {
      return Response.json({ scenes: [{ id: 21, scene_number: 1, heading: 'INT. STUDIO - DAY' }] })
    }
    throw new Error(`Unexpected fetch ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [pinia] },
  })
  try {
    await flushPromises()
    expect(wrapper.get('.scene-list button > span').text()).toBe('1 INT. STUDIO - DAY')
    expect(request.mock.calls.filter(([url]) => url === '/api/screenplays/4/scenes')).toHaveLength(1)
  } finally {
    wrapper.unmount()
  }
})

test('uploads a screenplay and displays its detected scenes', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({ id: 8, filename: 'script.txt' }))
    .mockResolvedValueOnce(Response.json({
      scenes: [{ id: 19, scene_number: 1, heading: 'INT. STUDIO - DAY' }],
    }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    attachTo: document.body, props: { projectId: 3, constraintsReady: false }, global: { plugins: [createPinia()] },
  })
  await flushPromises()

  const upload = wrapper.get('#screenplay-upload')
  expect(upload.isVisible()).toBe(true)
  const input = upload.get<HTMLInputElement>('input[type=file]')
  const file = new File(['INT. STUDIO - DAY'], 'script.txt')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await upload.trigger('submit')
  await flushPromises()

  expect(request.mock.calls[0][0]).toBe('/api/screenplays/projects/3')
  expect(request.mock.calls[1][0]).toBe('/api/screenplays/projects/3/upload')
  expect(request.mock.calls[1][1].method).toBe('POST')
  expect(request.mock.calls[1][1].body.get('file').name).toBe('script.txt')
  expect(request.mock.calls[2][0]).toBe('/api/screenplays/8/scenes')
  expect(upload.isVisible()).toBe(false)
  expect(wrapper.get('[aria-labelledby="screenplays-heading"]').text()).toContain('script.txt')
  expect(wrapper.get('button[aria-controls="screenplay-upload"]').text()).toBe('Upload revision')
  expect(wrapper.get('li button > span').text()).toBe('1 INT. STUDIO - DAY')
  wrapper.unmount()
})

test('uploads a separate revision and compares scene changes without writes', async () => {
  const scene = (id: number, scene_number: number, heading: string, raw_text: string) =>
    ({ id, scene_number, heading, raw_text })
  const original = [
    scene(20, 1, 'INT. STUDIO', 'Door opens.'),
    scene(21, 2, 'EXT. STREET', 'A car stops.'),
    scene(22, 3, 'INT. HALL', 'She waits.'),
  ]
  const revised = [
    scene(30, 1, 'EXT. GARDEN', 'Rain falls.'),
    scene(31, 2, 'INT. STUDIO', 'Door  opens.'),
    scene(32, 3, 'INT. HALL', 'She leaves.'),
  ]
  const request = vi.fn(async (url: string, _options?: RequestInit) => {
    switch (url) {
      case '/api/screenplays/projects/3': return Response.json([{ id: 4, filename: 'film.txt' }])
      case '/api/screenplays/projects/3/upload': return Response.json({ id: 8, filename: 'film.txt' })
      case '/api/screenplays/4/scenes': return Response.json({ scenes: original })
      case '/api/screenplays/8/scenes': return Response.json({ scenes: revised })
      case '/api/screenplays/8/carry-forward': return Response.json({ copied: 1 })
      default: throw new Error(`Unexpected fetch ${url}`)
    }
  })
  vi.stubGlobal('fetch', request)
  const pinia = createPinia()
  const wrapper = mount(ProjectScreenplays, {
    attachTo: document.body,
    props: { projectId: 3, constraintsReady: false }, global: { plugins: [pinia] },
  })
  try {
    await flushPromises()
    const upload = wrapper.get('#screenplay-upload')
    expect(upload.isVisible()).toBe(false)
    await wrapper.get('button[aria-controls="screenplay-upload"]').trigger('click')
    expect(upload.isVisible()).toBe(true)
    const input = upload.get<HTMLInputElement>('input[type=file]')
    Object.defineProperty(input.element, 'files', { value: [new File(['revision'], 'film.txt')] })
    await input.trigger('change')
    await upload.trigger('submit')
    await flushPromises()
    expect(upload.isVisible()).toBe(false)
    const compare = wrapper.get('.screenplay-comparison')
    const [before, after] = compare.findAll('select')
    const current = wrapper.get<HTMLSelectElement>('#selected-screenplay')
    expect(current.element.selectedOptions[0].text).toBe('film.txt (#8)')
    expect(before.text()).toContain('film.txt (#4)')
    await wrapper.get('[aria-label="Search screenplays"]').setValue('missing')
    expect(current.element.value).toBe('8')
    expect(current.element.selectedOptions[0].hidden).toBe(false)
    expect(wrapper.text()).toContain('No matches')
    await before.setValue('4')
    await after.setValue('8')
    await flushPromises()
    expect(compare.get('[role=status]').text()).toBe('1 added · 1 removed · 1 changed')
    expect(compare.text()).toContain('Added · Scene 1 · EXT. GARDEN')
    expect(compare.text()).toContain('Removed · Scene 2 · EXT. STREET')
    expect(compare.text()).toContain('Changed · Scene 3 · INT. HALL')
    expect(compare.text()).toContain('She waits.')
    expect(compare.text()).toContain('She leaves.')
    expect(useWorkspace(pinia).screenplayId).toBe(8)
    expect(request.mock.calls.filter(([, options]) => options?.method)).toHaveLength(1)
    const changed = compare.findAll('label').find((label) => label.text().includes('INT. HALL'))!.get('input')
    await changed.setValue(true)
    await compare.get('form').trigger('submit')
    await flushPromises()
    const carry = request.mock.calls.find(([url]) => url.endsWith('/carry-forward'))
    expect(carry?.[1]?.body).toBe(JSON.stringify({
      original_screenplay_id: 4,
      scenes: [{ original_scene_id: 22, revision_scene_id: 32 }],
    }))
    expect(compare.text()).toContain('Carried work forward for 1 selected scene')
  } finally {
    wrapper.unmount()
  }
})

test('analyzes the selected screenplay and displays the returned scene details', async () => {
  const scene = { id: 19, scene_number: 1, heading: 'INT. STUDIO - DAY' }
  let finishAnalysis!: (response: Response) => void
  const pendingAnalysis = new Promise<Response>((resolve) => { finishAnalysis = resolve })
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([{ id: 8, filename: 'script.txt' }]))
    .mockResolvedValueOnce(Response.json({ scenes: [{ ...scene, analyzed: false }] }))
    .mockReturnValueOnce(pendingAnalysis)
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, { props: { projectId: 3, constraintsReady: false }, global: { plugins: [createPinia()] } })
  await flushPromises()

  const button = wrapper.get<HTMLButtonElement>('section[aria-labelledby="screenplays-heading"] button.analyze-scenes')
  await button.trigger('click')
  expect(button.element.disabled).toBe(true)
  expect(request.mock.calls[2][0]).toBe('/api/screenplays/8/full-pipeline?generate_shots=false')
  expect(request.mock.calls[2][1].method).toBe('POST')

  finishAnalysis(Response.json({ scenes: [{
    ...scene,
    analyzed: true,
    characters: ['Maya'],
    actions: ['Checks the lights.'],
    dialogue: ['Ready.'],
    narrative_context: 'The crew prepares for the take.',
  }] }))
  await flushPromises()

  expect(wrapper.get('button[aria-current=true] > span').text()).toBe('1 INT. STUDIO - DAY')
  expect(wrapper.get('.scene-analysis').text()).toContain('Checks the lights.')
  expect(wrapper.get('[role=status]').text()).toBe('Scene analysis complete.')
  wrapper.unmount()
})

test('searches and filters scenes, navigates visible scenes, and saves director order', async () => {
  const scenes = [
    { id: 21, scene_number: 1, director_order: 2, heading: 'INT. STUDIO', raw_text: 'Mara checks the lights.', analyzed: true, characters: [], actions: [], dialogue: [], narrative_context: null },
    { id: 22, scene_number: 2, director_order: 1, heading: 'EXT. STREET', raw_text: 'Mara walks.', analyzed: false, characters: [], actions: [], dialogue: [], narrative_context: null },
    { id: 23, scene_number: 3, director_order: 3, heading: 'INT. OFFICE', raw_text: 'The director waits.', analyzed: true, characters: [], actions: [], dialogue: [], narrative_context: null },
  ]
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/screenplays/projects/3') return Response.json([{ id: 4, filename: 'film.txt' }])
    if (url === '/api/screenplays/4/scenes') return Response.json({ scenes })
    if (url === '/api/screenplays/4/scene-order') {
      const { scene_ids } = JSON.parse(String(options?.body)) as { scene_ids: number[] }
      return Response.json({ scenes: scene_ids.map((id, index) => ({
        ...scenes.find((scene) => scene.id === id)!,
        director_order: index + 1,
        characters: [], actions: [], dialogue: [], narrative_context: null,
      })) })
    }
    throw new Error(`Unexpected fetch ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const pinia = createPinia()
  useWorkspace(pinia).screenplayId = 4
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [pinia] },
  })
  try {
    await flushPromises()
    const headings = () => wrapper.findAll('.scene-list li > button:first-child span').map((button) => button.text().replace(/^\d+ /, ''))
    expect(headings()).toEqual(['EXT. STREET', 'INT. STUDIO', 'INT. OFFICE'])
    expect(wrapper.get('.scene-list').text()).toContain('1 INT. STUDIO')
    await wrapper.get('#scene-search').setValue('director waits')
    expect(wrapper.findAll('.scene-list li')).toHaveLength(1)
    expect(wrapper.get('.scene-list').text()).toContain('INT. OFFICE')
    const next = wrapper.get<HTMLButtonElement>('.scene-heading [aria-label="Next scene"]')
    expect(next.element.disabled).toBe(true)
    window.dispatchEvent(new KeyboardEvent('keydown', { altKey: true, key: 'ArrowRight' }))
    await flushPromises()
    expect(useWorkspace(pinia).sceneId).toBe(22)
    expect(wrapper.find('.scene-order-controls').exists()).toBe(false)

    await wrapper.get('#scene-search').setValue('')
    await wrapper.get('#scene-filter').setValue('needs-analysis')
    expect(wrapper.findAll('.scene-list li')).toHaveLength(1)
    expect(wrapper.get('.scene-list').text()).toContain('EXT. STREET')
    await wrapper.get('.scene-tools button').trigger('click')
    await next.trigger('click')
    expect(useWorkspace(pinia).sceneId).toBe(21)

    await wrapper.get('.scene-tools button[aria-pressed]').trigger('click')
    expect(wrapper.get<HTMLInputElement>('#scene-search').element.disabled).toBe(true)
    await wrapper.get('.scene-list li:nth-child(2) .scene-order-controls button:first-child').trigger('click')
    await flushPromises()
    expect(request.mock.calls.find(([url]) => url === '/api/screenplays/4/scene-order')?.[1]).toMatchObject({
      method: 'PUT',
      body: JSON.stringify({ scene_ids: [21, 22, 23] }),
    })
    expect(headings()).toEqual(['INT. STUDIO', 'EXT. STREET', 'INT. OFFICE'])
    expect(wrapper.get('.scene-list').text()).toContain('1 INT. STUDIO')
  } finally {
    wrapper.unmount()
  }
})
