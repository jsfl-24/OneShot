// @vitest-environment jsdom
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectLibrary from '../src/features/projects/ProjectLibrary.vue'

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
})

test('keeps search and sort across views and closes project actions after pin or Escape', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json([
    { id: 1, name: 'Afterlight' }, { id: 2, name: 'Quiet Hours' }, { id: 3, name: 'Moonlight' },
  ])))
  const wrapper = mount(ProjectLibrary, { attachTo: document.body, global: { stubs: { RouterLink: RouterLinkStub } } })
  try {
    await flushPromises()
    const names = () => wrapper.findAll('.project-card h2').map((heading) => heading.text())
    await wrapper.get('#project-search').setValue('light')
    expect(names()).toEqual(['Moonlight', 'Afterlight'])
    await wrapper.get('[aria-label="Sort projects"]').setValue('name')
    await wrapper.get('.view-controls button:last-child').trigger('click')
    expect(wrapper.get('.project-catalog').classes()).toContain('as-list')
    expect(names()).toEqual(['Afterlight', 'Moonlight'])
    await wrapper.get('.view-controls button:first-child').trigger('click')
    expect(wrapper.get('.project-catalog').classes()).toContain('as-grid')
    expect(names()).toEqual(['Afterlight', 'Moonlight'])

    const menu = wrapper.get<HTMLDetailsElement>('.project-card:last-child .project-actions')
    const pin = menu.get('button[aria-pressed]')
    menu.element.open = true
    await pin.trigger('keydown', { key: 'Escape' })
    expect(menu.element.open).toBe(false)
    expect(document.activeElement).toBe(menu.get('summary').element)
    menu.element.open = true
    await pin.trigger('click')
    expect(menu.element.open).toBe(false)
    expect(names()).toEqual(['Moonlight', 'Afterlight'])
  } finally {
    wrapper.unmount()
  }
})

test('restores a picked backup as a separate library project', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: ProjectLibrary },
      { path: '/projects/:id', component: { template: '<main>Project</main>' } },
    ],
  })
  await router.push('/')
  const original = { id: 1, name: 'Quiet Hours' }
  const copy = { id: 2, name: 'Quiet Hours (copy)' }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([original]))
    .mockResolvedValueOnce(Response.json(copy, { status: 201 }))
    .mockResolvedValueOnce(Response.json([original, copy]))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectLibrary, { global: { plugins: [router] } })
  try {
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('input[type=file]')
    const file = new File(['{}'], 'project.json', { type: 'application/json' })
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await flushPromises()
    expect(request.mock.calls[1][0]).toBe('/api/projects/restore-backup')
    expect(request.mock.calls[1][1].body.get('file').name).toBe(file.name)
    expect(wrapper.emitted('duplicated')).toEqual([[copy]])
    expect(wrapper.findAll('.project-card h2').map((item) => item.text())).toEqual([copy.name, original.name])
  } finally {
    wrapper.unmount()
  }
})

test('finds projects and requires the exact name before permanent deletion', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: ProjectLibrary },
      { path: '/projects/:id', component: { template: '<main>Project</main>' } },
    ],
  })
  await router.push('/')
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([{ id: 1, name: 'Quiet Hours' }, { id: 2, name: 'Afterlight' }]))
    .mockResolvedValueOnce(Response.json({ deleted: true }))
  vi.stubGlobal('fetch', request)

  const wrapper = mount(ProjectLibrary, { global: { plugins: [router] } })
  try {
    await flushPromises()
    const pin = wrapper.findAll('.project-card').find((card) => card.get('h2').text() === 'Quiet Hours')
      ?.findAll('button').find((button) => button.text() === 'Pin project')
    await pin!.trigger('click')
    expect(wrapper.get('.project-card h2').text()).toBe('Quiet Hours')
    expect(localStorage.getItem('oneshot:library:pinned')).toBe('["1:"]')
    await wrapper.get('#project-search').setValue('light')
    expect(wrapper.findAll('.project-card')).toHaveLength(1)
    expect(wrapper.get('.project-card h2').text()).toBe('Afterlight')
    await wrapper.get('.view-controls button:last-child').trigger('click')
    expect(wrapper.get('.project-catalog').classes()).toContain('as-list')
    const dialog = wrapper.get<HTMLDialogElement>('dialog').element
    dialog.showModal = () => { dialog.open = true }
    dialog.close = () => { dialog.open = false }
    await wrapper.get('.project-actions button:last-child').trigger('click')
    await flushPromises()
    const confirm = wrapper.get<HTMLButtonElement>('dialog button[type=submit]')
    expect(confirm.element.disabled).toBe(true)
    await wrapper.get('#project-action-name').setValue('afterlight')
    expect(confirm.element.disabled).toBe(true)
    await wrapper.get('#project-action-name').setValue('Afterlight')
    await wrapper.get('dialog form').trigger('submit')
    await flushPromises()
    expect(request).toHaveBeenLastCalledWith('/api/projects/2', { method: 'DELETE' })
    expect(wrapper.findAll('.project-card')).toHaveLength(0)
  } finally {
    wrapper.unmount()
  }
})

test('archives, duplicates and restores through the project collections', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: ProjectLibrary },
      { path: '/projects/:id', component: { template: '<main>Project</main>' } },
    ],
  })
  await router.push('/')
  const project = { id: 1, name: 'Quiet Hours', archived_at: null }
  const archived = { ...project, archived_at: '2026-12-23T10:00:00Z' }
  const duplicate = { ...project, id: 2, name: 'Quiet Hours (copy)' }
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json([project]))
    .mockResolvedValueOnce(Response.json(archived))
    .mockResolvedValueOnce(Response.json(duplicate))
    .mockResolvedValueOnce(Response.json([archived, duplicate]))
    .mockResolvedValueOnce(Response.json(project))
  vi.stubGlobal('fetch', request)
  const wrapper = mount(ProjectLibrary, { global: { plugins: [router] } })
  try {
    await flushPromises()
    const dialog = wrapper.get<HTMLDialogElement>('dialog').element
    dialog.showModal = () => { dialog.open = true }
    dialog.close = () => { dialog.open = false }

    async function submitAction(label: string) {
      const button = wrapper.findAll('.project-actions button').find((item) => item.text() === label)
      await button?.trigger('click')
      expect(dialog.open).toBe(true)
      await wrapper.get('dialog form').trigger('submit')
      await flushPromises()
    }

    await submitAction('Archive…')
    expect(wrapper.findAll('.project-card')).toHaveLength(0)
    const archivedTab = wrapper.get('.catalog-sidebar button:last-child')
    await archivedTab.trigger('click')
    expect(wrapper.get('.project-card h2').text()).toBe(project.name)
    expect(wrapper.find('.project-card a').exists()).toBe(false)

    await submitAction('Duplicate…')
    expect(wrapper.get('.project-card h2').text()).toBe(duplicate.name)
    await archivedTab.trigger('click')
    await submitAction('Restore…')
    expect(wrapper.findAll('.project-card')).toHaveLength(0)
    await wrapper.get('.catalog-sidebar button:first-child').trigger('click')
    expect(wrapper.findAll('.project-card h2').map((item) => item.text())).toEqual([
      duplicate.name, project.name,
    ])
    expect(request.mock.calls.filter(([, options]) => options?.method === 'POST')
      .map(([url]) => url)).toEqual([
      '/api/projects/1/archive', '/api/projects/1/duplicate', '/api/projects/1/restore',
    ])
  } finally {
    wrapper.unmount()
  }
})
