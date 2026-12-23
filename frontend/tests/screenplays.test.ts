// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ProjectScreenplays from '../src/features/projects/ProjectScreenplays.vue'

afterEach(() => vi.unstubAllGlobals())

test('uploads a screenplay and displays its detected scenes', async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({ id: 8, filename: 'script.txt' }))
    .mockResolvedValueOnce(Response.json({
      scenes: [{ id: 19, scene_number: 1, heading: 'INT. STUDIO - DAY' }],
    }))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, { props: { projectId: 3 } })
  await flushPromises()

  const input = wrapper.get<HTMLInputElement>('input[type=file]')
  const file = new File(['INT. STUDIO - DAY'], 'script.txt')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await wrapper.get('form').trigger('submit')
  await flushPromises()

  expect(request.mock.calls[0][0]).toBe('/api/screenplays/projects/3')
  expect(request.mock.calls[1][0]).toBe('/api/screenplays/projects/3/upload')
  expect(request.mock.calls[1][1].method).toBe('POST')
  expect(request.mock.calls[1][1].body.get('file').name).toBe('script.txt')
  expect(request.mock.calls[2][0]).toBe('/api/screenplays/8/scenes')
  expect(wrapper.get('li').text()).toBe('INT. STUDIO - DAY')
  wrapper.unmount()
})
