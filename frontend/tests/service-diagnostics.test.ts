// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ServiceDiagnostics from '../src/features/diagnostics/ServiceDiagnostics.vue'

afterEach(() => vi.unstubAllGlobals())

test('checks on launch, distinguishes unavailable services, and retries', async () => {
  const fetchService = vi.fn()
    .mockRejectedValueOnce(new TypeError('Offline'))
    .mockResolvedValueOnce(Response.json({ status: 'ok' }))
    .mockResolvedValueOnce(Response.json({
      services: [
        { id: 'llm', status: 'unavailable', detail: 'Model files are missing. Check MODEL_PATH or ONESHOT_MODELS_DIR.' },
        { id: 'embedding', status: 'unavailable', detail: 'The model service configuration is invalid. Check its .env and startup log.' },
        { id: 'knowledge', status: 'ready', detail: 'Collection is available.' },
      ],
    }))
  vi.stubGlobal('fetch', fetchService)
  const wrapper = mount(ServiceDiagnostics)
  try {
    await flushPromises()
    expect(fetchService.mock.calls.map(([url]) => url)).toEqual(['/api/health'])
    expect(wrapper.get('dialog').text()).toContain('Waiting for the local API.')
    await wrapper.get('dialog').findAll('button')[2].trigger('click')
    await flushPromises()
    expect(fetchService.mock.calls.map(([url]) => url)).toEqual(['/api/health', '/api/health', '/api/diagnostics'])
    expect(wrapper.get('dialog').text()).toContain('OneShot API · Ready')
    expect(wrapper.get('dialog').text()).toContain('LiteRT LLM · Unavailable')
    expect(wrapper.get('dialog').text()).toContain('Model files are missing. Check MODEL_PATH or ONESHOT_MODELS_DIR.')
    expect(wrapper.get('dialog').text()).toContain('EmbeddingGemma · Unavailable')
    expect(wrapper.get('dialog').text()).toContain('The model service configuration is invalid.')
  } finally {
    wrapper.unmount()
  }
})
