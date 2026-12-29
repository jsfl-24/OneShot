export const assetTargetKinds = {
  bible_entry: 'Film Bible entry',
  shot: 'Shot',
  storyboard: 'Storyboard frame',
}

export type AssetTargetKind = keyof typeof assetTargetKinds

export interface AssetLink {
  id: number
  target_kind: AssetTargetKind
  target_id: number
  label: string
}

export interface Asset {
  id: number
  project_id: number
  name: string
  filename: string
  media_type: string
  byte_size: number
  missing: boolean
  links: AssetLink[]
}

const base = (project: number) => `/api/projects/${project}/assets`

async function request<T>(project: number, path = '', options?: RequestInit): Promise<T> {
  const response = await fetch(base(project) + path, options)
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    const message = typeof detail === 'string' ? detail : detail?.message ?? detail?.[0]?.msg
    throw new Error(message ?? `The server returned HTTP ${response.status}.`)
  }
  return response.status === 204 ? undefined as T : response.json()
}

function fileUpload(file: File): RequestInit {
  const body = new FormData()
  body.set('file', file)
  return { method: 'POST', body }
}

function write(method: 'POST' | 'PATCH', data: object): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

export const listAssets = (project: number, signal: AbortSignal) =>
  request<Asset[]>(project, '', { signal })

export const assetContentUrl = (project: number, asset: number) =>
  `${base(project)}/${asset}/content`

export const importAsset = (project: number, file: File) =>
  request<Asset>(project, '', fileUpload(file))

export const relinkAsset = (project: number, asset: number, file: File) =>
  request<Asset>(project, `/${asset}/relink`, fileUpload(file))

export const renameAsset = (project: number, asset: number, name: string) =>
  request<Asset>(project, `/${asset}`, write('PATCH', { name }))

export const removeAsset = (project: number, asset: number) =>
  request<void>(project, `/${asset}`, { method: 'DELETE' })

export const linkAsset = (project: number, asset: number, targetKind: AssetTargetKind, targetId: number, draftOnly = false) =>
  request<Asset>(project, `/${asset}/links${draftOnly ? '?draft_only=true' : ''}`,
    write('POST', { target_kind: targetKind, target_id: targetId }))

export const unlinkAsset = (project: number, asset: number, link: number, draftOnly = false) =>
  request<void>(project, `/${asset}/links/${link}${draftOnly ? '?draft_only=true' : ''}`, { method: 'DELETE' })
