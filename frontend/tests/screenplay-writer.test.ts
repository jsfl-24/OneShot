// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import ScreenplayWriter from '../src/features/projects/ScreenplayWriter.vue'

test('v1 recognizes a scene heading typed in an action row and moves its complete scene', async () => {
  const wrapper = mount(ScreenplayWriter, {
    props: { projectId: 16, source: 'INT. KITCHEN - NIGHT\nMaya waits.' },
  })
  const rows = () => wrapper.findAll<HTMLTextAreaElement>('textarea')
  const cards = wrapper.get('[aria-label="Scene cards"]')
  const appendRow = async () => {
    const row = rows().at(-1)!
    row.element.setSelectionRange(row.element.value.length, row.element.value.length)
    await row.trigger('keydown', { key: 'Enter' })
    return rows().at(-1)!
  }
  try {
    const heading = await appendRow()
    expect(heading.attributes('data-kind')).toBe('action')
    await heading.setValue('EXT. GARDEN - DAY')
    expect(heading.attributes('data-kind')).toBe('heading')
    await (await appendRow()).setValue('Jo closes the gate.')
    const scenes = () => cards.findAll('li')
    expect(scenes()[1].text()).toContain('2. EXT. GARDEN - DAY')
    expect(scenes()[1].text()).toContain('Jo closes the gate.')
    await cards.get('[aria-label="Move scene 2 earlier"]').trigger('click')
    expect(scenes()[0].text()).toContain('1. EXT. GARDEN - DAY')
    expect(rows().map(({ element }) => element.value)).toEqual([
      'EXT. GARDEN - DAY', 'Jo closes the gate.', 'INT. KITCHEN - NIGHT', 'Maya waits.',
    ])
  } finally {
    wrapper.unmount()
  }
})

test('formats keyboard elements, recovers the draft and saves mixed-script text as a new revision', async () => {
  const props = {
    projectId: 13, screenplayId: 6, filename: 'Kitchen.txt',
    source: 'INT. KITCHEN - NIGHT\n                        Maya\n\nMaya waits.',
    characters: ['മായ'],
  }
  const request = vi.fn(async (_url: string, _options: RequestInit) => new Response(JSON.stringify({ id: 7, filename: 'Kitchen revision.txt' })))
  vi.stubGlobal('fetch', request)
  let wrapper = mount(ScreenplayWriter, { props })
  const button = (name: string) => wrapper.findAll('button').find((item) => item.text() === name)!
  try {
    const action = wrapper.findAll<HTMLTextAreaElement>('textarea[data-kind="action"]').at(-1)!
    action.element.setSelectionRange(action.element.value.length, action.element.value.length)
    await action.trigger('keydown', { key: 'Enter' })
    const cue = wrapper.findAll('textarea').at(-1)!
    await cue.trigger('keydown', { key: 'Tab' })
    expect(cue.attributes('data-kind')).toBe('character')
    await cue.trigger('focus')
    await cue.setValue('ma')
    expect(wrapper.get('[role="option"]').text()).toBe('Maya')
    await cue.trigger('keydown', { key: 'ArrowDown' })
    await cue.trigger('keydown', { key: 'Enter' })
    expect(cue.element.value).toBe('Maya')
    expect(wrapper.find('textarea[data-kind="dialogue"]').exists()).toBe(false)
    await cue.setValue('മാ')
    expect(wrapper.get('[role="option"]').text()).toBe('മായ')
    await wrapper.get('[role="option"]').trigger('click')
    expect(cue.element.value).toBe('മായ')
    await cue.trigger('keydown', { key: 'Enter' })
    const dialogue = wrapper.get('textarea[data-kind="dialogue"]')
    await dialogue.setValue('ഞാൻ ഇവിടെ. Stay here.')
    await button('Save draft').trigger('click')
    wrapper.unmount()
    wrapper = mount(ScreenplayWriter, { props })
    await flushPromises()
    expect(wrapper.get<HTMLTextAreaElement>('textarea[data-kind="dialogue"]').element.value).toBe('ഞാൻ ഇവിടെ. Stay here.')
    expect(wrapper.get('.writer-scenes').text()).toContain('INT. KITCHEN - NIGHT')
    await button('Save as new revision').trigger('click')
    await flushPromises()
    expect(request.mock.calls[0][0]).toBe('/api/screenplays/projects/13/upload')
    const file = (request.mock.calls[0][1].body as FormData).get('file') as File
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = reject
      reader.readAsText(file)
    })
    expect(content).toContain('Maya waits.\n\n                        മായ\n            ഞാൻ ഇവിടെ. Stay here.')
    expect(wrapper.emitted('saved')).toEqual([[{ id: 7, filename: 'Kitchen revision.txt' }]])
  } finally {
    wrapper.unmount()
    localStorage.clear()
    vi.unstubAllGlobals()
  }
})

