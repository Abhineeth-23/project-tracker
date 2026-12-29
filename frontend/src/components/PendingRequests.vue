<template>
  <section v-if="requests.length > 0" class="bg-white rounded-lg shadow-sm border border-amber-300 overflow-hidden">
    <div class="px-4 md:px-6 py-3 bg-amber-50 border-b border-amber-200 flex items-center justify-between gap-2">
      <h3 class="text-sm md:text-base font-bold text-amber-900">Requests to join {{ company || 'a project' }}</h3>
      <span class="text-xs font-bold text-amber-800">{{ requests.length }} waiting</span>
    </div>
    <ul class="divide-y divide-slate-100">
      <li v-for="r in requests" :key="r.id" class="px-4 md:px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="text-sm">
          <p class="font-semibold text-slate-800">
            {{ r.name }} <span class="font-mono text-xs font-normal text-slate-500">{{ r.rollNumber }}</span>
          </p>
          <p class="text-xs text-slate-600 mt-0.5">
            Wants to join <strong>{{ r.company }}</strong><template v-if="r.team"> ({{ r.team }})</template>.
            <template v-if="r.currentProjects.length">Already in {{ r.currentProjects.join(', ') }}.</template>
          </p>
        </div>
        <div v-if="canDecide" class="flex gap-2 shrink-0">
          <button @click="decide(r, 'approved')" :disabled="busyId === r.id" class="px-3 py-1.5 rounded-md bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold disabled:opacity-50">Approve</button>
          <button @click="decide(r, 'rejected')" :disabled="busyId === r.id" class="px-3 py-1.5 rounded-md bg-white hover:bg-slate-100 border border-slate-300 text-slate-700 text-xs font-bold disabled:opacity-50">Reject</button>
        </div>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '../stores/auth'
import { apiFetch, errorText, sendJSON } from '../api'

// Leave company empty to list requests for every project
const props = defineProps({ company: { type: String, default: '' } })
const emit = defineEmits(['decided'])

const authStore = useAuthStore()
const canDecide = computed(() => authStore.user?.role === 'admin')
const requests = ref([])
const busyId = ref(null)

const load = async () => {
  const company = props.company
  const query = company ? `?company=${encodeURIComponent(company)}` : ''
  try {
    const res = await apiFetch(`/api/memberships/pending${query}`)
    if (res.ok && company === props.company) requests.value = await res.json()
  } catch (err) {
    console.error('Failed to load join requests', err)
  }
}

const decide = async (request, status) => {
  busyId.value = request.id
  try {
    const res = await sendJSON('PATCH', `/api/memberships/${request.id}`, { status })
    if (!res.ok) alert(await errorText(res, 'Could not save this decision.'))
    await load()
    emit('decided')
  } catch (err) {
    alert('Network error. Could not connect to backend.')
  } finally {
    busyId.value = null
  }
}

watch(() => props.company, load, { immediate: true })
</script>
