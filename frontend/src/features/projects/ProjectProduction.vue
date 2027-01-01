<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { downloadCallSheet, getProduction, localDateTime, ProductionConflictError, savedDateTime, saveProduction, type SavedProduction } from '../../services/production'
import {
  budgetCategories, budgetCurrencies, exteriorNight, reviewDay, reviewSceneCandidates, sceneLocation,
  type BudgetCategory, type DayReview, type ProductionDay, type ProductionSceneProgress, type ProductionSchedule, type ProductionTake,
} from '../../services/production-schedule'
import type { Scene } from '../../services/screenplays'
import ProductionWindows from './ProductionWindows.vue'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ screenplayId: number; scenes: Scene[] }>()
const empty = (): ProductionSchedule => ({ actors: [], locations: [], scenes: [], days: [] })
const schedule = ref(empty())
const version = ref<number>()
const loading = ref(true)
const saving = ref(false)
const downloading = ref(false)
const downloadError = ref('')
const error = ref('')
const saveConflict = ref(false)
const notice = ref('')
const printError = ref(false)
const dayId = ref<string>()
const sceneId = ref(props.scenes[0]?.id)
const sceneSetup = ref<HTMLDetailsElement>()
const actorName = ref('')
const equipmentName = ref('')
const assignment = ref<number>()
const takeSceneId = ref<number>()
const takeForm = ref<ProductionTake>({ shot_ref: '', number: 1, result: 'usable', note: null })
const takeError = ref('')
const request = new AbortController()
let printFrame: HTMLIFrameElement | undefined
onScopeDispose(() => {
  request.abort()
  printFrame?.remove()
})

const recovery = useRecoveryDraft(
  () => `production:${props.screenplayId}`, () => version.value,
  () => schedule.value, (value) => { schedule.value = value }, () => saving.value,
)
const savedSnapshot = ref('')
const needsSave = computed(() => JSON.stringify(schedule.value) !== savedSnapshot.value)

function loadSnapshot(snapshot: SavedProduction) {
  version.value = snapshot.version
  schedule.value = snapshot.schedule
  savedSnapshot.value = JSON.stringify(snapshot.schedule)
  dayId.value ??= snapshot.schedule.days[0]?.id
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    loadSnapshot(await getProduction(props.screenplayId, request.signal))
    recovery.load()
    saveConflict.value = false
    if (!schedule.value.days.some((item) => item.id === dayId.value)) dayId.value = schedule.value.days[0]?.id
  } catch (cause) {
    if (!request.signal.aborted) error.value = cause instanceof Error ? cause.message : 'Could not load Production.'
  } finally {
    loading.value = false
  }
}

function reloadAfterConflict() {
  if (!needsSave.value || recovery.save()) void load()
}

async function save() {
  if (version.value === undefined || saving.value || saveConflict.value || recovery.stale.value) return
  saving.value = true
  error.value = notice.value = ''
  try {
    loadSnapshot(await saveProduction(props.screenplayId, {
      version: version.value, schedule: {
        ...schedule.value,
        days: schedule.value.days.map((item, index) => {
          if (!item.checklist?.length) return item
          const keys = new Set(checklistItems(reviewDay(schedule.value, props.scenes, index)).map(({ key }) => key))
          return { ...item, checklist: item.checklist.filter((key) => keys.has(key)) }
        }),
      },
    }, request.signal))
    recovery.clear()
    notice.value = 'Schedule saved.'
  } catch (cause) {
    if (!request.signal.aborted) {
      saveConflict.value = cause instanceof ProductionConflictError
      error.value = cause instanceof Error ? cause.message : 'Could not save the schedule.'
    }
  } finally {
    saving.value = false
  }
}

onMounted(load)

