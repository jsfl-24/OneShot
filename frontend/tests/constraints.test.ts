// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ProjectConstraints from '../src/features/projects/ProjectConstraints.vue'

afterEach(() => vi.unstubAllGlobals())

test('saves a partial draft, then confirms explicit unrestricted lists and angle choices', async () => {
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
    .mockResolvedValueOnce(Response.json(draft))
    .mockResolvedValueOnce(Response.json(confirmed))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectConstraints, { props: { projectId: 8 } })
  await flushPromises()

  const confirm = wrapper.get<HTMLButtonElement>('button[type=submit]')
  expect(confirm.element.disabled).toBe(true)
  await wrapper.get('#lens-mode').setValue('any')
  await wrapper.get('form button[type=button]').trigger('click')
  await flushPromises()
  expect(request.mock.calls[1][0]).toBe('/api/projects/8/constraints')
  expect(request.mock.calls[1][1].method).toBe('PUT')
  expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ available_lenses: [], confirm: false })

  await wrapper.get('#movement-mode').setValue('any')
  await wrapper.get('#high-angle').setValue('false')
  await wrapper.get('#low-angle').setValue('true')
  expect(confirm.element.disabled).toBe(false)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({
    camera_movement_allowed: [], high_angle_possible: false, low_angle_possible: true, confirm: true,
  })
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([true])
  expect(wrapper.get<HTMLTextAreaElement>('#equipment_constraints').element.value).toBe('Tripod only')

  await wrapper.get('#lens-mode').setValue('limited')
  expect(wrapper.emitted('edit-state')?.at(-1)).toEqual([true, false])
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([false])
  expect(confirm.element.disabled).toBe(true)
  await wrapper.get('#lens-mode').setValue('any')
  await wrapper.get('#low-angle').setValue('false')
  expect(wrapper.emitted('readiness')?.at(-1)).toEqual([false])
  wrapper.unmount()
})
