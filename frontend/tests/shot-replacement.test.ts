// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneRegenerate from '../src/features/projects/SceneRegenerate.vue'

afterEach(() => vi.unstubAllGlobals())

function mountControl() {
  const wrapper = mount(SceneRegenerate, { props: { sceneId: 12 } })
  const dialog = wrapper.get('dialog').element
  dialog.showModal = () => { dialog.open = true }
  dialog.close = () => {
    dialog.open = false
    dialog.dispatchEvent(new Event('close'))
  }
  return wrapper
}

const protectedScene = { scene_id: 12, scene_number: 2, edited_count: 2, unknown_count: 1 }

test('shows protected draft counts and sends exactly the reviewed snapshot after confirmation', async () => {
  const result = { shots: [{ id: 7, status: 'approved' }], warnings: ['Review a new draft'] }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json({ snapshot_id: 'reviewed', scenes: [protectedScene] }))
    .mockResolvedValueOnce(Response.json(result))
  vi.stubGlobal('fetch', request)
  const wrapper = mountControl()
  await wrapper.get('button').trigger('click')
  await flushPromises()

  expect(request).toHaveBeenCalledTimes(1)
  expect(request.mock.calls[0][0]).toBe('/api/shots/replacement-preview')
  expect(JSON.parse(request.mock.calls[0][1].body)).toEqual({ scene_id: 12 })
  expect(wrapper.get('dialog').text()).toContain('Edited or reordered drafts 2')
  expect(wrapper.get('dialog').text()).toContain('Drafts with unknown edit history 1')
  expect(wrapper.get('dialog').text()).toContain('Approved shots stay')

  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(request.mock.calls[1][0]).toBe('/api/shots/generate')
  expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({
    scene_id: 12, replace_existing: true, confirmed_snapshot_id: 'reviewed',
  })
  expect(wrapper.emitted('busy')).toEqual([[true], [false]])
  expect(wrapper.emitted('regenerated')).toEqual([[result]])
  wrapper.unmount()
})

test('cancels the preview without changing any shots', async () => {
  const request = vi.fn().mockResolvedValue(Response.json({ snapshot_id: 'unused', scenes: [] }))
  vi.stubGlobal('fetch', request)
  const wrapper = mountControl()
  await wrapper.get('button').trigger('click')
  await flushPromises()

  await wrapper.get('dialog button[type="button"]').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(1)
  expect(wrapper.emitted('busy')).toEqual([[true], [false]])
  expect(wrapper.emitted('regenerated')).toBeUndefined()
  wrapper.unmount()
})

test('refreshes saved shots on conflict and requires a new explicit confirmation', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json({ snapshot_id: 'old', scenes: [protectedScene] }))
    .mockResolvedValueOnce(Response.json({
      detail: 'Replacement preview is stale. Refresh it and confirm again.',
    }, { status: 409 }))
    .mockResolvedValueOnce(Response.json({ snapshot_id: 'new', scenes: [protectedScene] }))
    .mockResolvedValueOnce(Response.json({ shots: [], warnings: [] }))
  vi.stubGlobal('fetch', request)
  const wrapper = mountControl()

  await wrapper.get('button').trigger('click')
  await flushPromises()
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('confirm again')
  expect(wrapper.emitted('refresh')).toEqual([[]])
  expect(wrapper.emitted('regenerated')).toBeUndefined()
  expect(request).toHaveBeenCalledTimes(2)

  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(3)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(JSON.parse(request.mock.calls[3][1].body).confirmed_snapshot_id).toBe('new')
  wrapper.unmount()
})
