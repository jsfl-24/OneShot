// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ProjectSettingsDialog from '../src/features/projects/ProjectSettingsDialog.vue'

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
})

test('saves project details explicitly and opens defaults separately', async () => {
  const project = { id: 12, name: 'Original', description: 'An old description.' }
  const updated = { ...project, name: 'Revised', description: null }
  const request = vi.fn().mockResolvedValue(Response.json(updated))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectSettingsDialog, { props: { project } })
  try {
    const dialog = wrapper.get<HTMLDialogElement>('dialog').element
    dialog.showModal = () => { dialog.open = true }
    dialog.close = () => {
      dialog.open = false
      dialog.dispatchEvent(new Event('close'))
    }
    const trigger = document.createElement('button')
    wrapper.vm.open(trigger)
    await wrapper.get('input').setValue('  Revised ')
    await wrapper.get('textarea').setValue('')
    expect(request).not.toHaveBeenCalled()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/api/projects/12', expect.objectContaining({
      method: 'PATCH',
      body: JSON.stringify({ name: 'Revised', description: null }),
    }))
    expect(wrapper.emitted('updated')).toEqual([[updated]])
    expect(dialog.open).toBe(false)

    await wrapper.setProps({ project: updated })
    wrapper.vm.open(trigger)
    await wrapper.findAll('button').find((button) => button.text() === 'Project defaults')!.trigger('click')
    expect(wrapper.emitted('defaults')).toEqual([[]])
    expect(request).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})
