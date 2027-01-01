<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  approveShot, createShot, deleteDraft, duplicateShot, generateShots, listShots, reorderDrafts, splitDraft, updateShot,
  deleteShotPlan, listPlanShots, listShotPlans, reorderPlanDrafts, saveShotPlan, undoShotChange, updateDrafts,
  type AlternateShotPlan, type DraftEdit, type Shot, type ShotFields, type ShotList,
} from '../../services/shots'
import { shotCanEstablish } from '../../services/scene-opening'
import { listAssets, type Asset } from '../../services/assets'
import ShotEditor from './ShotEditor.vue'
import ShotTable from './ShotTable.vue'
import ShotReferences from './ShotReferences.vue'
import StoryboardFrames from './StoryboardFrames.vue'
import SceneRegenerate from './SceneRegenerate.vue'
import SceneOpeningReview from './SceneOpeningReview.vue'
import SceneBlocking from './SceneBlocking.vue'
import { listRecoveryDrafts, removeRecoveryDraft, useRecoveryKey } from './useRecoveryDraft'

const recoveryKey = useRecoveryKey()

const props = withDefaults(defineProps<{
  sceneId: number
  requestedPlanId?: number
  projectId?: number
  active?: boolean
  editorTarget?: HTMLElement
  sceneCharacters?: string[]
  sceneDialogue?: string[]
  constraintsReady: boolean
  inspectorOpen?: boolean
  constraintRevision?: number
  requiresEstablishing?: boolean
  locationUnresolved?: boolean
  batchBusy?: boolean
  batchResult?: ShotList
}>(), { active: true })
const emit = defineEmits<{
  'open-constraints': [event: MouseEvent]
  'busy-state': [busy: boolean]
  'plan-request-handled': []
}>()
const lifetime = new AbortController()
onUnmounted(() => {
  lifetime.abort()
  emit('busy-state', false)
})

const shots = ref<Shot[]>([])
const referenceId = ref<number>()
const referenceAssetId = ref<number>()
const referenceShot = computed(() => tableShots.value.find((shot) => shot.id === referenceId.value))
let referenceOpener: HTMLElement | undefined

function openReferences(shot: Shot, event: MouseEvent, assetId?: number) {
  if (controlsLocked.value || shot.id <= 0) return
  referenceOpener = event.currentTarget as HTMLElement
  referenceAssetId.value = assetId
  referenceId.value = shot.id
}

async function closeReferences() {
  referenceId.value = undefined
  await nextTick()
  if (props.active && referenceOpener?.isConnected) referenceOpener.focus()
  referenceOpener = undefined
}
const undo = ref<{ before: Shot[]; expected: Shot[] }>()
const shotFilter = ref<'all' | 'draft' | 'approved' | 'favourites'>('all')
const favouriteStorageKey = `oneshot:shot-favourites:v1:${props.projectId}:${props.sceneId}`
const favourites = ref<string[]>([])
const favouriteError = ref(false)
const showTable = ref(false)
const plans = ref<AlternateShotPlan[]>()
const planId = ref<number>()
const blockingOpen = ref(false)
const blockingKey = computed(() => `oneshot:blocking:v1:${recoveryKey(`${props.projectId}:${props.sceneId}:${planId.value ?? 'main'}`)}`)
const planShots = ref<Shot[]>([])
const planLoadFailed = ref(false)
const planAction = ref<'create' | 'rename' | 'delete'>()
const planName = ref('')
const activePlan = computed(() => plans.value?.find((plan) => plan.id === planId.value))
const warnings = ref<string[]>([])
const loading = ref(true)
const loadFailed = ref(false)
const generating = ref(false)
const mutating = ref(false)
const regenerating = ref(false)
const reviewingOpening = ref(false)
const editing = ref<Shot>()
const creating = ref(false)
const editorOpen = computed(() => creating.value || !!editing.value)
const editError = ref('')
const deleting = ref<number>()
const shotChange = ref(0)
const status = ref('')
const error = ref('')
const busy = computed(() => generating.value || mutating.value || regenerating.value || reviewingOpening.value)
const interactionBusy = computed(() => busy.value || loading.value || editorOpen.value || deleting.value !== undefined)
const controlsLocked = computed(() => interactionBusy.value || props.batchBusy || loadFailed.value)
const tableShots = computed(() => planId.value === undefined ? shots.value : planShots.value)
const checkedAssets = ref<Asset[]>()
const checkingDependencies = ref(false)
const dependencyError = ref(false)
const hasReferenceTargets = computed(() => tableShots.value.some((shot) => shot.id > 0))
const missingReferences = computed(() => {
  const missing = new Map<number, Asset[]>()
  for (const asset of checkedAssets.value ?? []) {
    if (!asset.missing) continue
    for (const link of asset.links) {
      if (link.target_kind === 'shot' && link.target_id > 0) {
        const references = missing.get(link.target_id) ?? []
        references.push(asset)
        missing.set(link.target_id, references)
      }
    }
  }
  return tableShots.value.flatMap((shot) => (missing.get(shot.id) ?? []).map((asset) => ({ shot, asset })))
})

