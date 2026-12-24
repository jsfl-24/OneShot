// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../src/app/App.vue'
import ProjectLibrary from '../src/features/projects/ProjectLibrary.vue'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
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
  vi.stubGlobal('fetch', request)

  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, createPinia()] } })
  try {
    await flushPromises()
    const dialog = wrapper.get<HTMLDialogElement>('dialog').element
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
    expect(wrapper.get<HTMLDialogElement>('dialog').element.open).toBe(true)
    expect(document.activeElement).toBe(wrapper.get('#project-name').element)
    expect(fileMenu.element.open).toBe(false)

    await wrapper.get('#project-name').setValue('Night Shoot')
    const file = new File(['INT. STUDIO - NIGHT'], 'script.txt', { type: 'text/plain' })
    const input = wrapper.get<HTMLInputElement>('#new-project-screenplay')
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await wrapper.get('dialog form').trigger('submit')
    await flushPromises()

    expect(request.mock.calls[1][1].method).toBe('POST')
    expect(request.mock.calls[2][0]).toBe('/api/screenplays/projects/12/upload')
    expect(request.mock.calls[2][1].body.get('file').name).toBe('script.txt')
    expect(wrapper.get<HTMLDialogElement>('dialog').element.open).toBe(false)
    expect(document.activeElement).toBe(fileMenu.get('summary').element)
    expect(router.currentRoute.value.path).toBe('/projects/12')
  } finally {
    wrapper.unmount()
  }
})
