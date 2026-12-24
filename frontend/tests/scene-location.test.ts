// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneLocationForm from '../src/features/projects/SceneLocationForm.vue'
import type { Scene } from '../src/services/screenplays'

afterEach(() => vi.unstubAllGlobals())

test('resolves an ambiguous location and can reset to the original heading', async () => {
  const scene: Scene = {
    id: 21, scene_number: 3, heading: 'INT./EXT. CAR - NIGHT', analyzed: true,
    main_location: 'CAR', setting: null, location_unresolved: true, requires_establishing: false,
    characters: [], actions: [], dialogue: [], narrative_context: null,
  }
  const resolved: Scene = { ...scene, main_location: 'GARAGE', setting: 'EXT', location_unresolved: false }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(resolved))
    .mockResolvedValueOnce(Response.json(scene))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(SceneLocationForm, { props: { scene } })
  try {
    expect(wrapper.get<HTMLDetailsElement>('details').element.open).toBe(true)
    await wrapper.get('input').setValue('Garage')
    await wrapper.get('select').setValue('EXT')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(request.mock.calls[0][0]).toBe('/api/scenes/21/location')
    expect(JSON.parse(request.mock.calls[0][1].body)).toEqual({ main_location: 'Garage', setting: 'EXT' })
    expect(wrapper.emitted('saved')?.[0]).toEqual([resolved])

    await wrapper.get('button[type=button]').trigger('click')
    await flushPromises()
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ main_location: null, setting: null })
    expect(wrapper.emitted('saved')?.[1]).toEqual([scene])
  } finally {
    wrapper.unmount()
  }
})
