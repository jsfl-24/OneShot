import { computed, hasInjectionContext, inject, ref, shallowRef, type InjectionKey } from 'vue'

const namespace = 'oneshot:recovery:v1:'
export const recoveryProjectScope: InjectionKey<() => string> = Symbol('recoveryProjectScope')

export function useRecoveryKey() {
  const scope = hasInjectionContext() ? inject(recoveryProjectScope) : undefined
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
  let original: T

  function fingerprint() {
    return JSON.stringify(baseline() ?? null)
  }

  function load() {
    entry.value = null
    recovered.value = false
    error.value = ''
    try {
      original = JSON.parse(JSON.stringify(capture())) as T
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
    if (stale.value) return
    try {
      const draft = JSON.stringify({ baseline: fingerprint(), value: capture() })
      localStorage.setItem(namespace + key(), draft)
      entry.value = JSON.parse(draft) as Draft
      recovered.value = false
      error.value = ''
    } catch {
      error.value = 'Could not save the recovery draft. Your edits are still open.'
    }
  }

  function clear(target = draftKey()) {
    try {
      removeRecoveryDraft(scopedKey(target))
      if (target === draftKey()) {
        entry.value = null
        recovered.value = false
        error.value = ''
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
    if (clear()) restore(structuredClone(original))
  }

  return { saved, stale, matchesSaved, recovered, error, load, save, clear, restoreStale, discard }
}