async function checkDependencies() {
  if (props.projectId === undefined || checkingDependencies.value) return
  checkingDependencies.value = true
  checkedAssets.value = undefined
  dependencyError.value = false
  try {
    checkedAssets.value = await listAssets(props.projectId, lifetime.signal)
  } catch {
    if (!lifetime.signal.aborted) dependencyError.value = true
  } finally {
    checkingDependencies.value = false
  }
}

function onDependenciesToggle(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) void checkDependencies()
}
const drafts = computed(() => tableShots.value.filter((shot) => shot.status !== 'approved'))
const sceneDuration = computed(() => tableShots.value.reduce((seconds, shot) => seconds + shot.duration, 0))
const draftDuration = computed(() => drafts.value.reduce((seconds, shot) => seconds + shot.duration, 0))

function formatDuration(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}
const favouritesOnly = computed(() => shotFilter.value === 'favourites')
watch([showTable, activePlan], ([table, plan]) => {
  if ((table || plan) && !favouritesOnly.value) shotFilter.value = 'all'
})
const visibleShots = computed(() => tableShots.value.filter((shot) => {
  if (favouritesOnly.value) return isFavourite(shot)
  if (activePlan.value || showTable.value || shotFilter.value === 'all') return true
  return shotFilter.value === 'approved' ? shot.status === 'approved' : shot.status !== 'approved'
}))

function favouriteKey(shot: Shot) {
  return `${shot.id < 0 ? planId.value : 'main'}:${shot.id}:${shot.created_at ?? ''}`
}

function isFavourite(shot: Shot) {
  return favourites.value.includes(favouriteKey(shot))
}

function toggleFavourite(shot: Shot) {
  const key = favouriteKey(shot)
  const next = isFavourite(shot) ? favourites.value.filter((item) => item !== key) : [...favourites.value, key]
  try {
    localStorage.setItem(favouriteStorageKey, JSON.stringify(next))
    favourites.value = next
    favouriteError.value = false
  } catch {
    favouriteError.value = true
  }
}
const storyboardShots = computed(() => shots.value.filter((shot) => shot.status === 'approved'))
const opener = computed(() => shots.value[0])
const dialogueWords = (line: string) => line.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()

const coverageGaps = computed(() => {
  const gaps: string[] = []
  const plan = tableShots.value
  const first = plan[0]
  if (!plan.length) gaps.push('No shots planned.')
  if (props.locationUnresolved) gaps.push('Confirm the scene location to check establishing coverage.')
  else if (props.requiresEstablishing) {
    if (!first?.is_establishing || !shotCanEstablish(first)) {
      gaps.push('A Wide or Extreme Wide establishing shot is needed at the start.')
    } else if (first.status !== 'approved') {
      gaps.push('The establishing shot still needs approval.')
    }
  }

  const normalize = (name: string) => name.trim().replace(/\s+/g, ' ').toLowerCase()
  const covered = new Set(plan.flatMap((shot) => (shot.characters ?? []).map(normalize)))
  const missing = new Map<string, string>()
  for (const name of props.sceneCharacters ?? []) {
    const key = normalize(name)
    if (key && !covered.has(key) && !missing.has(key)) missing.set(key, name.trim())
  }
  if (missing.size) gaps.push(`Not listed on any shot: ${[...missing.values()].join(', ')}.`)

  const savedDialogue = plan.map((shot) => ` ${dialogueWords(shot.dialogue ?? '')} `)
  const speakers = new Set((props.sceneCharacters ?? []).map(normalize))
  for (const line of new Set(props.sceneDialogue ?? [])) {
    const colon = line.indexOf(':')
    const speaker = colon < 0 ? '' : normalize(line.slice(0, colon).replace(/\s*\([^()]+\)\s*$/, ''))
    const words = dialogueWords(speakers.has(speaker) ? line.slice(colon + 1) : line)
    if (words && !savedDialogue.some((dialogue) => dialogue.includes(` ${words} `))) {
      gaps.push(`Dialogue to review: ${line.trim()}`)
    }
  }
  plan.forEach((shot, index) => {
    const previous = plan[index - 1]
    if (previous && previous.shot_type === shot.shot_type && previous.camera_angle === shot.camera_angle
      && normalize(previous.lens) === normalize(shot.lens) && previous.camera_movement === shot.camera_movement) {
      gaps.push(`Repeated setup: ${previous.ref} and ${shot.ref}.`)
    }
    for (const warning of new Set(shot.constraint_warnings)) gaps.push(`Production constraint · ${shot.ref}: ${warning}`)
  })
  return gaps
})
const discardedDrafts = ref<string[]>([])
const missingShotDrafts = computed(() => {
  if (loading.value || loadFailed.value || editorOpen.value) return []
  const prefix = recoveryKey(`shot:${props.sceneId}:`)
  const missing = listRecoveryDrafts(prefix).filter(({ key }) =>
    !shots.value.some((shot) => key === `${prefix}${shot.id}`))
  if (!props.requiresEstablishing || props.locationUnresolved || !opener.value
    || (opener.value.status === 'approved' && opener.value.is_establishing && shotCanEstablish(opener.value))) {
    const key = recoveryKey(`opening:${props.sceneId}`)
    missing.push(...listRecoveryDrafts(key).filter((entry) => entry.key === key))
  }
  return missing.filter(({ key }) => !discardedDrafts.value.includes(key))
})
function discardMissingDraft(key: string) {
  try {
    removeRecoveryDraft(key)
    discardedDrafts.value.push(key)
  } catch {
    error.value = 'Couldn’t discard the saved shot edit.'
  }
}
let editOpener: HTMLElement | null = null
let constraintsRefreshPending = false
let loadingRequest = false

