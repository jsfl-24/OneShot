// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../src/app/App.vue'
import { useWorkspace } from '../src/app/workspace'
import ProjectLibrary from '../src/features/projects/ProjectLibrary.vue'
import ProjectView from '../src/features/projects/ProjectView.vue'

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('shares scenes across tools and resumes a project from the library', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: ProjectLibrary },
      { path: '/projects/:id', component: ProjectView, props: true },
    ],
  })
  await router.push('/projects/8')
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  localStorage.setItem('oneshot:autosave', 'off')
  const projects = [{ id: 8, name: 'Project A', created_at: '2026-12-23T12:00:00Z' }, { id: 9, name: 'Project B' }]
  const scenes = [21, 22].map((number) => ({
    id: number, scene_number: number, heading: `INT. STUDIO ${number}`, raw_text: `Script for scene ${number}`,
    analyzed: true, characters: [], actions: [], dialogue: [],
  }))
  const responses: Record<string, unknown> = {
    '/api/projects/catalog': projects,
    '/api/projects/8': projects[0],
    '/api/projects/8/constraints': {
      confirmed: true, available_lenses: [], camera_movement_allowed: [],
      high_angle_possible: true, low_angle_possible: true, location_constraints: null,
      equipment_constraints: null, director_preferences: null, additional_notes: null,
    },
    '/api/screenplays/projects/8': [{ id: 80, filename: 'script.txt' }],
    '/api/screenplays/80/scenes': { scenes },
    '/api/scenes/21/shots': [{
      id: 1, ref: 'Scene 21 - Shot 01', status: 'draft', shot_type: 'Wide',
      camera_angle: 'Eye Level', lens: '35 mm', camera_movement: 'Static', duration: 3,
      action: 'Set lights', visual_description: 'Studio wide', constraint_warnings: [],
    }],
    '/api/scenes/22/shots': [],
    '/api/projects/8/scenes/22/constraints': { overrides: {} },
    '/api/projects/8/bible/entries': [],
    '/api/projects/8/scenes/21/breakdown': [],
  }
  let finishShotSave: ((response: Response) => void) | undefined
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/shots/1' && options?.method === 'PATCH') {
      return new Promise<Response>((resolve) => { finishShotSave = resolve })
    }
    if (url === '/api/shots/7/storyboard') {
      return Response.json({ shot_id: 7, prompt: 'A wide studio frame', negative_prompt: null })
    }
    if (!(url in responses)) throw new Error(`Unexpected request ${url}`)
    return Response.json(responses[url])
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    expect(wrapper.get('.scene-text').text()).toBe('Script for scene 21')
    expect(wrapper.findAll('.workspace-nav .icon-control').map((control) => control.attributes('aria-label')))
      .toEqual(['Projects', 'Screenplay', 'Breakdown', 'Shot Planning', 'Storyboard', 'Animatic', 'Production', 'Export'])
    expect(wrapper.get('.history-controls button:first-child').attributes('aria-label')).toBe('Back')
    await wrapper.get('button[aria-controls=production-constraints]').trigger('click')
    const inspector = wrapper.get('#production-constraints')
    const pin = inspector.get('.inspector-actions button[aria-pressed]')
    await pin.trigger('click')
    await wrapper.get('.workspace-nav [aria-label="Shot Planning"]').trigger('click')
    await flushPromises()
    expect(inspector.isVisible()).toBe(true)
    expect(pin.text()).toBe('Unpin')
    expect(wrapper.get('.shot-list').isVisible()).toBe(true)
    expect(wrapper.get('.shot-list').text()).toContain('Scene 21 - Shot 01')
    const edit = wrapper.get('.shot-actions > button[aria-label^="Edit "]')
    await edit.trigger('click')
    const editor = wrapper.get('.inspector .shot-editor')
    await editor.get('input').setValue('50 mm')
    const unsaved = wrapper.get<HTMLDialogElement>('dialog[aria-labelledby="unsaved-title"]')
    unsaved.element.showModal = () => { unsaved.element.open = true }
    unsaved.element.close = () => { unsaved.element.open = false }
    await wrapper.get('.workspace-nav [aria-label="Breakdown"]').trigger('click')
    expect(unsaved.element.open).toBe(true)
    await unsaved.get('button').trigger('click')
    expect(wrapper.get<HTMLInputElement>('.shot-editor input').element.value).toBe('50 mm')
    expect(wrapper.get('.workspace-nav [aria-label="Shot Planning"]').attributes('aria-current')).toBe('page')
    await editor.get('button.quiet').trigger('click')
    await wrapper.get('.scene-list li:last-child button').trigger('click')
    await flushPromises()
    expect(wrapper.find('.shot-editor').exists()).toBe(false)
    await wrapper.get('.scene-list li:first-child button').trigger('click')
    await flushPromises()
    await edit.trigger('click')
    expect(wrapper.get<HTMLInputElement>('.shot-editor input').element.value).toBe('50 mm')
    await wrapper.get('.shot-editor').trigger('keydown', { key: 'Escape' })
    await flushPromises()
    expect(document.activeElement).toBe(edit.element)
    expect(request.mock.calls.some(([, options]) => options?.method === 'PATCH')).toBe(false)
    await edit.trigger('click')
    const pendingEditor = wrapper.get('.shot-editor')
    await pendingEditor.get('input').setValue('85 mm')
    await pendingEditor.get('form').trigger('submit')
    expect(finishShotSave).toBeDefined()
    await wrapper.get('.scene-list li:last-child button').trigger('click')
    expect(wrapper.get('.scene-body h3').text()).toContain('Scene 21')
    await wrapper.get('.workspace-nav [aria-label="Export"]').trigger('click')
    expect(wrapper.find('#export-heading').exists()).toBe(false)
    finishShotSave!(Response.json({ detail: 'Could not save shot.' }, { status: 500 }))
    await flushPromises()
    expect(pendingEditor.text()).toContain('Could not save shot.')
    expect(pendingEditor.get<HTMLInputElement>('input').element.value).toBe('85 mm')
    await pendingEditor.get('input').setValue('50 mm')
    await pendingEditor.get('button.quiet').trigger('click')
    await wrapper.get('.scene-list li:last-child button').trigger('click')
    await flushPromises()
    expect(wrapper.get('.scene-body h3').text()).toContain('Scene 22')
    await pin.trigger('click')
    expect(inspector.isVisible()).toBe(true)
    await wrapper.get('.history-controls button:first-child').trigger('click')
    expect(inspector.isVisible()).toBe(false)
    expect(wrapper.get('.scene-text').text()).toBe('Script for scene 22')
    expect(wrapper.get('.scene-text').isVisible()).toBe(true)
    await wrapper.get('.history-controls button:last-child').trigger('click')
    expect(wrapper.get('.scene-body h3').text()).toContain('Scene 22')
    await wrapper.get('.project-header [aria-controls=production-constraints]').trigger('click')
    await inspector.get('.constraint-scope button:last-child').trigger('click')
    await flushPromises()
    expect(inspector.get('#scene-override-heading').text()).toBe('Scene 22 overrides')

    const settings = wrapper.get<HTMLDialogElement>('dialog[aria-labelledby="project-settings-title"]')
    settings.element.showModal = () => { settings.element.open = true }
    settings.element.close = () => { settings.element.open = false }
    await wrapper.get('.project-header-actions > button:last-child').trigger('click')
    expect(settings.element.open).toBe(true)
    await settings.findAll('button').find((button) => button.text() === 'Project defaults')!.trigger('click')
    expect(settings.element.open).toBe(false)
    expect(wrapper.get('#production-constraints').isVisible()).toBe(true)
    expect(inspector.get('#lens-mode').isVisible()).toBe(true)
    expect(document.activeElement).toBe(wrapper.get('#production-constraints h2').element)
    await wrapper.get('#lens-mode').setValue('limited')
    await wrapper.get('#lens-list').setValue('50 mm')
    await router.push('/')
    await flushPromises()
    const dialog = wrapper.get<HTMLDialogElement>('dialog[aria-labelledby="unsaved-title"]')
    dialog.element.showModal = () => { dialog.element.open = true }
    dialog.element.close = () => { dialog.element.open = false }
    const switching = router.push('/projects/9')
    await flushPromises()
    expect(dialog.element.open).toBe(true)
    await dialog.get('button').trigger('click')
    await switching
    expect(router.currentRoute.value.path).toBe('/')
    await router.push('/projects/8')
    await flushPromises()

    expect(wrapper.get('.scene-body h3').text()).toContain('Scene 22')
    expect(wrapper.get<HTMLTextAreaElement>('#lens-list').element.value).toBe('50 mm')
    for (const endpoint of ['/api/projects/8', '/api/screenplays/80/scenes', '/api/scenes/22/shots']) {
      expect(request.mock.calls.filter(([url]) => url === endpoint)).toHaveLength(1)
    }
  } finally {
    wrapper.unmount()
  }

  await router.push('/')
  const [draft] = responses['/api/scenes/21/shots'] as object[]
  responses['/api/scenes/21/shots'] = [
    { ...draft, id: 7, ref: 'Shot 07', status: 'approved' },
    draft,
    { ...draft, id: 2, ref: 'Shot 02', status: 'approved' },
  ]
  const reopened = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    const resume = reopened.findAll('a').find((link) => link.text() === 'Resume Project A')
    expect(resume).toBeDefined()
    await resume!.trigger('click')
    await flushPromises()
    expect(reopened.get('.scene-body h3').text()).toContain('Scene 22')
    expect(reopened.get('.workspace-nav [aria-label="Shot Planning"]').attributes('aria-current')).toBe('page')
    const storyboard = reopened.get('.workspace-nav [aria-label="Storyboard"]')
    const exportTool = reopened.get('.workspace-nav [aria-label="Export"]')
    await storyboard.trigger('click')
    await flushPromises()
    expect(reopened.text()).toContain('No approved shots for this scene.')
    await reopened.get('button[aria-label="Previous scene"]').trigger('click')
    await flushPromises()
    const frames = reopened.get('.scene-body > div > .storyboard-frames')
    expect(frames.findAll('li strong').map((frame) => frame.text())).toEqual(['Shot 07', 'Shot 02'])
    await frames.get('button').trigger('click')
    await flushPromises()
    expect(frames.text()).toContain('A wide studio frame')
    expect(frames.findAll('button').map((button) => button.text())).toEqual(['Regenerate prompt', 'Generate prompt'])
    expect(router.currentRoute.value.path).toBe('/projects/8')

    await exportTool.trigger('click')
    expect(exportTool.attributes('aria-current')).toBe('page')
    expect(reopened.get('.scene-body').isVisible()).toBe(false)
    const exports = reopened.get('.project-export')
    expect(exports.text()).toContain('all project scenes in playback order')
    await reopened.get('button[aria-label="Back"]').trigger('click')
    await flushPromises()
    expect(storyboard.attributes('aria-current')).toBe('page')
    expect(reopened.get('.scene-body h3').text()).toContain('Scene 21')
    await reopened.get('button[aria-label="Forward"]').trigger('click')
    expect(exportTool.attributes('aria-current')).toBe('page')
    expect(router.currentRoute.value.path).toBe('/projects/8')
    const breakdown = reopened.get('.workspace-nav [aria-label="Breakdown"]')
    await breakdown.trigger('click')
    expect(reopened.get('.scene-breakdown').text()).toContain('Script for scene 21')
    await reopened.get('button[aria-label="Back"]').trigger('click')
    expect(exportTool.attributes('aria-current')).toBe('page')
    await reopened.get('button[aria-label="Forward"]').trigger('click')
    expect(breakdown.attributes('aria-current')).toBe('page')
    await exportTool.trigger('click')
    await reopened.get('.app-menu button[title="Breakdown"]').trigger('click')
    expect(breakdown.attributes('aria-current')).toBe('page')
    await exportTool.trigger('click')
    const commands = reopened.get<HTMLDialogElement>('dialog[aria-labelledby="command-title"]')
    commands.element.showModal = () => { commands.element.open = true }
    commands.element.close = () => { commands.element.open = false }
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    await commands.get('input').setValue('Breakdown')
    await commands.get('input').trigger('keydown', { key: 'Enter' })
    expect(breakdown.attributes('aria-current')).toBe('page')
  } finally {
    reopened.unmount()
  }

  const restored = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    expect(restored.get('.workspace-nav [aria-label="Breakdown"]').attributes('aria-current')).toBe('page')
    expect(restored.get('.scene-breakdown').text()).toContain('Script for scene 21')
  } finally {
    restored.unmount()
  }
})

