// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ProjectConstraints from '../src/features/projects/ProjectConstraints.vue'

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
})

test('recovers a local draft, then confirms explicit unrestricted lists and angle choices', async () => {
  const empty = {
    available_lenses: null,
    camera_movement_allowed: null,
    high_angle_possible: null,
    low_angle_possible: null,
    location_constraints: null,
    equipment_constraints: 'Tripod only',
    director_preferences: null,
    additional_notes: null,
    confirmed: false,
  }
  const draft = { ...empty, available_lenses: [] }
  const confirmed = {
    ...draft, camera_movement_allowed: [], high_angle_possible: false, low_angle_possible: true, confirmed: true,
  }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(empty))
    .mockResolvedValueOnce(Response.json(empty))
    .mockResolvedValueOnce(Response.json(confirmed))
  vi.stubGlobal('fetch', request)
  let wrapper = mount(ProjectConstraints, { props: { projectId: 8 } })
  await flushPromises()

  expect(wrapper.get<HTMLButtonElement>('button[type=submit]').element.disabled).toBe(true)
  expect(wrapper.get('[role=status]').text()).toBe('4 of 4 choices left')
  await wrapper.get('#lens-mode').setValue('any')
  expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([true, false])
  await wrapper.get('form button[type=button]').trigger('click')
  expect(request).toHaveBeenCalledTimes(1)
  expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([false, false])
  wrapper.unmount()
  wrapper = mount(ProjectConstraints, { props: { projectId: 8 } })
  await flushPromises()
  expect(wrapper.get<HTMLSelectElement>('#lens-mode').element.value).toBe('any')

  const confirm = wrapper.get<HTMLButtonElement>('button[type=submit]')
  await wrapper.get('#movement-mode').setValue('any')
  await wrapper.get('#high-angle').setValue('false')
  await wrapper.get('#low-angle').setValue('true')
  expect(confirm.element.disabled).toBe(false)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(request.mock.calls[2][0]).toBe('/api/projects/8/constraints')
  expect(request.mock.calls[2][1].method).toBe('PUT')
  expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({
    available_lenses: [], camera_movement_allowed: [], high_angle_possible: false, low_angle_possible: true, confirm: true,
  })
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([true])
  expect(wrapper.get<HTMLTextAreaElement>('#equipment_constraints').element.value).toBe('Tripod only')

  await wrapper.get('#lens-mode').setValue('limited')
  expect(wrapper.get('[role=alert]').text()).toBe('Enter at least one lens.')
  expect(wrapper.get('[role=status]').text()).toBe('1 of 4 choices left')
  expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([true, false])
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([false])
  expect(confirm.element.disabled).toBe(true)
  await wrapper.get('#lens-mode').setValue('any')
  await wrapper.get('#low-angle').setValue('false')
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([false])
  wrapper.unmount()
})

test('keeps separate scene drafts and saves only explicit overrides', async () => {
  const defaults = {
    available_lenses: [], camera_movement_allowed: ['Static'], high_angle_possible: true,
    low_angle_possible: true, location_constraints: 'Studio only', equipment_constraints: null,
    director_preferences: null, additional_notes: null, confirmed: true,
  }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(defaults))
    .mockResolvedValueOnce(Response.json({ ...defaults, overrides: {} }))
    .mockResolvedValueOnce(Response.json({ ...defaults, overrides: {} }))
    .mockResolvedValueOnce(Response.json({
      ...defaults, high_angle_possible: false,
      overrides: { available_lenses: [], high_angle_possible: false },
    }))
    .mockResolvedValueOnce(Response.json({
      ...defaults, overrides: { available_lenses: [] },
    }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectConstraints, { props: { projectId: 8, sceneId: 21, sceneNumber: 7 } })
  try {
    await flushPromises()
    await wrapper.get('.constraint-scope button:last-child').trigger('click')
    await flushPromises()
    expect(wrapper.get('#scene-movement-mode').text()).toContain('Inherit · Static')
    expect(wrapper.get('#scene-override-heading').text()).toBe('Scene 7 overrides')
    await wrapper.get('#scene-lens-mode').setValue('limited')
    expect(wrapper.get('section [role=alert]').text()).toContain('at least one lens')
    expect(wrapper.get<HTMLButtonElement>('section button[type=submit]').element.disabled).toBe(true)
    await wrapper.get('#scene-lens-mode').setValue('any')
    await wrapper.get('#scene-high_angle_possible').setValue('false')
    expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([true, false])

    await wrapper.setProps({ sceneId: 22 })
    await flushPromises()
    expect(wrapper.get<HTMLSelectElement>('#scene-lens-mode').element.value).toBe('inherit')
    await wrapper.setProps({ sceneId: 21 })
    await flushPromises()
    expect(wrapper.get<HTMLSelectElement>('#scene-lens-mode').element.value).toBe('any')
    expect(wrapper.get<HTMLSelectElement>('#scene-high_angle_possible').element.value).toBe('false')
    await wrapper.get('section form').trigger('submit')
    await flushPromises()

    const url = '/api/projects/8/scenes/21/constraints'
    expect(request.mock.calls[3][0]).toBe(url)
    expect(JSON.parse(request.mock.calls[3][1].body)).toEqual({
      available_lenses: [], high_angle_possible: false,
    })
    const highAngles = wrapper.get<HTMLSelectElement>('#scene-high_angle_possible')
    await highAngles.setValue(highAngles.element.options[0].value)
    await wrapper.get('section form').trigger('submit')
    await flushPromises()
    expect(request.mock.calls[4][0]).toBe(url)
    expect(JSON.parse(request.mock.calls[4][1].body)).toEqual({ high_angle_possible: null })
    expect(wrapper.emitted('saved')).toHaveLength(2)
    expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([false, false])
  } finally {
    wrapper.unmount()
  }
})
