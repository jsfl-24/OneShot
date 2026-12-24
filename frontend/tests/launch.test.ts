// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import { RouterView } from 'vue-router'
import { router } from '../src/app/router'

afterEach(() => vi.unstubAllGlobals())

test('the initial route lists projects from the backend', async () => {
  const fetchProjects = vi.fn().mockResolvedValue(new Response(
    JSON.stringify([{ id: 12, name: 'Night Shoot', description: null }]),
  ))
  vi.stubGlobal('fetch', fetchProjects)
  const wrapper = mount(RouterView, { global: { plugins: [router] } })
  await router.isReady()
  await flushPromises()
  expect(fetchProjects).toHaveBeenCalledWith('/api/projects/catalog', undefined)
  expect(wrapper.get('main h1').text()).toBe('Projects')
  expect(wrapper.get('a').attributes('href')).toBe('#/projects/12')
  wrapper.unmount()
})