async function load() {
  if (busy.value || loadingRequest) return
  loadingRequest = true
  undo.value = undefined
  loading.value = true
  loadFailed.value = false
  try {
    const saved = await listShots(props.sceneId, lifetime.signal)
    if (lifetime.signal.aborted) return
    shots.value = saved
    if (planId.value !== undefined) {
      try {
        planShots.value = await listPlanShots(props.sceneId, planId.value, lifetime.signal)
        if (planLoadFailed.value) error.value = ''
        planLoadFailed.value = false
      } catch {
        if (!lifetime.signal.aborted) {
          planLoadFailed.value = true
          error.value = 'Couldn’t refresh the alternate plan.'
        }
      }
    }
  } catch {
    if (!lifetime.signal.aborted) loadFailed.value = true
  } finally {
    loadingRequest = false
    loading.value = false
  }
}

async function generate() {
  if (controlsLocked.value || shots.value.length || !props.constraintsReady || props.locationUnresolved) return
  generating.value = true
  error.value = ''
  warnings.value = []
  try {
    const result = await generateShots(props.sceneId, lifetime.signal)
    if (lifetime.signal.aborted) return
    applyGeneration(result)
  } catch (cause) {
    if (lifetime.signal.aborted) return
    error.value = cause instanceof TypeError
      ? 'Lost the connection during generation. Check for saved shots before trying again.'
      : `Couldn’t generate shots. ${cause instanceof Error ? cause.message : 'Try again.'}`
    generating.value = false
    await load()
  } finally {
    generating.value = false
  }
}

function applyGeneration(result: ShotList) {
  undo.value = undefined
  shots.value = result.shots
  warnings.value = result.warnings
  error.value = result.shots.length ? '' : 'No shots were saved. Review the generation warnings before trying again.'
  status.value = result.shots.length ? 'Shot list saved.' : ''
  shotChange.value++
}

function replaceShot(updated: Shot) {
  shots.value = shots.value.map((shot) => shot.id === updated.id ? updated : shot)
  warnings.value = []
  shotChange.value++
}

function openEditor(shot: Shot | undefined, event: MouseEvent) {
  editOpener = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  editError.value = ''
  editing.value = shot
  creating.value = !shot
}

async function closeEditor(restoreFocus = true) {
  discardedDrafts.value = []
  editing.value = undefined
  creating.value = false
  await nextTick()
  if (restoreFocus && editOpener?.isConnected) editOpener.focus({ preventScroll: true })
  editOpener = null
}

async function act(
  operation: () => Promise<void>, message: string | (() => string), editor = false, undoable = true,
) {
  if (busy.value || loading.value || loadFailed.value) return
  mutating.value = true
  status.value = ''
  error.value = ''
  editError.value = ''
  const before = shots.value
  try {
    await operation()
    if (lifetime.signal.aborted) return
    if (shots.value !== before) undo.value = undoable ? { before, expected: shots.value } : undefined
    status.value = typeof message === 'function' ? message() : message
  } catch (cause) {
    if (lifetime.signal.aborted) return
    const detail = cause instanceof TypeError
      ? 'The connection was lost. Refresh the shot list to check the saved result.'
      : cause instanceof Error ? cause.message : 'The shot action failed.'
    if (editor) editError.value = detail
    else error.value = detail
  } finally {
    mutating.value = false
  }
}

async function saveEdit(changes: Partial<ShotFields>, clearDraft: () => void) {
  const shot = editing.value
  if ((!shot && !creating.value) || busy.value || loading.value || loadFailed.value) return
  let returnedToDraft = false
  await act(async () => {
    const updated = shot
      ? await updateShot(shot.id, changes, lifetime.signal)
      : await createShot(props.sceneId, changes, lifetime.signal)
    if (lifetime.signal.aborted) return
    clearDraft()
    returnedToDraft = shot?.status === 'approved' && updated.status !== 'approved'
    if (shot) replaceShot(updated)
    else appendDraft(updated)
  }, () => {
    if (!shot) return 'Draft shot created.'
    return returnedToDraft ? 'Saved as draft. Review and approve the shot again.' : 'Shot saved.'
  }, true, shot?.status !== 'approved')
  if (!editError.value && !lifetime.signal.aborted) await closeEditor(props.active)
}

function approvalBlock(shot: Shot) {
  if (props.locationUnresolved) return 'Confirm the main location and INT/EXT before approval.'
  if (!props.requiresEstablishing) return ''
  if (opener.value?.is_establishing !== true || !shotCanEstablish(opener.value)) {
    return 'Review and correct the establishing shot before approving.'
  }
  if (opener.value.id !== shot.id && opener.value.status !== 'approved') {
    return 'Approve the establishing shot before later shots.'
  }
  return ''
}

