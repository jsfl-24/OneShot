// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import ProjectAssetsDialog from '../src/features/projects/ProjectAssetsDialog.vue'
import type { Asset, AssetTargetKind } from '../src/services/assets'

afterEach(() => vi.unstubAllGlobals())

const path = '/api/projects/5/assets'
const photo: Asset = {
  id: 7, project_id: 5, name: 'Station', filename: 'station.png',
  media_type: 'image/png', byte_size: 20, missing: false, links: [],
}

function openLibrary() {
  const wrapper = mount(ProjectAssetsDialog, { props: { projectId: 5, screenplayId: 3, sceneId: 17 } })
  const dialog = wrapper.get<HTMLDialogElement>('dialog').element
  dialog.showModal = () => { dialog.open = true }
  dialog.close = () => {
    dialog.open = false
    dialog.dispatchEvent(new Event('close'))
  }
  wrapper.vm.open(document.createElement('button'))
  return wrapper
}

test('imports, previews, renames, and links an asset from the project library', async () => {
  let asset = { ...photo }
  const labels: Record<AssetTargetKind, string> = {
    bible_entry: 'Station', shot: '3–1', storyboard: '3–2',
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === path && options?.method === 'POST') {
      const body = options.body as FormData
      expect(body.get('file')).toMatchObject({ name: 'station.png' })
      return Response.json(asset)
    }
    if (url === path) return Response.json([])
    if (url === `${path}/7` && options?.method === 'PATCH') {
      asset = { ...asset, ...JSON.parse(String(options.body)) }
      return Response.json(asset)
    }
    if (url === '/api/projects/5/bible/entries') return Response.json([{ id: 4, name: 'Station' }])
    if (url === '/api/screenplays/projects/5') return Response.json([{ id: 3, filename: 'script.txt' }])
    if (url === '/api/screenplays/3/scenes') {
      return Response.json({ scenes: [{ id: 17, scene_number: 3, heading: 'INT. STATION' }] })
    }
    if (url === '/api/scenes/17/shots') {
      return Response.json([{ id: 31, ref: '3–1', status: 'draft' }, { id: 32, ref: '3–2', status: 'approved' }])
    }
    if (url === `${path}/7/links` && options?.method === 'POST') {
      const target = JSON.parse(String(options.body)) as { target_kind: AssetTargetKind; target_id: number }
      asset = { ...asset, links: [...asset.links, { id: asset.links.length + 1, ...target, label: labels[target.target_kind] }] }
      return Response.json(asset)
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = openLibrary()
  try {
    await flushPromises()
    const upload = wrapper.get<HTMLInputElement>('input[aria-label="Import local asset"]')
    Object.defineProperty(upload.element, 'files', { value: [new File(['png'], 'station.png', { type: 'image/png' })] })
    await upload.trigger('change')
    await flushPromises()
    expect(wrapper.get('img').attributes('src')).toBe(`${path}/7/content`)
    const click = (label: string) => wrapper.findAll('button').find((button) => button.text() === label)!.trigger('click')
    await click('Rename')
    await wrapper.get('.asset-name input').setValue('Station reference')
    await wrapper.get('.asset-detail form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.asset-detail h3').text()).toBe('Station reference')

    const link = async (kind: AssetTargetKind, id: number) => {
      await click('Link asset')
      const form = wrapper.get('.asset-link-form')
      await form.get('select').setValue(kind)
      await flushPromises()
      const targets = form.findAll('select').at(-1)!
      if (kind === 'storyboard') expect(targets.text()).not.toContain('3–1')
      await targets.setValue(String(id))
      await form.trigger('submit')
      await flushPromises()
      expect(request).toHaveBeenCalledWith(`${path}/7/links`, expect.objectContaining({
        method: 'POST', body: JSON.stringify({ target_kind: kind, target_id: id }),
      }))
    }
    await link('bible_entry', 4)
    await link('shot', 31)
    await link('storyboard', 32)

    expect(wrapper.get('.usage-list').text()).toContain('Film Bible entry · Station')
    expect(wrapper.get('.usage-list').text()).toContain('Shot · 3–1')
    expect(wrapper.get('.usage-list').text()).toContain('Storyboard frame · 3–2')
    const remove = wrapper.findAll('button').find((button) => button.text() === 'Remove asset')!
    expect(remove.attributes('disabled')).toBeDefined()
  } finally {
    wrapper.unmount()
  }
})

test('relinks a missing local file without losing usage and confirms removal after unlinking', async () => {
  const asset: Asset = {
    ...photo, media_type: 'audio/wav', filename: 'station.wav', missing: true,
    links: [{ id: 9, target_kind: 'shot', target_id: 31, label: '3–1' }],
  }
  const request = vi.fn(async (url: string, options?: RequestInit) => {
    if (url === path) return Response.json([asset])
    if (url === `${path}/7/relink`) {
      expect(options?.method).toBe('POST')
      expect((options?.body as FormData).get('file')).toMatchObject({ name: 'relocated.wav' })
      return Response.json({ ...asset, missing: false })
    }
    if (url === `${path}/7/links/9` || url === `${path}/7`) {
      expect(options?.method).toBe('DELETE')
      return new Response(null, { status: 204 })
    }
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', request)
  const wrapper = openLibrary()
  try {
    await flushPromises()
    expect(wrapper.find('audio').exists()).toBe(false)
    const replacement = wrapper.get<HTMLInputElement>('input[aria-label="Relink local file"]')
    Object.defineProperty(replacement.element, 'files', { value: [new File(['wav'], 'relocated.wav')] })
    await replacement.trigger('change')
    await flushPromises()
    expect(wrapper.get('audio').attributes('src')).toBe(`${path}/7/content`)
    expect(wrapper.get('.usage-list').text()).toContain('Shot · 3–1')
    await wrapper.get('button[aria-label="Unlink Shot 3–1"]').trigger('click')
    await flushPromises()
    const click = (label: string) => wrapper.findAll('button').find((button) => button.text() === label)!.trigger('click')
    await click('Remove asset')
    expect(request.mock.calls.every(([url]) => url !== `${path}/7`)).toBe(true)
    await click('Confirm removal')
    await flushPromises()
    expect(wrapper.text()).toContain('Asset removed.')
    expect(wrapper.find('.asset-detail').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

test('offers the storyboard frame link only for images', async () => {
  const document = { ...photo, id: 8, name: 'Schedule', filename: 'schedule.pdf', media_type: 'application/pdf' }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url === path) return Response.json([document, photo])
    if (url === '/api/projects/5/bible/entries') return Response.json([])
    throw new Error(`Unexpected request ${url}`)
  }))
  const wrapper = openLibrary()
  const click = (label: string) => wrapper.findAll('button').find((button) => button.text() === label)!.trigger('click')
  const kinds = () => wrapper.get('.asset-link-form select').findAll('option').map((option) => option.element.value)
  try {
    await flushPromises()
    await click('Link asset')
    expect(kinds()).toEqual(['bible_entry', 'shot'])
    await wrapper.findAll('button').find((button) => button.text().includes('Station'))!.trigger('click')
    await click('Link asset')
    expect(kinds()).toContain('storyboard')
  } finally {
    wrapper.unmount()
  }
})
