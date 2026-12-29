<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @keydown.esc="emit('close')">
    <div role="dialog" aria-modal="true" aria-labelledby="my-projects-title" class="bg-white rounded-lg shadow-2xl border border-slate-200 w-full max-w-md max-h-[90vh] overflow-y-auto p-6">
      <div class="flex items-center justify-between mb-4 pb-3 border-b border-slate-100">
        <h3 id="my-projects-title" class="text-base font-bold text-slate-800">My Projects</h3>
        <button ref="closeButton" @click="emit('close')" aria-label="Close" class="text-slate-500 hover:text-slate-700 px-2 text-lg leading-none">×</button>
      </div>

      <ul class="space-y-2 mb-5">
        <li v-for="p in projects" :key="p.membershipId" class="flex items-center justify-between gap-3 border border-slate-200 rounded-md px-3 py-2.5">
          <div class="min-w-0">
            <p class="text-sm font-semibold text-slate-800 truncate">{{ p.company }}</p>
            <p class="text-xs text-slate-500">{{ p.team || 'No team yet' }}</p>
          </div>
          <span v-if="p.status !== 'approved'" :class="['text-xs font-bold shrink-0', p.status === 'pending' ? 'text-amber-700' : 'text-red-700']">
            {{ p.status === 'pending' ? 'Waiting for approval' : 'Not approved' }}
          </span>
          <span v-else-if="p.company === authStore.user.company" class="text-xs font-bold text-emerald-700 shrink-0">Viewing</span>
          <button v-else @click="emit('switch', p.company)" class="text-xs font-bold text-blue-700 hover:underline shrink-0">Open</button>
        </li>
      </ul>

      <form v-if="joinable.length" @submit.prevent="request" class="space-y-3 pt-4 border-t border-slate-100">
        <p class="text-sm font-semibold text-slate-800">Join another project</p>
        <p class="text-xs text-slate-500">The administrator has to approve your request before you can open it.</p>
        <label class="block text-xs font-semibold text-slate-700">
          Project
          <select v-model="company" required class="mt-1 w-full rounded-md border border-slate-300 py-2 px-3 text-sm font-normal bg-white">
            <option value="" disabled>Choose a project</option>
            <option v-for="p in joinable" :key="p.id" :value="p.name">{{ p.name }}</option>
          </select>
        </label>
        <label v-if="company" class="block text-xs font-semibold text-slate-700">
          Team
          <select v-model="team" class="mt-1 w-full rounded-md border border-slate-300 py-2 px-3 text-sm font-normal bg-white">
            <option value="">Unassigned (assign later)</option>
            <option v-for="t in teams" :key="t.id" :value="t.name">{{ t.name }}</option>
          </select>
        </label>
        <button type="submit" :disabled="busy || !company" class="w-full py-2.5 rounded-md bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold disabled:opacity-50">
          {{ busy ? 'Sending...' : 'Send request' }}
        </button>
      </form>
      <p v-if="message" role="status" class="mt-3 text-xs font-semibold text-slate-700">{{ message }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '../stores/auth'
import { apiFetch, errorText, sendJSON } from '../api'

const emit = defineEmits(['close', 'switch'])
const authStore = useAuthStore()

const allProjects = ref([])
const teams = ref([])
const company = ref('')
const team = ref('')
const busy = ref(false)
const message = ref('')
const closeButton = ref(null)

const projects = computed(() => authStore.user?.projects || [])
const joinable = computed(() => {
  const taken = projects.value.filter(p => p.status !== 'rejected').map(p => p.company)
  return allProjects.value.filter(p => !taken.includes(p.name))
})

onMounted(async () => {
  closeButton.value?.focus()
  try {
    const [res] = await Promise.all([apiFetch('/api/projects'), authStore.refreshStudent()])
    if (res.ok) allProjects.value = await res.json()
  } catch (err) {
    message.value = 'Network error. Could not load projects.'
  }
})

watch(company, async (name) => {
  team.value = ''
  teams.value = []
  if (!name) return
  try {
    const res = await apiFetch(`/api/teams?company=${encodeURIComponent(name)}`)
    if (res.ok && name === company.value) teams.value = await res.json()
  } catch (err) {
    console.error('Failed to load teams', err)
  }
})

const request = async () => {
  busy.value = true
  message.value = ''
  try {
    const res = await sendJSON('POST', '/api/memberships', { company: company.value, team: team.value })
    if (res.ok) {
      message.value = `Request sent. You can open ${company.value} once it is approved.`
      company.value = ''
      await authStore.refreshStudent()
    } else {
      message.value = await errorText(res, 'Could not send the request.')
    }
  } catch (err) {
    message.value = 'Network error. Could not connect to backend.'
  } finally {
    busy.value = false
  }
}
</script>
