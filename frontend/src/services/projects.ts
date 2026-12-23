export interface Project {
  id: number
  name: string
  description: string | null
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/projects${path}`, options)
  if (!response.ok) {
    throw new Error(`Project request failed (${response.status}).`)
  }
  return response.json()
}

export const listProjects = () => request<Project[]>('')
export const getProject = (id: string, signal: AbortSignal) =>
  request<Project>(`/${encodeURIComponent(id)}`, { signal })
export const createProject = (name: string) =>
  request<Project>('', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
