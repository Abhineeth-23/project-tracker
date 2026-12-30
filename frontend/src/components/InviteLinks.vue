<template>
  <div class="bg-white rounded-xl shadow-sm border border-slate-200 p-4 md:p-6 h-fit">
    <h3 class="text-base md:text-lg font-bold text-teal-700">Invite Students</h3>
    <p class="text-xs text-slate-500 mt-1 mb-5">New students can only register for {{ company }} with a link you create here.</p>

    <form @submit.prevent="create" class="space-y-4">
      <div>
        <label for="invite-team" :class="LABEL">Team</label>
        <select id="invite-team" v-model="team" :class="[INPUT, 'bg-white']">
          <option value="">Student chooses</option>
          <option v-for="t in teams" :key="t.id" :value="t.name">{{ t.name }}</option>
        </select>
      </div>
      <div class="grid grid-cols-2 gap-3">
        <div>
          <label for="invite-uses" :class="LABEL">Students</label>
          <input id="invite-uses" type="number" required min="1" max="500" v-model.number="maxUses" :class="INPUT">
        </div>
        <div>
          <label for="invite-days" :class="LABEL">Valid for (days)</label>
          <input id="invite-days" type="number" required min="1" max="90" v-model.number="days" :class="INPUT">
        </div>
      </div>
      <button type="submit" :disabled="isCreating" class="w-full bg-teal-600 hover:bg-teal-700 text-white font-bold py-2.5 rounded-lg shadow-sm text-sm disabled:opacity-50">
        Create Invite Link
      </button>
    </form>

    <div v-if="invites.length" class="border-t border-slate-100 mt-6 pt-4">
      <h4 :class="LABEL">Open Invites</h4>
      <ul class="space-y-2 max-h-[300px] overflow-y-auto pr-1">
        <li v-for="i in invites" :key="i.id" class="bg-slate-50 border border-slate-200 p-2.5 rounded-lg text-xs text-slate-600">
          <p class="font-semibold text-sm text-slate-700">{{ i.team || 'Any team' }}</p>
          <p class="mt-0.5">{{ i.uses }} of {{ i.maxUses }} used, expires {{ formatDate(i.expiresAt) }}</p>
          <input readonly :value="linkFor(i)" @focus="$event.target.select()" aria-label="Invite link" class="mt-2 w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-[11px] outline-none focus:ring-2 focus:ring-teal-500">
          <div class="mt-2 flex gap-4">
            <button @click="copy(i)" class="text-teal-700 hover:underline font-bold">{{ copiedId === i.id ? 'Copied' : 'Copy link' }}</button>
            <button @click="revoke(i)" class="text-red-600 hover:underline font-bold">Revoke</button>
          </div>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { apiFetch, errorText, sendJSON } from '../api'

const props = defineProps({ company: { type: String, required: true }, teams: { type: Array, default: () => [] } })

const LABEL = 'block text-[10px] md:text-xs font-bold text-slate-500 uppercase mb-2'
const INPUT = 'w-full rounded-lg border border-slate-200 py-2 px-3 text-sm focus:ring-2 focus:ring-teal-500 outline-none'

const invites = ref([])
const team = ref('')
const maxUses = ref(1)
const days = ref(7)
const isCreating = ref(false)
const copiedId = ref(null)

// The site root always loads, even if the host has no rewrite rule for deeper paths. It redirects to /login.
const linkFor = (invite) => `${window.location.origin}/?invite=${invite.token}`
const formatDate = (ms) => new Date(ms).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

const load = async () => {
  const company = props.company
  if (!company) return
  try {
    const res = await apiFetch(`/api/invites?company=${encodeURIComponent(company)}`)
    if (res.ok && company === props.company) invites.value = await res.json()
  } catch (err) {
    console.error('Failed to load invites', err)
  }
}

const create = async () => {
  isCreating.value = true
  try {
    const res = await sendJSON('POST', '/api/invites', {
      company: props.company, team: team.value, maxUses: maxUses.value, days: days.value
    })
    if (!res.ok) return alert(await errorText(res, 'Could not create this invite.'))
    await load()
  } catch (err) {
    alert('Network error. Could not connect to backend.')
  } finally {
    isCreating.value = false
  }
}

const copy = async (invite) => {
  try {
    await navigator.clipboard.writeText(linkFor(invite))
    copiedId.value = invite.id
  } catch {
    alert('Could not copy. Select the link and copy it by hand.')
  }
}

const revoke = async (invite) => {
  if (!confirm('Revoke this link? Nobody else will be able to register with it.')) return
  try {
    const res = await apiFetch(`/api/invites/${invite.id}`, { method: 'DELETE' })
    if (!res.ok) alert(await errorText(res, 'Could not revoke this invite.'))
    await load()
  } catch (err) {
    alert('Network error. Could not connect to backend.')
  }
}

watch(() => props.company, () => {
  invites.value = []
  team.value = ''
  load()
}, { immediate: true })
</script>
