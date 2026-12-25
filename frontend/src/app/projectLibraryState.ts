import type { Project } from '../services/projects'

export function projectKey(project: Project) {
  return `${project.id}:${project.created_at ?? ''}`
}

export function readLibraryState(key: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(`oneshot:library:${key}`) ?? 'null')
  } catch {
    return null
  }
}

export function writeLibraryState(key: string, value: unknown) {
  try {
    localStorage.setItem(`oneshot:library:${key}`, JSON.stringify(value))
  } catch {
    // The library still works when browser storage is unavailable.
  }
}