const dayIndex = computed(() => schedule.value.days.findIndex((item) => item.id === dayId.value))
const day = computed(() => schedule.value.days[dayIndex.value])
const review = computed(() => reviewDay(schedule.value, props.scenes, dayIndex.value))
const plannedMinutes = computed(() => {
  const { shooting, setup, travel, lookChange } = review.value.time
  return shooting + setup + travel + lookChange
})
const remainingMinutes = computed(() => (+review.value.wrap - +review.value.call) / 60_000 - plannedMinutes.value)
const formatMinutes = (minutes: number) => minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`
const budgetKeys = Object.keys(budgetCategories) as BudgetCategory[]
const dayBudget = computed(() => summarizeBudget(day.value ? [day.value] : []))
const revisionBudget = computed(() => summarizeBudget(schedule.value.days))

function summarizeBudget(days: ProductionDay[]) {
  let amount = 0
  let missing = 0
  for (const item of days) {
    for (const key of budgetKeys) {
      const cost = item.budget?.[key]
      if (cost == null) missing++
      else amount += cost
    }
  }
  return { amount, missing, hasEstimates: missing < days.length * budgetKeys.length }
}

function formatBudget({ amount, missing, hasEstimates }: ReturnType<typeof summarizeBudget>) {
  const currency = schedule.value.budget_currency
  if (!currency || !hasEstimates) return 'Unestimated'
  const cost = new Intl.NumberFormat(undefined, { style: 'currency', currency, currencyDisplay: 'code' }).format(amount / 100)
  return missing ? `${cost} (partial)` : cost
}

function setBudgetCost(key: BudgetCategory, event: Event) {
  const input = event.target as HTMLInputElement
  if (!day.value || !schedule.value.budget_currency) return
  const previous = day.value.budget?.[key]
  if (!input.validity.valid) {
    input.value = previous == null ? '' : String(previous / 100)
    return
  }
  const budget = day.value.budget ?? { cast_crew: null, locations: null, equipment: null, other: null }
  day.value.budget = { ...budget, [key]: input.value === '' ? null : Math.round(input.valueAsNumber * 100) }
  notice.value = ''
}
const candidates = computed(() => reviewSceneCandidates(schedule.value, props.scenes, dayIndex.value))
const suggestions = computed(() => candidates.value.filter(({ slot }) => !slot.issues.length))
const rejected = computed(() => candidates.value.filter(({ slot }) => slot.issues.length))
const pickedScene = computed(() => props.scenes.find((item) => item.id === sceneId.value))
const estimate = computed(() => schedule.value.scenes.find((item) => item.scene_id === sceneId.value))
const normalized = (value: string) => value.trim().replace(/\s+/g, ' ').toLowerCase()
const distinctNames = (names: string[]) => [...new Map(names.filter((name) => name.trim())
  .map((name) => [normalized(name), name.trim()])).values()].sort()
const characters = computed(() => distinctNames(props.scenes.flatMap((scene) => scene.characters)))
const locations = computed(() => distinctNames(props.scenes.map(sceneLocation)))
const dayEquipment = computed(() => distinctNames(review.value.slots.flatMap((slot) => slot.equipment)))
const canAddEquipment = computed(() => !!equipmentName.value.trim()
  && !(schedule.value.equipment ?? []).some(({ name }) => normalized(name) === normalized(equipmentName.value)))
const dateFormatter = new Intl.DateTimeFormat(undefined, {
  weekday: 'short', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
})
const timeZone = dateFormatter.resolvedOptions().timeZone
const canDownload = computed(() => !saving.value && !downloading.value && !saveConflict.value && !dayNeedsSave.value
  && !recovery.stale.value && (version.value ?? 0) > 0 && day.value?.confirmed
  && review.value.slots.length > 0 && review.value.issues.length === 0)

async function exportCallSheet() {
  if (!canDownload.value || version.value === undefined || !day.value) return
  downloading.value = true
  downloadError.value = ''
  try {
    await downloadCallSheet(props.screenplayId, version.value, day.value.id, review.value, timeZone, request.signal)
  } catch (cause) {
    if (!request.signal.aborted) downloadError.value = cause instanceof Error ? cause.message : 'Could not download the call sheet.'
  } finally {
    downloading.value = false
  }
}
const format = (time: Date) => Number.isNaN(time.getTime()) ? 'Unconfirmed' : dateFormatter.format(time)
const sceneLabel = (scene: Scene) => `Scene ${scene.scene_number} · ${scene.heading}`
const savedDay = computed(() => {
  if (!savedSnapshot.value) return
  const saved: ProductionSchedule = JSON.parse(savedSnapshot.value)
  const index = saved.days.findIndex((item) => item.id === dayId.value)
  if (index >= 0) return { day: saved.days[index], review: reviewDay(saved, props.scenes, index) }
})
function confirmationInputs(item: ProductionDay, review: DayReview) {
  return JSON.stringify([item.name, item.call, item.scene_ids, review])
}
const dayNeedsSave = computed(() => !day.value || !savedDay.value?.day.confirmed
  || confirmationInputs(day.value, review.value) !== confirmationInputs(savedDay.value.day, savedDay.value.review))

const sceneStatuses = { to_shoot: 'To shoot', in_progress: 'In progress', complete: 'Complete' } as const
const takeResults = { usable: 'Usable', preferred: 'Preferred', retake: 'Retake' } as const
const progressByScene = computed(() => new Map(schedule.value.scene_progress?.map((item) => [item.scene_id, item])))
const completedScenes = computed(() => day.value?.scene_ids.filter((id) => progressByScene.value.get(id)?.status === 'complete').length ?? 0)
const takeScene = computed(() => {
  const id = takeSceneId.value
  if (id !== undefined && day.value?.scene_ids.includes(id) && savedDay.value?.day.scene_ids.includes(id)) {
    return props.scenes.find((scene) => scene.id === id)
  }
})
const takeProgress = computed(() => takeScene.value && progressByScene.value.get(takeScene.value.id))

function openTakeLog(id: number) {
  takeSceneId.value = id
  takeForm.value = { shot_ref: '', number: 1, result: 'usable', note: null }
  takeError.value = ''
}

function sceneProgress(id: number): ProductionSceneProgress {
  const current = progressByScene.value.get(id)
  if (current) return current
  schedule.value.scene_progress ??= []
  const progress = schedule.value.scene_progress
  progress.push({ scene_id: id, status: 'to_shoot', takes: [] })
  return progress[progress.length - 1]
}

function setSceneStatus(event: Event) {
  if (!takeScene.value) return
  const status = (event.target as HTMLSelectElement).value as ProductionSceneProgress['status']
  sceneProgress(takeScene.value.id).status = status
  notice.value = ''
}

function logTake() {
  if (!takeScene.value) return
  const { number, result } = takeForm.value
  const shot_ref = takeForm.value.shot_ref.trim()
  if (!shot_ref || !Number.isInteger(number) || number < 1 || number > 9999) return
  if (takeProgress.value?.takes.some((take) => take.number === number && normalized(take.shot_ref) === normalized(shot_ref))) {
    takeError.value = 'This shot or slate already has that take number.'
    return
  }
  sceneProgress(takeScene.value.id).takes.push({ shot_ref, number, result, note: takeForm.value.note?.trim() || null })
  takeForm.value = { shot_ref, number: Math.min(number + 1, 9999), result, note: null }
  takeError.value = notice.value = ''
}

function checklistItems(dayReview: DayReview) {
  const items: { key: string; label: string }[] = []
  const add = (key: unknown[], label: string) => items.push({ key: JSON.stringify(key), label })
  for (const slot of dayReview.slots) {
    const location = sceneLocation(slot.scene)
    add(['scene', slot.scene.id, slot.scene.heading, location, slot.start, slot.end],
      `${sceneLabel(slot.scene)} · ${format(slot.start)} – ${format(slot.end)}`)
  }
  for (const { actor, time } of dayReview.actorCalls) {
    add(['call', actor, time], `Actor call · ${actor} · ${format(time)}`)
  }
  for (const location of distinctNames(dayReview.slots.map((slot) => sceneLocation(slot.scene)))) {
    add(['location', location], `Prepare location · ${location}`)
  }
  for (const slot of dayReview.slots) {
    for (const actor of slot.lookChanges) {
      const look = slot.looks[actor]
      add(['look', slot.scene.id, actor, look], `Look change · ${actor} · ${look} · Scene ${slot.scene.scene_number}`)
    }
  }
  for (const name of distinctNames(dayReview.slots.flatMap((slot) => slot.equipment))) {
    add(['equipment', name], `Check equipment · ${name}`)
  }
  return items
}
const checklist = computed(() => savedDay.value ? checklistItems(savedDay.value.review) : [])

function tickChecklist(key: string, event: Event) {
  if (!day.value) return
  const checked = new Set(day.value.checklist ?? [])
  if ((event.target as HTMLInputElement).checked) checked.add(key)
  else checked.delete(key)
  day.value.checklist = [...checked]
}

function printChecklist() {
  const snapshot = savedDay.value
  if (!snapshot || !day.value) return
  printError.value = false
  printFrame?.remove()
  const frame = printFrame = document.createElement('iframe')
  frame.title = 'Print shoot-day checklist'
  frame.tabIndex = -1
  frame.style.cssText = 'position:fixed;width:0;height:0;border:0'
  document.body.append(frame)
  const paper = frame.contentDocument
  const view = frame.contentWindow
  const closeFrame = () => {
    frame.remove()
    if (printFrame === frame) printFrame = undefined
  }
  if (!paper || !view) {
    closeFrame()
    printError.value = true
    return
  }
  paper.title = `Checklist · ${snapshot.day.name}`
  const style = paper.createElement('style')
  style.textContent = 'body{font:12pt sans-serif;margin:12mm;color:black}li{list-style:none;break-inside:avoid;margin:0 0 8pt}ul{padding:0}'
  paper.head.append(style)
  const heading = paper.createElement('h1')
  heading.textContent = paper.title
  const timing = paper.createElement('p')
  timing.textContent = `Call ${format(snapshot.review.call)} · Wrap ${format(snapshot.review.wrap)} (${timeZone})`
  const rows = paper.createElement('ul')
  for (const item of checklist.value) {
    const row = paper.createElement('li')
    row.textContent = `${day.value.checklist?.includes(item.key) ? '☑' : '☐'} ${item.label}`
    rows.append(row)
  }
  paper.body.append(heading, timing, rows)
  view.addEventListener('afterprint', closeFrame, { once: true })
  try {
    view.print()
  } catch {
    closeFrame()
    printError.value = true
  }
}
const actorFor = (character: string) => schedule.value.actors.find(({ characters }) =>
  characters.some((name) => normalized(name) === normalized(character)))
const locationFor = (name: string) => schedule.value.locations.find((item) => normalized(item.name) === normalized(name))
const sceneActors = computed(() => [...new Set((pickedScene.value?.characters ?? [])
  .map((character) => actorFor(character)?.name).filter((name): name is string => Boolean(name)))])
const assignedDay = (id: number) => schedule.value.days.find((item) => item.scene_ids.includes(id))
watch(dayId, () => {
  assignment.value = undefined
  takeSceneId.value = undefined
  downloadError.value = ''
  printError.value = false
})

// Compare each confirmed day's review, including equipment conflicts across days.
const confirmations = computed(() => new Map(schedule.value.days.flatMap((item, index) => item.confirmed
  ? [[item.id, confirmationInputs(item, reviewDay(schedule.value, props.scenes, index))] as const] : [])))
watch([schedule, confirmations], ([current, inputs], [previous, before]) => {
  if (current !== previous) return
  let changed = false
  for (const item of current.days) {
    if (item.confirmed && before.has(item.id) && before.get(item.id) !== inputs.get(item.id)) {
      item.confirmed = false
      changed = true
    }
  }
  if (!changed) return
  notice.value = ''
  downloadError.value = ''
})

function addDay() {
  let number = schedule.value.days.length + 1
  while (schedule.value.days.some((item) => item.name === `Day ${number}`)) number++
  const id = crypto.randomUUID()
  schedule.value.days.push({ id, name: `Day ${number}`, call: '', scene_ids: [], confirmed: false })
  dayId.value = id
}

function removeDay() {
  if (!day.value || day.value.scene_ids.length) return
  schedule.value.days.splice(dayIndex.value, 1)
  dayId.value = schedule.value.days[0]?.id
}

function assign(id: number) {
  const destination = day.value
  if (!destination || destination.scene_ids.includes(id)) return
  const source = assignedDay(id)
  if (source) source.scene_ids = source.scene_ids.filter((item) => item !== id)
  destination.scene_ids.push(id)
  assignment.value = undefined
}

function move(index: number, direction: number) {
  const ids = day.value?.scene_ids
  const another = index + direction
  if (ids && another >= 0 && another < ids.length) {
    const id = ids[index]
    ids[index] = ids[another]
    ids[another] = id
  }
}

function addActor() {
  const name = actorName.value.trim()
  if (!name || schedule.value.actors.some((item) => normalized(item.name) === normalized(name))) return
  schedule.value.actors.push({ name, characters: [], availability: null })
  actorName.value = ''
}

function mapCharacter(character: string, event: Event) {
  const name = (event.target as HTMLSelectElement).value
  const previous = actorFor(character)
  if (previous) previous.characters = previous.characters.filter((item) => normalized(item) !== normalized(character))
  schedule.value.actors.find((item) => item.name === name)?.characters.push(character)
}

function addLocation(name: string) {
  schedule.value.locations.push({ name, group: '', availability: null, night_windows: null })
}

function addEquipment() {
  if (!canAddEquipment.value) return
  const equipment = schedule.value.equipment ??= []
  equipment.push({ name: equipmentName.value.trim(), availability: null })
  equipmentName.value = ''
}

function setEquipment(name: string, event: Event) {
  if (!estimate.value) return
  const otherEquipment = (estimate.value.equipment ?? []).filter((item) => normalized(item) !== normalized(name))
  const checked = (event.target as HTMLInputElement).checked
  estimate.value.equipment = checked ? [...otherEquipment, name] : otherEquipment
}

function addEstimate() {
  if (!pickedScene.value || estimate.value) return
  schedule.value.scenes.push({
    scene_id: pickedScene.value.id, minutes: 0, setup_minutes: 0, travel_minutes: 0, look_change_minutes: 0, looks: {},
  })
}

function openEstimate(id: number) {
  sceneId.value = id
  if (sceneSetup.value) {
    sceneSetup.value.open = true
    sceneSetup.value.querySelector('select')?.focus()
  }
}

function readLook(actor: string) {
  const looks = estimate.value?.looks
  return looks && Object.hasOwn(looks, actor) ? looks[actor] : ''
}

const estimateFields = [
  ['minutes', 'Scene'], ['setup_minutes', 'Setup'], ['travel_minutes', 'Travel'], ['look_change_minutes', 'Look change'],
] as const

function setMinutes(field: typeof estimateFields[number][0], event: Event) {
  if (!estimate.value) return
  const input = event.target as HTMLInputElement
  if (input.validity.valid) estimate.value[field] = input.valueAsNumber || 0
  else input.value = String(estimate.value[field])
}

function setLook(actor: string, event: Event) {
  const value = (event.target as HTMLInputElement).value.trim()
  if (!estimate.value) return
  if (value) estimate.value.looks = { ...estimate.value.looks, [actor]: value }
  else delete estimate.value.looks[actor]
}
</script>

<template>
  <p v-if="loading" role="status">Loading shoot schedule…</p>
  <template v-else>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="saveConflict" type="button" class="quiet" @click="reloadAfterConflict">Save draft and reload</button>
    <button v-if="version === undefined" type="button" @click="load">Retry</button>
    <fieldset v-else class="production" :disabled="saving || downloading || recovery.stale.value">
      <div class="production-toolbar">
        <h3>Shoot days</h3>
        <select v-model="dayId" aria-label="Shoot day">
          <option v-if="!schedule.days.length" :value="undefined">No shoot days</option>
          <option v-for="item in schedule.days" :key="item.id" :value="item.id">{{ item.name || 'Untitled day' }}</option>
        </select>
        <button type="button" class="quiet" @click="addDay">Add shoot day</button>
        <button type="button" class="save-schedule" :disabled="!needsSave || saveConflict" @click="save">{{ saving ? 'Saving…' : 'Save schedule' }}</button>
      </div>
      <p v-if="notice" role="status">{{ notice }}</p>
      <section v-if="day" aria-label="Selected shoot day" class="day-plan">
        <div class="day-time">
          <label>Day name <input v-model.trim="day.name" maxlength="100" required></label>
          <label>Call
            <input type="datetime-local" required :value="localDateTime(day.call)"
              @change="day.call = savedDateTime(($event.target as HTMLInputElement).value)">
          </label>
          <p>Wrap <strong>{{ format(review.wrap) }}</strong> · 12 hours</p>
          <button type="button" class="quiet" :disabled="!!day.scene_ids.length" @click="removeDay">Remove empty day</button>
        </div>
        <section v-if="review.slots.length || review.time.missing" class="time-estimate" aria-label="Time estimate">
          <h4>Time estimate</h4>
          <p>Shooting {{ formatMinutes(review.time.shooting) }} · Setup {{ formatMinutes(review.time.setup) }} · Travel {{ formatMinutes(review.time.travel) }} · Look changes {{ formatMinutes(review.time.lookChange) }}</p>
          <p><strong>{{ review.time.missing ? 'Estimated so far' : 'Total estimated time' }}</strong> · {{ formatMinutes(plannedMinutes) }}</p>
          <p v-if="review.time.missing">Missing time estimates for {{ review.time.missing }} {{ review.time.missing === 1 ? 'scene' : 'scenes' }}.</p>
          <p v-if="remainingMinutes < 0" class="conflict">{{ formatMinutes(-remainingMinutes) }} past wrap</p>
          <p v-else-if="!review.time.missing">{{ formatMinutes(remainingMinutes) }} remaining until wrap</p>
        </section>
        <details class="budget-estimate">
          <summary>Budget estimates</summary>
          <label>Schedule currency
            <select v-model="schedule.budget_currency" :disabled="revisionBudget.hasEstimates">
              <option :value="null">Choose currency</option>
              <option v-for="currency in budgetCurrencies" :key="currency" :value="currency">{{ currency }}</option>
            </select>
          </label>
          <p v-if="revisionBudget.hasEstimates">Clear entered costs before changing currency.</p>
          <div v-if="schedule.budget_currency" class="budget-fields">
            <label v-for="(label, key) in budgetCategories" :key="key">{{ label }}
              <input type="number" min="0" max="10000000000" step="0.01"
                :value="day.budget?.[key] == null ? '' : day.budget[key] / 100" @change="setBudgetCost(key, $event)">
            </label>
          </div>
          <p><strong>Day estimate</strong> · {{ formatBudget(dayBudget) }}</p>
          <p><strong>Revision estimate</strong> · {{ formatBudget(revisionBudget) }}</p>
        </details>
        <p v-if="dayEquipment.length"><strong>Day equipment</strong> · {{ dayEquipment.join(', ') }}</p>
        <p v-if="day.scene_ids.length">{{ completedScenes }} of {{ day.scene_ids.length }} scenes complete</p>
        <p v-if="!review.slots.length">Assign a scene to plan this day.</p>
        <div v-else class="schedule-table">
          <table>
            <caption>Shooting order</caption>
            <thead><tr><th scope="col">Slot</th><th scope="col">Scene and location</th><th scope="col">Cast and looks</th><th scope="col">Order</th></tr></thead>
            <tbody>
              <tr v-for="(slot, index) in review.slots" :key="slot.scene.id">
                <td>{{ format(slot.start) }}<br>{{ format(slot.end) }}</td>
                <th scope="row">
                  <button type="button" class="quiet" @click="openEstimate(slot.scene.id)">{{ sceneLabel(slot.scene) }}</button>
                  <p>{{ sceneLocation(slot.scene) || 'Location unconfirmed' }} · {{ exteriorNight(slot.scene) ? 'Exterior night' : slot.scene.time_of_day || 'Time unconfirmed' }}</p>
                  <p v-if="slot.equipment.length">Equipment · {{ slot.equipment.join(', ') }}</p>
                  <p v-if="savedDay?.day.scene_ids.includes(slot.scene.id)">
                    {{ sceneStatuses[progressByScene.get(slot.scene.id)?.status ?? 'to_shoot'] }} ·
                    <button type="button" class="quiet" :aria-label="`Take log for scene ${slot.scene.scene_number}`"
                      :aria-expanded="takeScene?.id === slot.scene.id" @click="openTakeLog(slot.scene.id)">Take log</button>
                  </p>
                  <ul v-if="slot.issues.length" class="slot-issues">
                    <li v-for="issue in slot.issues" :key="issue.message" :class="issue.kind">
                      {{ issue.kind === 'conflict' ? 'Conflict' : 'Unconfirmed' }} · {{ issue.message }}
                    </li>
                  </ul>
                </th>
                <td>
                  <p v-for="actor in slot.actors" :key="actor">{{ actor }} · {{ slot.looks[actor] || 'Look unconfirmed' }}</p>
                  <p v-if="slot.lookChanges.length">Look changes · {{ slot.lookChanges.join(', ') }}</p>
                </td>
                <td>
                  <button type="button" class="quiet" :disabled="index === 0"
                    :aria-label="`Move scene ${slot.scene.scene_number} earlier`" @click="move(index, -1)">↑</button>
                  <button type="button" class="quiet" :disabled="index === review.slots.length - 1"
                    :aria-label="`Move scene ${slot.scene.scene_number} later`" @click="move(index, 1)">↓</button>
                  <button type="button" class="quiet" :aria-label="`Unschedule scene ${slot.scene.scene_number}`"
                    @click="day.scene_ids = day.scene_ids.filter((id) => id !== slot.scene.id)">Unschedule</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <section v-if="takeScene" class="take-log" aria-label="Take log">
          <div class="production-toolbar">
            <h4>Take log · {{ sceneLabel(takeScene) }}</h4>
            <button type="button" class="quiet" @click="takeSceneId = undefined">Close take log</button>
          </div>
          <label>Scene status
            <select :value="takeProgress?.status ?? 'to_shoot'" @change="setSceneStatus">
              <option v-for="(label, status) in sceneStatuses" :key="status" :value="status">{{ label }}</option>
            </select>
          </label>
          <p v-if="!takeProgress?.takes.length">No takes logged.</p>
          <ul v-else>
            <li v-for="take in takeProgress.takes" :key="`${take.shot_ref}:${take.number}`">
              {{ take.shot_ref }} · Take {{ take.number }} · {{ takeResults[take.result] }}
              <p v-if="take.note">{{ take.note }}</p>
            </li>
          </ul>
          <form class="production-toolbar" @submit.prevent="logTake">
            <label>Shot or slate <input v-model="takeForm.shot_ref" maxlength="200" required></label>
            <label>Take number <input v-model.number="takeForm.number" type="number" min="1" max="9999" required></label>
            <label>Result
              <select v-model="takeForm.result">
                <option v-for="(label, result) in takeResults" :key="result" :value="result">{{ label }}</option>
              </select>
            </label>
            <label>Note <input v-model="takeForm.note" maxlength="500"></label>
            <button type="submit" :disabled="!takeForm.shot_ref.trim()">Log take</button>
          </form>
          <p v-if="takeError" role="alert">{{ takeError }}</p>
        </section>
        <div class="production-toolbar">
          <label>Scene assignment
            <select v-model="assignment">
              <option :value="undefined">Choose a scene</option>
              <option v-for="scene in scenes.filter((item) => assignedDay(item.id)?.id !== day?.id)" :key="scene.id" :value="scene.id">
                {{ sceneLabel(scene) }} · {{ assignedDay(scene.id)?.name || 'Unscheduled' }}
              </option>
            </select>
          </label>
          <button type="button" :disabled="assignment === undefined" @click="assignment !== undefined && assign(assignment)">Assign to day</button>
        </div>
        <details>
          <summary>Scene suggestions</summary>
          <p v-if="!suggestions.length">No unscheduled scenes fit the confirmed time and availability.</p>
          <ul v-else>
            <li v-for="candidate in suggestions" :key="candidate.slot.scene.id">
              <strong>{{ sceneLabel(candidate.slot.scene) }}</strong>
              <p>{{ format(candidate.slot.start) }} – {{ format(candidate.slot.end) }} · {{ candidate.addedBookingDays }} additional actor booking days</p>
              <p v-if="candidate.bookedActors.length">Already booked · {{ candidate.bookedActors.join(', ') }}</p>
              <p v-if="candidate.proximity < 2">{{ candidate.proximity === 0 ? 'Same location' : 'Nearby location group' }}</p>
              <p v-if="candidate.slot.lookChanges.length">Look changes · {{ candidate.slot.lookChanges.join(', ') }}</p>
              <button type="button" @click="assign(candidate.slot.scene.id)">Add Scene {{ candidate.slot.scene.scene_number }} to day</button>
            </li>
          </ul>
          <details v-if="rejected.length">
            <summary>Scenes that need review</summary>
            <ul>
              <li v-for="candidate in rejected" :key="candidate.slot.scene.id">
                <strong>{{ sceneLabel(candidate.slot.scene) }}</strong>
                <p v-for="issue in candidate.slot.issues" :key="issue.message" :class="issue.kind">
                  {{ issue.kind === 'conflict' ? 'Conflict' : 'Unconfirmed' }} · {{ issue.message }}
                </p>
              </li>
            </ul>
          </details>
        </details>
        <details v-if="savedDay" class="day-checklist">
          <summary>Shoot-day checklist</summary>
          <p v-if="!checklist.length">Assign scenes and save the schedule to build the checklist.</p>
          <template v-else>
            <ul>
              <li v-for="item in checklist" :key="item.key">
                <label>
                  <input type="checkbox" :checked="day.checklist?.includes(item.key)" @change="tickChecklist(item.key, $event)">
                  {{ item.label }}
                </label>
              </li>
            </ul>
            <button type="button" class="quiet" @click="printChecklist">Print checklist</button>
            <p v-if="printError" role="alert">Could not open the print dialog.</p>
          </template>
        </details>
        <button v-if="!day.confirmed || review.issues.length" type="button"
          :disabled="!review.slots.length || !!review.issues.length" @click="day.confirmed = true">Confirm shoot day</button>
        <section v-else class="call-sheet" aria-label="Call sheet">
          <h4>Call sheet · {{ day.name }}</h4>
          <p>Call {{ format(review.call) }} · Wrap {{ format(review.wrap) }} ({{ timeZone }})</p>
          <button type="button" :disabled="!canDownload" @click="exportCallSheet">
            {{ downloading ? 'Preparing PDF…' : 'Download call sheet PDF' }}
          </button>
          <p v-if="dayNeedsSave">Save the schedule before downloading the call sheet.</p>
          <p v-if="downloadError" role="alert">{{ downloadError }}</p>
          <h5>Actor calls</h5>
          <ul><li v-for="{ actor, time } in review.actorCalls" :key="actor">{{ actor }} · {{ format(time) }}</li></ul>
          <h5>Shooting order</h5>
          <ol>
            <li v-for="slot in review.slots" :key="slot.scene.id">
              {{ format(slot.start) }} – {{ format(slot.end) }} · {{ sceneLabel(slot.scene) }} · {{ sceneLocation(slot.scene) }}
              <strong v-if="exteriorNight(slot.scene)"> · Exterior night</strong>
              <p v-if="slot.actors.length">{{ slot.actors.map((actor) => `${actor}: ${slot.looks[actor]}`).join(' · ') }}</p>
            </li>
          </ol>
        </section>
      </section>
      <details>
        <summary>Cast and availability</summary>
        <div class="production-toolbar">
          <label>Actor name <input v-model="actorName" maxlength="100" @keydown.enter.prevent="addActor"></label>
          <button type="button" class="quiet" :disabled="!actorName.trim() || schedule.actors.some(({ name }) => normalized(name) === normalized(actorName))"
            @click="addActor">Add actor</button>
        </div>
        <div class="cast-map">
          <label v-for="character in characters" :key="character">{{ character }}
            <select :value="actorFor(character)?.name ?? ''" @change="mapCharacter(character, $event)">
              <option value="">Unmapped</option>
              <option v-for="actor in schedule.actors" :key="actor.name" :value="actor.name">{{ actor.name }}</option>
            </select>
          </label>
        </div>
        <ProductionWindows v-for="actor in schedule.actors" :key="actor.name" v-model="actor.availability" :label="`${actor.name} availability`" />
      </details>
      <details>
        <summary>Locations and night windows</summary>
        <p v-if="!locations.length">Resolve scene locations in Breakdown.</p>
        <section v-for="location in locations" :key="location" class="location-settings">
          <h4>{{ location }}</h4>
          <template v-for="entry in schedule.locations.filter((item) => locationFor(location) === item)" :key="entry.name">
            <label>Nearby location group <input v-model.trim="entry.group" maxlength="100" placeholder="e.g. Kitchen property"></label>
            <ProductionWindows v-model="entry.availability" label="Location availability" />
            <ProductionWindows v-model="entry.night_windows" label="Exterior night hours" />
          </template>
          <button v-if="!locationFor(location)" type="button" class="quiet" @click="addLocation(location)">Set availability for {{ location }}</button>
        </section>
      </details>
      <details>
        <summary>Equipment and availability</summary>
        <div class="production-toolbar">
          <label>Equipment name <input v-model="equipmentName" maxlength="100" @keydown.enter.prevent="addEquipment"></label>
          <button type="button" class="quiet" :disabled="!canAddEquipment" @click="addEquipment">Add equipment</button>
        </div>
        <ProductionWindows v-for="item in schedule.equipment" :key="item.name"
          v-model="item.availability" :label="`${item.name} availability`" />
      </details>
      <details ref="sceneSetup">
        <summary>Scene estimates, looks and equipment</summary>
        <label>Scene
          <select v-model="sceneId">
            <option v-for="scene in scenes" :key="scene.id" :value="scene.id">{{ sceneLabel(scene) }}</option>
          </select>
        </label>
        <button v-if="pickedScene && !estimate" type="button" class="quiet" @click="addEstimate">Add estimate</button>
        <template v-if="estimate">
          <div class="cast-map">
            <label v-for="[field, label] in estimateFields" :key="field">{{ label }} minutes
              <input type="number" :min="field === 'minutes' ? 1 : 0" max="1440" step="1" required
                :value="estimate[field]" @change="setMinutes(field, $event)">
            </label>
          </div>
          <label v-for="actor in sceneActors" :key="actor">{{ actor }} look
            <input :value="readLook(actor)" maxlength="200" @change="setLook(actor, $event)">
          </label>
          <fieldset v-if="schedule.equipment?.length" class="scene-equipment">
            <legend>Required equipment</legend>
            <label v-for="item in schedule.equipment" :key="item.name">
              <input type="checkbox" :checked="estimate.equipment?.some((name) => normalized(name) === normalized(item.name))"
                @change="setEquipment(item.name, $event)">
              {{ item.name }}
            </label>
          </fieldset>
        </template>
      </details>
    </fieldset>
    <RecoveryDraftActions v-if="recovery.saved.value || recovery.error.value" :recovery="recovery" :disabled="saving" />
  </template>
</template>

<style scoped>
.production { border: 0; margin: 0; padding: 0; min-width: 0; }
.production h3, .production h4, .production h5 { margin-block: 0; }
.production p { margin-block: 4px; }
.production-toolbar, .day-time, .cast-map, .budget-fields { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-2); }
.save-schedule { margin-inline-start: auto; }
.day-time { align-items: center; }
.day-plan, .production > details { padding-block: var(--space-3); border-block-end: 1px solid var(--shell-line); }
.production summary { cursor: pointer; font-weight: 700; }
.production details[open] > summary { margin-block-end: var(--space-2); }
.production label { display: grid; gap: 4px; font-weight: 500; }
.production input, .production select {
  font: inherit; min-width: 0; max-width: 100%;
  color: var(--text); background: var(--shell-surface); border: 1px solid var(--shell-line);
  border-radius: 6px; padding: 5px 8px;
}
.scene-equipment { border: 0; margin: var(--space-2) 0 0; padding: 0; }
.scene-equipment label { display: inline-flex; align-items: center; margin-inline-end: var(--space-3); }
.schedule-table { overflow-x: auto; margin-block: var(--space-3); }
.schedule-table table { border-collapse: collapse; width: 100%; min-width: 38rem; }
.schedule-table caption { text-align: start; font-weight: 700; padding-block-end: var(--space-2); }
.schedule-table td, .schedule-table th { padding: var(--space-2); border-block-end: 1px solid var(--shell-line); text-align: start; vertical-align: top; }
.schedule-table th { font-weight: 600; }
.slot-issues { padding-inline-start: 1.2rem; font-weight: 400; }
.conflict { color: var(--accent); }
.day-plan > details, .day-plan > button, .call-sheet, .cast-map, .location-settings { margin-block-start: var(--space-3); }
.call-sheet { padding: var(--space-3); background: var(--shell-surface); border-inline-start: 2px solid var(--accent); }
.day-checklist ul { padding: 0; list-style: none; }
.day-checklist label { display: flex; align-items: baseline; gap: var(--space-2); }
.time-estimate, .budget-fields { margin-block-start: var(--space-2); }
.budget-fields input { width: 9rem; }
.take-log { margin-block: var(--space-3); padding: var(--space-3); border: 1px solid var(--shell-line); }
.take-log > label { margin-block: var(--space-2); max-width: max-content; }
.take-log li { overflow-wrap: anywhere; }
</style>
