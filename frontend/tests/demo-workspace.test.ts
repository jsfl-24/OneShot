// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import DemoWorkspace from '../src/features/demo/DemoWorkspace.vue'

test('browses sample scenes and exits without calling services', async () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount(DemoWorkspace)
  try {
    expect(wrapper.text()).toContain('Offline demo')
    expect(wrapper.text()).toContain('Mara threads')
    await wrapper.get('select').setValue('1')
    expect(wrapper.text()).toContain('Mara locks')
    expect(wrapper.text()).toContain('The cinema entrance at dawn')
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('exit')).toHaveLength(1)
    expect(fetch).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})
