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
    .mockResolvedValueOnce(Response.json({ confirmed: true }))
    .mockResolvedValueOnce(Response.json({ shots: [shot], warnings: ['Review the opening shot.'] }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 8 } })
  await flushPromises()

  expect(request.mock.calls.map(([path]) => path)).toEqual(['/api/scenes/2/shots', '/api/projects/8/constraints'])
  await wrapper.get('button').trigger('click')
  await flushPromises()

  expect(request.mock.calls[2][0]).toBe('/api/shots/generate')
  expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({ scene_id: 2, replace_existing: false })
  expect(wrapper.text()).toContain(shot.ref)
  expect(wrapper.text()).toContain('Review the opening shot.')
  expect(wrapper.find('button').exists()).toBe(false)
  wrapper.unmount()
})

test('shows saved shots without offering replacement', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json([{ ...shot, status: 'approved' }]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 8 } })
  await flushPromises()

  expect(wrapper.text()).toContain('approved')
  expect(wrapper.find('button').exists()).toBe(false)
  expect(request).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

test('shows the constraint setup link when generation is gated', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({ confirmed: false }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneShots, { props: { sceneId: 2, projectId: 8 } })
  await flushPromises()

  expect(wrapper.get('a').attributes('href')).toBe('http://127.0.0.1:8000/ui/')
  expect(wrapper.get('button').text()).toBe('Check again')
  expect(request).toHaveBeenCalledTimes(2)
  wrapper.unmount()
})
