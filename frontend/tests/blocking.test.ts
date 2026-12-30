// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import SceneBlocking from '../src/features/projects/SceneBlocking.vue'

test('saves marker edits to the selected plan only', async () => {
  const mainKey = 'test:scene-blocking:main'
  const alternateKey = 'test:scene-blocking:alternate'
  const open = (storageKey: string, planName: string) => mount(SceneBlocking, { props: { storageKey, planName } })
  const main = open(mainKey, 'Main plan')
  const alternate = open(alternateKey, 'Window coverage')
  let reopened: ReturnType<typeof open> | undefined
  try {
    const add = (kind: string) => main.findAll('button').find((button) => button.text() === 'Add ' + kind)!.trigger('click')
    await add('actor')
    await main.get('input[maxlength="40"]').setValue('Maya')
    expect(main.get('[aria-label="Actor: Maya"]').attributes('aria-pressed')).toBe('true')
    await add('prop')
    await add('camera')
    const camera = main.get<HTMLButtonElement>('[aria-label="Camera: Camera"]')
    const grid = main.get('.blocking-grid').element
    vi.spyOn(grid, 'getBoundingClientRect').mockReturnValue({ width: 500, height: 250 } as DOMRect)
    camera.element.setPointerCapture = vi.fn()
    const pointer = { pointerId: 1, button: 0, clientX: 200, clientY: 150 }
    await camera.trigger('pointerdown', pointer)
    await camera.trigger('pointermove', { ...pointer, clientX: 250 })
    await camera.trigger('pointerup', { ...pointer, clientX: 250 })
    expect(camera.attributes('style')).toContain('left: 60%')
    await main.get('input[max="359"]').setValue('90')
    expect(main.get('.blocking-cone').attributes('style')).toContain('rotate: 90deg')
    await main.get('[aria-label="Prop: Prop"]').trigger('click')
    await main.findAll('button').find((button) => button.text() === 'Remove marker')!.trigger('click')
    expect(main.find('[aria-label="Prop: Prop"]').exists()).toBe(false)

    expect(alternate.findAll('.blocking-marker')).toHaveLength(0)
    await alternate.findAll('button').find((button) => button.text() === 'Add camera')!.trigger('click')
    await alternate.get('input[max="359"]').setValue('270')
    expect(main.get('.blocking-cone').attributes('style')).toContain('rotate: 90deg')

    reopened = open(mainKey, 'Main plan')
    expect(reopened.find('[aria-label="Actor: Maya"]').exists()).toBe(true)
    expect(reopened.get('[aria-label="Camera: Camera"]').attributes('style')).toContain('left: 60%')
    expect(reopened.get('.blocking-cone').attributes('style')).toContain('rotate: 90deg')
    expect(reopened.findAll('.blocking-marker')).toHaveLength(2)
  } finally {
    main.unmount()
    alternate.unmount()
    reopened?.unmount()
    localStorage.removeItem(mainKey)
    localStorage.removeItem(alternateKey)
    vi.restoreAllMocks()
  }
})