function approvalLabel(shot: Shot) {
  return props.requiresEstablishing && shot.id === opener.value?.id && shot.is_establishing
    ? 'Approve opener' : 'Approve'
}

function approve(shot: Shot) {
  if (controlsLocked.value || shot.status === 'approved' || approvalBlock(shot)) return
  return act(async () => {
    const approved = await approveShot(shot.id, lifetime.signal)
    if (!lifetime.signal.aborted) replaceShot(approved)
  }, `${shot.ref} approved.`, false, false)
}

function undoLastChange() {
  const change = undo.value
  if (!change || controlsLocked.value) return
  return act(async () => {
    shots.value = await undoShotChange(props.sceneId, change.before, change.expected, lifetime.signal)
    warnings.value = []
    shotChange.value++
  }, 'Last draft change undone.', false, false)
}

function appendDraft(draft: Shot) {
  shots.value = [...shots.value, draft]
  if (shotFilter.value === 'approved') shotFilter.value = 'all'
  shotChange.value++
}

function duplicate(shot: Shot) {
  if (controlsLocked.value) return
  return act(async () => {
    const copy = await duplicateShot(shot.id, lifetime.signal)
    if (lifetime.signal.aborted) return
    appendDraft(copy)
  }, 'Draft copy added to the end of the scene.')
}

function split(shot: Shot) {
  if (controlsLocked.value || shot.status === 'approved' || shot.duration < 2) return
  return act(async () => {
    const result = await splitDraft(shot.id, lifetime.signal)
    if (lifetime.signal.aborted) return
    shots.value = result
    warnings.value = []
    shotChange.value++
  }, 'Shot split into two drafts. Edit each description to match its action.')
}

function canMove(shot: Shot, delta: number) {
  const index = drafts.value.findIndex((draft) => draft.id === shot.id)
  return index >= 0 && index + delta >= 0 && index + delta < drafts.value.length
}

function move(shot: Shot, delta: number) {
  if (!canMove(shot, delta)) return
  return moveDraft(shot.id, drafts.value[drafts.value.findIndex((draft) => draft.id === shot.id) + delta].id)
}

function moveDraft(id: number, targetId: number) {
  if (controlsLocked.value || planLoadFailed.value || favouritesOnly.value || id === targetId) return
  const ids = drafts.value.map((draft) => draft.id)
  const from = ids.indexOf(id)
  const to = ids.indexOf(targetId)
  if (from < 0 || to < 0) return
  ids.splice(from, 1)
  ids.splice(to, 0, id)
  const selected = planId.value
  return act(async () => {
    if (selected !== undefined) {
      planShots.value = await reorderPlanDrafts(props.sceneId, selected, ids, lifetime.signal)
      return
    }
    const ordered = await reorderDrafts(id, ids, lifetime.signal)
    if (lifetime.signal.aborted) return
    shots.value = ordered
    warnings.value = []
    shotChange.value++
  }, 'Draft shot order saved.')
}

function editTable(ids: number[], edit: DraftEdit) {
  if (controlsLocked.value || planLoadFailed.value) return
  const selected = planId.value
  return act(async () => {
    const updated = await updateDrafts(props.sceneId, selected, ids, edit, lifetime.signal)
    if (selected !== undefined) {
      planShots.value = updated
      return
    }
    shots.value = updated
    warnings.value = []
    shotChange.value++
  }, ids.length === 1 ? 'Draft shot saved.' : `${ids.length} draft shots saved.`)
}

function openPlans() {
  if (controlsLocked.value) return
  return act(async () => {
    plans.value = await listShotPlans(props.sceneId, lifetime.signal)
  }, '')
}

async function showPlan(id: number | undefined) {
  if (id !== undefined) planShots.value = await listPlanShots(props.sceneId, id, lifetime.signal)
  planId.value = id
  planLoadFailed.value = false
  planAction.value = undefined
}

watch([() => props.requestedPlanId, () => props.active, controlsLocked], ([id, active, locked]) => {
  if (id === undefined || !active || locked) return
  emit('plan-request-handled')
  void act(async () => {
    plans.value = await listShotPlans(props.sceneId, lifetime.signal)
    if (!plans.value.some((plan) => plan.id === id)) throw new Error('The refreshed plan is no longer available.')
    await showPlan(id)
  }, '')
}, { immediate: true })

function selectPlan(event: Event) {
  const select = event.target as HTMLSelectElement
  const selected = select.value ? Number(select.value) : undefined
  select.value = planId.value === undefined ? '' : String(planId.value)
  if (controlsLocked.value || selected === planId.value) return
  return act(() => showPlan(selected), '')
}

function namePlan(action: 'create' | 'rename') {
  planAction.value = action
  planName.value = action === 'rename' ? activePlan.value?.name ?? '' : ''
}

function savePlan() {
  const action = planAction.value
  const name = planName.value.trim()
  if (controlsLocked.value || !name || (action !== 'create' && action !== 'rename')) return
  const selected = action === 'rename' ? planId.value : undefined
  return act(async () => {
    const saved = await saveShotPlan(props.sceneId, selected, name, lifetime.signal)
    if (selected === undefined) {
      plans.value = [...(plans.value ?? []), saved]
      planAction.value = undefined
      await showPlan(saved.id)
    } else {
      plans.value = plans.value?.map((plan) => plan.id === saved.id ? saved : plan)
      planAction.value = undefined
    }
  }, action === 'create' ? 'Alternate plan created.' : 'Alternate plan renamed.')
}

