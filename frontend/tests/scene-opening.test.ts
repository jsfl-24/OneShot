// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneOpeningReview from '../src/features/projects/SceneOpeningReview.vue'
import type { Shot } from '../src/services/shots'

afterEach(() => vi.unstubAllGlobals())

const first = {
  id: 12,
  ref: 'Scene 01 - Shot 01',
  status: 'approved',
  shot_type: 'Wide',
  camera_angle: 'Eye Level',
  camera_movement: 'Static',
  lens: '35 mm',
  duration: 4,
  is_establishing: null,
  action: 'Maya enters.',
  visual_description: 'Wide view of the studio and its doorway.',
  characters: ['Maya'],
  dialogue: null,
  continuity_notes: null,
  director_notes: null,
  constraint_warnings: [],
} satisfies Shot

const storedReview = {
  version: 'opening-version',
  first_shot_id: first.id,
  approved: false,
  reason: 'Mark the first shot as establishing or insert an establishing shot.',
}

test('offers approval only after checking the establishing draft and respects busy state', async () => {
  const draft = { ...first, status: 'draft' as const, is_establishing: true }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json({ ...storedReview, reason: 'Approve the establishing shot before later shots.' }))
    .mockResolvedValueOnce(Response.json([draft]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneOpeningReview, { props: { sceneId: 9, firstShot: draft } })
  try {
    expect(wrapper.get('button').text()).toBe('Review establishing shot')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.get('button').text()).toBe('Approve establishing shot')
    await wrapper.setProps({ disabled: true })
    expect(wrapper.get('button').element.disabled).toBe(true)
    expect(wrapper.emitted('approve')).toBeUndefined()
    await wrapper.setProps({ disabled: false })
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('approve')).toEqual([[draft]])
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
  }
})

test('classifies a legacy opener using the reviewed shot version', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(storedReview))
    .mockResolvedValueOnce(Response.json([first]))
    .mockResolvedValueOnce(Response.json({ ...storedReview, approved: true }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneOpeningReview, { props: { sceneId: 9, firstShot: first } })
  try {
    await wrapper.get('button').trigger('click')
    await flushPromises()
    const confirm = wrapper.findAll('button').find((button) => button.text() === 'Confirm first shot as establishing')
    expect(confirm).toBeDefined()
    await confirm!.trigger('click')
    await flushPromises()

    expect(request.mock.calls.map(([url]) => url)).toEqual([
      '/api/scenes/9/opening', '/api/scenes/9/shots', '/api/scenes/9/opening',
    ])
    expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({
      version: 'opening-version',
      first_shot_id: 12,
      new_shot: null,
    })
    expect(wrapper.emitted('refresh')).toHaveLength(1)
    expect(wrapper.emitted('busy')?.at(-1)).toEqual([false])
  } finally {
    wrapper.unmount()
  }
})

test('offers a manual opening draft for an ineligible first shot', async () => {
  const incompatible = { ...first, shot_type: 'Close-Up' } satisfies Shot
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(storedReview))
    .mockResolvedValueOnce(Response.json([incompatible]))
    .mockResolvedValueOnce(Response.json({ ...storedReview, first_shot_id: 19 }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneOpeningReview, {
    props: { sceneId: 9, firstShot: incompatible },
  })
  try {
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).not.toContain('Confirm first shot as establishing')
    await wrapper.get('button').trigger('click')
    await wrapper.get('input[required]:not([type=number])').setValue('35 mm')
    await wrapper.get('input[type=number]').setValue('5')
    const [action, visual] = wrapper.findAll('textarea[required]')
    await action.setValue('Maya takes a step.')
    await visual.setValue('A wide angle shows the studio, doorway, and Maya crossing the threshold.')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(JSON.parse(request.mock.calls[2][1].body)).toMatchObject({
      version: 'opening-version',
      first_shot_id: 12,
      new_shot: {
        is_establishing: true,
        duration: 5,
        lens: '35 mm',
        shot_type: 'Wide',
        action: 'Maya takes a step.',
      },
    })
    expect(wrapper.emitted('refresh')).toHaveLength(1)
  } finally {
    wrapper.unmount()
  }
})

test('refreshes without offering a write when the saved opener changed', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(storedReview))
    .mockResolvedValueOnce(Response.json([{ ...first, visual_description: 'A changed description' }]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneOpeningReview, { props: { sceneId: 9, firstShot: first } })
  try {
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('The first shot changed')
    expect(wrapper.emitted('refresh')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('Confirm first shot as establishing')
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
  }
})
