// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { requestDraftLeaveKey } from '../src/app/draftAutosave'
import { useWorkspace } from '../src/app/workspace'
import ProjectScreenplays from '../src/features/projects/ProjectScreenplays.vue'

afterEach(() => vi.unstubAllGlobals())

test('indexes scene sources on demand and opens the exact revision scene after the draft guard', async () => {
  const pinia = createPinia()
  const workspace = useWorkspace(pinia)
  workspace.openTool('breakdown')
  const scene = {
    id: 21, scene_number: 4, heading: 'INT. STATION - DAY', main_location: 'Station',
    setting: 'INT', time_of_day: 'DAY', analyzed: true, characters: ['Maya', ' MAYA '],
    raw_text: 'Maya holds a brass key.', actions: [], dialogue: [], narrative_context: null,
  }
  let revisionAvailable = false
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    switch (url) {
      case '/api/screenplays/projects/3':
        return Response.json([{ id: 4, filename: 'script.txt' }, { id: 5, filename: 'script.txt' }])
      case '/api/screenplays/4/scenes':
        return Response.json({ scenes: [scene, { ...scene, id: 22, scene_number: 5, analyzed: false }] })
      case '/api/screenplays/5/scenes':
        return revisionAvailable
          ? Response.json({ scenes: [
              { ...scene, id: 31, scene_number: 1, characters: [], location_unresolved: true },
              { ...scene, id: 32, raw_text: 'Maya holds a ticket.' },
            ] })
          : Response.json({ detail: 'Offline' }, { status: 503 })
      default:
        throw new Error(`Unexpected request ${url}`)
    }
  })
  vi.stubGlobal('fetch', request)
  const leave = vi.fn(async () => true)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [pinia], provide: { [requestDraftLeaveKey as symbol]: leave } },
  })
  try {
    await flushPromises()
    expect(wrapper.get('.scene-breakdown').text()).toContain('Unreviewed mentions')
    expect(wrapper.get('.scene-breakdown').text()).toContain('Interior')
    expect(wrapper.get('.scene-breakdown').text()).toContain('DAY')
    expect(request).toHaveBeenCalledTimes(2)
    await wrapper.get('[aria-label="Next scene"]').trigger('click')
    expect(wrapper.get('.scene-breakdown').text()).toContain('Analyze this screenplay')
    await wrapper.findAll('.breakdown-views button')[1].trigger('click')
    await flushPromises()
    const bible = wrapper.get('.film-bible')
    expect(bible.get('[role="alert"]').text()).toContain('script.txt (#5)')
    expect(bible.text()).toContain('Maya')

    const altArrow = new KeyboardEvent('keydown', { key: 'ArrowLeft', altKey: true, cancelable: true })
    window.dispatchEvent(altArrow)
    expect(altArrow.defaultPrevented).toBe(false)
    expect(workspace.sceneId).toBe(22)

    revisionAvailable = true
    await bible.get('button').trigger('click')
    await flushPromises()
    expect(request.mock.calls.filter(([url]) => url === '/api/screenplays/4/scenes')).toHaveLength(1)
    expect(request.mock.calls.filter(([url]) => url === '/api/screenplays/5/scenes')).toHaveLength(2)
    await bible.get('select').setValue('Characters')
    await bible.get('input').setValue('MAYA')
    const entry = bible.get('details')
    expect(entry.get('summary').text()).toContain('2 scenes')
    expect(entry.text()).toContain('character identity needs review')
    const revisionLink = entry.findAll('button')[1]
    leave.mockResolvedValueOnce(false)
    await revisionLink.trigger('click')
    expect(workspace.screenplayId).toBe(4)
    expect(workspace.sceneId).toBe(22)
    await revisionLink.trigger('click')
    await flushPromises()
    expect(workspace.screenplayId).toBe(5)
    expect(workspace.sceneId).toBe(32)
    expect(wrapper.get('.scene-breakdown').text()).toContain('Maya holds a ticket.')
  } finally {
    wrapper.unmount()
  }
})

test('offers Screenplay from the empty Film Bible', async () => {
  const pinia = createPinia()
  const workspace = useWorkspace(pinia)
  workspace.openTool('breakdown')
  const request = vi.fn(async () => Response.json([]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false }, global: { plugins: [pinia] },
  })
  try {
    await flushPromises()
    await wrapper.findAll('.breakdown-views button')[1].trigger('click')
    expect(wrapper.get('.breakdown').text()).toContain('Add a screenplay to start the Film Bible index.')
    await wrapper.findAll('.breakdown button').at(-1)!.trigger('click')
    expect(workspace.tool).toBe('screenplay')
    expect(request).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})
