export const bibleCategories = {
  character: 'Character',
  location: 'Location',
  prop: 'Prop',
  wardrobe: 'Wardrobe',
  vehicle: 'Vehicle',
  lighting: 'Lighting',
  background: 'Background performer',
  special_requirement: 'Special requirement',
  visual_style: 'Visual style',
  cinematography: 'Cinematography',
}

export type BibleCategory = keyof typeof bibleCategories

export interface EntryFields {
  category: BibleCategory
  name: string
  aliases: string[]
  description: string | null
}

export interface BibleEntry extends EntryFields {
  id: number
  version: number
  status: 'draft' | 'approved'
}

export interface LinkFields {
  quantity: number | null
  notes: string | null
  evidence: string | null
  source_kind: 'manual' | 'screenplay' | 'analysis'
}

export interface BreakdownSuggestion {
  category: BibleCategory
  name: string
  quantity: number | null
  evidence: string | null
  inferred: boolean
  source_kind: 'screenplay' | 'analysis'
}

export interface SceneSuggestions {
  source_snapshot: string
  candidates: BreakdownSuggestion[]
}

type LinkDraft = LinkFields & { expected_source_snapshot?: string }

export interface SceneElement extends LinkFields {
  id: number
  entry_id: number
  screenplay_id: number
  scene_id: number
  scene_number: number
  scene_heading: string
  status: 'draft' | 'approved'
  version: number
  approved_entry_version: number | null
  current_source_snapshot: string | null
  needs_review: boolean
  evidence_valid: boolean
}

export interface BibleEntryDetail extends BibleEntry {
  usage: SceneElement[]
}

interface ContextSource {
  entry_id: number
  link_id: number | null
  category: BibleCategory
  name: string
}

export interface ContextFact extends ContextSource {
  entry_version: number
  link_version: number | null
  description: string | null
  quantity: number | null
  notes: string | null
  evidence: string | null
}

export interface ExcludedContextFact extends ContextSource {
  reason: 'entry_draft' | 'link_draft' | 'needs_review' | 'location_conflict' | 'scene_override' | 'context_limit'
}

export interface ApprovedSceneContext {
  scene_id: number
  screenplay_id: number
  scene_number: number
  heading: string
  location: { name: string | null; setting: 'INT' | 'EXT' | null; time_of_day: string | null }
  facts: ContextFact[]
  excluded: ExcludedContextFact[]
  truncated: boolean
}

interface ChangeReview {
  scene: ApprovedSceneContext
  comparison: ApprovedSceneContext | null
  script_changed: boolean
  cross_revision: boolean
  affected_shots: { id: number; scene_id: number; ref: string; status: 'draft' | 'approved'; storyboard: boolean }[]
  generation_review?: {
    scene_id: number; plan_id: number | null; plan_name: string
    status: 'unknown' | 'current' | 'stale'; reasons: string[]
  }[]
}

export class BibleRequestError extends Error {
  constructor(readonly status: number, message: string, readonly code?: string) {
    super(message)
  }
}

async function request<T>(project: number, path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/projects/${project}${path}`, options)
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    const message = typeof detail === 'string' ? detail : detail?.message ?? detail?.[0]?.msg
    throw new BibleRequestError(response.status, message ?? `The server returned HTTP ${response.status}.`, detail?.code)
  }
  return response.status === 204 ? undefined as T : response.json()
}

function write(method: 'POST' | 'PATCH', data: object): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

const entries = '/bible/entries'
const links = (scene: number) => `/scenes/${scene}/breakdown`

export const listBibleEntries = (project: number, signal?: AbortSignal) =>
  request<BibleEntry[]>(project, entries, { signal })

export const getBibleEntry = (project: number, entry: number, signal?: AbortSignal) =>
  request<BibleEntryDetail>(project, `${entries}/${entry}`, { signal })

export const createBibleEntry = (
  project: number, data: EntryFields & { retry_key?: string; first_link?: LinkDraft & { scene_id: number } },
) => request<BibleEntryDetail>(project, entries, write('POST', data))

export const updateBibleEntry = (project: number, entry: number, version: number, data: EntryFields) =>
  request<BibleEntryDetail>(project, `${entries}/${entry}`, write('PATCH', { ...data, expected_version: version }))

export const approveBibleEntry = (project: number, entry: BibleEntry) =>
  request<BibleEntryDetail>(project, `${entries}/${entry.id}/approve`, write('POST', { expected_version: entry.version }))

export const deleteBibleEntry = (project: number, entry: BibleEntry) =>
  request<void>(project, `${entries}/${entry.id}?expected_version=${entry.version}`, { method: 'DELETE' })

export const listSceneElements = (project: number, scene: number, signal?: AbortSignal) =>
  request<SceneElement[]>(project, links(scene), { signal })

export const getChangeReview = (
  project: number, scene: number, comparison: number | null, signal: AbortSignal,
) => request<ChangeReview>(
  project, `${links(scene)}/change-review${comparison === null ? '' : `?compare_scene_id=${comparison}`}`, { signal },
)

export const suggestSceneElements = (project: number, scene: number, signal: AbortSignal) =>
  request<SceneSuggestions>(project, `${links(scene)}/suggestions`, { method: 'POST', signal })

export const attachBibleEntry = (project: number, scene: number, entry: number, data: LinkDraft) =>
  request<SceneElement>(project, links(scene), write('POST', { ...data, entry_id: entry }))

export const updateSceneElement = (project: number, link: SceneElement, data: LinkFields) =>
  request<SceneElement>(project, `${links(link.scene_id)}/${link.id}`, write('PATCH', { ...data, expected_version: link.version }))

export const confirmSceneElement = (project: number, link: SceneElement, entry: BibleEntry) =>
  request<SceneElement>(project, `${links(link.scene_id)}/${link.id}/confirm`, write('POST', {
    expected_version: link.version,
    expected_entry_version: entry.version,
    expected_source_snapshot: link.current_source_snapshot,
  }))

export const unlinkSceneElement = (project: number, link: SceneElement) =>
  request<void>(project, `${links(link.scene_id)}/${link.id}?expected_version=${link.version}`, { method: 'DELETE' })
