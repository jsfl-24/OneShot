// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../src/app/App.vue'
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
  }
  let finishShotSave: ((response: Response) => void) | undefined
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/shots/1' && options?.method === 'PATCH') {
      return new Promise<Response>((resolve) => { finishShotSave = resolve })
    }
    if (url === '/api/projects/8/approved-shots.csv' || url === '/api/projects/8/approved-shots.pdf') {
      return Response.json({ detail: 'Export unavailable.' }, { status: 503 })
    }
    if (!(url in responses)) throw new Error(`Unexpected request ${url}`)
    return Response.json(responses[url])
  })
  vi.stubGlobal('fetch', request)
  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    expect(wrapper.get('.scene-text').text()).toBe('Script for scene 21')
    expect(wrapper.get('.workspace-nav a').attributes('aria-label')).toBe('Projects')
    expect(wrapper.get('.workspace-nav button:last-child').attributes('aria-label')).toBe('Shot Planning')
    expect(wrapper.get('.history-controls button:first-child').attributes('aria-label')).toBe('Back')
    await wrapper.get('button[aria-controls=production-constraints]').trigger('click')
    const inspector = wrapper.get('#production-constraints')
    const pin = inspector.get('.inspector-actions button[aria-pressed]')
    await pin.trigger('click')
    await wrapper.get('.workspace-nav button:last-child').trigger('click')
    await flushPromises()
    expect(inspector.isVisible()).toBe(true)
    expect(pin.text()).toBe('Unpin')
    expect(wrapper.get('.shot-list').isVisible()).toBe(true)
    expect(wrapper.get('.shot-list').text()).toContain('Scene 21 - Shot 01')
    const edit = wrapper.get('.shot-actions > button:first-child')
    await edit.trigger('click')
    const editor = wrapper.get('.inspector .shot-editor')
    await editor.get('input').setValue('50 mm')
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
    const exports = wrapper.get<HTMLDetailsElement>('.export-menu')
    const summary = exports.get('summary')
    exports.element.open = true
    await exports.get('button').trigger('keydown', { key: 'Escape' })
    expect(exports.element.open).toBe(false)
    expect(document.activeElement).toBe(summary.element)
    exports.element.open = true
    await exports.trigger('focusout', { relatedTarget: pin.element })
    expect(exports.element.open).toBe(false)
    for (const format of ['csv', 'pdf']) {
      exports.element.open = true
      await exports.findAll('button').find((button) => button.text() === format.toUpperCase())!.trigger('click')
      await flushPromises()
      expect(exports.element.open).toBe(false)
      expect(request.mock.calls).toContainEqual([`/api/projects/8/approved-shots.${format}`, undefined])
      expect(wrapper.get('.project-header + [role="alert"]').text()).toBe('Export unavailable.')
    }
    await edit.trigger('click')
    const pendingEditor = wrapper.get('.shot-editor')
    await pendingEditor.get('input').setValue('85 mm')
    await pendingEditor.get('form').trigger('submit')
    expect(finishShotSave).toBeDefined()
    await wrapper.get('.scene-list li:last-child button').trigger('click')
    expect(wrapper.get('.scene-body h3').text()).toContain('Scene 21')
    expect(exports.findAll('button').every((button) => button.attributes('disabled') !== undefined)).toBe(true)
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
  const reopened = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    const resume = reopened.findAll('a').find((link) => link.text() === 'Resume Project A')
    expect(resume).toBeDefined()
    await resume!.trigger('click')
    await flushPromises()
    expect(reopened.get('.scene-body h3').text()).toContain('Scene 22')
    expect(reopened.get('.workspace-nav button:last-child').attributes('aria-current')).toBe('page')
  } finally {
    reopened.unmount()
  }
})
