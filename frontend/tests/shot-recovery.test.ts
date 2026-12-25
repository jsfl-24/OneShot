// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import { nextTick } from 'vue'
import { requestDraftLeaveKey } from '../src/app/draftAutosave'
import ShotEditor from '../src/features/projects/ShotEditor.vue'
import type { Shot } from '../src/services/shots'

const shot: Shot = {
  id: 12,
  ref: 'Scene 01 - Shot 01',
  status: 'approved',
  is_establishing: true,
  shot_type: 'Wide',
  camera_angle: 'Eye Level',
  camera_movement: 'Static',
  lens: '35 mm',
  duration: 4,
  action: 'Maya enters.',
  visual_description: 'Wide view of the studio.',
  characters: [],
  dialogue: null,
  continuity_notes: null,
  director_notes: null,
  constraint_warnings: [],
}

afterEach(() => {
  localStorage.clear()
  Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
})

test('recovers an approved shot edit locally and blocks it when the saved shot changed', async () => {
  HTMLDialogElement.prototype.showModal = vi.fn()
  const open = (savedShot: Shot) => mount(ShotEditor, {
    props: { sceneId: 9, shot: savedShot, busy: false, error: '' },
  })
  const editor = open(shot)
  await editor.get('textarea').setValue('Saved draft view.')
  await editor.get('button.quiet').trigger('click')
  expect(editor.emitted('save')).toBeUndefined()
  editor.unmount()

  const recovered = open(shot)
  await nextTick()
  expect(recovered.text()).toContain('Recovered draft')
  expect(recovered.get('textarea').element.value).toBe('Saved draft view.')
  expect(recovered.emitted('save')).toBeUndefined()
  recovered.unmount()

  const changed = open({ ...shot, visual_description: 'Changed on disk.' })
  await nextTick()
  expect(changed.get('textarea').element.value).toBe('Changed on disk.')
  await changed.get('button.quiet').trigger('click')
  expect(changed.get('textarea').element.value).toBe('Saved draft view.')
  await changed.get('form').trigger('submit')
  expect(changed.emitted('save')).toBeUndefined()
  changed.unmount()
})

test('keeps unfinished shot edits open when the leave prompt is canceled', async () => {
  HTMLDialogElement.prototype.showModal = vi.fn()
  const requestLeave = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true)
  const editor = mount(ShotEditor, {
    props: { sceneId: 9, shot, busy: false, error: '' },
    global: { provide: { [requestDraftLeaveKey]: requestLeave } },
  })
  try {
    await editor.get('textarea').setValue('Unfinished view.')
    const cancel = () => editor.get('.dialog-actions button.quiet').trigger('click')
    await cancel()
    expect(editor.emitted('dismiss')).toBeUndefined()
    expect(editor.get('textarea').element.value).toBe('Unfinished view.')
    await cancel()
    expect(editor.emitted('dismiss')).toHaveLength(1)
    expect(editor.emitted('save')).toBeUndefined()
  } finally {
    editor.unmount()
  }
})