test('renumbers moved scene cards and saves complete scenes as a new revision', async () => {
  const kitchen = ['INT. KITCHEN - NIGHT', 'Maya waits at the stove.', 'MAYA', 'Is anyone there?']
  const garden = ['EXT. GARDEN - DAY', 'Jo closes the gate.', 'JO', 'I am out here.']
  const props = {
    projectId: 14, screenplayId: 8, filename: 'Garden.txt',
    source: ['A SHORT FILM', '', ...kitchen, '', ...garden].join('\n'),
  }
  const request = vi.fn(async (_url: string, _options: RequestInit) => Response.json({ id: 9, filename: 'Garden revision.txt' }))
  vi.stubGlobal('fetch', request)
  let wrapper = mount(ScreenplayWriter, { props, attachTo: document.body })
  const cards = () => wrapper.get('[aria-label="Scene cards"]')
  const headings = () => cards().findAll('button').map((button) => button.text()).filter((label) => /^\d+\./.test(label))
  const button = (label: string) => wrapper.findAll('button').find((item) => item.text() === label)!
  try {
    expect(headings()).toEqual(['1. INT. KITCHEN - NIGHT', '2. EXT. GARDEN - DAY'])
    expect(cards().text()).toContain('Jo closes the gate.')
    await cards().get('[aria-label="Move scene 2 earlier"]').trigger('click')
    const reordered = ['1. EXT. GARDEN - DAY', '2. INT. KITCHEN - NIGHT']
    expect(headings()).toEqual(reordered)
    await button(reordered[1]).trigger('click')
    expect(document.activeElement).toBe(wrapper.findAll<HTMLTextAreaElement>('textarea[data-kind="heading"]')[1].element)
    await button('Save draft').trigger('click')
    wrapper.unmount()
    wrapper = mount(ScreenplayWriter, { props, attachTo: document.body })
    await flushPromises()
    expect(headings()).toEqual(reordered)

    await button('Save as new revision').trigger('click')
    await flushPromises()
    expect(request.mock.calls.map(([url]) => url)).toEqual(['/api/screenplays/projects/14/upload'])
    const file = (request.mock.calls[0][1].body as FormData).get('file') as File
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = reject
      reader.readAsText(file)
    })
    expect(content.split('\n').map((line) => line.trim()).filter(Boolean)).toEqual(['A SHORT FILM', ...garden, ...kitchen])
    expect(wrapper.emitted('saved')).toEqual([[{ id: 9, filename: 'Garden revision.txt' }]])
  } finally {
    wrapper.unmount()
    localStorage.clear()
    vi.unstubAllGlobals()
  }
})

test('estimates runtime from draft scene lines and updates when a scene is removed', async () => {
  const wrapper = mount(ScreenplayWriter, {
    props: {
      projectId: 15,
      source: ['A SHORT FILM', 'INT. KITCHEN - NIGHT', ...Array(53).fill('Maya waits.'), 'EXT. GARDEN - DAY', 'Jo closes the gate.'].join('\n'),
    },
  })
  const cards = wrapper.get('[aria-label="Scene cards"]')
  try {
    expect(cards.text()).toContain('Estimated runtime: ~1.1 min')
    expect(cards.text()).toContain('~1.0 min')
    expect(cards.text()).toContain('~0.1 min')
    await wrapper.get('textarea[data-kind="heading"]').setValue('')
    expect(cards.text()).toContain('Estimated runtime: ~0.1 min')
    expect(cards.text()).not.toContain('~1.0 min')
  } finally {
    wrapper.unmount()
    localStorage.clear()
  }
})
