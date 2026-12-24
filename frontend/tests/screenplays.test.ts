// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { useWorkspace } from '../src/app/workspace'
import ProjectScreenplays from '../src/features/projects/ProjectScreenplays.vue'

afterEach(() => vi.unstubAllGlobals())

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
    expect(wrapper.get('.scene-list button').text()).toBe('INT. STUDIO - DAY')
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
  const wrapper = mount(ProjectScreenplays, { props: { projectId: 3, constraintsReady: false }, global: { plugins: [createPinia()] } })
  await flushPromises()

  const input = wrapper.get<HTMLInputElement>('input[type=file]')
  const file = new File(['INT. STUDIO - DAY'], 'script.txt')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await wrapper.get('form').trigger('submit')
  await flushPromises()

  expect(request.mock.calls[0][0]).toBe('/api/screenplays/projects/3')
  expect(request.mock.calls[1][0]).toBe('/api/screenplays/projects/3/upload')
  expect(request.mock.calls[1][1].method).toBe('POST')
  expect(request.mock.calls[1][1].body.get('file').name).toBe('script.txt')
  expect(request.mock.calls[2][0]).toBe('/api/screenplays/8/scenes')
  expect(wrapper.get('li button').text()).toBe('INT. STUDIO - DAY')
  wrapper.unmount()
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

  const button = wrapper.get<HTMLButtonElement>('section[aria-labelledby="scenes-heading"] button')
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

  expect(wrapper.get('button[aria-current=true]').text()).toBe(scene.heading)
  expect(wrapper.get('.scene-analysis').text()).toContain('Checks the lights.')
  expect(wrapper.get('[role=status]').text()).toBe('Scene analysis complete.')
  wrapper.unmount()
})
