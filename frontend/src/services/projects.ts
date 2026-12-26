export interface Project {
  id: number
  name: string
  description: string | null
  created_at?: string
  updated_at?: string
  archived_at?: string | null
}

export interface CatalogProject extends Project {
  screenplay_count: number
  scene_count: number
  analyzed_scene_count: number
  shot_count: number
  scenes_with_shots: number
}

async function checkedResponse(path: string, options?: RequestInit): Promise<Response> {
  const response = await fetch(`/api/projects${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `The server returned HTTP ${response.status}.`)
  }
  return response
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  return (await checkedResponse(path, options)).json()
}

export const listProjects = () => request<CatalogProject[]>('/catalog')
export const getProject = (id: string, signal: AbortSignal) =>
  request<Project>(`/${encodeURIComponent(id)}`, { signal })
export const createProject = (name: string) =>
  request<Project>('', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
export const updateProject = (id: number, changes: { name: string; description?: string | null }) => request<Project>(`/${id}`, {
  method: 'PATCH',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(changes),
})
export const renameProject = (id: number, name: string) => updateProject(id, { name })
export const deleteProject = (id: number) => request<{ deleted: boolean }>(`/${id}`, { method: 'DELETE' })
export const archiveProject = (id: number) => request<Project>(`/${id}/archive`, { method: 'POST' })
export const restoreProject = (id: number) => request<Project>(`/${id}/restore`, { method: 'POST' })
export const duplicateProject = (id: number) => request<Project>(`/${id}/duplicate`, { method: 'POST' })

async function download(path: string, filename: string) {
  const response = await checkedResponse(path)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const downloadProjectBackup = (id: number) =>
  download(`/${id}/backup`, `oneshot-project-${id}.json`)

export const downloadApprovedShots = (id: number, format: 'csv' | 'pdf') =>
  download(`/${id}/approved-shots.${format}`, `oneshot-project-${id}-approved-shots.${format}`)

export function restoreProjectBackup(file: File) {
  const body = new FormData()
  body.append('file', file)
  return request<Project>('/restore-backup', { method: 'POST', body })
}
