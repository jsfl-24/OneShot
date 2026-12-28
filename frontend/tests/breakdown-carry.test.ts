// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import BreakdownCarry from '../src/features/projects/BreakdownCarry.vue'

test('previews and explicitly selects Breakdown links from a chosen scene pair', async () => {
  const request = vi.fn(async (_url: string, _options: RequestInit) => Response.json({
    snapshot: 'saved-preview',
    scenes: [{
      revision_scene_id: 22,
      changed: true,
      occupied: false,
      links: [
        { id: 3, name: 'Brass key', notes: 'Left pocket', quantity: 2, evidence: null, evidence_lost: true },
        { id: 4, name: 'Coat', notes: null, quantity: null, evidence: 'Red coat.', evidence_lost: false },
      ],
    }],
    copied: 1,
  }))
  vi.stubGlobal('fetch', request)
  const scene = {
    analyzed: false, heading: 'INT. HOUSE - DAY', characters: [], actions: [], dialogue: [],
    narrative_context: null,
  }
  const wrapper = mount(BreakdownCarry, { props: {
    projectId: 3, originalId: 4, revisionId: 5, disabled: false,
    pairs: [{
      before: { ...scene, id: 11, scene_number: 4 },
      after: { ...scene, id: 22, scene_number: 5 },
    }],
  } })
  try {
    await wrapper.get('input').setValue(true)
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('The original quote is missing from the revision')
    expect(wrapper.text()).toContain('Red coat.')
    const pair = {
      original_screenplay_id: 4, revision_screenplay_id: 5,
      scenes: [{ original_scene_id: 11, revision_scene_id: 22 }],
    }
    expect(request.mock.calls[0][0]).toBe('/api/projects/3/breakdown/carry-preview')
    expect(JSON.parse(String(request.mock.calls[0][1].body))).toEqual(pair)
    const copy = wrapper.findAll('button')[1]
    expect(copy.attributes('disabled')).toBeDefined()
    await wrapper.findAll('.carry-target input')[1].setValue(true)
    await copy.trigger('click')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/projects/3/breakdown/carry')
    expect(JSON.parse(String(request.mock.calls[1][1].body))).toEqual({
      ...pair, snapshot: 'saved-preview', link_ids: [4],
    })
    expect(wrapper.text()).toContain('Copied 1 link as a draft.')
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})
