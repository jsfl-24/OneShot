// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { defineComponent, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../src/app/App.vue'
import { useWorkspace } from '../src/app/workspace'
import ProjectLibrary from '../src/features/projects/ProjectLibrary.vue'
import { useRecoveryDraft } from '../src/features/projects/useRecoveryDraft'
import { version } from '../package.json'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.clear()
})

test('autosave setting controls the recovery prompt when switching projects', async () => {
  const project = defineComponent({
    props: { id: { type: String, required: true } },
    setup(props) {
      useWorkspace().openProject(props.id)
      const value = ref('')
      const draft = useRecoveryDraft(() => `test:${props.id}`, () => null, () => value.value, (text) => { value.value = text })
      draft.load()
      return { value }
    },
    template: '<input aria-label="Edit" v-model="value">',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/projects/:id', component: project, props: true }],
  })
  await router.push('/projects/1')
  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    for (const dlg of wrapper.findAll<HTMLDialogElement>('dialog')) {
      dlg.element.showModal = () => { dlg.element.open = true }
      dlg.element.close = () => { dlg.element.open = false }
    }
    await wrapper.get('.menu-panel button:last-child').trigger('click')
    const toggle = wrapper.get<HTMLInputElement>('[aria-labelledby="settings-title"] input')
    expect(toggle.element.checked).toBe(true)
    await toggle.setValue(false)
    await wrapper.get('[aria-labelledby="settings-title"] button').trigger('click')
    await wrapper.get('[aria-label="Edit"]').setValue('Saved for later')

    const prompt = wrapper.get<HTMLDialogElement>('[aria-labelledby="unsaved-title"]')
    const canceled = router.push('/projects/2')
    await flushPromises()
    expect(prompt.element.open).toBe(true)
    await prompt.get('button:first-child').trigger('click')
    await canceled
    expect(router.currentRoute.value.path).toBe('/projects/1')

    const input = wrapper.get('[aria-label="Edit"]')
    await input.setValue('Keyboard draft')
    const saveShortcut = new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true })
    input.element.dispatchEvent(saveShortcut)
    expect(saveShortcut.defaultPrevented).toBe(true)
    expect(localStorage.getItem('oneshot:recovery:v1:test:1')).toContain('Keyboard draft')
    expect(router.currentRoute.value.path).toBe('/projects/1')

    await input.setValue('Saved for later')
    const saved = router.push('/projects/2')
    await flushPromises()
    await prompt.get('button:last-child').trigger('click')
    await saved
    expect(router.currentRoute.value.path).toBe('/projects/2')
    expect(localStorage.getItem('oneshot:recovery:v1:test:1')).toContain('Saved for later')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    const search = wrapper.get<HTMLDialogElement>('[aria-labelledby="command-title"]')
    expect(search.element.open).toBe(true)
    await search.get('input').setValue('About')
    await search.get('input').trigger('keydown.enter')
    expect(search.element.open).toBe(false)
    expect(wrapper.get<HTMLDialogElement>('[aria-labelledby="help-title"]').element.open).toBe(true)
    expect(wrapper.get('[aria-labelledby="help-title"]').text()).toContain(`OneShot ${version}`)
  } finally {
    wrapper.unmount()
  }
})

test('opens the offline demo from the startup status and returns to live mode', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<main>Live project library</main>' } }],
  })
  await router.push('/')
  const request = vi.fn().mockRejectedValue(new TypeError('Offline'))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(App, { global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    expect(wrapper.text()).toContain('Some local services need attention.')
    await wrapper.get('.startup-status').findAll('button')[1].trigger('click')
    await flushPromises()
    expect(wrapper.get('main').text()).toContain('Read-only sample project')
    expect(wrapper.text()).not.toContain('Live project library')
    expect(request).toHaveBeenCalledTimes(1)
    await wrapper.get('main button').trigger('click')
    await flushPromises()
    expect(wrapper.get('main').text()).toContain('Live project library')
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
  }
})

test('creates a project with a screenplay and opens it in the same window', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: ProjectLibrary },
      { path: '/projects/:id', component: { template: '<main>Project workspace</main>' } },
    ],
  })
  await router.push('/')
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({ id: 12, name: 'Night Shoot' }))
    .mockResolvedValueOnce(Response.json({ id: 4, filename: 'script.txt' }))
  vi.stubGlobal('fetch', (url: string, options?: RequestInit) => {
    if (url === '/api/health') return Promise.resolve(Response.json({ status: 'ok' }))
    if (url === '/api/diagnostics') return Promise.resolve(Response.json({ services: [] }))
    return request(url, options)
  })

  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    const projectDialog = wrapper.get<HTMLDialogElement>('dialog[aria-labelledby="new-project-title"]')
    const dialog = projectDialog.element
    dialog.showModal = () => {
      dialog.open = true
      dialog.querySelector('input')?.focus()
    }
    dialog.close = () => {
      dialog.open = false
      dialog.dispatchEvent(new Event('close'))
    }
    const fileMenu = wrapper.get<HTMLDetailsElement>('.app-menu details')
    fileMenu.element.open = true
    await fileMenu.get('button').trigger('click')
    expect(projectDialog.element.open).toBe(true)
    expect(document.activeElement).toBe(wrapper.get('#project-name').element)
    expect(fileMenu.element.open).toBe(false)

    await wrapper.get('#project-name').setValue('Night Shoot')
    const file = new File(['INT. STUDIO - NIGHT'], 'script.txt', { type: 'text/plain' })
    const input = wrapper.get<HTMLInputElement>('#new-project-screenplay')
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await projectDialog.get('form').trigger('submit')
    await flushPromises()

    expect(request.mock.calls[1][1].method).toBe('POST')
    expect(request.mock.calls[2][0]).toBe('/api/screenplays/projects/12/upload')
    expect(request.mock.calls[2][1].body.get('file').name).toBe('script.txt')
    expect(projectDialog.element.open).toBe(false)
    expect(document.activeElement).toBe(fileMenu.get('summary').element)
    expect(router.currentRoute.value.path).toBe('/projects/12')
  } finally {
    wrapper.unmount()
  }
})
