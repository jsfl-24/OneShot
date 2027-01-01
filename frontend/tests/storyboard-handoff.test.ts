// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useWorkspace } from '../src/app/workspace'
import ProjectView from '../src/features/projects/ProjectView.vue'
import type { Asset } from '../src/services/assets'

test('previews linked images and refreshes Animatic after relinking without changing time or screenplay captions', async () => {
  const pinia = createPinia()
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: ProjectView }] })
  await router.push('/')
  const path = '/api/projects/7/assets'
  const asset: Asset = {
    id: 9, project_id: 7, name: 'Kitchen frame', filename: 'kitchen.png',
    missing: false, media_type: 'image/png', byte_size: 20,
    links: [{ id: 11, label: '01A', target_kind: 'storyboard', target_id: 4 }],
  }
  const scriptScene = {
    id: 2, scene_number: 1, heading: 'INT. KITCHEN', analyzed: true,
    raw_text: 'Maya sets the cup down.\nMAYA\nLeave it there.',
    characters: ['Maya'], actions: ['Maya sets the cup down.'], dialogue: ['MAYA: Leave it there.'],
  }
  const responses: Record<string, unknown> = {
    '/api/projects/7': { id: 7, name: 'Fixture' },
    '/api/projects/7/constraints': { confirmed: true },
    '/api/screenplays/projects/7': [{ id: 3, filename: 'script.txt' }],
    '/api/screenplays/3/scenes': { scenes: [scriptScene] },
    '/api/scenes/2/shots': [{
      id: 4, ref: '01A', duration: 5, status: 'approved',
      action: 'Maya looks at the window.', dialogue: 'Leave it there.',
    }],
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === path) return Response.json([asset])
    if (url === `${path}/9/relink` && options?.method === 'POST') {
      expect((options.body as FormData).get('file')).toMatchObject({ name: 'new-kitchen.png' })
      asset.missing = false
      return Response.json(asset)
    }
    if (url in responses) return Response.json(responses[url])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectView, { props: { id: '7' }, global: { plugins: [router, pinia] } })
  try {
    await flushPromises()
    const workspace = useWorkspace(pinia)
    workspace.openTool('storyboard')
    await flushPromises()
    expect(wrapper.get('.storyboard-frames img').attributes('src')).toContain(`${path}/9/content`)

    workspace.openTool('animatic')
    await flushPromises()
    const animatic = wrapper.get('[aria-label="Storyboard playback"]')
    const frame = () => animatic.get('.frame-image img')
    const initialSrc = frame().attributes('src')
    expect(animatic.get('figcaption').text()).toBe('MAYA: Leave it there.')
    const playhead = animatic.get<HTMLInputElement>('input[type="range"]')
    await playhead.setValue('2')
    asset.missing = true
    await frame().trigger('error')
    expect(animatic.get('.frame-image').text()).toBe('Storyboard frame missing')

    const dialog = wrapper.get<HTMLDialogElement>('dialog.asset-dialog')
    dialog.element.showModal = () => { dialog.element.open = true }
    await wrapper.get('button[aria-haspopup="dialog"]').trigger('click')
    await flushPromises()
    const replacement = dialog.get<HTMLInputElement>('input[aria-label="Relink local file"]')
    Object.defineProperty(replacement.element, 'files', {
      value: [new File(['png'], 'new-kitchen.png', { type: 'image/png' })],
    })
    await replacement.trigger('change')
    await flushPromises()
    expect(frame().attributes('src')).toContain(`${path}/9/content`)
    expect(frame().attributes('src')).not.toBe(initialSrc)
    expect(playhead.element.value).toBe('2')
    expect(animatic.get('figcaption').text()).toBe('MAYA: Leave it there.')
    expect(request.mock.calls.filter(([url]) => url === '/api/scenes/2/shots')).toHaveLength(2)
  } finally {
    wrapper.unmount()
    localStorage.clear()
    vi.unstubAllGlobals()
  }
})
