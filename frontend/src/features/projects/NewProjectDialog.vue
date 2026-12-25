<script setup lang="ts">
import { inject, ref } from 'vue'
import { requestDraftLeaveKey } from '../../app/draftAutosave'
import { createProject, type Project } from '../../services/projects'
import { uploadScreenplay } from '../../services/screenplays'
import RecoveryDraftActions from './RecoveryDraftActions.vue'
import { useRecoveryDraft } from './useRecoveryDraft'

const emit = defineEmits<{ created: [project: Project] }>()
const dialog = ref<HTMLDialogElement>()
const name = ref('')
const saving = ref(false)
const error = ref('')
const file = ref<File>()
const created = ref<Project>()
const fileInput = ref<HTMLInputElement>()
let returnFocus: HTMLElement | null = null
const recovery = useRecoveryDraft(() => 'new-project', () => null, () => name.value, (value) => { name.value = value })
const requestDraftLeave = inject(requestDraftLeaveKey, async () => true)

function open(trigger: HTMLElement | null) {
  if (!dialog.value || dialog.value.open) return
  returnFocus = trigger
  name.value = ''
  error.value = ''
  file.value = undefined
  created.value = undefined
  if (fileInput.value) fileInput.value.value = ''
  recovery.load()
  dialog.value.showModal()
}

function restoreFocus() {
  recovery.deactivate()
  if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true })
  returnFocus = null
}

async function submit() {
  const title = name.value.trim()
  if (!title || saving.value) return
  if (file.value && !/\.(pdf|docx|txt)$/i.test(file.value.name)) {
    error.value = 'Choose a PDF, DOCX or TXT screenplay.'
    return
  }
  saving.value = true
  error.value = ''
  try {
    created.value ??= await createProject(title)
    recovery.clear()
    recovery.deactivate()
    if (file.value) {
      await uploadScreenplay(created.value.id, file.value, new AbortController().signal)
    }
    finish()
  } catch (cause) {
    error.value = created.value
      ? 'Project created. The upload could not be confirmed. Open the project to check its screenplays.'
      : cause instanceof TypeError
        ? 'Couldn’t confirm project creation. Check the project list before trying again.'
        : cause instanceof Error ? cause.message : 'Couldn’t create the project.'
  } finally {
    saving.value = false
  }
}

function finish() {
  if (!created.value) return
  emit('created', created.value)
  dialog.value?.close()
}

async function cancel(event?: Event) {
  event?.preventDefault()
  if (!saving.value && created.value) finish()
  else if (!saving.value && (!recovery.dirty.value || await requestDraftLeave())) dialog.value?.close()
}

defineExpose({ open })
</script>

<template>
  <dialog
    ref="dialog"
    class="project-dialog"
    aria-labelledby="new-project-title"
    @close="restoreFocus"
    @cancel="cancel"
  >
    <form @submit.prevent="submit">
      <h2 id="new-project-title">New project</h2>
      <label for="project-name">Project name</label>
      <input id="project-name" v-model="name" required autofocus :disabled="saving || !!created" />
      <div class="screenplay-option">
        <label for="new-project-screenplay">Screenplay <span>Optional</span></label>
        <input
          id="new-project-screenplay"
          ref="fileInput"
          type="file"
          accept=".pdf,.docx,.txt"
          aria-describedby="new-project-formats"
          :disabled="saving || !!created"
          @change="file = fileInput?.files?.[0]"
        />
        <p id="new-project-formats">PDF, DOCX or TXT</p>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <RecoveryDraftActions v-if="!created" :recovery="recovery" :disabled="saving" />
      <div class="dialog-actions">
        <button v-if="!created" class="quiet" type="button" :disabled="saving" @click="cancel()">Cancel</button>
        <button v-if="created && !saving" type="button" @click="finish">Open project</button>
        <button v-else type="submit" :disabled="saving || !name.trim()">
          {{ saving ? (created ? 'Uploading screenplay…' : 'Creating…') : 'Create project' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.screenplay-option { margin-block-start: 18px; }
.screenplay-option span, #new-project-formats { font-size: 0.85rem; }
.screenplay-option span { margin-inline-start: 8px; }
#new-project-formats { margin: 4px 0 0; }
</style>
