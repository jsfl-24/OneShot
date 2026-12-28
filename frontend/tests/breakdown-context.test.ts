// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import BreakdownContextPreview from '../src/features/projects/BreakdownContextPreview.vue'
import type { ApprovedSceneContext, ContextFact } from '../src/services/bible'

afterEach(() => vi.unstubAllGlobals())

const key: ContextFact = {
  entry_id: 6, entry_version: 2, link_id: 7, link_version: 1, category: 'prop', name: 'Brass key',
  description: null, quantity: 1, notes: 'In the left hand', evidence: 'takes the key',
}
const scene: ApprovedSceneContext = {
  scene_id: 21, screenplay_id: 4, scene_number: 1, heading: 'INT. STATION - DAY',
  location: { name: 'Station', setting: 'INT', time_of_day: 'DAY' },
  facts: [key, {
    ...key, entry_id: 11, category: 'visual_style', name: 'Practical light',
    link_id: null, link_version: null, quantity: null, notes: null,
    description: 'Use available light.', evidence: null,
  }],
  excluded: [
    { entry_id: 8, link_id: 9, category: 'wardrobe', name: 'Red jacket', reason: 'needs_review' },
    { entry_id: 10, link_id: 16, category: 'prop', name: 'Ticket', reason: 'link_draft' },
  ],
  truncated: false,
}
const comparison: ApprovedSceneContext = {
  ...scene, scene_id: 22, scene_number: 2, heading: 'EXT. STATION - NIGHT',
  location: { name: 'Station', setting: 'EXT', time_of_day: 'NIGHT' },
  facts: [{ ...key, link_id: 12, notes: 'In the pocket', evidence: 'pockets the key' }],
  excluded: [], truncated: true,
}
const scenes = [scene, comparison].map(({ scene_id, scene_number, heading }) => ({
  id: scene_id, scene_number, heading, analyzed: true, characters: [], actions: [], dialogue: [],
  narrative_context: null,
}))
const contextUrl = '/api/projects/3/scenes/21/breakdown/context'

test('lazily shows included and excluded facts and compares only the chosen scene', async () => {
  const fetch = vi.fn(async (url: string) => Response.json({
    scene, comparison: url.endsWith('?compare_scene_id=22') ? comparison : null,
  }))
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount(BreakdownContextPreview, {
    props: { projectId: 3, sceneId: 21, scenes, revision: 0 },
  })
  try {
    expect(fetch).not.toHaveBeenCalled()
    const disclosure = wrapper.get<HTMLDetailsElement>('details')
    disclosure.element.open = true
    await disclosure.trigger('toggle')
    await flushPromises()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0][0]).toBe(contextUrl)
    expect(wrapper.text()).toContain('Project guidance')
    expect(wrapper.text()).toContain('Review the current entry and scene evidence')
    expect(wrapper.text()).toContain('Confirm this use in Breakdown')
    expect(wrapper.find('table').exists()).toBe(false)
    expect(wrapper.findAll('option').map((option) => option.text())).toEqual([
      'Choose a scene', '2 · EXT. STATION - NIGHT',
    ])

    await wrapper.get('button[aria-label="Open Brass key in Film Bible"]').trigger('click')
    await wrapper.get('button[aria-label="Review Red jacket in Film Bible"]').trigger('click')
    expect(wrapper.emitted('openBible')).toEqual([[6], [8]])

    await wrapper.get('select').setValue('22')
    await flushPromises()
    const differences = wrapper.get('table')
    expect(differences.text()).toContain('In the left hand')
    expect(differences.text()).toContain('In the pocket')
    expect(differences.text()).toContain('pockets the key')
    expect(differences.text()).toContain('Exterior')
    expect(differences.text()).toContain('No approved fact in preview')
    expect(wrapper.text()).toContain('each preview limit')
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([contextUrl, `${contextUrl}?compare_scene_id=22`])
  } finally {
    wrapper.unmount()
  }
})

test('refreshes after a saved link and ignores an obsolete read', async () => {
  let earlier: ((response: Response) => void) | undefined
  const fetch = vi.fn()
    .mockImplementationOnce(() => new Promise<Response>((resolve) => { earlier = resolve }))
    .mockResolvedValueOnce(Response.json({ scene: { ...scene, facts: [] }, comparison: null }))
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount(BreakdownContextPreview, {
    props: { projectId: 3, sceneId: 21, scenes, revision: 0 },
  })
  try {
    const disclosure = wrapper.get<HTMLDetailsElement>('details')
    disclosure.element.open = true
    await disclosure.trigger('toggle')
    await wrapper.setProps({ revision: 1 })
    await flushPromises()
    expect(fetch.mock.calls[0][1].signal.aborted).toBe(true)
    earlier!(Response.json({ scene, comparison: null }))
    await flushPromises()
    expect(wrapper.text()).toContain('no approved Film Bible facts')
    expect(wrapper.text()).not.toContain('Brass key')
  } finally {
    wrapper.unmount()
  }
})
