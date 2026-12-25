// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { createDraftAutosave, draftAutosaveKey } from '../src/app/draftAutosave'
import { listRecoveryDrafts, useRecoveryDraft } from '../src/features/projects/useRecoveryDraft'

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

test('recovers raw edits for the original record and clears them on discard', () => {
  const open = (key: string) => {
    let text = 'Original'
    const draft = useRecoveryDraft(() => key, () => 'v1', () => text, (value) => { text = value })
    draft.load()
    return { draft, text: () => text, edit: (value: string) => { text = value } }
  }
  const first = open('shot:21:1')
  first.edit('  unfinished\n')
  first.draft.save()
  expect(open('shot:22:1').text()).toBe('Original')
  const reopened = open('shot:21:1')
  expect(reopened.text()).toBe('  unfinished\n')
  expect(reopened.draft.recovered.value).toBe(true)
  reopened.draft.discard()
  expect(reopened.text()).toBe('Original')
  expect(listRecoveryDrafts('shot:21:')).toEqual([])
})

test('retains stale edits for review without overwriting the draft or the updated shot', () => {
  let baseline = { approved: true, action: 'Original' }
  let text = 'Unfinished'
  const draft = useRecoveryDraft(() => 'shot:21:1', () => baseline, () => text, (value) => { text = value })
  draft.load()
  draft.save()
  baseline = { approved: true, action: 'Regenerated' }
  text = baseline.action
  draft.load()
  expect(text).toBe('Regenerated')
  expect(draft.stale.value).toBe(true)
  draft.save()
  draft.restoreStale()
  expect(text).toBe('Unfinished')
  expect(baseline).toEqual({ approved: true, action: 'Regenerated' })
  expect(draft.stale.value).toBe(true)
})

test('reports storage failure and preserves open edits', () => {
  const restore = vi.fn<(value: string) => void>()
  const draft = useRecoveryDraft(() => 'rename:1', () => null, () => 'Unsaved', restore)
  draft.load()
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('Quota') })
  draft.save()
  expect(draft.error.value).toContain('Could not save')
  expect(draft.saved.value).toBe(false)
  expect(restore).not.toHaveBeenCalled()
})

test('editing a recovered object marks it unsaved without altering the stored copy', () => {
  const form = ref({ notes: { location: 'First pass' } })
  const draft = useRecoveryDraft(() => 'constraints:1', () => null, () => form.value, (value) => { form.value = value })
  draft.load()
  draft.save()
  draft.load()
  expect(draft.matchesSaved.value).toBe(true)
  form.value.notes.location = 'New edits'
  expect(draft.matchesSaved.value).toBe(false)
  expect(listRecoveryDrafts('constraints:1')[0].value).toEqual({ notes: { location: 'First pass' } })
})

test('autosave persists only recovery edits and off allows save or discard on leave', async () => {
  const autosave = createDraftAutosave()
  const form = ref('Original')
  const wrapper = mount(defineComponent({
    setup() {
      const recovery = useRecoveryDraft(() => 'test:1', () => 'Confirmed', () => form.value, (value) => { form.value = value })
      recovery.load()
      return () => null
    },
  }), { global: { provide: { [draftAutosaveKey]: autosave } } })
  try {
    form.value = 'Autosaved'
    await nextTick()
    expect(listRecoveryDrafts('test:')).toEqual([{ key: 'test:1', value: 'Autosaved' }])
    autosave.setEnabled(false)
    expect(createDraftAutosave().enabled.value).toBe(false)
    form.value = 'Unsaved'
    await nextTick()
    expect(autosave.dirty()).toBe(true)
    autosave.discard()
    expect(form.value).toBe('Autosaved')
    form.value = 'Manually saved'
    expect(autosave.save()).toBe(true)
    expect(autosave.dirty()).toBe(false)
    expect(listRecoveryDrafts('test:')[0].value).toBe('Manually saved')
  } finally {
    wrapper.unmount()
  }
})