test('downloads CSV, PDF and XLSX from the Export workspace', async () => {
  const pinia = createPinia()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/projects/:id', component: ProjectView, props: true }],
  })
  await router.push('/projects/8')
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const prefix = '/api/projects/8/approved-shots.'
  let failPdf = true
  const request = vi.fn(async (url: string) => {
    switch (url) {
      case '/api/projects/8': return Response.json({ id: 8, name: 'Export fixture' })
      case '/api/projects/8/constraints': return Response.json({ confirmed: true })
      case '/api/screenplays/projects/8': return Response.json([])
      case prefix + 'csv': return new Response('approved shots')
      case prefix + 'pdf':
        return failPdf ? Response.json({ detail: 'Export unavailable.' }, { status: 503 }) : new Response('%PDF')
      case prefix + 'xlsx': return new Response('xlsx fixture')
      default: throw new Error(`Unexpected request ${url}`)
    }
  })
  vi.stubGlobal('fetch', request)
  const filenames: string[] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    filenames.push(this.download)
  })
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL() { return 'blob:approved-shots' }
    static revokeObjectURL() {}
  })
  const wrapper = mount(ProjectView, { props: { id: '8' }, global: { plugins: [router, pinia] } })
  try {
    await flushPromises()
    useWorkspace(pinia).openTool('export')
    await flushPromises()
    const panel = wrapper.get('.project-export')
    async function download(format: 'CSV' | 'PDF' | 'XLSX') {
      const button = panel.findAll('button').find((item) => item.text() === `Download ${format}`)
      expect(button).toBeDefined()
      await button!.trigger('click')
      await flushPromises()
    }

    await download('PDF')
    expect(panel.get('[role="alert"]').text()).toBe('Export unavailable.')
    expect(filenames).toEqual([])
    failPdf = false

    await download('CSV')
    await download('PDF')
    expect(filenames).toEqual(['oneshot-project-8-approved-shots.csv', 'oneshot-project-8-approved-shots.pdf'])
    expect(panel.find('[role="alert"]').exists()).toBe(false)

    await download('XLSX')
    expect(filenames.at(-1)).toBe('oneshot-project-8-approved-shots.xlsx')
    expect(request.mock.calls.map(([url]) => url).filter((url) => url.startsWith(prefix)))
      .toEqual(['pdf', 'csv', 'pdf', 'xlsx'].map((format) => prefix + format))
  } finally {
    wrapper.unmount()
  }
})