function deletePlan() {
  const selected = planId.value
  if (controlsLocked.value || selected === undefined || planAction.value !== 'delete') return
  return act(async () => {
    await deleteShotPlan(props.sceneId, selected, lifetime.signal)
    plans.value = plans.value?.filter((plan) => plan.id !== selected)
    await showPlan(undefined)
  }, 'Alternate plan deleted.')
}

async function confirmDelete(shot: Shot) {
  if (deleting.value !== shot.id || shot.status === 'approved') return
  await act(async () => {
    await deleteDraft(shot.id, lifetime.signal)
    if (lifetime.signal.aborted) return
    undo.value = undefined
    shots.value = await listShots(props.sceneId, lifetime.signal)
    warnings.value = []
    deleting.value = undefined
    shotChange.value++
  }, 'Draft shot deleted.')
}

function refreshOpening() {
  shotChange.value++
  void load()
}

watch(() => props.active, (active) => {
  if (!active && editorOpen.value && !mutating.value) void closeEditor(false)
  if (!active && referenceId.value !== undefined) void closeReferences()
})

function closeActions(event: Event) {
  const menu = (event.currentTarget as HTMLElement).closest('details')
  if (!menu?.open || (event instanceof FocusEvent && event.relatedTarget instanceof Node && menu.contains(event.relatedTarget))) return
  menu.open = false
  if (!(event instanceof FocusEvent)) menu.querySelector('summary')?.focus()
}

watch(() => props.constraintRevision, () => { constraintsRefreshPending = true })
watch([() => props.constraintRevision, busy, loading, editorOpen], () => {
  if (!constraintsRefreshPending || busy.value || loading.value || editorOpen.value) return
  constraintsRefreshPending = false
  void load()
})
watch(interactionBusy, (value) => emit('busy-state', value), { immediate: true })
watch(() => props.batchResult, (result) => {
  if (!result) return
  applyGeneration(result)
  if (planId.value !== undefined) void load()
}, { immediate: true })

onMounted(() => {
  if (props.projectId !== undefined) {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(favouriteStorageKey) ?? '[]')
      if (Array.isArray(saved)) favourites.value = saved.filter((item): item is string => typeof item === 'string')
    } catch {
      favouriteError.value = true
    }
  }
  void load()
})
</script>

