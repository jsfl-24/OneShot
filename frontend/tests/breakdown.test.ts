// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { requestDraftLeaveKey } from '../src/app/draftAutosave'
import { useWorkspace } from '../src/app/workspace'
import ProjectScreenplays from '../src/features/projects/ProjectScreenplays.vue'
import SceneBreakdownLinks from '../src/features/projects/SceneBreakdownLinks.vue'
import type { BibleEntry, SceneElement } from '../src/services/bible'
import type { Scene } from '../src/services/screenplays'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

test('indexes scene sources on demand and opens the exact revision scene after the draft guard', async () => {
  const pinia = createPinia()
  const workspace = useWorkspace(pinia)
  workspace.openTool('breakdown')
  const scene = {
    id: 21, scene_number: 4, heading: 'INT. STATION - DAY', main_location: 'Station',
    setting: 'INT', time_of_day: 'DAY', analyzed: true, characters: ['Maya', ' MAYA '],
    raw_text: 'Maya holds a brass key.', actions: [], dialogue: [], narrative_context: null,
  }
  let revisionAvailable = false
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    expect(options?.method).toBeUndefined()
    switch (url) {
      case '/api/screenplays/projects/3':
        return Response.json([{ id: 4, filename: 'script.txt' }, { id: 5, filename: 'script.txt' }])
      case '/api/projects/3/bible/entries':
      case '/api/projects/3/scenes/21/breakdown':
      case '/api/projects/3/scenes/22/breakdown':
      case '/api/projects/3/scenes/32/breakdown':
        return Response.json([])
      case '/api/screenplays/4/scenes':
        return Response.json({ scenes: [scene, { ...scene, id: 22, scene_number: 5, analyzed: false }] })
      case '/api/screenplays/5/scenes':
        return revisionAvailable
          ? Response.json({ scenes: [
              { ...scene, id: 31, scene_number: 1, characters: [], location_unresolved: true },
              { ...scene, id: 32, raw_text: 'Maya holds a ticket.' },
            ] })
          : Response.json({ detail: 'Offline' }, { status: 503 })
      default:
        throw new Error(`Unexpected request ${url}`)
    }
  })
  vi.stubGlobal('fetch', request)
  const leave = vi.fn(async () => true)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [pinia], provide: { [requestDraftLeaveKey as symbol]: leave } },
  })
  try {
    await flushPromises()
    expect(wrapper.get('.scene-breakdown').text()).toContain('Unreviewed mentions')
    expect(wrapper.get('.scene-breakdown').text()).toContain('Interior')
    expect(wrapper.get('.scene-breakdown').text()).toContain('DAY')
    expect(request.mock.calls.some(([url]) => url === '/api/screenplays/5/scenes')).toBe(false)
    await wrapper.get('[aria-label="Next scene"]').trigger('click')
    expect(wrapper.get('.scene-breakdown').text()).toContain('Analyze this screenplay')
    await wrapper.findAll('.breakdown-views button')[1].trigger('click')
    await flushPromises()
    const source = wrapper.get<HTMLDetailsElement>('.source-mentions')
    source.element.open = true
    await source.trigger('toggle')
    await flushPromises()
    const bible = source.get('.film-bible')
    expect(bible.get('[role="alert"]').text()).toContain('script.txt (#5)')
    expect(bible.text()).toContain('Maya')

    const altArrow = new KeyboardEvent('keydown', { key: 'ArrowLeft', altKey: true, cancelable: true })
    window.dispatchEvent(altArrow)
    expect(altArrow.defaultPrevented).toBe(false)
    expect(workspace.sceneId).toBe(22)

    revisionAvailable = true
    await bible.get('button').trigger('click')
    await flushPromises()
    expect(request.mock.calls.filter(([url]) => url === '/api/screenplays/4/scenes')).toHaveLength(1)
    expect(request.mock.calls.filter(([url]) => url === '/api/screenplays/5/scenes')).toHaveLength(2)
    await bible.get('select').setValue('Characters')
    await bible.get('input').setValue('MAYA')
    const entry = bible.get('details')
    expect(entry.get('summary').text()).toContain('2 scenes')
    expect(entry.text()).toContain('character identity needs review')
    const revisionLink = entry.findAll('button')[1]
    leave.mockResolvedValueOnce(false)
    await revisionLink.trigger('click')
    expect(workspace.screenplayId).toBe(4)
    expect(workspace.sceneId).toBe(22)
    await revisionLink.trigger('click')
    await flushPromises()
    expect(workspace.screenplayId).toBe(5)
    expect(workspace.sceneId).toBe(32)
    expect(wrapper.get('.scene-breakdown').text()).toContain('Maya holds a ticket.')
  } finally {
    wrapper.unmount()
  }
})

