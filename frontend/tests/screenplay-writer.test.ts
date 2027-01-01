// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import ScreenplayWriter from '../src/features/projects/ScreenplayWriter.vue'

test('formats keyboard elements, recovers the draft and saves mixed-script text as a new revision', async () => {
  const props = {
    projectId: 13, screenplayId: 6, filename: 'Kitchen.txt',
    source: 'INT. KITCHEN - NIGHT\n                        Maya\n\nMaya waits.',
    characters: ['മായ'],
  }
  const request = vi.fn(async (_url: string, _options: RequestInit) => new Response(JSON.stringify({ id: 7, filename: 'Kitchen revision.txt' })))
  vi.stubGlobal('fetch', request)
  let wrapper = mount(ScreenplayWriter, { props })
  const button = (name: string) => wrapper.findAll('button').find((item) => item.text() === name)!
  try {
    const action = wrapper.findAll<HTMLTextAreaElement>('textarea[data-kind="action"]').at(-1)!
    action.element.setSelectionRange(action.element.value.length, action.element.value.length)
    await action.trigger('keydown', { key: 'Enter' })
    const cue = wrapper.findAll('textarea').at(-1)!
    await cue.trigger('keydown', { key: 'Tab' })
    expect(cue.attributes('data-kind')).toBe('character')
    await cue.trigger('focus')
    await cue.setValue('ma')
    expect(wrapper.get('[role="option"]').text()).toBe('Maya')
    await cue.trigger('keydown', { key: 'ArrowDown' })
    await cue.trigger('keydown', { key: 'Enter' })
    expect(cue.element.value).toBe('Maya')
    expect(wrapper.find('textarea[data-kind="dialogue"]').exists()).toBe(false)
    await cue.setValue('മാ')
    expect(wrapper.get('[role="option"]').text()).toBe('മായ')
    await wrapper.get('[role="option"]').trigger('click')
    expect(cue.element.value).toBe('മായ')
    await cue.trigger('keydown', { key: 'Enter' })
    const dialogue = wrapper.get('textarea[data-kind="dialogue"]')
    await dialogue.setValue('ഞാൻ ഇവിടെ. Stay here.')
    await button('Save draft').trigger('click')
    wrapper.unmount()
    wrapper = mount(ScreenplayWriter, { props })
    await flushPromises()
    expect(wrapper.get<HTMLTextAreaElement>('textarea[data-kind="dialogue"]').element.value).toBe('ഞാൻ ഇവിടെ. Stay here.')
    expect(wrapper.get('.writer-scenes').text()).toContain('INT. KITCHEN - NIGHT')
    await button('Save as new revision').trigger('click')
    await flushPromises()
    expect(request.mock.calls[0][0]).toBe('/api/screenplays/projects/13/upload')
    const file = (request.mock.calls[0][1].body as FormData).get('file') as File
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = reject
      reader.readAsText(file)
    })
    expect(content).toContain('Maya waits.\n\n                        മായ\n            ഞാൻ ഇവിടെ. Stay here.')
    expect(wrapper.emitted('saved')).toEqual([[{ id: 7, filename: 'Kitchen revision.txt' }]])
  } finally {
    wrapper.unmount()
    localStorage.clear()
    vi.unstubAllGlobals()
  }
})