<template>
  <section class="shots" :aria-labelledby="`shots-heading-${sceneId}`">
    <h3 :id="`shots-heading-${sceneId}`">Shots</h3>
    <details class="storyboard">
      <summary>{{ loading || loadFailed ? 'Storyboard' : `Storyboard · ${storyboardShots.length} approved` }}</summary>
      <p v-if="loading">Checking for approved shots…</p>
      <p v-else-if="loadFailed">Retry loading the saved shots to see this storyboard.</p>
      <p v-else-if="!storyboardShots.length">Approve a shot to see it here.</p>
      <StoryboardFrames v-else :shots="storyboardShots" allow-image />
    </details>
    <div v-if="!loading && !loadFailed" class="shot-plans">
      <button v-if="!plans" type="button" class="shot-action" :disabled="controlsLocked" @click="openPlans">Alternate plans</button>
      <template v-else>
        <label>Shot plan
          <select :value="planId ?? ''" :disabled="controlsLocked" @change="selectPlan">
            <option value="">Main plan</option>
            <option v-for="plan in plans" :key="plan.id" :value="plan.id">{{ plan.name }}</option>
          </select>
        </label>
        <button type="button" class="shot-action" :disabled="controlsLocked || !shots.some((shot) => shot.status !== 'approved')"
          @click="namePlan('create')">New alternate</button>
        <span v-if="!shots.some((shot) => shot.status !== 'approved')">Add a draft to the main plan to create an alternate.</span>
        <template v-if="activePlan">
          <button type="button" class="shot-action" :disabled="controlsLocked" @click="namePlan('rename')">Rename</button>
          <button type="button" class="shot-action" :disabled="controlsLocked" @click="planAction = 'delete'">Delete alternate</button>
        </template>
      </template>
    </div>
    <form v-if="planAction === 'create' || planAction === 'rename'" class="shot-plans" @submit.prevent="savePlan">
      <label>Plan name <input v-model="planName" :disabled="controlsLocked" required maxlength="100"></label>
      <button type="submit" :disabled="controlsLocked || !planName.trim()">
        {{ planAction === 'create' ? 'Copy main drafts' : 'Save name' }}
      </button>
      <button type="button" class="shot-action" :disabled="controlsLocked" @click="planAction = undefined">Cancel</button>
    </form>
    <div v-if="planAction === 'delete' && activePlan" class="delete-confirm">
      <p>Delete alternate plan “{{ activePlan.name }}” and its drafts?</p>
      <button type="button" class="shot-action" :disabled="controlsLocked" @click="planAction = undefined">Cancel</button>
      <button type="button" :disabled="controlsLocked" @click="deletePlan">Delete plan permanently</button>
    </div>
    <details v-if="projectId !== undefined && !loading && !loadFailed && !planLoadFailed" class="shot-blocking"
      @toggle="blockingOpen = ($event.currentTarget as HTMLDetailsElement).open">
      <summary>2D Blocking</summary>
      <SceneBlocking v-if="blockingOpen && active"
        :key="blockingKey" :storage-key="blockingKey" :plan-name="activePlan?.name ?? 'Main plan'" />
    </details>
    <section v-if="!loading && !loadFailed && !planLoadFailed" class="shot-coverage" :aria-labelledby="`coverage-heading-${sceneId}`">
      <h4 :id="`coverage-heading-${sceneId}`">Coverage</h4>
      <ul v-if="coverageGaps.length">
        <li v-for="gap in coverageGaps" :key="gap">{{ gap }}</li>
      </ul>
      <p v-else>No coverage flags in this plan.</p>
      <details v-if="projectId !== undefined && hasReferenceTargets" class="shot-dependencies"
        @toggle="onDependenciesToggle">
        <summary>Shot dependencies</summary>
        <p v-if="checkingDependencies" role="status">Checking linked files…</p>
        <p v-else-if="dependencyError" role="alert">Couldn’t check linked files.</p>
        <template v-else-if="checkedAssets">
          <p v-if="!missingReferences.length">No missing shot references.</p>
          <ul v-else aria-label="Missing shot references">
            <li v-for="{ shot, asset } in missingReferences" :key="`${shot.id}:${asset.id}`">
              {{ shot.ref }} · {{ asset.filename }} · File missing
              <button type="button" class="shot-action" :disabled="controlsLocked"
                :aria-label="`View references for ${shot.ref}: ${asset.filename}`"
                @click="openReferences(shot, $event, asset.id)">View references</button>
            </li>
          </ul>
        </template>
        <button v-if="!checkingDependencies" type="button" class="quiet" @click="checkDependencies">
          {{ checkedAssets ? 'Check again' : dependencyError ? 'Retry' : 'Check linked files' }}
        </button>
      </details>
    </section>
    <p v-if="loading" role="status">Checking saved shots…</p>
    <div v-else-if="loadFailed">
      <p role="alert">Couldn’t check the saved shots.</p>
      <button type="button" @click="load">Retry</button>
    </div>
    <p v-else-if="generating" role="status">Generating shots…</p>
    <template v-else-if="!activePlan">
      <p v-if="locationUnresolved">Set the scene location and choose Interior or Exterior before generating shots.</p>
      <div v-if="!constraintsReady" class="constraint-blocker">
        <p>Confirm project defaults before generating shots.</p>
        <button
          type="button"
          aria-controls="production-constraints"
          :aria-expanded="inspectorOpen ?? false"
          @click="emit('open-constraints', $event)"
        >
          Set constraints
        </button>
      </div>
      <button v-else-if="!shots.length && !locationUnresolved" type="button" :disabled="controlsLocked" @click="generate">Generate shots</button>
    </template>
    <div v-if="!activePlan && shots.length && !loadFailed" class="shot-tools">
      <SceneOpeningReview
        v-if="requiresEstablishing && !locationUnresolved && opener"
        :revision="shotChange"
        :scene-id="sceneId"
        :first-shot="opener"
        :disabled="batchBusy || mutating || regenerating || editorOpen || deleting !== undefined || loading"
        @busy="reviewingOpening = $event"
        @approve="approve"
        @refresh="refreshOpening"
      />
      <SceneRegenerate
        :scene-id="sceneId"
        :disabled="batchBusy || !constraintsReady || !!locationUnresolved || mutating || reviewingOpening || loading || editorOpen || deleting !== undefined"
        @busy="regenerating = $event"
        @regenerated="applyGeneration"
        @refresh="load"
      />
    </div>
    <button v-if="!activePlan && !loading && !loadFailed" type="button" class="shot-action" :disabled="controlsLocked" @click="openEditor(undefined, $event)">Add shot</button>
    <button v-if="!activePlan && undo" type="button" class="shot-action" :disabled="controlsLocked" @click="undoLastChange">Undo last change</button>
    <p v-if="mutating" role="status">Saving shot changes…</p>
    <p v-else-if="status" role="status">{{ status }}</p>
    <p v-if="error" role="alert">{{ error }} <button type="button" class="shot-action" :disabled="busy || editorOpen" @click="load">Refresh shots</button></p>
    <div v-if="!activePlan && warnings.length" role="status">
      <p>Generation warnings</p>
      <ul><li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li></ul>
    </div>
    <button v-if="!activePlan && shots.length && !loadFailed" type="button" class="shot-action" :disabled="controlsLocked"
      @click="showTable = !showTable">{{ showTable ? 'Show cards' : 'Show table' }}</button>
    <dl v-if="!loading && !loadFailed && !planLoadFailed" class="scene-duration" aria-label="Scene durations in minutes and seconds">
      <div><dt>Scene total</dt><dd>{{ formatDuration(sceneDuration) }}</dd></div>
      <div><dt>Approved</dt><dd>{{ formatDuration(sceneDuration - draftDuration) }}</dd></div>
      <div><dt>Drafts</dt><dd>{{ formatDuration(draftDuration) }}</dd></div>
    </dl>
    <p v-if="activePlan && !drafts.length && !loadFailed && !planLoadFailed">No drafts in this alternate plan.</p>
    <div v-if="!loadFailed && !planLoadFailed && ((!activePlan && !showTable && shots.length > 1) || (projectId !== undefined && tableShots.length))" class="shot-filter">
      <label :for="`shot-filter-${sceneId}`">Show</label>
      <select :id="`shot-filter-${sceneId}`" v-model="shotFilter" :disabled="controlsLocked">
        <option value="all">All shots</option>
        <option v-if="!activePlan && !showTable" value="draft">Drafts</option>
        <option v-if="!activePlan && !showTable" value="approved">Approved</option>
        <option v-if="projectId !== undefined" value="favourites">Favourites</option>
      </select>
      <span>{{ visibleShots.length }} of {{ tableShots.length }}</span>
    </div>
    <p v-if="favouriteError" role="alert">Couldn’t access favourites on this device.</p>
    <p v-if="favouritesOnly && tableShots.length && !visibleShots.length" role="status">No favourite shots in this plan.</p>
    <ShotTable v-if="(activePlan || showTable) && visibleShots.length && !loadFailed && !planLoadFailed"
      :key="`${planId ?? 'main'}:${favouritesOnly}`" :shots="visibleShots" :locked="controlsLocked"
      :can-reorder="!favouritesOnly"
      @edit="editTable" @move="moveDraft">
      <template v-if="projectId !== undefined" #favourite="{ shot }">
        <button type="button" class="shot-action favourite" :aria-label="`Favourite ${shot.ref}`"
          :aria-pressed="isFavourite(shot)" @click="toggleFavourite(shot)">{{ isFavourite(shot) ? '★' : '☆' }}</button>
      </template>
      <template v-if="projectId !== undefined && (!activePlan || storyboardShots.length)" #references="{ shot }">
        <button v-if="shot.id > 0" type="button" class="shot-action" :disabled="controlsLocked"
          :aria-label="`References for ${shot.ref}`" @click="openReferences(shot, $event)">References</button>
      </template>
    </ShotTable>
    <p v-if="!favouritesOnly && !activePlan && !showTable && shots.length && !visibleShots.length" role="status">No {{ shotFilter }} shots in this scene.</p>
    <ul v-if="!activePlan && !showTable && visibleShots.length" class="shot-list">
      <li v-for="shot in visibleShots" :key="shot.id">
        <h4>{{ shot.ref }} <span>{{ shot.status }}</span></h4>
        <p>{{ shot.shot_type }} · {{ shot.camera_angle }} · {{ shot.lens }} · {{ shot.camera_movement }} · {{ shot.duration }} s</p>
        <p>{{ shot.visual_description }}</p>
        <p><strong>Action</strong> {{ shot.action }}</p>
        <ul v-if="shot.constraint_warnings.length" aria-label="Constraint warnings">
          <li v-for="(warning, index) in shot.constraint_warnings" :key="index">{{ warning }}</li>
        </ul>
        <p v-if="shot.status !== 'approved' && approvalBlock(shot)" class="shot-note">{{ approvalBlock(shot) }}</p>
        <div class="shot-actions">
          <button v-if="projectId !== undefined" type="button" class="shot-action favourite"
            :aria-label="`Favourite ${shot.ref}`" :aria-pressed="isFavourite(shot)"
            @click="toggleFavourite(shot)">{{ isFavourite(shot) ? '★' : '☆' }}</button>
          <button v-if="projectId !== undefined" type="button" class="shot-action" :disabled="controlsLocked"
            :aria-label="`References for ${shot.ref}`" @click="openReferences(shot, $event)">References</button>
          <button type="button" class="shot-action" :disabled="controlsLocked" :aria-label="`Edit ${shot.ref}`" @click="openEditor(shot, $event)">Edit</button>
          <button v-if="shot.status !== 'approved'" type="button" class="shot-action"
            :disabled="controlsLocked || !!approvalBlock(shot)" :aria-label="`${approvalLabel(shot)} ${shot.ref}`" @click="approve(shot)">
            {{ approvalLabel(shot) }}
          </button>
          <details class="shot-menu" name="shot-actions" @keydown.esc.stop="closeActions" @focusout="closeActions">
            <summary :aria-label="`More actions for ${shot.ref}`" title="More actions">•••</summary>
            <div @click="closeActions">
              <button type="button" :disabled="controlsLocked" :aria-label="`Duplicate ${shot.ref}`" @click="duplicate(shot)">Duplicate</button>
              <template v-if="shot.status !== 'approved'">
                <button type="button" title="Divide the duration between two drafts" :disabled="controlsLocked || shot.duration < 2" :aria-label="`Split ${shot.ref}`" @click="split(shot)">Split</button>
                <button v-if="!favouritesOnly" type="button" :disabled="controlsLocked || !canMove(shot, -1)" :aria-label="`Move ${shot.ref} earlier`" @click="move(shot, -1)">Move up</button>
                <button v-if="!favouritesOnly" type="button" :disabled="controlsLocked || !canMove(shot, 1)" :aria-label="`Move ${shot.ref} later`" @click="move(shot, 1)">Move down</button>
                <button type="button" :disabled="controlsLocked" :aria-label="`Delete ${shot.ref}`" @click="deleting = shot.id">Delete draft</button>
              </template>
            </div>
          </details>
        </div>
        <div v-if="deleting === shot.id" class="delete-confirm">
          <p>Delete draft {{ shot.ref }}?</p>
          <button type="button" class="shot-action" :disabled="busy" @click="deleting = undefined">Cancel</button>
          <button type="button" :disabled="batchBusy || busy || loading || loadFailed" @click="confirmDelete(shot)">Delete draft permanently</button>
        </div>
      </li>
    </ul>
    <div v-if="!activePlan && missingShotDrafts.length">
      <details v-for="draft in missingShotDrafts" :key="draft.key">
        <summary>{{ draft.key === recoveryKey(`opening:${sceneId}`) ? 'Recovered opening draft' : 'Recovered edit for an unavailable shot' }}</summary>
        <dl>
          <template v-for="(value, field) in (draft.value as Record<string, unknown>)" :key="field">
            <dt>{{ String(field).replaceAll('_', ' ') }}</dt>
            <dd>{{ value }}</dd>
          </template>
        </dl>
        <button type="button" class="quiet" @click="discardMissingDraft(draft.key)">Discard draft</button>
      </details>
    </div>
    <ShotReferences v-if="projectId !== undefined && referenceShot && active"
      :project-id="projectId" :shot="referenceShot" :initial-asset-id="referenceAssetId" @close="closeReferences" />
    <Teleport v-if="editorOpen && active" :to="editorTarget ?? 'body'" :disabled="!editorTarget">
      <ShotEditor :scene-id="sceneId" :shot="editing" :busy="mutating" :error="editError" @dismiss="closeEditor" @save="saveEdit" />
    </Teleport>
  </section>
