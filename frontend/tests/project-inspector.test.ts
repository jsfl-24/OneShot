// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectView from '../src/features/projects/ProjectView.vue'

afterEach(() => vi.unstubAllGlobals())

test('opens unconfirmed constraints and keeps edits when the inspector closes', async () => {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: ProjectView }] })
  await router.push('/')
  const request = vi.fn(async (url: string) => {
    if (url === '/api/projects/8') return Response.json({ id: 8, name: 'Fixture project' })
    if (url === '/api/screenplays/projects/8') return Response.json([])
    if (url === '/api/projects/8/constraints') return Response.json({
      confirmed: false, available_lenses: null, camera_movement_allowed: null,
      high_angle_possible: null, low_angle_possible: null, location_constraints: null,
      equipment_constraints: null, director_preferences: null, additional_notes: null,
    })
    throw new Error(`Unexpected URL ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectView, { attachTo: document.body, props: { id: '8' }, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    const toolbar = wrapper.get('button[aria-controls=production-constraints]')
    const inspector = wrapper.get('#production-constraints')
    expect(inspector.isVisible()).toBe(true)
    expect(toolbar.attributes('aria-expanded')).toBe('true')
    await wrapper.get('#lens-mode').setValue('limited')
    await wrapper.get('#lens-list').setValue('50 mm')

    await inspector.get('.inspector-actions button:last-child').trigger('click')
    await flushPromises()
    expect(inspector.isVisible()).toBe(false)
    expect(document.activeElement).toBe(toolbar.element)

    await toolbar.trigger('click')
    await flushPromises()
    expect(inspector.isVisible()).toBe(true)
    expect(document.activeElement).toBe(inspector.get('h2').element)
    expect(wrapper.get<HTMLTextAreaElement>('#lens-list').element.value).toBe('50 mm')
    expect(request.mock.calls.filter(([url]) => url === '/api/projects/8/constraints')).toHaveLength(1)

    const pin = inspector.get('.inspector-actions button[aria-pressed]')
    await pin.trigger('click')
    expect(pin.attributes('aria-pressed')).toBe('true')
    await pin.trigger('keydown', { key: 'Escape' })
    await flushPromises()
    expect(pin.attributes('aria-pressed')).toBe('false')
    expect(toolbar.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(toolbar.element)
  } finally {
    wrapper.unmount()
  }
})
