import { ref, type InjectionKey } from 'vue'

const settingsKey = 'oneshot:autosave'
type EditableDraft = { dirty(): boolean; save(): boolean; discard(): void }

export const draftAutosaveKey: InjectionKey<ReturnType<typeof createDraftAutosave>> = Symbol('draftAutosave')
export const requestDraftLeaveKey: InjectionKey<() => Promise<boolean>> = Symbol('requestDraftLeave')

export function createDraftAutosave() {
  const enabled = ref(true)
  const settingsError = ref('')
  const drafts = new Set<EditableDraft>()
  try {
    enabled.value = localStorage.getItem(settingsKey) !== 'off'
  } catch {
    settingsError.value = 'Could not read autosave settings.'
  }

  function setEnabled(value: boolean) {
    try {
      localStorage.setItem(settingsKey, value ? 'on' : 'off')
      enabled.value = value
      settingsError.value = ''
    } catch {
      settingsError.value = 'Could not save autosave settings.'
    }
  }

  return {
    enabled,
    settingsError,
    setEnabled,
    register(draft: EditableDraft) {
      drafts.add(draft)
      return () => { drafts.delete(draft) }
    },
    dirty: () => [...drafts].some((draft) => draft.dirty()),
    save: () => [...drafts].filter((draft) => draft.dirty()).map((draft) => draft.save()).every(Boolean),
    discard: () => [...drafts].filter((draft) => draft.dirty()).forEach((draft) => draft.discard()),
  }
}
