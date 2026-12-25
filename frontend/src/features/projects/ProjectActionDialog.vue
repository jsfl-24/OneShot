<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'
import {
  archiveProject, deleteProject, duplicateProject, renameProject, restoreProject, type Project,
} from '../../services/projects'

type ProjectAction = 'rename' | 'delete' | 'archive' | 'restore' | 'duplicate'
const emit = defineEmits<{
  updated: [project: Project]
  deleted: [id: number]
  duplicated: [project: Project]
}>()
const dialog = ref<HTMLDialogElement>()
const project = ref<Project>()
const action = ref<ProjectAction>('rename')
const name = ref('')
const pending = ref(false)
const error = ref('')
const discardsDraft = ref(false)
const recovery = useRecoveryDraft(
  () => `rename:${project.value?.id}`,
  () => [project.value?.name, project.value?.created_at],
  () => name.value,
  (value) => { name.value = value },
)
let opener: HTMLElement | null = null
const titles: Record<ProjectAction, string> = {
  rename: 'Rename project',
  delete: 'Delete project',
  archive: 'Archive project',
  restore: 'Restore project',
  duplicate: 'Duplicate project',
}
const invalid = computed(() => action.value === 'delete'
  ? name.value !== project.value?.name
  : action.value === 'rename' && (!name.value.trim() || recovery.stale.value))

async function open(target: Project, operation: ProjectAction, trigger: HTMLElement | null, dirty = false) {
  project.value = target
  action.value = operation
  name.value = operation === 'rename' ? target.name : ''
  error.value = ''
  discardsDraft.value = dirty
  opener = trigger
  if (operation === 'rename') recovery.load()
  await nextTick()
  if (!dialog.value?.open) dialog.value?.showModal()
}

async function submit() {
  const target = project.value
  if (!target || pending.value || invalid.value) return

  pending.value = true
  error.value = ''
  try {
    switch (action.value) {
      case 'delete':
        await deleteProject(target.id)
        emit('deleted', target.id)
        break
      case 'rename': {
        const renamed = await renameProject(target.id, name.value.trim())
        recovery.clear(`rename:${target.id}`)
        emit('updated', renamed)
        break
      }
      case 'archive':
        emit('updated', await archiveProject(target.id))
        break
      case 'restore':
        emit('updated', await restoreProject(target.id))
        break
      case 'duplicate':
        emit('duplicated', await duplicateProject(target.id))
        break
    }
    dialog.value?.close()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'The project could not be updated.'
  } finally {
    pending.value = false
  }
}

function restoreFocus() {
  if (opener?.isConnected) opener.focus()
  else document.getElementById('project-search')?.focus()
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="project-dialog" aria-labelledby="project-action-title" @close="restoreFocus" @cancel="pending && $event.preventDefault()">
    <form v-if="project" @submit.prevent="submit">
      <h2 id="project-action-title">{{ titles[action] }}</h2>
      <template v-if="action === 'delete'">
        <p>This permanently deletes {{ project.name }}, its screenplays, scenes, shots and production constraints.</p>
        <label for="project-action-name">Type {{ project.name }} to confirm</label>
      </template>
      <label v-else-if="action === 'rename'" for="project-action-name">Project name</label>
      <p v-else-if="action === 'archive'">Move {{ project.name }} to Archived. You can restore it any time.</p>
      <p v-else-if="action === 'restore'">Move {{ project.name }} back to All projects.</p>
      <p v-else>Create an active copy of {{ project.name }}, including its saved screenplays, shots and approvals.</p>
      <input v-if="action === 'rename' || action === 'delete'" id="project-action-name" v-model="name" autofocus required :disabled="pending" />
      <p v-if="discardsDraft">Any unsaved production constraint edits will be discarded.</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <RecoveryDraftActions v-if="action === 'rename'" :recovery="recovery" :disabled="pending" />
      <div class="dialog-actions">
        <button class="quiet" type="button" :autofocus="action !== 'rename' && action !== 'delete'" :disabled="pending" @click="dialog?.close()">Cancel</button>
        <button type="submit" :disabled="pending || invalid">
          {{ titles[action] }}
        </button>
      </div>
    </form>
  </dialog>
</template>