test('offers Screenplay from the empty Film Bible', async () => {
  const pinia = createPinia()
  const workspace = useWorkspace(pinia)
  workspace.openTool('breakdown')
  const request = vi.fn(async () => Response.json([]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false }, global: { plugins: [pinia] },
  })
  try {
    await flushPromises()
    await wrapper.findAll('.breakdown-views button')[1].trigger('click')
    expect(wrapper.get('.breakdown').text()).toContain('Add entries now')
    expect(wrapper.get('.film-bible header button').text()).toBe('Add entry')
    await wrapper.findAll('.breakdown button').find((button) => button.text() === 'Open Screenplay')!.trigger('click')
    expect(workspace.tool).toBe('screenplay')
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
  }
})

test('edits the project catalogue and confirms a scene use against reviewed versions', async () => {
  const pinia = createPinia()
  const workspace = useWorkspace(pinia)
  workspace.openTool('breakdown')
  let entry: BibleEntry | undefined
  let use: SceneElement | undefined
  const scene: Scene = {
    id: 21, scene_number: 4, heading: 'INT. STATION - DAY', raw_text: 'Maya holds a brass key.', location: 'Station',
    analyzed: true, characters: ['Maya'], actions: [], dialogue: [], narrative_context: null,
  }
  const base = '/api/projects/3'
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    const method = options?.method ?? 'GET'
    const data = options?.body ? JSON.parse(String(options.body)) : {}
    if (url === '/api/screenplays/projects/3') return Response.json([{ id: 4, filename: 'script.txt' }])
    if (url === '/api/screenplays/4/scenes') return Response.json({ scenes: [scene] })
    if (url === base + '/bible/entries' && method === 'GET') return Response.json(entry ? [entry] : [])
    if (url === base + '/bible/entries' && method === 'POST') {
      expect(data.first_link).toMatchObject({ scene_id: 21, notes: 'Left hand', quantity: 1 })
      expect(data.retry_key).toBeTruthy()
      entry = { id: 3, version: 1, status: 'draft', category: data.category, name: data.name, aliases: [], description: null }
      use = {
        id: 9, entry_id: 3, scene_id: 21, scene_number: 4, screenplay_id: 4, scene_heading: scene.heading,
        version: 1, status: 'draft', quantity: 1, notes: 'Left hand', source_kind: 'manual',
        evidence: null, evidence_valid: true, approved_entry_version: null, current_source_snapshot: null,
        needs_review: false,
      }
      return Response.json({ ...entry, usage: [use] })
    }
    if (url === base + '/bible/entries/3' && method === 'GET') return Response.json({ ...entry, usage: [use] })
    if (url === base + '/bible/entries/3/approve' && method === 'POST') {
      expect(data).toEqual({ expected_version: 1 })
      entry = { ...entry!, status: 'approved' }
      return Response.json({ ...entry, usage: [use] })
    }
    if (url === base + '/scenes/21/breakdown') return Response.json(use ? [use] : [])
    if (url === base + '/scenes/21/breakdown/9/confirm') {
      expect(data).toEqual({ expected_version: 1, expected_entry_version: 1, expected_source_snapshot: null })
      use = { ...use!, status: 'approved', approved_entry_version: 1 }
      return Response.json(use)
    }
    throw new Error(`Unexpected request ${url} ${method}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectScreenplays, {
    props: { projectId: 3, constraintsReady: false },
    global: { plugins: [pinia] },
  })
  const click = async (label: string) => {
    await vi.waitFor(() => expect(wrapper.findAll('button').map((button) => button.text())).toContain(label))
    await wrapper.findAll('button').find((button) => button.text() === label)!.trigger('click')
    await flushPromises()
  }
  try {
    await flushPromises()
    await click('Add entry to scene')
    const inputs = wrapper.get('.bible-editor').findAll('input')
    await inputs[0].setValue('Brass key')
    await wrapper.get('.bible-editor select').setValue('prop')
    await inputs[1].setValue('1')
    await wrapper.findAll('.bible-editor textarea')[2].setValue('Left hand')
    await wrapper.get('.bible-editor').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.scene-links').text()).toContain('Left hand')
    expect(wrapper.get('.scene-links').text()).not.toContain('Confirm scene use')
    await click('Review entry in Film Bible')
    expect(wrapper.get('.entry-detail').text()).toContain('Scene 4')
    await click('Approve entry')
    await click('Scene 4 · INT. STATION - DAY')
    await click('Confirm scene use')
    expect(wrapper.get('.scene-links').text()).toContain('Confirmed')
  } finally {
    wrapper.unmount()
  }
})

test('keeps a conflicting local edit and lets the user reapply against the reviewed latest link', async () => {
  const scene: Scene = {
    id: 21, scene_number: 4, heading: 'INT. STATION - DAY', analyzed: false, characters: [],
    actions: [], dialogue: [], narrative_context: null,
  }
  let link: SceneElement = {
    id: 9, entry_id: 3, scene_id: 21, scene_number: 4, screenplay_id: 4, scene_heading: scene.heading,
    version: 1, status: 'draft', quantity: 1, notes: 'Left hand', source_kind: 'manual',
    evidence: null, evidence_valid: true, approved_entry_version: null, current_source_snapshot: null,
    needs_review: false,
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith('/bible/entries')) {
      return Response.json([{ id: 3, name: 'Brass key', category: 'prop', status: 'draft', version: 1, aliases: [], description: null }])
    }
    if (url.endsWith('/breakdown')) return Response.json([link])
    if (url.endsWith('/breakdown/9') && options?.method === 'PATCH') {
      const data = JSON.parse(String(options.body))
      if (data.expected_version === 1) {
        link = { ...link, version: 2, notes: 'On the table' }
        return Response.json({ detail: 'This record changed.' }, { status: 409 })
      }
      expect(data.expected_version).toBe(2)
      link = { ...link, notes: data.notes, version: 3 }
      return Response.json(link)
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const create = () => mount(SceneBreakdownLinks, { props: { projectId: 3, scene } })
  const edit = async (wrapper: ReturnType<typeof create>) => {
    await flushPromises()
    await wrapper.findAll('button').find((button) => button.text() === 'Edit scene use')!.trigger('click')
  }
  const first = create()
  await edit(first)
  await first.get('.bible-editor textarea').setValue('In pocket')
  await first.findAll('button').find((button) => button.text() === 'Save draft')!.trigger('click')
  first.unmount()
  const reopened = create()
  try {
    await edit(reopened)
    expect(reopened.get<HTMLTextAreaElement>('.bible-editor textarea').element.value).toBe('In pocket')
    await reopened.get('.bible-editor').trigger('submit')
    await flushPromises()
    expect(reopened.get('.conflict').text()).toContain('On the table')
    expect(reopened.get<HTMLTextAreaElement>('.bible-editor textarea').element.value).toBe('In pocket')
    await reopened.get('.conflict button').trigger('click')
    await reopened.get('.bible-editor').trigger('submit')
    await flushPromises()
    expect(reopened.get('.scene-links').text()).toContain('In pocket')
    expect(link.version).toBe(3)
  } finally {
    reopened.unmount()
  }
  const nextDraft = create()
  await edit(nextDraft)
  await nextDraft.get('.bible-editor textarea').setValue('In satchel')
  await nextDraft.findAll('button').find((button) => button.text() === 'Save draft')!.trigger('click')
  nextDraft.unmount()
  link = { ...link, version: 4, notes: 'On the shelf' }
  const stale = create()
  try {
    await edit(stale)
    await stale.findAll('button').find((button) => button.text() === 'Review draft')!.trigger('click')
    expect(stale.get('.conflict').text()).toContain('On the shelf')
    await stale.get('.conflict button').trigger('click')
    expect(stale.get<HTMLTextAreaElement>('.bible-editor textarea').element.value).toBe('In satchel')
    expect(stale.get('.bible-editor button[type="submit"]').attributes('disabled')).toBeUndefined()
  } finally {
    stale.unmount()
  }
})
