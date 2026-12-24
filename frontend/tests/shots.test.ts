// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneShots from '../src/features/projects/SceneShots.vue'

afterEach(() => vi.unstubAllGlobals())

const shot = {
  id: 1,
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
    expect(wrapper.findAll('h4').map((heading) => heading.text())).toEqual([
      'Later draft draft', 'Approved middle approved', `${shot.ref} draft`,
    ])
    await wrapper.get('button[aria-label="Approve Later draft"]').trigger('click')
    await flushPromises()
    expect(request.mock.calls[2][0]).toBe('/api/shots/3/approve')
    expect(wrapper.get('h4').text()).toBe('Later draft approved')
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
  const defaultShowModal = HTMLDialogElement.prototype.showModal
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  try {
    await flushPromises()
    await wrapper.get(`button[aria-label="Edit ${shot.ref}"]`).trigger('click')
    const editor = wrapper.get('dialog[aria-labelledby=shot-editor-title]')
    await editor.get('input').setValue('50 mm')
    await editor.get('form').trigger('submit')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/shots/1')
    expect(request.mock.calls[1][1].method).toBe('PATCH')
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ lens: '50 mm' })
    expect(wrapper.text()).toContain('Saved as draft.')
    expect(wrapper.get('h4').text()).toBe(`${shot.ref} draft`)
  } finally {
    HTMLDialogElement.prototype.showModal = defaultShowModal
    wrapper.unmount()
  }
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
