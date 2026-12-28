// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import SceneBreakdownLinks from '../src/features/projects/SceneBreakdownLinks.vue'
import type { BibleEntry, SceneElement, SceneSuggestions } from '../src/services/bible'
import type { Scene } from '../src/services/screenplays'

const scene: Scene = {
  id: 21, scene_number: 4, heading: 'INT. STATION - DAY',
  raw_text: 'Maya pockets one brass key.', analyzed: true, characters: ['Maya'],
  actions: [], dialogue: [], narrative_context: null,
}
const entriesPath = '/api/projects/3/bible/entries'
const linksPath = '/api/projects/3/scenes/21/breakdown'
const suggestionsPath = linksPath + '/suggestions'
const result: SceneSuggestions = {
  source_snapshot: 'a'.repeat(64),
  candidates: [
    {
      category: 'prop', name: 'Brass key', quantity: 1,
      evidence: 'one brass key', inferred: false, source_kind: 'screenplay',
    },
    {
      category: 'lighting', name: 'Practical light', quantity: null,
      evidence: null, inferred: true, source_kind: 'analysis',
    },
  ],
}

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

const create = () => mount(SceneBreakdownLinks, { props: { projectId: 3, scene } })

async function click(wrapper: ReturnType<typeof create>, label: string) {
  const button = wrapper.findAll('button').find((item) => item.text() === label)
  expect(button, label).toBeDefined()
  await button!.trigger('click')
  await flushPromises()
}

test('reviews scene-local suggestions before saving a populated draft with its source snapshot', async () => {
  let entry: BibleEntry | undefined
  let use: SceneElement | undefined
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === suggestionsPath) {
      expect(options).toMatchObject({ method: 'POST' })
      return Response.json(result)
    }
    if (url === entriesPath && options?.method === 'POST') {
      const payload = JSON.parse(String(options.body))
      expect(payload).toMatchObject({
        category: 'prop', name: 'Brass key',
        first_link: {
          scene_id: 21, quantity: 1, notes: 'Keep the key in the same pocket',
          evidence: 'one brass key', source_kind: 'screenplay', expected_source_snapshot: result.source_snapshot,
        },
      })
      expect(payload).not.toHaveProperty('status')
      expect(payload.first_link).not.toHaveProperty('status')
      entry = { id: 3, version: 1, status: 'draft', name: payload.name, category: 'prop', aliases: [], description: null }
      use = {
        id: 9, entry_id: 3, scene_id: 21, scene_number: 4, screenplay_id: 4, scene_heading: scene.heading,
        version: 1, status: 'draft', quantity: 1, notes: payload.first_link.notes,
        evidence: 'one brass key', source_kind: 'screenplay', evidence_valid: true,
        approved_entry_version: null, current_source_snapshot: result.source_snapshot, needs_review: false,
      }
      return Response.json({ ...entry, usage: [use] })
    }
    if (url === entriesPath) return Response.json(entry ? [entry] : [])
    if (url === linksPath) return Response.json(use ? [use] : [])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = create()
  try {
    await flushPromises()
    expect(request.mock.calls.some(([path]) => path === suggestionsPath)).toBe(false)
    await click(wrapper, 'Suggest elements')
    const review = wrapper.get('.suggestion-review')
    expect(review.get('blockquote').text()).toBe('one brass key')
    expect(review.text()).toContain('Inferred')
    await click(wrapper, 'Create draft entry')
    expect(wrapper.get<HTMLInputElement>('.bible-editor input[required]').element.value).toBe('Brass key')
    expect(wrapper.findAll<HTMLTextAreaElement>('.bible-editor textarea')[3].element.value).toBe('one brass key')
    expect(request.mock.calls.filter(([, options]) => options?.method === 'POST')).toHaveLength(1)
    await wrapper.findAll('.bible-editor textarea')[2].setValue('Keep the key in the same pocket')
    await wrapper.get('.bible-editor').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.scene-links .link-list').text()).toContain('Draft')
    expect(wrapper.get('.suggestion-review').text()).not.toContain('Brass key')
  } finally {
    wrapper.unmount()
  }
})

test('requires an explicit existing entry selection and closes off stale saves', async () => {
  const existing: BibleEntry = {
    id: 3, version: 1, status: 'approved', name: 'Station key', category: 'prop', aliases: ['brass key'], description: null,
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === suggestionsPath) return Response.json(result)
    if (url === entriesPath) return Response.json([existing])
    if (url === linksPath && options?.method === 'POST') {
      expect(JSON.parse(String(options.body))).toMatchObject({
        entry_id: 3, expected_source_snapshot: result.source_snapshot, evidence: 'one brass key',
      })
      return Response.json({
        detail: { code: 'stale_breakdown_suggestion', message: 'The scene changed. Rerun suggestions before saving.' },
      }, { status: 409 })
    }
    if (url === linksPath) return Response.json([])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = create()
  try {
    await flushPromises()
    await click(wrapper, 'Suggest elements')
    expect(wrapper.get('.suggestion-review').text()).toContain('Possible matches · Station key')
    await click(wrapper, 'Link to existing entry')
    const picker = wrapper.get<HTMLSelectElement>('.bible-editor select')
    expect(picker.element.value).toBe('')
    await picker.setValue('3')
    await wrapper.get('.bible-editor textarea').setValue('Pocket')
    await wrapper.get('.bible-editor').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.bible-editor [role="alert"]').text()).toContain('Rerun suggestions')
    expect(wrapper.get<HTMLTextAreaElement>('.bible-editor textarea').element.value).toBe('Pocket')
    expect(wrapper.get('.bible-editor button[type="submit"]').attributes('disabled')).toBeDefined()
    await click(wrapper, 'Cancel')
    expect(wrapper.find('.suggestion-review').exists()).toBe(false)
    expect(wrapper.get('[role="alert"]').text()).toContain('Rerun suggestions')
    await click(wrapper, 'Rerun suggestions')
    expect(wrapper.get('.suggestion-review').text()).toContain('Brass key')
  } finally {
    wrapper.unmount()
  }
})

test('cancels a delayed request without preventing manual scene editing', async () => {
  let finish: (response: Response) => void = () => {}
  let signal: AbortSignal | null | undefined
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === suggestionsPath) {
      signal = options?.signal
      return new Promise<Response>((resolve) => { finish = resolve })
    }
    if (url === entriesPath || url === linksPath) return Response.json([])
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = create()
  try {
    await flushPromises()
    await click(wrapper, 'Suggest elements')
    await click(wrapper, 'Add entry to scene')
    expect(wrapper.find('.bible-editor').exists()).toBe(true)
    await click(wrapper, 'Cancel suggestions')
    expect(signal?.aborted).toBe(true)
    finish(Response.json(result))
    await flushPromises()
    await click(wrapper, 'Cancel')
    expect(wrapper.find('.suggestion-review').exists()).toBe(false)
    await click(wrapper, 'Suggest elements')
  } finally {
    wrapper.unmount()
  }
  expect(signal?.aborted).toBe(true)
})
