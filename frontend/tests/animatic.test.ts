// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import SceneAnimatic from '../src/features/projects/SceneAnimatic.vue'
import type { Scene } from '../src/services/screenplays'

const scene = (id: number, values: Partial<Scene> = {}): Scene => ({
  id, scene_number: id, heading: 'INT. KITCHEN — NIGHT', analyzed: true,
  characters: ['Maya'], actions: [], dialogue: [], narrative_context: null, ...values,
})

test('plays approved shots at saved durations with subtitles, missing frames and boundary cues', async () => {
  const scenes = [
    scene(1),
    scene(2, { raw_text: 'Maya sets the cup down.\nMAYA\nLeave it there.\nCUT TO:', actions: ['Maya sets the cup down.'], dialogue: ['MAYA: Leave it there.'] }),
    scene(3),
  ]
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    if (url === '/api/projects/7/assets') return Response.json([
      { id: 9, name: 'Kitchen frame', missing: false, media_type: 'image/png', links: [{ target_kind: 'storyboard', target_id: 4 }] },
      { id: 10, name: 'Shot reference', missing: false, media_type: 'image/png', links: [{ target_kind: 'shot', target_id: 2 }] },
    ])
    if (url === '/api/scenes/1/shots') return Response.json([{ id: 1, ref: '01A', duration: 5, status: 'approved' }])
    if (url === '/api/scenes/2/shots') return Response.json([
      { id: 4, ref: '02B', duration: 2, status: 'approved', action: 'maya sets the cup down', dialogue: 'Leave it there.' },
      { id: 3, ref: 'Draft', duration: 60, status: 'draft' },
      { id: 2, ref: '02A', duration: 3, status: 'approved', action: 'Maya looks at the window.' },
    ])
    if (url === '/api/scenes/3/shots') return Response.json([{ id: 5, ref: '03A', duration: 4, status: 'approved' }])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'performance'] })
  const wrapper = mount(SceneAnimatic, { props: { projectId: 7, sceneId: 2, scenes } })
  try {
    await flushPromises()
    const current = () => wrapper.get('[aria-current="step"]').text()
    const position = () => wrapper.get<HTMLInputElement>('input[type="range"]').element
    expect(wrapper.findAll('.reel-shots button').map((button) => button.text()))
      .toEqual(['01A · 5 s', '02B · 2 s', '02A · 3 s', '03A · 4 s'])
    expect(current()).toBe('02B · 2 s')
    expect(position().value).toBe('5')
    expect(position().max).toBe('14')
    expect(wrapper.get('img').attributes('src')).toBe('/api/projects/7/assets/9/content')
    expect(wrapper.get('figcaption').text()).toContain('Maya sets the cup down.')
    expect(wrapper.get('figcaption').text()).toContain('MAYA: Leave it there.')
    await wrapper.get('.reel-controls button').trigger('click')
    await vi.advanceTimersByTimeAsync(2000)
    expect(current()).toBe('02A · 3 s')
    expect(wrapper.get('.frame-image').text()).toBe('Storyboard frame missing')
    expect(wrapper.get('figcaption').text()).toBe('Maya looks at the window.')
    await vi.advanceTimersByTimeAsync(2000)
    expect(wrapper.get('figcaption .transition').text()).toBe('CUT TO:')
    await vi.advanceTimersByTimeAsync(1000)
    expect(current()).toBe('03A · 4 s')
    expect(wrapper.find('figcaption .transition').exists()).toBe(false)
    await wrapper.get('.reel-controls button').trigger('click')
    await vi.advanceTimersByTimeAsync(2000)
    expect(position().value).toBe('10')
    await wrapper.get('input[type="range"]').setValue('6')
    expect(current()).toBe('02B · 2 s')
    await wrapper.get('img').trigger('error')
    expect(wrapper.get('.frame-image').text()).toBe('Storyboard frame missing')
    expect(wrapper.get('figcaption').text()).toContain('MAYA: Leave it there.')
    await wrapper.findAll('.reel-shots button')[3].trigger('click')
    await wrapper.get('.reel-controls button').trigger('click')
    await vi.advanceTimersByTimeAsync(4000)
    expect(position().value).toBe('14')
    expect(wrapper.get('.reel-controls button').text()).toBe('Play')
    expect(request).toHaveBeenCalledTimes(4)
  } finally {
    wrapper.unmount()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  }
})
