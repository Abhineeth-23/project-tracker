<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @keydown.esc="emit('close')">
    <form @submit.prevent="save" role="dialog" aria-modal="true" aria-labelledby="project-form-title" class="bg-white rounded-lg shadow-2xl border border-slate-200 w-full max-w-lg max-h-[90vh] overflow-y-auto p-6 space-y-4">
      <h3 id="project-form-title" class="text-lg font-bold text-slate-900">{{ project ? `Edit ${project.name}` : 'Add a project' }}</h3>

      <p v-if="error" role="alert" class="p-2.5 bg-red-50 text-red-700 text-xs rounded-md border border-red-200 font-medium">{{ error }}</p>

      <label class="block text-xs font-semibold text-slate-700">
        Project name
        <input ref="nameInput" v-model="form.name" required maxlength="120" type="text" class="mt-1 w-full rounded-md border border-slate-300 py-2 px-3 text-sm font-normal focus:ring-2 focus:ring-[#4db03c] outline-none">
      </label>

      <label class="block text-xs font-semibold text-slate-700">
        Description (optional)
        <textarea v-model="form.description" rows="2" class="mt-1 w-full rounded-md border border-slate-300 py-2 px-3 text-sm font-normal focus:ring-2 focus:ring-[#4db03c] outline-none"></textarea>
      </label>

      <fieldset>
        <legend class="text-xs font-semibold text-slate-700 mb-1.5">Colour</legend>
        <div class="flex flex-wrap gap-2">
          <button
            v-for="preset in presets" :key="preset.color" type="button" @click="pick(preset)"
            :aria-pressed="form.color === preset.color"
            :class="['flex items-center gap-1.5 pl-1.5 pr-2.5 py-1 rounded-md border text-xs font-medium', form.color === preset.color ? 'border-slate-800 bg-slate-100 text-slate-900' : 'border-slate-200 text-slate-600 hover:border-slate-400']"
          >
            <span class="w-5 h-5 rounded flex items-end overflow-hidden" :style="{ background: preset.color }"><span class="w-full h-1.5" :style="{ background: preset.accent }"></span></span>
            {{ preset.label }}
          </button>
        </div>
      </fieldset>

      <label v-if="!project" class="block text-xs font-semibold text-slate-700">
        Teams, one per line (you can add more later)
        <textarea v-model="form.teams" rows="4" class="mt-1 w-full rounded-md border border-slate-300 py-2 px-3 text-sm font-normal focus:ring-2 focus:ring-[#4db03c] outline-none"></textarea>
      </label>

      <div class="flex items-center justify-between gap-2 pt-3 border-t border-slate-100">
        <button v-if="project" type="button" @click="toggleArchived" :disabled="saving" class="text-xs font-bold text-slate-600 hover:text-slate-900 underline disabled:opacity-50">
          {{ project.status === 'active' ? 'Archive project' : 'Restore project' }}
        </button>
        <div class="flex gap-2 ml-auto">
          <button type="button" @click="emit('close')" class="px-4 py-2 rounded-md text-xs font-bold text-slate-600 hover:bg-slate-100">Cancel</button>
          <button type="submit" :disabled="saving" class="px-4 py-2 rounded-md bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold disabled:opacity-50">
            {{ saving ? 'Saving...' : project ? 'Save changes' : 'Add project' }}
          </button>
        </div>
      </div>
    </form>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { errorText, sendJSON } from '../api'
import { THEME_PRESETS } from '../theme'

const props = defineProps({ project: { type: Object, default: null } })
const emit = defineEmits(['close', 'saved'])

const start = props.project || { name: '', description: '', ...THEME_PRESETS[2] }
const form = reactive({ name: start.name, description: start.description, color: start.color, accent: start.accent, teams: '' })
const presets = THEME_PRESETS.some(p => p.color === start.color)
  ? THEME_PRESETS
  : [{ label: 'Current', color: start.color, accent: start.accent }, ...THEME_PRESETS]
const saving = ref(false)
const error = ref('')
const nameInput = ref(null)

onMounted(() => nameInput.value?.focus())

const pick = ({ color, accent }) => Object.assign(form, { color, accent })

const submit = async (method, path, body) => {
  saving.value = true
  error.value = ''
  try {
    const res = await sendJSON(method, path, body)
    if (res.ok) emit('saved')
    else error.value = await errorText(res, 'Could not save the project.')
  } catch (err) {
    error.value = 'Network error. Could not connect to backend.'
  } finally {
    saving.value = false
  }
}

const save = () => {
  const { teams, ...details } = form
  if (props.project) return submit('PUT', `/api/projects/${props.project.id}`, details)
  return submit('POST', '/api/projects', { ...details, teams: teams.split('\n').map(t => t.trim()).filter(Boolean) })
}

const toggleArchived = () => {
  const archiving = props.project.status === 'active'
  if (archiving && !confirm(`Archive ${props.project.name}? Students can still read their logs but can't add new ones, and nobody new can join. You can restore it at any time.`)) return
  submit('PUT', `/api/projects/${props.project.id}`, { status: archiving ? 'archived' : 'active' })
}
</script>
