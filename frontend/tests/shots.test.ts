// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneShots from '../src/features/projects/SceneShots.vue'

afterEach(() => vi.unstubAllGlobals())

const shot = {
  id: 1,
  ref: 'Scene 02 - Shot 01',
  status: 'draft',
  shot_type: 'wide',
  camera_angle: 'eye_level',
  lens: '35mm',
  camera_movement: 'static',
  duration: 4,
  visual_description: 'The set comes into view.',
  action: 'Maya checks the lights.',
  constraint_warnings: [],
}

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
  expect(wrapper.find('button').exists()).toBe(false)
  wrapper.unmount()
})

test('shows saved shots without offering replacement', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json([{ ...shot, status: 'approved' }]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, constraintsReady: false } })
  await flushPromises()

  expect(wrapper.text()).toContain('approved')
  expect(wrapper.find('button').exists()).toBe(false)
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
