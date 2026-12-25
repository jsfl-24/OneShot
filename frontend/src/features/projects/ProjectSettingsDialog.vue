<script setup lang="ts">
import { inject, ref } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import { updateProject, type Project } from '../../services/projects'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const props = defineProps<{ project: Project }>()
const emit = defineEmits<{ updated: [project: Project]; defaults: [] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const description = ref('')
const saving = ref(false)
const error = ref('')
let opener: HTMLElement | null = null
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)
const recovery = useRecoveryDraft(
  () => 'project-settings',
  () => [props.project.name, props.project.description ?? null],
  () => ({ name: name.value, description: description.value }),
  (draft) => {
    name.value = draft.name
    description.value = draft.description
  },
)

function open(trigger: HTMLElement) {
  if (!dialog.value || dialog.value.open) return
  opener = trigger
  name.value = props.project.name
  description.value = props.project.description ?? ''
  error.value = ''
  recovery.load()
  dialog.value.showModal()
}

function onClose() {
  recovery.deactivate()
  if (opener?.isConnected && document.activeElement === document.body) opener.focus()
}

async function close(showDefaults = false) {
  if (saving.value || (recovery.dirty.value && !await requestDraftLeave())) return
  recovery.deactivate()
  dialog.value?.close()
  if (showDefaults) emit('defaults')
}

async function submit() {
  const title = name.value.trim()
  if (!title || saving.value || recovery.stale.value) return
  saving.value = true
  error.value = ''
  try {
    const changes: { name: string; description?: string | null } = { name: title }
    if (description.value !== (props.project.description ?? '')) {
      changes.description = description.value.trim() || null
    }
    const project = await updateProject(props.project.id, changes)
    recovery.clear()
    recovery.deactivate()
    dialog.value?.close()
    emit('updated', project)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Couldn’t save project settings.'
  } finally {
    saving.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="project-dialog" aria-labelledby="project-settings-title" @cancel.prevent="close()" @close="onClose">
    <form @submit.prevent="submit">
      <h2 id="project-settings-title">Project settings</h2>
      <label for="settings-project-name">Project name</label>
      <input id="settings-project-name" v-model="name" required autofocus :disabled="saving" />
      <label for="settings-project-description">Description</label>
      <textarea id="settings-project-description" v-model="description" rows="3" :disabled="saving" />
      <p v-if="error" role="alert">{{ error }}</p>
      <RecoveryDraftActions :recovery="recovery" :disabled="saving" />
      <div class="dialog-actions">
        <button class="quiet" type="button" :disabled="saving" @click="close(true)">Project defaults</button>
        <button class="quiet" type="button" :disabled="saving" @click="close()">Cancel</button>
        <button type="submit" :disabled="saving || !name.trim() || recovery.stale.value">
          {{ saving ? 'Saving…' : 'Save changes' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
textarea { box-sizing: border-box; width: 100%; font: inherit; }
label:not(:first-of-type) { margin-block-start: 12px; }
</style>