</template>

<style scoped>
.shots { margin-block: 24px 8px; }
.shot-list { list-style: none; padding: 0; }
.shot-list > li {
  border-top: 1px solid color-mix(in srgb, var(--text) 25%, transparent);
  padding-block: 12px;
}
.shot-list h4, .shot-list p { margin-block: 0 8px; }
.shot-list h4 span { font-weight: 400; margin-inline-start: 8px; }
.shot-tools { margin-block: 12px; }
.shot-plans { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); margin-block: var(--space-3); }
.shot-plans :is(select, input) {
  font: inherit; color: var(--text); background: var(--shell-surface);
  padding: 5px 8px; border: 1px solid var(--shell-line); border-radius: 8px;
}
.constraint-blocker { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); margin-block: var(--space-3); }
.constraint-blocker p { margin: 0; }
.shots > button + .shot-action { margin-inline-start: var(--space-2); }
.storyboard { margin-block: 12px; }
.storyboard > summary {
  width: fit-content;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--shell-line);
  border-radius: 8px;
  background: var(--shell-surface);
  color: var(--text);
  cursor: pointer;
  font-weight: 700;
}
.storyboard > summary:is(:hover, :focus-visible), .storyboard[open] > summary {
  color: var(--accent);
  border-color: currentColor;
}
.shot-coverage { border-inline-start: 2px solid var(--shell-line); padding-inline-start: 10px; margin-block: 12px; }
.shot-blocking { margin-block: var(--space-3); }
.shot-blocking > summary { cursor: pointer; font-weight: 700; }
.shot-coverage h4, .shot-coverage ul, .shot-coverage p { margin-block: 0 4px; }
.shot-dependencies { margin-block-start: var(--space-2); }
.shot-dependencies summary { cursor: pointer; font-weight: 700; }
.shot-dependencies li { margin-block: var(--space-2); }
.shot-filter { display: flex; align-items: center; gap: 8px; margin-block: 12px; }
.shot-filter select { font: inherit; padding: 6px 8px; border: 1px solid var(--shell-line); border-radius: 8px; background: var(--shell-surface); color: var(--text); }
.scene-duration {
  display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); margin-block: var(--space-3);
  padding: var(--space-2) var(--space-3); border: 1px solid var(--shell-line);
  border-radius: 8px; background: var(--shell-surface);
}
.scene-duration > div { display: flex; align-items: baseline; gap: var(--space-2); }
.scene-duration dd { margin: 0; font-weight: 700; font-variant-numeric: tabular-nums; }
.shot-actions, .delete-confirm { display: flex; flex-wrap: wrap; gap: 6px; margin-block-start: 8px; }
.delete-confirm p { flex-basis: 100%; }
.shot-action { color: var(--text); background: var(--shell-surface); border-color: var(--shell-line); padding: 5px 8px; }
.favourite[aria-pressed='true'] { color: var(--accent); }
.shot-menu summary, .shot-menu button { display: block; padding: 5px 10px; color: var(--text); background: transparent; border: 1px solid var(--shell-line); border-radius: 8px; }
.shot-menu summary { width: fit-content; list-style: none; }
.shot-menu[open] summary, .shot-menu button:enabled:hover { color: var(--accent); border-color: currentColor; }
.shot-menu > div { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; font-size: .875rem; }
.shot-actions { align-items: start; }
.shot-note { font-size: 0.9em; }
</style>
