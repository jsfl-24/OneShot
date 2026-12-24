// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ScreenplayRegenerate from '../src/features/projects/ScreenplayRegenerate.vue'

afterEach(() => vi.unstubAllGlobals())

const preview = {
  snapshot_id: 'screenplay-snapshot',
  scenes: [{ scene_id: 12, scene_number: 2, edited_count: 1, unknown_count: 2 }],
}

function mockStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(value) { controller = value },
  })
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(preview))
    .mockResolvedValueOnce(new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }))
  vi.stubGlobal('fetch', request)
  return {
    request,
    chunk: (value: string) => controller.enqueue(encoder.encode(value)),
    close: () => controller.close(),
  }
}

function mountControl() {
  const wrapper = mount(ScreenplayRegenerate, { props: { screenplayId: 7 } })
  const dialog = wrapper.get('dialog').element
  dialog.showModal = () => { dialog.open = true }
  dialog.close = () => {
    dialog.open = false
    dialog.dispatchEvent(new Event('close'))
  }
  return wrapper
}

test('reviews screenplay drafts, reports streamed progress and applies the completed plans', async () => {
  const stream = mockStream()
  const wrapper = mountControl()
  await wrapper.get('button').trigger('click')
  await flushPromises()

  expect(stream.request.mock.calls[0][0]).toBe('/api/shots/replacement-preview')
  expect(JSON.parse(stream.request.mock.calls[0][1].body)).toEqual({ screenplay_id: 7 })
  expect(wrapper.get('dialog').text()).toContain('Scene 2')
  expect(wrapper.get('dialog').text()).toContain('2 with unknown edit history')
  expect(stream.request).toHaveBeenCalledTimes(1)

  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(stream.request.mock.calls[1][0]).toBe('/api/screenplays/7/generate-shots-stream')
  expect(JSON.parse(stream.request.mock.calls[1][1].body)).toEqual({
    replace_existing: true,
    confirmed_snapshot_id: 'screenplay-snapshot',
  })
  stream.chunk('event: progress\r')
  stream.chunk('\ndata: {"percent":50,"detail":"Scene 1 finished"}\r\n\r\n')
  await flushPromises()
  expect(wrapper.get('progress').attributes('value')).toBe('50')
  expect(wrapper.get('[role="status"]').text()).toContain('Scene 1 finished')

  const result = {
    screenplay_id: 7, total_scenes: 1,
    plans: [{ scene_id: 12, scene_number: 2, shots: [], warnings: [] }],
  }
  stream.chunk(`event: complete\ndata: ${JSON.stringify(result)}\n\n`)
  stream.close()
  await flushPromises()
  expect(wrapper.emitted('regenerated')).toEqual([[result]])
  expect(wrapper.emitted('refresh')).toBeUndefined()
  expect(wrapper.emitted('busy')).toEqual([[true], [false]])
  wrapper.unmount()
})

test('refreshes saved shots after a late failure without restarting generation', async () => {
  const stream = mockStream()
  const wrapper = mountControl()
  await wrapper.get('button').trigger('click')
  await flushPromises()
  await wrapper.get('form').trigger('submit')
  await flushPromises()

  stream.chunk('event: progress\ndata: {"percent":50,"detail":"Scene 1 finished"}\n\n')
  stream.chunk('event: error\ndata: {"message":"Scene 2 failed validation."}\n\n')
  stream.close()
  await flushPromises()

  expect(wrapper.get('[role="alert"]').text()).toContain('Scene 2 failed validation.')
  expect(wrapper.get('[role="alert"]').text()).toContain('Earlier scenes may already have new drafts.')
  expect(wrapper.emitted('regenerated')).toBeUndefined()
  expect(wrapper.emitted('refresh')).toEqual([[]])
  expect(stream.request).toHaveBeenCalledTimes(2)
  wrapper.unmount()
})
