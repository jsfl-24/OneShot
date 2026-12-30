import { defineStore } from 'pinia'

export type ProjectTool = 'screenplay' | 'breakdown' | 'shots' | 'storyboard' | 'animatic' | 'production' | 'export'

export const useWorkspace = defineStore('workspace', {
  state: () => ({
    projectId: undefined as string | undefined,
    screenplayId: undefined as number | undefined,
    sceneId: undefined as number | undefined,
    history: ['screenplay'] as ProjectTool[],
    position: 0,
    constraintsDirty: false,
    constraintsSaving: false,
    constraintRevision: 0,
    navigationNotice: '',
  }),
  getters: {
    tool: (state) => state.history[state.position],
    canGoBack: (state) => state.position > 0,
    canGoForward: (state) => state.position + 1 < state.history.length,
  },
  actions: {
    openProject(id: string) {
      if (this.projectId === id) return
      this.$reset()
      this.projectId = id
    },
    openTool(tool: ProjectTool) {
      if (this.tool === tool) return
      this.history.splice(this.position + 1, this.history.length, tool)
      this.position++
    },
    back() {
      if (this.canGoBack) this.position--
    },
    forward() {
      if (this.canGoForward) this.position++
    },
  },
})
