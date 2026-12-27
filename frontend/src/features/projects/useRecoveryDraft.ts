import { computed, getCurrentScope, hasInjectionContext, inject, onScopeDispose, ref, shallowRef, watch, type InjectionKey } from 'vue'
import { draftAutosaveKey } from '../../app/draftAutosave'

const namespace = 'oneshot:recovery:v1:'
export const recoveryProjectScope: InjectionKey<() => string> = Symbol('recoveryProjectScope')

export function useRecoveryKey() {
  const scope = hasInjectionContext() ? inject(recoveryProjectScope, undefined) : undefined
  return (key: string) => (scope?.() ?? '') + key
}
type Draft = { baseline: string; value: unknown }

function read(key: string): Draft | null {
  const raw = localStorage.getItem(namespace + key)
  if (raw === null) return null
  const draft = JSON.parse(raw)
  if (typeof draft?.baseline !== 'string' || !Object.hasOwn(draft, 'value')) {
    throw new Error('Invalid recovery draft')
  }
  return draft
}

export function removeRecoveryDraft(key: string) {
  localStorage.removeItem(namespace + key)
}

export function listRecoveryDrafts(prefix: string) {
  const drafts: { key: string; value: unknown }[] = []
  try {
    for (const storageKey of Object.keys(localStorage)) {
      if (!storageKey.startsWith(namespace + prefix)) continue
      const key = storageKey.slice(namespace.length)
      try {
        const draft = read(key)
        if (draft) drafts.push({ key, value: draft.value })
      } catch {
        // Leave unreadable drafts in storage and continue listing the others.
      }
    }
  } catch {
    // The editor reports unavailable storage when it loads or saves a draft.
  }
  return drafts
}

export function useRecoveryDraft<T>(
  draftKey: () => string,
  baseline: () => unknown,
  capture: () => T,
  restore: (value: T) => void,
  busy?: () => boolean,
) {
  const scopedKey = useRecoveryKey()
  const key = () => scopedKey(draftKey())
  const entry = shallowRef<Draft | null>(null)
  const saved = computed(() => entry.value !== null)
  const stale = computed(() => !!entry.value && entry.value.baseline !== fingerprint())
  const matchesSaved = computed(() => !!entry.value && !stale.value &&
    JSON.stringify(capture()) === JSON.stringify(entry.value.value))
  const recovered = ref(false)
  const error = ref('')
  const original = ref('')
  const activeKey = ref('')
  const snapshot = computed(() => JSON.stringify(capture()))
  const dirty = computed(() => activeKey.value === key() && !stale.value
    && snapshot.value !== (entry.value ? JSON.stringify(entry.value.value) : original.value))
  const autosave = hasInjectionContext() ? inject(draftAutosaveKey, undefined) : undefined

  function fingerprint() {
    return JSON.stringify(baseline() ?? null)
  }

  function load() {
    entry.value = null
    recovered.value = false
    error.value = ''
    try {
      original.value = snapshot.value
      activeKey.value = key()
      entry.value = read(key())
      if (entry.value && !stale.value) {
        restore(structuredClone(entry.value.value) as T)
        recovered.value = true
      }
    } catch {
      error.value = 'Could not load the recovery draft.'
    }
  }

  function save() {
    if (stale.value || activeKey.value !== key()) return false
    try {
      const draft = JSON.stringify({ baseline: fingerprint(), value: capture() })
      localStorage.setItem(namespace + key(), draft)
      entry.value = JSON.parse(draft) as Draft
      recovered.value = false
      error.value = ''
      return true
    } catch {
      error.value = 'Could not save the recovery draft. Your edits are still open.'
      return false
    }
  }

  function clear(target = draftKey()) {
    try {
      removeRecoveryDraft(scopedKey(target))
      if (target === draftKey()) {
        entry.value = null
        recovered.value = false
        error.value = ''
        original.value = snapshot.value
      }
      return true
    } catch {
      error.value = 'Could not remove the recovery draft.'
      return false
    }
  }

  function restoreStale() {
    if (entry.value && stale.value) {
      restore(structuredClone(entry.value.value) as T)
      recovered.value = true
    }
  }

  function discard() {
    const initial = original.value
    if (clear()) {
      restore(JSON.parse(initial) as T)
      original.value = snapshot.value
    }
  }

  function deactivate() {
    activeKey.value = ''
  }

  if (autosave) {
    const unregister = autosave.register({
      dirty: () => dirty.value,
      save,
      busy,
      discard: () => {
        const value = entry.value ? structuredClone(entry.value.value) : JSON.parse(original.value)
        restore(value as T)
        error.value = ''
      },
    })
    if (getCurrentScope()) onScopeDispose(unregister)
    watch([autosave.enabled, snapshot, activeKey], ([enabled]) => {
      if (enabled && dirty.value) save()
    })
  }

  return { saved, stale, dirty, matchesSaved, recovered, error, load, save, clear, restoreStale, discard, deactivate }
}
